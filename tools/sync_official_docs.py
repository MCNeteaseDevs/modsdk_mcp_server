#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""网易新文档站 (newdev/docs VitePress) 全量确定性同步引擎。

以 https://mc.163.com/newdev/docs/api-index.json 为一级真相源，
一次性同步：
- ModSDK 3.11 / BE 1.26.20 (ModAPI-Beta): 接口、事件、枚举值、更新信息
- Apollo / PresetAPI / ShaderSDK 全量结构化索引与正文
- 精选官方 mcguide 纯 Markdown 教程（含 3.11 世界生成、连接纹理、UI、规范、审核白名单）
- 同源冻结 3.10 稳定版基线 (ModAPI)，产出零格式噪声的 3.10 → 3.11 机器可读差异与迁移说明

所有文件完成校验后才以事务方式原子落盘，失败自动回滚。MCP 运行时完全离线。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

SITE_URL = "https://mc.163.com"
DOCS_ROOT_URL = "https://mc.163.com/newdev/docs"
API_INDEX_JSON_URL = "https://mc.163.com/newdev/docs/api-index.json"
MODAPI_311_CHANGELOG_URL = "https://mc.163.com/newdev/docs/api/ModAPI-Beta/gengxinxinxi/3.11.html"
MODAPI_310_CHANGELOG_URL = "https://mc.163.com/newdev/docs/api/gengxinxinxi/3.10.html"
PYTHON_WHITELIST_URL = (
    "https://mc.163.com/newdev/docs/mcguide/36-shenheyuxiajia/"
    "kecheng-07-python-mokuaibaimingdan.html"
)
PYTHON_WHITELIST_DOC_PATH = "审核与下架/Python模块白名单"
USER_AGENT = "Mozilla/5.0 (compatible; modsdk-mcp-doc-sync/3.11)"

SIDE_CODE_MAP = {
    0: "通用",
    1: "客户端",
    2: "服务端",
    3: "服务端/客户端",
}

# 经核验 HTTP 200 的精选官方 mcguide 纯 Markdown 教程清单（本地相对 docs/教程/ 的路径 -> URL）
CURATED_GUIDES: Dict[str, str] = {
    # 3.11 数据驱动世界生成（全部 9 篇）
    "世界生成/1-概述与快速开始": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/6-zidingyishijieshengcheng/1-gaishuyukuaisukaishi.html",
    "世界生成/2-维度入口与地形设置": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/6-zidingyishijieshengcheng/2-weidurukouyudixingshezhi.html",
    "世界生成/3-密度函数": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/6-zidingyishijieshengcheng/3-miduhanshu.html",
    "世界生成/4-噪声与随机种子控制": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/6-zidingyishijieshengcheng/4-zaoshengyusuijizhongzikongzhi.html",
    "世界生成/5-群系分布": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/6-zidingyishijieshengcheng/5-qunxifenbu.html",
    "世界生成/6-地表与洞顶方块": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/6-zidingyishijieshengcheng/6-dibiaoyudongdingfangkuai.html",
    "世界生成/7-洞穴与峡谷": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/6-zidingyishijieshengcheng/7-dongxueyuxiagu.html",
    "世界生成/8-结构地形适配": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/6-zidingyishijieshengcheng/8-jiegoudixingshipei.html",
    "世界生成/9-综合示例与常见问题排查": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/6-zidingyishijieshengcheng/9-zongheshiliyuchangjianwentipaicha.html",
    # 自定义方块（含 3.11 netease:connected_texture）
    "自定义方块/0-自定义方块概述": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/0-zidingyifangkuaigaishu.html",
    "自定义方块/1-JSON组件": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/1-json-zujian.html",
    "自定义方块/2-功能": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/2-gongneng.html",
    "自定义方块/4-自定义方块实体": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/4-zidingyifangkuaishiti.html",
    "自定义方块/4.1-自定义方块实体外观": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/4-1-zidingyifangkuaishitiwaiguan.html",
    "自定义方块/5-自定义方块模型": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/5-zidingyifangkuaimoxing.html",
    "自定义方块/8-常见报错": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/8-changjianbaocuo.html",
    "自定义方块/自定义红石方块": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/3-teshufangkuai/4-zidingyihongshifangkuai.html",
    # 自定义物品与分页分组
    "自定义物品/1-自定义基础物品": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/1-zidingyiwupin/1-zidingyijichuwupin.html",
    "自定义物品/2-自定义武器及工具": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/1-zidingyiwupin/2-zidingyiwuqijigongju.html",
    "自定义物品/3-自定义盔甲": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/1-zidingyiwupin/3-zidingyikuijia.html",
    "自定义物品/4-自定义生物蛋": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/1-zidingyiwupin/4-zidingyishengwudan.html",
    "自定义物品/5-自定义蓄力物品": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/1-zidingyiwupin/5-zidingyixuliwupin.html",
    "自定义物品/7-自定义桶": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/1-zidingyiwupin/7-zidingyitong.html",
    "自定义物品/8-自定义盾牌": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/1-zidingyiwupin/8-zidingyidunpai.html",
    "自定义物品/9-自定义鱼竿": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/1-zidingyiwupin/9-zidingyiyugan.html",
    "自定义物品/自定义配方": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/5-zidingyipeifang.html",
    "自定义物品/自定义物品分组": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/12-zidingyiwupinfenzu.html",
    "自定义物品/自定义物品分页": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/13-zidingyiwupinfenye.html",
    # 自定义维度
    "自定义维度/0-总览": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/4-zidingyiweidu/0-zidingyiweidujixiangguanneirongzonglan.html",
    "自定义维度/1-自定义维度": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/4-zidingyiweidu/1-zidingyiweidu.html",
    "自定义维度/2-群系地貌": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/4-zidingyiweidu/2-qunxidimao.html",
    "自定义维度/3-生物生成": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/4-zidingyiweidu/3-shengwushengcheng.html",
    "自定义维度/4-自定义特征": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/4-zidingyiweidu/4-zidingyitezheng.html",
    "自定义维度/5-自定义传送门": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/4-zidingyiweidu/5-zidingyichuansongmen.html",
    "自定义维度/6-自定义大型特征": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/4-zidingyiweidu/6-zidingyidaxingtezheng.html",
    # 自定义生物
    "自定义生物/01-自定义基础生物": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/3-zidingyishengwu/01-zidingyijichushengwu.html",
    "自定义生物/02-重写原版生物": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/3-zidingyishengwu/02-zhongxieyuanbanshengwu.html",
    "自定义生物/03-实体位置绑定": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/3-zidingyishengwu/03-shengwuweizhibangding.html",
    "自定义生物/04-使用API修改玩家表现": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/3-zidingyishengwu/04-shiyong-api-xiugaiwanjiabiaoxian.html",
    "自定义生物/05-使用坐骑拓展接口": "/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/3-zidingyishengwu/05-shiyong-api-zidingyizuoqi.html",
    # 物理玩法
    "物理玩法/1-物理的使用指南": "/mcguide/20-wanfakaifa/20-wuliwanfakaifa/1-wulideshiyongzhinan.html",
    # 界面与交互 (JSON UI)
    "界面与交互/30-UI说明文档": "/mcguide/18-jiemianyujiaohu/30-ui-shuomingwendang.html",
    "界面与交互/70-UI数据绑定": "/mcguide/18-jiemianyujiaohu/70-ui-shujubangding.html",
    "界面与交互/61-原生界面修改文档": "/mcguide/18-jiemianyujiaohu/61-yuanshengjiemianxiugaiwendang.html",
    # 规范与审核
    "规范与审核/5-多人联机适配规范": "/mcguide/9-guifankaifa/5-duorenlianjishipeiguifan.html",
    "规范与审核/6-模型规范指南": "/mcguide/9-guifankaifa/6-moxingguifanzhinan.html",
    "规范与审核/7-性能优化规范": "/mcguide/9-guifankaifa/7-xingnengyouhuaguifan.html",
    "规范与审核/8-通用设置接口规范": "/mcguide/9-guifankaifa/8-tongyongshezhiguifan.html",
    "规范与审核/开发者内容审核制度介绍": "/mcguide/36-shenheyuxiajia/kecheng-02-kaifazheneirongshenhezhidujieshao.html",
    "规范与审核/机器审核流程及指标介绍": "/mcguide/36-shenheyuxiajia/kecheng-03-jiqishenheliuchengjizhibiaojieshao.html",
    "规范与审核/模组性能违规及处罚细则": "/mcguide/36-shenheyuxiajia/kecheng-04-mozuxingnengweiguijichufaxize.html",
}

Fetcher = Callable[[str], Tuple[str, Mapping[str, str]]]


@dataclass
class BookSnapshot:
    version: str
    status: str
    api_entries: List[Dict[str, Any]]
    event_entries: List[Dict[str, Any]]
    enum_pages: Dict[str, Dict[str, Any]]
    extra_pages: Dict[str, Dict[str, Any]] = field(default_factory=dict)


@dataclass
class SyncPlan:
    version: str
    files: Dict[Path, Optional[str]]
    api_entries: List[Dict[str, Any]]
    event_entries: List[Dict[str, Any]]
    comparison: Dict[str, Any]
    guide_count: int
    page_count: int


# ============================================================================
# VitePress HTML 正文提取与 Markdown 转换
# ============================================================================

def _find_matching_div_end(html: str, start: int) -> int:
    depth = 0
    for tag in re.finditer(r"</?div\b[^>]*>", html[start:], re.I):
        text = tag.group(0)
        if text.startswith("</"):
            depth -= 1
            if depth == 0:
                return start + tag.start()
        elif not text.endswith("/>"):
            depth += 1
    return len(html)


def extract_vp_doc_html(html: str) -> str:
    """提取 VitePress 页面中 <main> 内的 .vp-doc 正文 HTML。"""
    main_match = re.search(r"<main\b[^>]*>(.*?)</main>", html, re.S | re.I)
    scope = main_match.group(1) if main_match else html
    vp_match = re.search(r'<div\b[^>]*class="[^"]*\bvp-doc\b[^"]*"[^>]*>', scope, re.I)
    if vp_match:
        end = _find_matching_div_end(scope, vp_match.start())
        return scope[vp_match.end():end]
    # 兼容旧 VuePress 测试夹具
    old_marker = '<div class="theme-default-content content__default">'
    old_start = html.find(old_marker)
    if old_start != -1:
        old_start += len(old_marker)
        end = _find_matching_div_end(html, old_start - len(old_marker))
        return html[old_start:end]
    raise ValueError("找不到 VitePress vp-doc 正文容器")


def normalize_text(value: str) -> str:
    value = unescape(re.sub(r"<[^>]+>", " ", value))
    value = value.replace("\xa0", " ").replace("\u200b", "")
    return re.sub(r"\s+", " ", value).strip()


def _strip_vp_noise(html: str) -> str:
    html = re.sub(r'<a\b[^>]*class="[^"]*header-anchor[^"]*"[^>]*>.*?</a>', "", html, flags=re.S | re.I)
    html = re.sub(r'<button\b[^>]*class="[^"]*copy[^"]*"[^>]*>.*?</button>', "", html, flags=re.S | re.I)
    html = re.sub(r'<span\b[^>]*class="lang"[^>]*>.*?</span>', "", html, flags=re.S | re.I)
    html = re.sub(r"<script\b[^>]*>.*?</script>", "", html, flags=re.S | re.I)
    html = re.sub(r"<style\b[^>]*>.*?</style>", "", html, flags=re.S | re.I)
    return html


def _extract_code_block_text(pre_html: str) -> str:
    """将 Shiki/Prism 高亮的 <pre><code>...</code></pre> 还原为纯代码文本。"""
    # Shiki 使用 <span class="line">...</span> 分行
    if 'class="line"' in pre_html:
        lines = re.findall(r'<span class="line">(.*?)</span>(?=\n|<span class="line">|</code>)', pre_html, re.S)
        if lines:
            decoded = [unescape(re.sub(r"<[^>]+>", "", ln)).replace("\xa0", " ").rstrip() for ln in lines]
            return "\n".join(decoded).strip("\n")
    text = unescape(re.sub(r"<[^>]+>", "", pre_html))
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
    return "\n".join(line.rstrip() for line in text.strip().split("\n"))


class MarkdownConverter(HTMLParser):
    """VitePress HTML -> 干净纯文本 Markdown（自动丢弃图片标签噪音）。"""

    def __init__(self, base_url: str = "") -> None:
        super().__init__(convert_charrefs=True)
        self.out: List[str] = []
        self.list_stack: List[str] = []
        self.in_pre = False
        self.in_code = False
        self.in_table = False
        self.in_cell = False
        self.current_row: List[str] = []
        self.current_cell: List[str] = []
        self.table_header_written = False
        self.base_url = base_url
        self.links: List[str] = []
        self.nested_cells = 0
        self.lang_hint = ""
        self.skip_depth = 0

    def handle_starttag(self, tag: str, attrs: Sequence[Tuple[str, Optional[str]]]) -> None:
        am = dict(attrs)
        cls = am.get("class", "") or ""
        if self.skip_depth:
            if tag not in ("br", "hr", "img", "meta", "input"):
                self.skip_depth += 1
            return
        if tag == "a" and "header-anchor" in cls:
            self.skip_depth = 1
            return
        if tag == "button" and "copy" in cls:
            self.skip_depth = 1
            return
        if tag == "span" and cls.strip() == "lang":
            self.skip_depth = 1
            return
        if tag == "div" and "language-" in cls:
            m = re.search(r"language-([A-Za-z0-9_-]+)", cls)
            if m:
                self.lang_hint = m.group(1)
        if self.in_cell:
            if tag in ("td", "th"):
                self.nested_cells += 1
            if tag in ("br", "p", "li", "tr", "td", "th"):
                self.current_cell.append(" ")
            return
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._blank()
            self.out.append("#" * int(tag[1]) + " ")
        elif tag == "p":
            self._blank()
        elif tag in ("ul", "ol"):
            self.list_stack.append(tag)
            self._blank()
        elif tag == "li":
            self._blank()
            indent = "  " * max(0, len(self.list_stack) - 1)
            marker = "1. " if self.list_stack and self.list_stack[-1] == "ol" else "- "
            self.out.append(indent + marker)
        elif tag == "br":
            self.out.append("\n")
        elif tag == "strong":
            self.out.append("**")
        elif tag == "em":
            self.out.append("*")
        elif tag == "pre":
            self.in_pre = True
            lang = self.lang_hint
            self.lang_hint = ""
            if not lang and "language-python" in cls:
                lang = "python"
            self._blank()
            self.out.append("```{}\n".format(lang))
        elif tag == "code" and not self.in_pre:
            self.in_code = True
            self.out.append("`")
        elif tag == "table":
            self.in_table = True
            self.table_header_written = False
            self._blank()
        elif tag == "tr" and self.in_table:
            self.current_row = []
        elif tag in ("td", "th") and self.in_table:
            self.in_cell = True
            self.current_cell = []
        elif tag == "a":
            href = am.get("href", "") or ""
            self.links.append(urllib.parse.urljoin(self.base_url, href))
            self.out.append("[")
        elif tag == "img":
            # 纯 Markdown 文档不保留外链图片标签，节省上下文
            return

    def handle_endtag(self, tag: str) -> None:
        if self.skip_depth:
            self.skip_depth -= 1
            return
        if self.in_cell and tag not in ("td", "th"):
            if tag in ("p", "li", "tr"):
                self.current_cell.append(" ")
            return
        if self.in_cell and tag in ("td", "th") and self.nested_cells:
            self.nested_cells -= 1
            self.current_cell.append(" ")
            return
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6", "p", "li"):
            self._blank()
        elif tag in ("ul", "ol"):
            if self.list_stack:
                self.list_stack.pop()
            self._blank()
        elif tag == "strong":
            self.out.append("**")
        elif tag == "em":
            self.out.append("*")
        elif tag == "pre":
            self.out.append("\n```\n\n")
            self.in_pre = False
        elif tag == "code" and self.in_code and not self.in_pre:
            self.out.append("`")
            self.in_code = False
        elif tag in ("td", "th") and self.in_table:
            self.current_row.append(normalize_text("".join(self.current_cell)))
            self.in_cell = False
            self.current_cell = []
        elif tag == "tr" and self.in_table and self.current_row:
            row = "| " + " | ".join(cell.replace("|", "\\|") for cell in self.current_row) + " |\n"
            self.out.append(row)
            if not self.table_header_written:
                self.out.append("| " + " | ".join("---" for _ in self.current_row) + " |\n")
                self.table_header_written = True
            self.current_row = []
        elif tag == "table":
            self.in_table = False
            self._blank()
        elif tag == "a" and self.links:
            url = self.links.pop()
            if url.startswith("#"):
                self.out.append("]")
            else:
                self.out.append("]({})".format(url))

    def handle_data(self, data: str) -> None:
        if self.skip_depth:
            return
        cleaned = data.replace("\u200b", "")
        if self.in_cell:
            self.current_cell.append(cleaned)
        elif self.in_pre:
            self.out.append(cleaned)
        elif not cleaned.strip():
            return
        else:
            self.out.append(cleaned)

    def _blank(self) -> None:
        if not self.out:
            return
        text = "".join(self.out[-3:])
        if re.search(r"(?:^|\n)[ \t]*(?:- |1\. )$", text):
            return
        if text.endswith("\n\n"):
            return
        self.out.append("\n" if text.endswith("\n") else "\n\n")

    def markdown(self) -> str:
        text = "".join(self.out)
        text = re.sub(r"[ \t]+\n", "\n", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip() + "\n"


def html_to_markdown(vp_html: str, source_url: str = "") -> str:
    parser = MarkdownConverter(source_url)
    parser.feed(_strip_vp_noise(vp_html))
    parser.close()
    return parser.markdown()


def render_doc(markdown: str, url: str, last_modified: str, version: str = "3.11") -> str:
    return (
        "---\n"
        'source_url: "{}"\n'
        'last_modified: "{}"\n'
        'sdk_version: "{}"\n'
        'synced_from: "NetEase newdev official docs"\n'
        "---\n\n"
        "{}"
    ).format(url, last_modified, version, markdown)


# ============================================================================
# API/事件条目结构化解析（防双端锚点冲突 + 保留备注内缩进代码块）
# ============================================================================

class TableParser(HTMLParser):
    """保留最外层表格列；嵌套表格压平为单元格文本。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.rows: List[List[str]] = []
        self.row: List[str] = []
        self.cell: Optional[List[str]] = None

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag == "table":
            self.depth += 1
        elif tag == "tr" and self.depth == 1:
            self.row = []
        elif tag in ("td", "th") and self.depth == 1:
            self.cell = []
        elif self.cell is not None and tag in ("td", "th", "tr", "br", "p", "li"):
            self.cell.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag == "table":
            self.depth -= 1
        elif tag in ("td", "th") and self.depth == 1 and self.cell is not None:
            self.row.append(re.sub(r"\s+", " ", "".join(self.cell)).replace("\u200b", "").strip())
            self.cell = None
        elif tag == "tr" and self.depth == 1 and self.row:
            self.rows.append(self.row)
        elif self.cell is not None and tag in ("td", "th", "tr", "p", "li"):
            self.cell.append(" ")

    def handle_data(self, text: str) -> None:
        if self.cell is not None:
            self.cell.append(text)


def parse_table(table_html: str) -> List[List[str]]:
    parser = TableParser()
    parser.feed(table_html)
    parser.close()
    return parser.rows


def _table_after_label(section_html: str, label: str) -> str:
    match = re.search(
        r">\s*{}\s*</p>\s*(?:<[^>]+>\s*)*(<table\b[^>]*>)".format(re.escape(label)),
        section_html,
        re.S | re.I,
    )
    if not match:
        return ""
    start = match.start(1)
    depth = 0
    for tag in re.finditer(r"</?table\b[^>]*>", section_html[start:], re.I):
        depth += -1 if tag.group(0).startswith("</") else 1
        if depth == 0:
            return section_html[start:start + tag.end()]
    return ""


def parse_params(section_html: str) -> List[Dict[str, str]]:
    table_html = _table_after_label(section_html, "参数")
    rows = parse_table(table_html) if table_html else []
    return [
        {
            "param_name": row[0],
            "param_type": row[1],
            "param_comment": row[2],
        }
        for row in rows[1:]
        if len(row) >= 3
    ]


def parse_return(section_html: str) -> Dict[str, str]:
    table_html = _table_after_label(section_html, "返回值")
    rows = parse_table(table_html) if table_html else []
    if len(rows) > 1 and len(rows[1]) >= 2:
        return {"return_type": rows[1][0], "return_comment": rows[1][1]}
    if re.search(r">\s*返回值\s*</p>\s*<p\b[^>]*>\s*无\s*</p>", section_html, re.S):
        return {"return_type": "", "return_comment": "无"}
    return {"return_type": "", "return_comment": ""}


def parse_desc(section_html: str, fallback: str) -> str:
    match = re.search(r">\s*描述\s*</p>\s*<p\b[^>]*>(.*?)</p>", section_html, re.S | re.I)
    return normalize_text(match.group(1)) if match else fallback


def _extract_top_level_lis(ul_html: str) -> List[str]:
    """切分最外层 <li>...</li>，完整保留内嵌 <pre>、<ul> 与缩进代码块。"""
    items: List[str] = []
    pos = 0
    while True:
        start_m = re.search(r"<li\b[^>]*>", ul_html[pos:], re.I)
        if not start_m:
            break
        start = pos + start_m.start()
        depth = 0
        end = len(ul_html)
        for tag in re.finditer(r"</?li\b[^>]*>", ul_html[start:], re.I):
            depth += -1 if tag.group(0).startswith("</") else 1
            if depth == 0:
                end = start + tag.end()
                break
        inner = ul_html[pos + start_m.end():end - 5 if ul_html[end - 5:end].lower() == "</li>" else end]
        items.append(inner)
        pos = end
    return items


def parse_remarks(section_html: str) -> List[str]:
    """按 bullet 分组解析备注，保留缩进代码块与子列表，不丢失示例。"""
    marker = re.search(r">\s*备注\s*</p>", section_html, re.S | re.I)
    if not marker:
        return []
    tail = section_html[marker.end():]
    end_candidates = [
        m.start()
        for m in (
            re.search(r"<li\b[^>]*>\s*<p\b[^>]*>\s*示例\s*</p>", tail, re.S | re.I),
            re.search(r"<h3\b", tail, re.I),
        )
        if m
    ]
    block = tail[:min(end_candidates)] if end_candidates else tail
    ul_m = re.search(r"<ul\b[^>]*>(.*)</ul>", block, re.S | re.I)
    if ul_m:
        raw_items = _extract_top_level_lis(ul_m.group(1))
    else:
        raw_items = _extract_top_level_lis(block)
    cleaned: List[str] = []
    for raw in raw_items:
        # 把 <pre> 代码块转换成带缩进的代码块保留在同一条 remark 中
        parts: List[str] = []
        cursor = 0
        for pre_m in re.finditer(r"<pre\b[^>]*>.*?</pre>", raw, re.S | re.I):
            prefix = normalize_text(raw[cursor:pre_m.start()])
            if prefix:
                parts.append(prefix)
            code = _extract_code_block_text(pre_m.group(0))
            if code:
                parts.append("```\n" + code + "\n```")
            cursor = pre_m.end()
        suffix = normalize_text(raw[cursor:])
        if suffix:
            parts.append(suffix)
        joined = "\n".join(parts).strip()
        if joined and joined not in cleaned:
            cleaned.append(joined)
    if not cleaned:
        fallback = normalize_text(block)
        if fallback:
            cleaned.append(fallback)
    return cleaned


def parse_examples(section_html: str) -> List[str]:
    """仅从“示例”小节之后提取代码示例（无示例标记时回退全节）。"""
    ex_marker = re.search(r">\s*示例\s*</p>", section_html, re.S | re.I)
    scope = section_html[ex_marker.end():] if ex_marker else section_html
    examples = []
    for pre_m in re.finditer(r"<pre\b[^>]*>.*?</pre>", scope, re.S | re.I):
        code = _extract_code_block_text(pre_m.group(0))
        if code:
            examples.append(code)
    return examples


def extract_heading_section(vp_html: str, name: str, link_fragment: str = "") -> str:
    """精确提取单个 API/事件所属的 <h2> 区块，彻底规避双端锚点冲突。"""
    candidates = [name.lower()]
    if link_fragment:
        frag = urllib.parse.unquote(link_fragment).lower()
        if frag not in ("服务端接口", "客户端接口", "服务端", "客户端") and frag not in candidates:
            candidates.append(frag)
    for anchor in candidates:
        pat = re.compile(r'<h2\b[^>]*\bid=["\']{}["\'][^>]*>'.format(re.escape(anchor)), re.I)
        m = pat.search(vp_html)
        if m:
            nxt = re.search(r"<h2\b", vp_html[m.end():], re.I)
            end = m.end() + nxt.start() if nxt else len(vp_html)
            return vp_html[m.start():end]
    # 回退：扫描全部 <h2>，匹配清洗后的精确标题文本
    headings = list(re.finditer(r"<h2\b[^>]*>(.*?)</h2>", vp_html, re.S | re.I))
    target = name.lower()
    for idx, hm in enumerate(headings):
        title = normalize_text(_strip_vp_noise(hm.group(1))).lower()
        if title == target or title.startswith(target + " "):
            end = headings[idx + 1].start() if idx + 1 < len(headings) else len(vp_html)
            return vp_html[hm.start():end]
    return ""


def split_side_sections(section_html: str) -> Dict[str, str]:
    headings = list(re.finditer(r"<h3\b[^>]*>(.*?)</h3>", section_html, re.S | re.I))
    sections: Dict[str, str] = {}
    for idx, hm in enumerate(headings):
        title = normalize_text(_strip_vp_noise(hm.group(1)))
        side = ""
        if "服务端接口" in title:
            side = "服务端"
        elif "客户端接口" in title:
            side = "客户端"
        if not side:
            continue
        end = headings[idx + 1].start() if idx + 1 < len(headings) else len(section_html)
        sections[side] = section_html[hm.start():end]
    return sections


def parse_fallback_params(arg_str: str) -> List[Dict[str, str]]:
    if not arg_str or not arg_str.strip():
        return []
    params = []
    # 逗号分割但忽略括号内逗号（如 tuple(float,float,float)）
    parts: List[str] = []
    buf: List[str] = []
    depth = 0
    for ch in arg_str:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif ch == "," and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
            continue
        buf.append(ch)
    if buf:
        parts.append("".join(buf).strip())
    for item in parts:
        if not item:
            continue
        if ":" in item:
            pname, ptype = item.split(":", 1)
            params.append({"param_name": pname.strip(), "param_type": ptype.strip(), "param_comment": ""})
        else:
            params.append({"param_name": item.strip(), "param_type": "", "param_comment": ""})
    return params


def choose_method_path(section_html: str, side: str, fallback: str) -> str:
    paths = re.findall(r"method\s+in\s+([A-Za-z0-9_.]+)", normalize_text(section_html))
    if not paths:
        return fallback
    selected = paths[0]
    if side == "服务端":
        for p in paths:
            if ".server." in p or p.endswith("Server"):
                selected = p
                break
    elif side == "客户端":
        for p in paths:
            if ".client." in p or p.endswith("Client"):
                selected = p
                break
    return selected[4:] if selected.startswith("mod.") else selected


def _header_value(headers: Mapping[str, str], name: str) -> str:
    lower = name.lower()
    for k, v in headers.items():
        if str(k).lower() == lower:
            return str(v)
    return ""


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def _http_date_to_iso(value: str) -> str:
    if not value:
        return "unknown"
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return value
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def fetch(url: str) -> Tuple[str, Dict[str, str]]:
    encoded_url = urllib.parse.quote(url, safe=":/?#[]@!$&'()*+,;=%")
    req = urllib.request.Request(encoded_url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=45) as resp:
        return resp.read().decode("utf-8", errors="replace"), dict(resp.headers.items())


class CachedFetcher:
    def __init__(self, cache_dir: Optional[Path], delay: float = 0.05) -> None:
        self.cache_dir = cache_dir
        self.delay = delay
        if cache_dir:
            cache_dir.mkdir(parents=True, exist_ok=True)

    def __call__(self, url: str) -> Tuple[str, Mapping[str, str]]:
        cache_path = self.cache_dir / (_sha256(url) + ".json") if self.cache_dir else None
        if cache_path and cache_path.exists():
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            return cached["html"], cached["headers"]
        last_exc: Optional[Exception] = None
        for attempt in range(3):
            try:
                html, headers = fetch(url)
                if cache_path:
                    cache_path.write_text(_json_text({"url": url, "html": html, "headers": headers}), encoding="utf-8")
                if self.delay:
                    time.sleep(self.delay)
                return html, headers
            except Exception as exc:
                last_exc = exc
                if attempt < 2:
                    time.sleep(0.8 * (attempt + 1))
        assert last_exc is not None
        raise last_exc


def _canonical_book_name(book: str) -> str:
    return "ModAPI" if book in ("ModAPI", "ModAPI-Beta") else book


def _page_url_from_index_link(link_path: str) -> str:
    clean = link_path.split("#", 1)[0].rstrip("/")
    if not clean.startswith("/"):
        clean = "/" + clean
    if not clean.endswith(".html"):
        clean += ".html"
    return DOCS_ROOT_URL + clean


def _build_entry_from_page(
    item: Mapping[str, Any],
    vp_html: str,
    page_url: str,
    last_modified: str,
    sdk_version: str,
) -> Dict[str, Any]:
    name = item["n"]
    raw_book = item["b"]
    book = _canonical_book_name(raw_book)
    entry_kind = "event" if item["k"] == "事件" else "api"
    side_code = int(item.get("s", 0))
    side = SIDE_CODE_MAP.get(side_code, "通用")
    frag = item["l"].split("#", 1)[1] if "#" in item["l"] else ""

    whole_section = extract_heading_section(vp_html, name, frag)
    if whole_section:
        side_sections = split_side_sections(whole_section)
        section_html = side_sections.get(side, whole_section)
        desc = parse_desc(section_html, item.get("d", ""))
        params = parse_params(section_html) or parse_fallback_params(item.get("a", ""))
        ret_info = parse_return(section_html)
        remarks = parse_remarks(section_html)
        examples = parse_examples(section_html)
        method_path = (item.get("m") or "").strip() or choose_method_path(section_html, side, f"{book}:{name}")
        anchor_url = f"{page_url}#{name.lower()}"
    else:
        desc = item.get("d", "")
        params = parse_fallback_params(item.get("a", ""))
        ret_info = {"return_type": "", "return_comment": ""}
        remarks = []
        examples = []
        method_path = (item.get("m") or "").strip() or f"{book}:{name}"
        anchor_url = f"{page_url}#{urllib.parse.quote(frag)}" if frag else page_url

    if entry_kind == "event":
        if book == "ModAPI":
            class_path = {"服务端": "server.serverEvent", "客户端": "client.clientEvent"}.get(side, "common.event")
        else:
            class_path = f"{book}.event"
    else:
        class_path = method_path[4:] if method_path.startswith("mod.") else method_path

    cat_parts = [p for p in (item.get("c", ""), item.get("p", "")) if p]
    doc_class_path = ["/".join(cat_parts)] if cat_parts else []

    return {
        "name": name,
        "path": class_path,
        "book": book,
        "desc": desc,
        "doc_class_path": doc_class_path,
        "param": params,
        "return": ret_info,
        "remarks": remarks,
        "examples": examples,
        "side": side,
        "source_url": anchor_url,
        "source_last_modified": last_modified,
        "sdk_version": sdk_version if book == "ModAPI" else book,
        "state": [{
            "comment": f"来自网易新文档站 {sdk_version if book == 'ModAPI' else book} ({book})",
            "operation": "同步",
            "version": sdk_version if book == "ModAPI" else book,
        }],
    }


def _dedup_entries(entries: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    unique: Dict[Tuple[str, str, str, str], Dict[str, Any]] = {}
    for e in entries:
        key = (e["book"], e["path"], e["name"], e["side"])
        if key not in unique:
            unique[key] = e
    return [unique[k] for k in sorted(unique)]


def _parse_book_entries(
    index_items: Sequence[Mapping[str, Any]],
    pages: Mapping[str, Tuple[str, Mapping[str, str]]],
    sdk_version: str,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Dict[str, Any]], int]:
    """解析单个手册的全部 API、事件与枚举页。返回 (apis, events, enums, missing_anchors)。"""
    apis: List[Dict[str, Any]] = []
    events: List[Dict[str, Any]] = []
    enums: Dict[str, Dict[str, Any]] = {}
    vp_cache: Dict[str, str] = {}
    missing_anchors = 0

    for item in index_items:
        url = _page_url_from_index_link(item["l"])
        if url not in pages:
            continue
        html, headers = pages[url]
        if url not in vp_cache:
            vp_cache[url] = extract_vp_doc_html(html)
        vp_html = vp_cache[url]
        last_mod = _header_value(headers, "Last-Modified")

        if item["k"] == "枚举":
            enum_name = item["n"]
            md = html_to_markdown(vp_html, url)
            enums[enum_name] = {
                "url": url,
                "headers": dict(headers),
                "markdown": md,
                "source_sha256": _sha256(html),
            }
            continue

        frag = item["l"].split("#", 1)[1] if "#" in item["l"] else ""
        if not extract_heading_section(vp_html, item["n"], frag):
            missing_anchors += 1
        entry = _build_entry_from_page(item, vp_html, url, last_mod, sdk_version)
        if item["k"] == "事件":
            events.append(entry)
        else:
            apis.append(entry)

    return _dedup_entries(apis), _dedup_entries(events), enums, missing_anchors


def parse_python_whitelist_entries(html: str) -> List[Dict[str, str]]:
    entries: List[Dict[str, str]] = []
    vp_html = extract_vp_doc_html(html)
    seen: Set[str] = set()
    for cell in re.findall(r"<td\b[^>]*>(.*?)</td>", vp_html, re.S | re.I):
        raw_display = normalize_text(cell)
        normalized = re.sub(r"[（(][^）)]*新增[^）)]*[）)]$", "", raw_display).strip()
        if normalized and re.match(r"^[A-Za-z_][A-Za-z0-9_.]*$", normalized):
            if normalized not in seen:
                seen.add(normalized)
                entries.append({"raw_display": raw_display, "normalized_name": normalized})
    return entries


def build_python_whitelist_snapshot(
    html: str,
    headers: Mapping[str, str],
    entries: Sequence[Mapping[str, str]],
) -> Dict[str, Any]:
    modules = [e["normalized_name"] for e in entries]
    module_text = "\n".join(modules) + "\n"
    annotations_removed = {
        e["raw_display"]: e["normalized_name"]
        for e in entries
        if e["raw_display"] != e["normalized_name"]
    }
    retrieved_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return {
        "schema_version": "2.0",
        "source_id": "netease-python-module-whitelist",
        "source_url": PYTHON_WHITELIST_URL,
        "retrieved_at": retrieved_at,
        "last_modified": _http_date_to_iso(_header_value(headers, "Last-Modified")),
        "source_sha256": _sha256(html),
        "modules_sha256": _sha256(module_text),
        "module_count": len(modules),
        "normalization": {
            "annotations_removed": annotations_removed,
        },
        "entries": [dict(e) for e in entries],
        "modules": modules,
    }


def render_python_whitelist(modules: Sequence[str], last_modified: str) -> str:
    lines = [
        "# Python模块白名单",
        "",
        f"本页由网易开发者官网白名单表格同步生成，共 {len(modules)} 个精确模块路径。",
        "",
        "| 序号 | 模块 |",
        "| --- | --- |",
    ]
    lines.extend(f"| {i} | `{m}` |" for i, m in enumerate(modules, 1))
    return render_doc("\n".join(lines) + "\n", PYTHON_WHITELIST_URL, last_modified, "3.11")


def _enum_values_from_md(md: str) -> Dict[str, str]:
    values: Dict[str, str] = {}
    for block in re.findall(r"```[^\n]*\n(.*?)```", md, re.S):
        for name, val in re.findall(r"(?m)^\s*([A-Za-z_]\w*)\s*=\s*([^\n#]+)", block):
            values[name] = val.strip()
    return values


def _entry_summary(entry: Mapping[str, Any]) -> Dict[str, Any]:
    return {
        k: entry[k]
        for k in ("name", "side", "path", "doc_class_path", "param", "return", "desc", "remarks", "source_url")
    }


def compare_modapi_snapshots(
    before_apis: Sequence[Dict[str, Any]],
    before_events: Sequence[Dict[str, Any]],
    before_enums: Mapping[str, Dict[str, Any]],
    after_apis: Sequence[Dict[str, Any]],
    after_events: Sequence[Dict[str, Any]],
    after_enums: Mapping[str, Dict[str, Any]],
    changelog_311_md: str,
) -> Dict[str, Any]:
    """同源比较 3.10 稳定版 (ModAPI) vs 3.11 Beta (ModAPI-Beta)。"""
    retrieved_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    report: Dict[str, Any] = {
        "schema_version": "2.0",
        "from_version": "3.10",
        "to_version": "3.11",
        "retrieved_at": retrieved_at,
        "scope": "同源网易 newdev/docs 抓取的 3.10 稳定版 (ModAPI) 与 3.11 Beta 1 (ModAPI-Beta) 结构化完整差异。",
    }

    for kind, old_list, new_list in (("api", before_apis, after_apis), ("event", before_events, after_events)):
        old_map = {(e["path"], e["name"], e["side"]): e for e in old_list}
        new_map = {(e["path"], e["name"], e["side"]): e for e in new_list}
        changed = []
        for k in sorted(set(old_map) & set(new_map)):
            fields = [f for f in ("param", "return", "desc", "doc_class_path") if old_map[k][f] != new_map[k][f]]
            if fields:
                changed.append({
                    "name": k[1],
                    "side": k[2],
                    "path": k[0],
                    "changed_fields": fields,
                    "source_url": new_map[k]["source_url"],
                    "before": _entry_summary(old_map[k]),
                    "after": _entry_summary(new_map[k]),
                })
        report[kind] = {
            "before_count": len(old_map),
            "after_count": len(new_map),
            "added": [_entry_summary(new_map[k]) for k in sorted(set(new_map) - set(old_map))],
            "removed": [_entry_summary(old_map[k]) for k in sorted(set(old_map) - set(new_map))],
            "changed": changed,
        }

    enum_diff: Dict[str, Any] = {"before_count": 0, "after_count": 0, "added": [], "removed": [], "changed": []}
    for ename in sorted(set(before_enums) | set(after_enums)):
        ov = _enum_values_from_md(before_enums[ename]["markdown"]) if ename in before_enums else {}
        nv = _enum_values_from_md(after_enums[ename]["markdown"]) if ename in after_enums else {}
        enum_diff["before_count"] += len(ov)
        enum_diff["after_count"] += len(nv)
        for const in sorted(set(ov) | set(nv)):
            if ov.get(const) == nv.get(const):
                continue
            op = "added" if const not in ov else "removed" if const not in nv else "changed"
            page = after_enums.get(ename) or before_enums[ename]
            enum_diff[op].append({
                "enum": ename,
                "name": const,
                "before_value": ov.get(const),
                "after_value": nv.get(const),
                "source_url": page["url"],
            })
    report["enum"] = enum_diff

    release_entries = []
    plain = re.sub(r"\[([^\]]+)\]\([^\n]*?\)", r"\1", changelog_311_md)
    for op, name, side, comment in re.findall(
        r"(?m)^(?:\d+\.\s*|-\s*)?(新增|调整|删除|废弃)\s*([A-Za-z_]\w*)\s*\((服务端|客户端)\)[，,、\s]*(.*)$",
        plain,
    ):
        release_entries.append({
            "operation": op,
            "name": name,
            "side": side,
            "comment": comment.strip(),
            "source_url": MODAPI_311_CHANGELOG_URL,
        })
    report["release_notes"] = {
        "entries": release_entries,
        "summary": {
            "declared_added": sum(1 for e in release_entries if e["operation"] == "新增"),
            "declared_adjusted": sum(1 for e in release_entries if e["operation"] == "调整"),
            "declared_removed": sum(1 for e in release_entries if e["operation"] in ("删除", "废弃")),
        },
    }
    report["caveats"] = [
        "3.11 Beta 1 (2026-12-24) 与 3.10 稳定版分支存在并行提交：api.removed 中列出的条目主要是 3.10 稳定版热更（跨房间通信、通用设置组件接口）尚未合入 3.11 Beta 1，不代表 3.11 正式删除。",
        "计划节点：2027-01-06 Beta 2，2027-01-20 稳定版，2027-01-22 全渠道更新。",
        "数据驱动世界生成器为实验性内容，API 静态文档同步不等同于游戏实机验收。",
    ]
    return report


def render_migration_report(comparison: Dict[str, Any]) -> str:
    lines = [
        "# ModSDK 3.10 → 3.11 (BE 1.26.20) 迁移说明",
        "",
        f"同步时间：{comparison['retrieved_at']}。",
        f"官方更新日志：[3.11 Beta]({MODAPI_311_CHANGELOG_URL})",
        "",
        "## 差异总览",
        "",
        "| 比较对象 | 3.10 (Stable) | 3.11 (Beta 1) | 新增 | 仅在3.10热更(未入Beta1) | 变更 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for kind, label in (("api", "接口"), ("event", "事件"), ("enum", "枚举常量")):
        d = comparison[kind]
        lines.append(
            f"| {label} | {d['before_count']} | {d['after_count']} | {len(d['added'])} | {len(d['removed'])} | {len(d['changed'])} |"
        )
    lines.extend(["", "## 注意事项与分支边界", ""])
    for c in comparison["caveats"]:
        lines.append(f"- {c}")

    lines.extend(["", "## 3.11 新增接口", "", "| 接口 | 端侧 | 类路径 | 简述 |", "| --- | --- | --- | --- |"])
    for e in comparison["api"]["added"]:
        lines.append(f"| [{e['name']}]({e['source_url']}) | {e['side']} | `{e['path']}` | {e['desc'][:60]} |")

    lines.extend(["", "## 3.11 变更接口", "", "| 接口 | 端侧 | 变更字段 |", "| --- | --- | --- |"])
    for e in comparison["api"]["changed"]:
        lines.append(f"| [{e['name']}]({e['source_url']}) | {e['side']} | {', '.join(e['changed_fields'])} |")

    lines.extend(["", "## 3.11 变更事件", "", "| 事件 | 端侧 | 变更字段 |", "| --- | --- | --- |"])
    for e in comparison["event"]["changed"]:
        lines.append(f"| [{e['name']}]({e['source_url']}) | {e['side']} | {', '.join(e['changed_fields'])} |")

    if comparison["api"]["removed"] or comparison["event"]["removed"]:
        lines.extend([
            "",
            "## 仅出现在 3.10 稳定版（3.11 Beta 1 暂未同步的条目）",
            "",
            "下列条目多为 3.10 稳定版 11 月后热更（联机大厅跨房间通信与通用设置组件接口），等待 3.11 Beta 2/稳定版合并：",
            "",
        ])
        for e in comparison["api"]["removed"]:
            lines.append(f"- [接口] `{e['name']}` ({e['side']})")
        for e in comparison["event"]["removed"]:
            lines.append(f"- [事件] `{e['name']}` ({e['side']})")
    lines.append("")
    return "\n".join(lines)


def _group_by_path(entries: Sequence[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for e in entries:
        grouped.setdefault(e["path"], []).append(e)
    return grouped


def _render_api_index_md(title: str, apis: Sequence[Dict[str, Any]]) -> str:
    lines = [f"# {title}", "", "| 名称 | 端侧 | 分类 | 类路径 | 简述 |", "| --- | --- | --- | --- | --- |"]
    for e in sorted(apis, key=lambda x: (x["book"], x["name"], x["side"])):
        desc = e["desc"].replace("|", "\\|").replace("\n", " ")[:60]
        lines.append(f"| [{e['name']}]({e['source_url']}) | {e['side']} | {'/'.join(e['doc_class_path'])} | `{e['path']}` | {desc} |")
    return "\n".join(lines) + "\n"


# ============================================================================
# 原子落盘（保留完整回滚语义）
# ============================================================================

def _read_text_preserving_newlines(path: Path) -> str:
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return handle.read()


def _write_temp_file(target: Path, content: str) -> Path:
    fd, tmp_name = tempfile.mkstemp(prefix=".modsdk-sync-", suffix=".tmp", dir=str(target.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
    except Exception:
        if tmp.exists():
            tmp.unlink()
        raise
    return tmp


def write_files_atomically(repo_root: Path, files: Mapping[Path, Optional[str]]) -> None:
    repo_root = Path(repo_root).resolve()
    targets = sorted((Path(p).resolve(), c) for p, c in files.items())
    for target, _ in targets:
        target.relative_to(repo_root)  # 越界直接抛 ValueError

    created_dirs: Set[Path] = set()
    originals: Dict[Path, Tuple[bool, str]] = {}
    temp_paths: Dict[Path, Path] = {}
    replaced: List[Path] = []
    try:
        for target, content in targets:
            missing: List[Path] = []
            cur = target.parent
            while not cur.exists() and cur != repo_root.parent:
                missing.append(cur)
                cur = cur.parent
            target.parent.mkdir(parents=True, exist_ok=True)
            created_dirs.update(missing)
            originals[target] = (target.exists(), _read_text_preserving_newlines(target) if target.exists() else "")
            if content is not None:
                temp_paths[target] = _write_temp_file(target, content)

        for target, content in targets:
            if content is None:
                if target.exists():
                    target.unlink()
            else:
                os.replace(str(temp_paths[target]), str(target))
                del temp_paths[target]
            replaced.append(target)
    except Exception as exc:
        rollback_errors: List[str] = []
        for target in reversed(replaced):
            existed, orig = originals[target]
            try:
                if existed:
                    rt = _write_temp_file(target, orig)
                    os.replace(str(rt), str(target))
                elif target.exists():
                    target.unlink()
            except Exception as rexc:
                rollback_errors.append(f"{target}: {rexc}")
        for tp in temp_paths.values():
            if tp.exists():
                tp.unlink()
        for d in sorted(created_dirs, key=lambda p: len(p.parts), reverse=True):
            try:
                d.rmdir()
            except OSError:
                pass
        if rollback_errors:
            raise RuntimeError("同步失败且回滚不完整: " + "; ".join(rollback_errors)) from exc
        raise


# ============================================================================
# 主构建管线
# ============================================================================

def build_sync_plan(
    repo_root: Path,
    workers: int = 8,
    fetcher: Fetcher = fetch,
    include_guides: bool = True,
) -> SyncPlan:
    repo_root = Path(repo_root).resolve()
    print("正在拉取官方结构化总索引 api-index.json ...", flush=True)
    index_raw, _ = fetcher(API_INDEX_JSON_URL)
    all_index: List[Dict[str, Any]] = json.loads(index_raw)
    if not isinstance(all_index, list) or len(all_index) < 1000:
        raise ValueError("api-index.json 数据异常或过小，拒绝覆盖")

    by_book: Dict[str, List[Dict[str, Any]]] = {}
    for item in all_index:
        by_book.setdefault(item.get("b", ""), []).append(item)

    target_books = ("ModAPI-Beta", "ModAPI", "Apollo", "PresetAPI", "ShaderSDK")
    urls_to_fetch: Set[str] = {
        MODAPI_311_CHANGELOG_URL,
        MODAPI_310_CHANGELOG_URL,
        PYTHON_WHITELIST_URL,
    }
    for b in target_books:
        for item in by_book.get(b, []):
            urls_to_fetch.add(_page_url_from_index_link(item["l"]))
    if include_guides:
        for rel_url in CURATED_GUIDES.values():
            urls_to_fetch.add(DOCS_ROOT_URL + rel_url)

    print(f"需抓取页面总数: {len(urls_to_fetch)} (并发={workers}) ...", flush=True)
    pages: Dict[str, Tuple[str, Mapping[str, str]]] = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        results = ex.map(lambda u: (u, fetcher(u)), sorted(urls_to_fetch))
        for u, pair in results:
            pages[u] = pair

    # 解析 3.11 (ModAPI-Beta) 与其他手册
    apis_311, events_311, enums_311, miss_311 = _parse_book_entries(by_book.get("ModAPI-Beta", []), pages, "3.11")
    apis_310, events_310, enums_310, miss_310 = _parse_book_entries(by_book.get("ModAPI", []), pages, "3.10")
    apis_apollo, events_apollo, _, _ = _parse_book_entries(by_book.get("Apollo", []), pages, "Apollo")
    apis_preset, events_preset, _, _ = _parse_book_entries(by_book.get("PresetAPI", []), pages, "PresetAPI")
    apis_shader, events_shader, _, _ = _parse_book_entries(by_book.get("ShaderSDK", []), pages, "ShaderSDK")

    print(
        f"解析完成: ModAPI-3.11={len(apis_311)} API/{len(events_311)} Event/{len(enums_311)} Enum (miss={miss_311}); "
        f"ModAPI-3.10={len(apis_310)} API/{len(events_310)} Event (miss={miss_310}); "
        f"Apollo={len(apis_apollo)}/{len(events_apollo)}; PresetAPI={len(apis_preset)}; ShaderSDK={len(apis_shader)}",
        flush=True,
    )

    if not apis_311 or not events_311:
        raise ValueError("3.11 ModAPI-Beta 解析结果为空，拒绝覆盖")

    all_apis = apis_311 + apis_apollo + apis_preset + apis_shader
    all_events = events_311 + events_apollo + events_preset + events_shader

    files: Dict[Path, Optional[str]] = {}
    docs_dir = repo_root / "docs"
    snapshots_dir = repo_root / "standard" / "registry" / "snapshots"

    # 先标记清理 docs 下旧分类文档（随后重新写入）
    for sub in ("接口", "事件", "枚举值", "更新信息", "教程", "Apollo", "PresetAPI", "ShaderSDK", "审核与下架"):
        sub_path = docs_dir / sub
        if sub_path.exists():
            for md in sub_path.rglob("*.md"):
                files[md] = None

    # 1. 结构化 JSON 索引（全手册合一）
    files[docs_dir / "interface.json"] = _json_text(_group_by_path(all_apis))
    files[docs_dir / "events.json"] = _json_text(_group_by_path(all_events))

    # 2. 枚举值 Markdown（3.11 ModAPI-Beta）
    enum_idx_lines = ["# 枚举值索引 (ModSDK 3.11)", ""]
    for ename in sorted(enums_311):
        ep = enums_311[ename]
        files[docs_dir / "枚举值" / f"{ename}.md"] = render_doc(
            ep["markdown"], ep["url"], _header_value(ep["headers"], "Last-Modified"), "3.11"
        )
        enum_idx_lines.append(f"- [{ename}]({ep['url']})")
    files[docs_dir / "枚举值" / "索引.md"] = "\n".join(enum_idx_lines) + "\n"

    # 3. 各手册紧凑 Markdown 索引页
    files[docs_dir / "接口" / "Api索引表.md"] = _render_api_index_md("ModSDK 3.11 API 索引", apis_311)
    files[docs_dir / "事件" / "事件索引表.md"] = _render_api_index_md("ModSDK 3.11 事件索引", events_311)
    files[docs_dir / "Apollo" / "索引.md"] = _render_api_index_md("Apollo SDK 索引", apis_apollo + events_apollo)
    files[docs_dir / "PresetAPI" / "索引.md"] = _render_api_index_md("PresetAPI 索引", apis_preset + events_preset)
    files[docs_dir / "ShaderSDK" / "索引.md"] = _render_api_index_md("ShaderSDK 索引", apis_shader + events_shader)

    # 4. 更新日志与迁移报告
    cl311_html, cl311_hdr = pages[MODAPI_311_CHANGELOG_URL]
    cl311_md = html_to_markdown(extract_vp_doc_html(cl311_html), MODAPI_311_CHANGELOG_URL)
    files[docs_dir / "更新信息" / "3.11.md"] = render_doc(
        cl311_md, MODAPI_311_CHANGELOG_URL, _header_value(cl311_hdr, "Last-Modified"), "3.11"
    )
    comparison = compare_modapi_snapshots(
        apis_310, events_310, enums_310, apis_311, events_311, enums_311, cl311_md
    )
    files[docs_dir / "更新信息" / "3.11-迁移说明.md"] = render_migration_report(comparison)

    # 5. 冻结 3.10 基线与 3.10 → 3.11 差异快照
    retrieved_at = comparison["retrieved_at"]
    baseline_310 = {
        "schema_version": "2.0",
        "frozen_at": retrieved_at,
        "version": "3.10",
        "bedrock_version": "1.21.130",
        "api_count": len(apis_310),
        "event_count": len(events_310),
        "enum_count": len(enums_310),
        "api_entries": apis_310,
        "event_entries": events_310,
    }
    files[snapshots_dir / "modsdk-3.10-baseline.json"] = _json_text(baseline_310)
    files[snapshots_dir / "modsdk-3.10-to-3.11.json"] = _json_text(comparison)

    # 6. 精选 mcguide 教程（纯 Markdown，写入 docs/教程/）
    guide_count = 0
    if include_guides:
        for rel_name, rel_url in sorted(CURATED_GUIDES.items()):
            url = DOCS_ROOT_URL + rel_url
            gh, ghdr = pages[url]
            gmd = html_to_markdown(extract_vp_doc_html(gh), url)
            files[docs_dir / "教程" / f"{rel_name}.md"] = render_doc(
                gmd, url, _header_value(ghdr, "Last-Modified"), "3.11"
            )
            guide_count += 1

    # 7. Python 模块白名单
    wl_html, wl_hdr = pages[PYTHON_WHITELIST_URL]
    wl_entries = parse_python_whitelist_entries(wl_html)
    wl_modules = [e["normalized_name"] for e in wl_entries]
    if not wl_modules or len(set(wl_modules)) != len(wl_modules):
        raise ValueError("Python 模块白名单为空或存在重复项，拒绝覆盖")
    wl_snapshot = build_python_whitelist_snapshot(wl_html, wl_hdr, wl_entries)
    files[snapshots_dir / "python-module-whitelist.json"] = _json_text(wl_snapshot)
    files[docs_dir / f"{PYTHON_WHITELIST_DOC_PATH}.md"] = render_python_whitelist(
        wl_modules, _header_value(wl_hdr, "Last-Modified")
    )

    # 8. docs/config.json 与 official-docs.json 溯源清单
    config = {
        "schema_version": "2.0",
        "modsdk_version": "3.11",
        "bedrock_version": "1.26.20",
        "books": {
            "ModAPI": {"api_count": len(apis_311), "event_count": len(events_311), "enum_count": len(enums_311)},
            "Apollo": {"api_count": len(apis_apollo), "event_count": len(events_apollo)},
            "PresetAPI": {"api_count": len(apis_preset), "event_count": len(events_preset)},
            "ShaderSDK": {"api_count": len(apis_shader), "event_count": len(events_shader)},
        },
        "guide_count": guide_count,
        "whitelist_count": len(wl_modules),
    }
    files[docs_dir / "config.json"] = _json_text(config)

    manifest = {
        "schema_version": "2.0",
        "retrieved_at": retrieved_at,
        "source_index_url": API_INDEX_JSON_URL,
        "source_index_sha256": _sha256(index_raw),
        "current": {
            "version": "3.11",
            "bedrock_version": "1.26.20",
            "status": "beta",
            "docs_base_url": "https://mc.163.com/newdev/docs/api/ModAPI-Beta",
            "books": config["books"],
            "missing_anchors_311": miss_311,
            "missing_anchors_310": miss_310,
            "guide_count": guide_count,
        },
        "python_module_whitelist": {
            k: wl_snapshot[k]
            for k in ("source_url", "source_sha256", "modules_sha256", "module_count", "last_modified")
        },
        "output_files": [
            {"path": p.relative_to(repo_root).as_posix(), "sha256": _sha256(c)}
            for p, c in sorted(files.items())
            if c is not None
        ],
    }
    files[snapshots_dir / "official-docs.json"] = _json_text(manifest)

    # 写盘前验证所有 JSON 可解析
    for p, c in files.items():
        if c is not None and p.suffix == ".json":
            json.loads(c)

    return SyncPlan(
        version="3.11",
        files=files,
        api_entries=all_apis,
        event_entries=all_events,
        comparison=comparison,
        guide_count=guide_count,
        page_count=len(pages),
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="从网易 newdev/docs 同步 ModSDK 3.11 全量文档与多手册索引")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--delay", type=float, default=0.02)
    parser.add_argument("--cache-dir", type=Path, help="可选缓存目录")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--skip-guides", action="store_true")
    args = parser.parse_args(argv)
    try:
        plan = build_sync_plan(
            repo_root=args.repo_root,
            workers=max(1, min(16, args.workers)),
            fetcher=CachedFetcher(args.cache_dir, max(0.0, args.delay)),
            include_guides=not args.skip_guides,
        )
        if not args.dry_run:
            write_files_atomically(args.repo_root, plan.files)
        print(
            f"{'已核对' if args.dry_run else '已同步'} ModSDK {plan.version}: "
            f"{plan.page_count} 页面, {len(plan.api_entries)} API, {len(plan.event_entries)} 事件, "
            f"{plan.guide_count} 篇精选教程, {sum(1 for v in plan.files.values() if v is not None)} 个产出文件",
            flush=True,
        )
    except Exception as exc:
        print(f"官方文档同步失败: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
