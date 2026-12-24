# -*- coding: utf-8 -*-
"""网易《我的世界》ModSDK 3.11 MCP Server (V3.0)。

提供 11 个正交高密度原语工具：
1. get_development_guidance   — 版本化开发规则与证据边界
2. get_version_changes        — 3.10 → 3.11 机器可读差异与迁移摘要
3. search_api                 — 全手册结构化检索 (ModAPI / Apollo / PresetAPI / ShaderSDK)
4. get_api_detail             — 精确签名、参数、返回值、分组备注与示例
5. browse_api_category        — 按分类树浏览接口/事件
6. search_docs                — 检索精选官方纯 Markdown 教程与枚举值
7. read_doc                   — 列目录 / 读全文 / 读指定章节
8. query_schema               — 查询 3.11 JSON 组件 Schema 与可校验架构蓝图/ModPC 探针
9. validate_artifacts         — 单文件与跨文件工程图静态编译器门禁
10. diagnose_runtime_log      — 纯离线运行/审核日志归因
11. scaffold_addon            — 完整双包骨架（支持 3.11 世界生成/连接纹理/UI 样板）

传输协议：stdio（默认）、Streamable HTTP (/mcp) 与向后兼容 SSE (/sse)。
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    GetPromptResult,
    Prompt,
    PromptArgument,
    PromptMessage,
    Resource,
    TextContent,
    Tool,
)

from .diagnostics import diagnose_log
from .docs_reader import get_docs_reader
from .guidance import render_guidance_json
from .scaffold import scaffold_addon
from .schemas import format_schema_query_markdown
from .standards import (
    get_python_module_whitelist,
    get_python_module_whitelist_snapshot,
    get_registry,
    get_version_profile,
)
from .validation import (
    Artifact,
    CURRENT_TARGET_VERSION,
    ValidationReport,
    get_registered_detectors,
    validate_artifacts,
)

_TARGET_PROFILE = get_version_profile()
MODSDK_LABEL = f"ModSDK {_TARGET_PROFILE['version']} / BE {_TARGET_PROFILE['bedrock_version']}"

GUIDE_RESOURCE_PATHS: Dict[str, tuple[str, str, str]] = {
    "worldgen": (
        "3.11 数据驱动世界生成指南",
        "netease_worldgen 七类配置、dm<N> 高度、密度函数、群系、雕刻器与 beardifier 完整教程",
        "教程/世界生成",
    ),
    "connected-texture": (
        "3.11 连接纹理与方块 JSON 组件",
        "自定义方块 JSON 组件（含 netease:connected_texture 与 netease:ct_layout 规范）",
        "教程/自定义方块/1-JSON组件.md",
    ),
    "json-ui": (
        "JSON UI 完整说明文档",
        "网易官方 JSON UI 控件、属性、绑定、动画说明",
        "教程/界面与交互/30-UI说明文档.md",
    ),
    "custom-dimension": (
        "自定义维度教程合集",
        "维度配置、群系地貌、生物生成、特征与传送门",
        "教程/自定义维度",
    ),
    "custom-block": (
        "自定义方块教程合集",
        "方块概述、组件、功能、实体外观与红石方块",
        "教程/自定义方块",
    ),
    "custom-entity": (
        "自定义生物教程合集",
        "自定义基础生物、重写原版生物、绑定与坐骑",
        "教程/自定义生物",
    ),
    "custom-item": (
        "自定义物品教程合集",
        "基础物品、武器工具、盔甲、蓄力、分页与分组（含 CompoundItem）",
        "教程/自定义物品",
    ),
    "general-settings": (
        "通用设置接口规范",
        "官方通用设置 RegisterSettingInst 与链式控件规范",
        "教程/规范与审核/8-通用设置接口规范.md",
    ),
    "physics": (
        "物理玩法开发指南",
        "PhysX 自定义刚体、关节、摩擦与视觉平滑指南",
        "教程/物理玩法/1-物理的使用指南.md",
    ),
    "audit-whitelist": (
        "Python 模块白名单",
        "官方 456 项精确允许导入的 Python 模块清单",
        "审核与下架/Python模块白名单.md",
    ),
}

server = Server(
    "minecraft-modsdk",
    instructions=f"""你是网易《我的世界》{MODSDK_LABEL} 开发助手（官方状态：{_TARGET_PROFILE['status']}）。

固定工作流：
1. 调用 get_development_guidance 获取与目标、端侧和产物匹配的规则。
2. 涉及 API/事件时用 search_api → get_api_detail 查证（覆盖 ModAPI 3.11 / Apollo / PresetAPI / ShaderSDK）；涉及 JSON 结构与 3.11 写法时用 query_schema。
3. 编写或修改产物后，必须调用 validate_artifacts 做单文件/跨文件工程图静态门禁；critical 阻断必须修复。
4. 遇到运行/审核报错时优先调用 diagnose_runtime_log。

运行时完全离线，只使用仓库内经校验的 3.11 官方快照。不得猜测签名。""",
)


# ============================================================================
# Resources
# ============================================================================

@server.list_resources()
async def list_resources() -> List[Resource]:
    registry = get_registry()
    docs_reader = get_docs_reader()
    resources: List[Resource] = [
        Resource(uri="modsdk-guidance://versions", name="ModSDK 规范版本", description="版本配置与证据状态", mimeType="application/json"),
        Resource(uri="modsdk-guidance://index", name="ModSDK 开发规则索引", description="全部版本化规则摘要", mimeType="application/json"),
        Resource(uri="modsdk-guidance://sources", name="ModSDK 规范来源", description="官方来源与溯源信息", mimeType="application/json"),
        Resource(uri="modsdk-guidance://changes", name="ModSDK 3.10→3.11 完整差异", description="同源机器可读差异", mimeType="application/json"),
    ]
    for rule in registry.rules:
        resources.append(Resource(
            uri=f"modsdk-guidance://rules/{rule['id']}",
            name=f"规则: {rule['id']}",
            description=rule["title"],
            mimeType="application/json",
        ))

    total = docs_reader.get_api_entry_count()
    resources.append(Resource(
        uri="api-index://full",
        name="全手册 API/事件紧凑索引",
        description=f"{total} 条 API/事件紧凑索引（含 ModAPI 3.11 / Apollo / PresetAPI / ShaderSDK）",
        mimeType="text/plain",
    ))
    for book, count in sorted(docs_reader.get_api_books().items()):
        resources.append(Resource(
            uri=f"api-index://{book}",
            name=f"索引: {book} ({count}条)",
            description=f"{book} 手册下的全部 API/事件索引",
            mimeType="text/plain",
        ))

    for key, (title, desc, _) in GUIDE_RESOURCE_PATHS.items():
        resources.append(Resource(uri=f"guide://{key}", name=title, description=desc, mimeType="text/markdown"))
    return resources


@server.read_resource()
async def read_resource(uri) -> str:
    uri = str(uri)
    if uri.startswith("modsdk-guidance://"):
        registry = get_registry()
        key = uri[len("modsdk-guidance://"):]
        if key == "versions":
            payload = {
                "schema_version": registry.manifest["schema_version"],
                "default_version": registry.manifest["default_version"],
                "versions": list(registry.versions),
            }
        elif key == "index":
            payload = {
                "schema_version": registry.manifest["schema_version"],
                "rules": [
                    {
                        f: r[f]
                        for f in ("id", "title", "domain", "sides", "artifact_types", "min_version", "max_version", "severity", "enforcement", "authority")
                    }
                    for r in registry.rules
                ],
            }
        elif key == "sources":
            payload = {"schema_version": registry.manifest["schema_version"], "sources": list(registry.sources)}
        elif key == "changes":
            payload = registry.get_version_changes()
        elif key.startswith("rules/"):
            rid = key[len("rules/"):]
            try:
                payload = registry.get_rule(rid)
            except KeyError:
                return json.dumps({"error": "未知规则 ID", "rule_id": rid}, ensure_ascii=False)
        else:
            return json.dumps({"error": "未知 guidance Resource", "uri": uri}, ensure_ascii=False)
        return json.dumps(payload, ensure_ascii=False, indent=2)

    if uri.startswith("api-index://"):
        key = uri[len("api-index://"):]
        docs_reader = get_docs_reader()
        return docs_reader.generate_compact_index(book=None if key == "full" else key)

    if uri.startswith("guide://"):
        key = uri[len("guide://"):]
        entry = GUIDE_RESOURCE_PATHS.get(key)
        if not entry:
            return f"未知教程资源: {uri}"
        _, _, rel_target = entry
        docs_reader = get_docs_reader()
        target = docs_reader.docs_path / rel_target
        if target.is_file():
            return target.read_text(encoding="utf-8")
        if target.is_dir():
            parts = []
            for md in sorted(target.rglob("*.md")):
                parts.append(f"## {md.relative_to(docs_reader.docs_path).as_posix()}\n\n{md.read_text(encoding='utf-8')}")
            if parts:
                return "\n\n---\n\n".join(parts)
        return f"教程文件尚未同步: {rel_target}"

    return f"未知资源 URI: {uri}"


# ============================================================================
# 11 个正交核心工具
# ============================================================================

@server.list_tools()
async def list_tools() -> List[Tool]:
    return [
        Tool(
            name="get_development_guidance",
            description="按开发目标、领域、端侧和 ModSDK 版本返回版本化规则与证据边界（默认 3.11 / BE 1.26.20）。",
            inputSchema={
                "type": "object",
                "properties": {
                    "goal": {"type": "string", "minLength": 1, "description": "开发目标描述"},
                    "domain": {
                        "type": "string",
                        "enum": ["auto", "python", "architecture", "api_event", "json_content", "json_ui", "performance", "multiplayer"],
                        "default": "auto",
                    },
                    "side": {
                        "type": "string",
                        "enum": ["auto", "client", "server", "common", "cross_side"],
                        "default": "auto",
                    },
                    "target_version": {"type": "string", "default": "current"},
                    "max_rules": {"type": "integer", "minimum": 1, "maximum": 12, "default": 8},
                },
                "required": ["goal"],
            },
        ),
        Tool(
            name="get_version_changes",
            description="查询 ModSDK 3.10 → 3.11 同源完整差异（接口/事件/枚举/更新日志说明），支持按节筛选与分页。",
            inputSchema={
                "type": "object",
                "properties": {
                    "section": {"type": "string", "enum": ["overview", "api", "event", "enum", "release_notes"], "default": "overview"},
                    "operation": {"type": "string", "enum": ["all", "added", "removed", "changed"], "default": "all"},
                    "query": {"type": "string", "default": ""},
                    "offset": {"type": "integer", "minimum": 0, "default": 0},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 20},
                },
            },
        ),
        Tool(
            name="search_api",
            description="全手册结构化搜索 API 或事件（覆盖 ModAPI 3.11 / Apollo / PresetAPI / ShaderSDK），支持中文、驼峰分词与端侧过滤。",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "API 名、事件名或中文关键词"},
                    "entry_type": {"type": "string", "enum": ["all", "api", "event"], "default": "all"},
                    "book": {"type": "string", "enum": ["all", "ModAPI", "Apollo", "PresetAPI", "ShaderSDK"], "default": "all"},
                    "side": {"type": "string", "enum": ["all", "server", "client"], "default": "all"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 30, "default": 8},
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="get_api_detail",
            description="按精确名称获取 API/事件的完整参数签名、返回值、分组备注与代码示例。",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "精确 API 或事件名称"},
                    "book": {"type": "string", "enum": ["all", "ModAPI", "Apollo", "PresetAPI", "ShaderSDK"], "default": "all"},
                },
                "required": ["name"],
            },
        ),
        Tool(
            name="browse_api_category",
            description="按分类目录树浏览 API/事件。不传 category 返回全部分类树。",
            inputSchema={
                "type": "object",
                "properties": {
                    "category": {"type": "string", "default": ""},
                    "entry_type": {"type": "string", "enum": ["all", "api", "event"], "default": "all"},
                    "book": {"type": "string", "enum": ["all", "ModAPI", "Apollo", "PresetAPI", "ShaderSDK"], "default": "all"},
                },
            },
        ),
        Tool(
            name="search_docs",
            description="检索仓库内精选官方纯 Markdown 教程、3.11 世界生成/连接纹理指南、枚举值与审核白名单。",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "检索关键词"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 30, "default": 10},
                    "fuzzy": {"type": "boolean", "default": True},
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="read_doc",
            description="读取离线文档：不传 filepath 列出全部文档；传 filepath 返回正文（大文档返回目录）；同时传 section_title 返回指定章节。",
            inputSchema={
                "type": "object",
                "properties": {
                    "filepath": {"type": "string", "default": ""},
                    "section_title": {"type": "string", "default": ""},
                },
            },
        ),
        Tool(
            name="query_schema",
            description="查询 ModSDK 3.11 结构化 JSON 组件 Schema（connected_texture/worldgen/item_1_10/compound_item/block_modern/manifest/ui）或可校验架构蓝图（含 ModPC-MCP-Tool 探针）。",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "default": "", "description": "组件或关键词"},
                    "domain": {"type": "string", "default": "all", "description": "过滤域，默认 all"},
                    "pattern": {"type": "string", "default": "", "description": "蓝图 ID（填 'list' 列出全部蓝图）"},
                },
            },
        ),
        Tool(
            name="validate_artifacts",
            description="编译器级静态校验门禁：支持单文件 (code+filename) 或多文件工程图联检 (files 数组)。涵盖 Python 2.7/456 白名单/数据驱动事件字段与端侧 API/3.11 陷阱、世界生成全图与 beardifier、连接纹理跨包预算、CompoundItem 分轨与双包 manifest UUID 互绑。",
            inputSchema={
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "单文件文本内容（与 files 二选一）"},
                    "filename": {"type": "string", "default": "unknown.py", "description": "单文件名"},
                    "artifact_type": {
                        "type": "string",
                        "enum": ["auto", "python", "json", "json_ui", "item", "block", "manifest_json", "worldgen_json"],
                        "default": "auto",
                    },
                    "side": {"type": "string", "enum": ["auto", "client", "server", "common", "cross_side"], "default": "auto"},
                    "target_version": {"type": "string", "default": "current"},
                    "project_modules": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "显式声明的组件自身根包名列表",
                    },
                    "files": {
                        "type": "array",
                        "description": "多文件跨包联检列表",
                        "items": {
                            "type": "object",
                            "properties": {
                                "filename": {"type": "string"},
                                "content": {"type": "string"},
                                "artifact_type": {"type": "string", "default": "auto"},
                                "side": {"type": "string", "default": "auto"},
                            },
                            "required": ["filename", "content"],
                        },
                    },
                },
            },
        ),
        Tool(
            name="diagnose_runtime_log",
            description="纯离线诊断运行报错、Traceback、审核错误码（如 24）、白名单拦截、世界生成/连接纹理/PhysX/音效异常日志。",
            inputSchema={
                "type": "object",
                "properties": {
                    "log_text": {"type": "string", "description": "原始报错日志或 Traceback"},
                    "event_name": {"type": "string", "default": "", "description": "可选：关联事件名（用于 KeyError 精准提示）"},
                },
                "required": ["log_text"],
            },
        ),
        Tool(
            name="scaffold_addon",
            description="生成完整可通过 validate_artifacts 的双包 AddOn 工程骨架（不直接写盘），可选包含 3.11 数据驱动世界生成、连接纹理与 JSON UI 最小闭环样板。",
            inputSchema={
                "type": "object",
                "properties": {
                    "mod_name": {"type": "string", "description": "Mod 显示名称"},
                    "mod_id": {"type": "string", "description": "小写标识符与命名空间"},
                    "author": {"type": "string", "default": "Author"},
                    "description": {"type": "string", "default": "ModSDK 3.11 AddOn"},
                    "version": {"type": "string", "default": "1.0.0"},
                    "min_engine_version": {"type": "array", "items": {"type": "integer"}, "default": [1, 21, 0]},
                    "pack_dir_mode": {"type": "string", "enum": ["fixed", "random_hex"], "default": "fixed"},
                    "include_ui": {"type": "boolean", "default": False},
                    "include_worldgen": {"type": "boolean", "default": False},
                    "include_connected_texture": {"type": "boolean", "default": False},
                },
                "required": ["mod_name", "mod_id"],
            },
        ),
    ]


# ============================================================================
# 工具执行分发
# ============================================================================

def _json_response(payload: Any) -> List[TextContent]:
    return [TextContent(type="text", text=json.dumps(payload, ensure_ascii=False, indent=2))]


def _blocked_response(code: str, message: str) -> List[TextContent]:
    return _json_response({
        "status": "blocked",
        "blocked": True,
        "issue_count": 1,
        "issues": [{"code": code, "severity": "critical", "message": message}],
    })


def _format_api_entry(entry: Dict[str, Any]) -> str:
    lines = [
        f"### `{entry['name']}` ({entry.get('book', 'ModAPI')} / {entry.get('side', '')} / {entry.get('type', '')})",
        f"- 类路径：`{entry.get('class_path', '')}`",
    ]
    if entry.get("category"):
        lines.append(f"- 分类：{entry['category']}")
    if entry.get("desc"):
        lines.append(f"- 描述：{entry['desc']}")
    params = entry.get("params") or []
    if params:
        lines.append("- 参数：")
        for p in params:
            comment = f" — {p['param_comment']}" if p.get("param_comment") else ""
            lines.append(f"  - `{p.get('param_name', '')}` (`{p.get('param_type', '')}`){comment}")
    ret = entry.get("return") or {}
    if ret.get("return_type") or ret.get("return_comment"):
        lines.append(f"- 返回值：`{ret.get('return_type', '')}` {ret.get('return_comment', '')}")
    remarks = entry.get("remarks") or []
    if remarks:
        lines.append("- 备注：")
        for r in remarks:
            lines.append(f"  - {r}")
    examples = entry.get("examples") or []
    if examples:
        lines.append("- 示例：")
        for ex in examples[:2]:
            lines.extend(["```python", ex, "```"])
    if entry.get("source_url"):
        lines.append(f"- 来源：{entry['source_url']}")
    return "\n".join(lines)


def _handle_version_changes(arguments: Dict[str, Any]) -> List[TextContent]:
    data = get_registry().get_version_changes()
    section = arguments.get("section", "overview")
    op = arguments.get("operation", "all")
    q = (arguments.get("query") or "").strip().casefold()
    offset = max(0, int(arguments.get("offset", 0)))
    limit = max(1, min(50, int(arguments.get("limit", 20))))

    if section == "overview":
        return _json_response({
            "from_version": data.get("from_version"),
            "to_version": data.get("to_version"),
            "retrieved_at": data.get("retrieved_at"),
            "scope": data.get("scope"),
            "counts": {
                k: {
                    "before": data[k]["before_count"],
                    "after": data[k]["after_count"],
                    "added": len(data[k]["added"]),
                    "removed_or_unmerged_from_310": len(data[k]["removed"]),
                    "changed": len(data[k]["changed"]),
                }
                for k in ("api", "event", "enum")
                if k in data
            },
            "release_notes_summary": data.get("release_notes", {}).get("summary", {}),
            "caveats": data.get("caveats", []),
        })

    if section == "release_notes":
        items = data.get("release_notes", {}).get("entries", [])
        if q:
            items = [i for i in items if q in json.dumps(i, ensure_ascii=False).casefold()]
        return _json_response({"total": len(items), "offset": offset, "items": items[offset:offset + limit]})

    sec = data.get(section, {})
    ops = ("added", "removed", "changed") if op == "all" else (op,)
    items = []
    for o in ops:
        for row in sec.get(o, []):
            item = dict(row)
            item["_operation"] = o
            if q and q not in json.dumps(item, ensure_ascii=False).casefold():
                continue
            items.append(item)
    return _json_response({"section": section, "operation": op, "total": len(items), "offset": offset, "items": items[offset:offset + limit]})


@server.call_tool()
async def call_tool(name: str, arguments: Dict[str, Any]) -> List[TextContent]:
    arguments = arguments or {}

    if name == "get_development_guidance":
        try:
            text = render_guidance_json(
                request=arguments.get("goal", ""),
                version=arguments.get("target_version", "current"),
                domains=None if arguments.get("domain", "auto") == "auto" else [arguments["domain"]],
                sides=None if arguments.get("side", "auto") == "auto" else [arguments["side"]],
                limit=arguments.get("max_rules", 8),
            )
            return [TextContent(type="text", text=text)]
        except (ValueError, TypeError) as exc:
            return _blocked_response("GUIDANCE_REQUEST_INVALID", str(exc))

    if name == "get_version_changes":
        return _handle_version_changes(arguments)

    if name == "search_api":
        docs = get_docs_reader()
        results = docs.search_api(
            query=arguments.get("query", ""),
            limit=int(arguments.get("limit", 8)),
            entry_type=arguments.get("entry_type", "all"),
            book=arguments.get("book", "all"),
            side=arguments.get("side", "all"),
        )
        if not results:
            return [TextContent(type="text", text=f"未找到与 `{arguments.get('query', '')}` 匹配的 API/事件。")]
        return [TextContent(type="text", text="\n\n---\n\n".join(_format_api_entry(r) for r in results))]

    if name == "get_api_detail":
        docs = get_docs_reader()
        detail = docs.get_api_detail(arguments.get("name", ""), book=arguments.get("book", "all"))
        if detail is None:
            return [TextContent(type="text", text=f"未找到精确名称 `{arguments.get('name', '')}`。请先用 search_api 检索。")]
        items = detail if isinstance(detail, list) else [detail]
        return [TextContent(type="text", text="\n\n---\n\n".join(_format_api_entry(i) for i in items))]

    if name == "browse_api_category":
        docs = get_docs_reader()
        cat = (arguments.get("category") or "").strip()
        if not cat:
            return _json_response({"books": docs.get_api_books(), "categories": docs.get_api_categories()})
        items = docs.browse_api_category(
            cat,
            entry_type=arguments.get("entry_type", "all"),
            book=arguments.get("book", "all"),
        )
        return _json_response({"category": cat, "count": len(items), "items": items})

    if name == "search_docs":
        docs = get_docs_reader()
        query = arguments.get("query", "")
        limit = int(arguments.get("limit", 10))
        fuzzy = bool(arguments.get("fuzzy", True))
        results = docs.fuzzy_search(query, limit=limit) if fuzzy else docs.search(query, limit=limit)
        if not results:
            return [TextContent(type="text", text=f"未找到与 `{query}` 匹配的文档。")]
        lines = [f"## 文档搜索结果：{query} ({len(results)} 条)", ""]
        for r in results:
            lines.append(f"- **`{r.get('filepath', '')}`** — {r.get('title', '')}\n  {r.get('snippet', '')}")
        return [TextContent(type="text", text="\n".join(lines))]

    if name == "read_doc":
        docs = get_docs_reader()
        fp = (arguments.get("filepath") or "").strip()
        sec = (arguments.get("section_title") or "").strip()
        if not fp:
            return _json_response({"documents": docs.list_documents()})
        doc = docs.get_document(fp)
        if doc is None:
            return [TextContent(type="text", text=f"未找到文档 `{fp}`。请不传 filepath 调用 read_doc 查看目录。")]
        if sec:
            content = docs.get_section_content(fp, sec)
            return [TextContent(type="text", text=content or f"文档 `{fp}` 中未找到章节 `{sec}`。")]
        if len(doc.content) > 12000:
            struct = docs.get_document_structure(fp)
            return _json_response({
                "filepath": fp,
                "title": doc.title,
                "size_chars": len(doc.content),
                "note": "文档较长，请传 section_title 读取具体章节。",
                "structure": struct,
            })
        return [TextContent(type="text", text=doc.content)]

    if name == "query_schema":
        text = format_schema_query_markdown(
            query=arguments.get("query", ""),
            domain=arguments.get("domain", "all"),
            pattern=arguments.get("pattern", ""),
        )
        return [TextContent(type="text", text=text)]

    if name == "validate_artifacts":
        tv = arguments.get("target_version", "current")
        try:
            resolved_version = get_version_profile(tv)["version"]
        except KeyError:
            return _blocked_response("TARGET_VERSION_UNSUPPORTED", f"不支持的目标版本：{tv}")

        proj_mods = tuple(arguments.get("project_modules") or ())
        files_arg = arguments.get("files")
        artifacts: List[Artifact] = []
        if files_arg:
            for item in files_arg:
                side = item.get("side", "auto")
                if side not in ("auto", "client", "server", "common", "cross_side"):
                    return _blocked_response("SIDE_INVALID", f"无效端侧：{side}")
                artifacts.append(Artifact(
                    content=item["content"],
                    filename=item["filename"],
                    artifact_type=item.get("artifact_type", "auto"),
                    side=side,
                    target_version=resolved_version,
                    project_modules=proj_mods,
                ))
        elif "code" in arguments:
            side = arguments.get("side", "auto")
            if side not in ("auto", "client", "server", "common", "cross_side"):
                return _blocked_response("SIDE_INVALID", f"无效端侧：{side}")
            artifacts.append(Artifact(
                content=arguments["code"],
                filename=arguments.get("filename", "unknown.py"),
                artifact_type=arguments.get("artifact_type", "auto"),
                side=side,
                target_version=resolved_version,
                project_modules=proj_mods,
            ))
        else:
            return _blocked_response("VALIDATION_INPUT_MISSING", "请提供 code 或 files 参数")

        report: ValidationReport = validate_artifacts(artifacts, whitelist=get_python_module_whitelist())
        payload = report.to_dict()
        payload["status"] = "blocked" if report.blocked else ("warning" if report.has_warnings else "ok")
        payload["target_version"] = resolved_version
        return _json_response(payload)

    if name == "diagnose_runtime_log":
        return _json_response(diagnose_log(
            log_text=arguments.get("log_text", ""),
            event_name=arguments.get("event_name") or None,
        ))

    if name == "scaffold_addon":
        try:
            bundle = scaffold_addon(
                mod_name=arguments.get("mod_name", ""),
                mod_id=arguments.get("mod_id", ""),
                author=arguments.get("author", "Author"),
                description=arguments.get("description", "ModSDK 3.11 AddOn"),
                version=arguments.get("version", "1.0.0"),
                min_engine_version=arguments.get("min_engine_version"),
                pack_dir_mode=arguments.get("pack_dir_mode", "fixed"),
                include_ui=bool(arguments.get("include_ui", False)),
                include_worldgen=bool(arguments.get("include_worldgen", False)),
                include_connected_texture=bool(arguments.get("include_connected_texture", False)),
            )
        except ValueError as exc:
            return _blocked_response("SCAFFOLD_ARGUMENT_INVALID", str(exc))

        mod_id = arguments["mod_id"].strip()
        proj_mods = (f"{mod_id}_Script", mod_id, "modConfig")
        artifacts = [
            Artifact(
                content=content,
                filename=path,
                artifact_type="auto",
                side="auto",
                target_version=CURRENT_TARGET_VERSION,
                project_modules=proj_mods,
            )
            for path, content in bundle["files"].items()
            if path.endswith((".py", ".json"))
        ]
        report = validate_artifacts(artifacts, whitelist=get_python_module_whitelist())
        bundle["validation"] = report.to_dict()
        bundle["status"] = "blocked" if report.blocked else ("warning" if report.has_warnings else "ok")
        return _json_response(bundle)

    return _blocked_response("TOOL_UNKNOWN", f"未知工具：{name}")


# ============================================================================
# Prompts
# ============================================================================

@server.list_prompts()
async def list_prompts() -> List[Prompt]:
    return [
        Prompt(name="modsdk_expert", description="ModSDK 3.11 全栈开发专家工作流", arguments=[]),
        Prompt(
            name="debug_help",
            description="基于日志与离线规则定位 ModSDK 故障",
            arguments=[PromptArgument(name="error_message", description="报错日志或 Traceback", required=True)],
        ),
    ]


@server.get_prompt()
async def get_prompt(name: str, arguments: Optional[Dict[str, str]]) -> GetPromptResult:
    if name == "modsdk_expert":
        return GetPromptResult(messages=[PromptMessage(
            role="user",
            content=TextContent(
                type="text",
                text=f"以 {MODSDK_LABEL} 为目标：1) get_development_guidance；2) search_api/get_api_detail/query_schema；3) validate_artifacts 过门禁；4) 报错走 diagnose_runtime_log。",
            ),
        )])
    if name == "debug_help":
        msg = (arguments or {}).get("error_message", "")
        return GetPromptResult(messages=[PromptMessage(
            role="user",
            content=TextContent(
                type="text",
                text=f"请先调用 diagnose_runtime_log 分析以下日志，再查证相关 API 并用 validate_artifacts 复核修复：\n\n```\n{msg}\n```",
            ),
        )])
    raise ValueError(f"未知提示词: {name}")


# ============================================================================
# 运行时与传输层 (stdio + Streamable HTTP /mcp + 兼容 SSE /sse)
# ============================================================================

def _configure_diagnostics() -> None:
    reconfigure = getattr(sys.stderr, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8", errors="backslashreplace")


def _initialize_runtime():
    registry = get_registry()
    docs_reader = get_docs_reader()
    return registry, docs_reader


def _health_payload() -> Dict[str, Any]:
    registry = get_registry()
    profile = registry.get_version_profile(registry.manifest["default_version"])
    docs = get_docs_reader()
    snapshot = get_python_module_whitelist_snapshot()
    return {
        "status": "ok",
        "server": "netease-modsdk-mcp",
        "schema_version": registry.manifest["schema_version"],
        "modsdk_version": profile["version"],
        "bedrock_version": profile["bedrock_version"],
        "version_status": profile["status"],
        "tool_count": 11,
        "rule_count": len(registry.rules),
        "detector_count": len(get_registered_detectors()),
        "document_count": len(docs.list_documents()),
        "api_entry_count": docs.get_api_entry_count(),
        "book_counts": docs.get_api_books(),
        "whitelist_count": snapshot["module_count"],
        "snapshot_time": snapshot["retrieved_at"],
        "runtime_evidence_status": profile["runtime_evidence_status"],
    }


async def main_stdio() -> None:
    _configure_diagnostics()
    _initialize_runtime()
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def create_http_app():
    """同时挂载 MCP Streamable HTTP (/mcp) 与向后兼容 SSE (/sse, /messages/)。"""
    from mcp.server.sse import SseServerTransport
    from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse, Response
    from starlette.routing import Mount, Route

    _configure_diagnostics()
    _initialize_runtime()

    sse = SseServerTransport("/messages/")
    session_manager = StreamableHTTPSessionManager(app=server, stateless=True)

    async def handle_sse(request):
        async with sse.connect_sse(request.scope, request.receive, request._send) as streams:
            await server.run(streams[0], streams[1], server.create_initialization_options())
        return Response()

    async def handle_mcp(scope, receive, send):
        await session_manager.handle_request(scope, receive, send)

    async def health_check(request):
        return JSONResponse(_health_payload())

    @asynccontextmanager
    async def lifespan(app):
        async with session_manager.run():
            yield

    return Starlette(
        debug=False,
        lifespan=lifespan,
        routes=[
            Route("/health", endpoint=health_check, methods=["GET"]),
            Mount("/mcp", app=handle_mcp),
            Route("/sse", endpoint=handle_sse, methods=["GET"]),
            Mount("/messages/", app=sse.handle_post_message),
        ],
    )


# 兼容旧函数名
create_sse_app = create_http_app


async def main_http(host: str = "0.0.0.0", port: int = 8000) -> None:
    import uvicorn

    app = create_http_app()
    print(f"ModSDK 3.11 MCP Server 启动于 http://{host}:{port}", file=sys.stderr)
    print(f"- Streamable HTTP: http://{host}:{port}/mcp", file=sys.stderr)
    print(f"- SSE (兼容):      http://{host}:{port}/sse", file=sys.stderr)
    print(f"- Health:          http://{host}:{port}/health", file=sys.stderr)
    config = uvicorn.Config(app, host=host, port=port, log_level="info")
    await uvicorn.Server(config).serve()


def run() -> None:
    asyncio.run(main_stdio())


def run_http() -> None:
    host = os.environ.get("MCP_HOST", "0.0.0.0")
    port = int(os.environ.get("MCP_PORT", "8000"))
    asyncio.run(main_http(host, port))


run_sse = run_http


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("--http", "--sse"):
        run_http()
    else:
        run()
