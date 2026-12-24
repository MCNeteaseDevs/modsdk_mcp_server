# -*- coding: utf-8 -*-
"""ModSDK 3.11 纯离线运行与审核日志诊断引擎。"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from .standards import get_python_module_whitelist
from .validation import load_event_schema_index


_DIAGNOSTIC_RULES = (
    {
        "id": "AUDIT-ERR-24",
        "pattern": re.compile(r"(?:错误码\s*24|error\s*code\s*[:=]?\s*24|missing\s+entities)", re.I),
        "title": "平台审核错误码 24：缺少必选目录",
        "rule_ids": ["ARCH-PACKAGE-001"],
        "fix": "确保 behavior_pack/entities/ 目录与 resource_pack/textures/ 目录存在且在打包时保留（可放置 .gitkeep）。",
    },
    {
        "id": "PY-CROSS-SIDE",
        "pattern": re.compile(r"ImportError:\s*No module named\s+(mod\.(?:client|server)[^\s'\"]*)", re.I),
        "title": "跨端模块导入崩溃",
        "rule_ids": ["ARCH-SIDE-001"],
        "fix": "客户端脚本只能导入 mod.client.*，服务端脚本只能导入 mod.server.*；跨端协作请改用 NotifyToServer / NotifyToClient。",
    },
    {
        "id": "PY-SYNTAX-27",
        "pattern": re.compile(r"SyntaxError:\s*(?:invalid syntax|invalid token|leading zeros)", re.I),
        "title": "Python 2.7 语法不兼容或编码问题",
        "rule_ids": ["PY-COMPAT-001", "PY-ENCODING-001"],
        "fix": "检查是否误用 f-string、类型注解、async/await、海象运算符 :=、match/case 或缺失 # -*- coding: utf-8 -*-。",
    },
    {
        "id": "PY-UNICODE-ERROR",
        "pattern": re.compile(r"(?:UnicodeDecodeError|UnicodeEncodeError)", re.I),
        "title": "Python 2.7 字符串编码异常",
        "rule_ids": ["PY-ENCODING-001", "PY-STRING-001"],
        "fix": "文件统一保存为 UTF-8 并声明 # -*- coding: utf-8 -*-，禁用 u/U/ur/ru 前缀并避免隐式 ASCII 混拼。",
    },
    {
        "id": "WG-HEIGHT-INVALID",
        "pattern": re.compile(r"netease:height", re.I),
        "title": "3.11 数据驱动维度 netease:height 配置无效",
        "rule_ids": ["WG-311-DIM-001"],
        "fix": "确保仅在 generator.type='data_driven' 下使用 netease:height，且 min/max 为 [-512, 512] 内 16 的整数倍严格整数、max > min。",
    },
    {
        "id": "WG-MULTIPLY-OP",
        "pattern": re.compile(r"(?:unknown\s+(?:density\s+)?(?:operator|type).*?multiply|invalid\s+type.*?multiply)", re.I),
        "title": "3.11 密度函数算子名称错误 (multiply → mul)",
        "rule_ids": ["WG-311-GRAPH-001"],
        "fix": "将密度节点中的 \"type\": \"multiply\" 改为 \"type\": \"mul\"。",
    },
    {
        "id": "WG-BEARDIFIER",
        "pattern": re.compile(r"beardifier", re.I),
        "title": "3.11 结构地形适配 beardifier 状态/缺失",
        "rule_ids": ["WG-311-GRAPH-001"],
        "fix": "若 Jigsaw 结构配置了非 none 的 terrain_adaptation，请在 terrain_settings.router.final_density 中叠加 {\"type\": \"beardifier\"}。",
    },
    {
        "id": "CT-NOT-WORKING",
        "pattern": re.compile(r"(?:connected_texture|ct_layout)", re.I),
        "title": "3.11 连接纹理配置/图集异常",
        "rule_ids": ["CT-311-BLOCK-001"],
        "fix": "确认：① 方块 format_version >= 1.21.130；② 同时配置 minecraft:geometry 与 minecraft:material_instances；③ material_instances 与 rules 二选一；④ terrain_texture.json 声明合法 netease:ct_layout 且无 PBR .texture_set.json。",
    },
    {
        "id": "PHYSX-SMOOTHING",
        "pattern": re.compile(r"(?:SetClientVisualSmoothing|commonblock|bufferDelayMs|SetPlayerSurfaceFriction)", re.I),
        "title": "3.11 PhysX 视觉平滑或表面摩擦配置失败",
        "rule_ids": ["PHYSX-311-SMOOTHING-001", "PHYSX-311-FRICTION-001"],
        "fix": "CommonBlock 模式省略 renderMode（不要传 'commonblock'）；linear 模式禁用 bufferDelayMs；SetPlayerSurfaceFriction 仅在服务端 KINEMATIC 平台开启且不存档。",
    },
    {
        "id": "AUDIO-FADE-ERROR",
        "pattern": re.compile(r"PlayCustomMusic.*?(?:TypeError|OverflowError|-1|-2|-3|-4|-5|-6)", re.I | re.S),
        "title": "3.11 PlayCustomMusic 参数或播放错误",
        "rule_ids": ["MISC-311-AUDIO-SKIN-001"],
        "fix": "fadeIn/fadeOut 须为有限非负 float，loopFadeCount 须为 [0, 2147483647] 整数；错误码：-1 服务端调用、-2 位置错、-3 同名BGM、-4 播放失败、-5 实体不存在、-6 超 16 格距离。",
    },
    {
        "id": "BLOCK-LIGHT-UPGRADE",
        "pattern": re.compile(r"block_light_emission|upgrade.*block.*failed", re.I),
        "title": "方块光照值域或版本升级失败",
        "rule_ids": ["JSON-BLOCK-FORMAT-001"],
        "fix": "1.10.0/1.16.0 的 minecraft:block_light_emission 须在 [0.0, 1.0] 浮点范围；使用 0-15 整数光照请改用 1.19.20/1.21.130 的 minecraft:light_emission。",
    },
    {
        "id": "UI-NONE-CONTROL",
        "pattern": re.compile(r"'NoneType'\s+object\s+has\s+no\s+attribute.*?(?:SetText|GetEditText|SetEditText|AddTouchEventParams|SetVisible)", re.I),
        "title": "JSON UI 控件路径或生命周期未就绪",
        "rule_ids": ["UI-PATH-001", "UI-LIFE-002", "UI-EDIT-001"],
        "fix": "PushScreen 后请等待 ScreenNode.Create 再查询控件；核对 asButton/asTextEditBox 目标节点真实类型；ScrollView 动态路径先调用 GetScrollViewContentPath。",
    },
)


def diagnose_log(log_text: str, event_name: Optional[str] = None) -> Dict[str, Any]:
    """对输入日志做纯离线模式归因，返回结构化诊断结果。"""
    text = (log_text or "").strip()
    if not text:
        return {"status": "empty", "findings": [], "message": "日志内容为空。"}

    findings: List[Dict[str, Any]] = []
    whitelist = get_python_module_whitelist()
    event_index = load_event_schema_index()

    # 1. 精确白名单拦截诊断
    for m in re.finditer(r"(?:No module named|ImportError:\s*cannot import|违规模块)\s*['\"]?([A-Za-z_][A-Za-z0-9_.]*)['\"]?", text, re.I):
        mod_name = m.group(1)
        if mod_name.startswith(("mod.client", "mod.server")):
            continue
        allowed = mod_name in whitelist
        findings.append({
            "id": "PY-WHITELIST-CHECK",
            "title": f"模块导入诊断：{mod_name}",
            "evidence": m.group(0),
            "in_official_whitelist": allowed,
            "rule_ids": ["PY-IMPORT-001", "PY-IMPORT-002"],
            "fix": (
                f"{mod_name!r} 在官方 456 项白名单中，请检查拼写或端侧运行环境。"
                if allowed
                else f"{mod_name!r} 不在官方 456 项精确白名单内（默认拒绝），请移除依赖或改用白名单模块。"
            ),
        })

    # 2. 事件 KeyError 字段精准诊断
    for m in re.finditer(r"KeyError:\s*['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]", text):
        bad_key = m.group(1)
        hints: List[str] = []
        if event_name and event_name in event_index:
            all_fields = sorted({f for fs in event_index[event_name].values() for f in fs})
            hints.append(f"{event_name} 官方合法字段：{', '.join(all_fields)}")
        else:
            # 从日志上下文尝试提取事件名
            ev_hits = [ev for ev in event_index if ev in text]
            for ev in ev_hits[:2]:
                all_fields = sorted({f for fs in event_index[ev].values() for f in fs})
                hints.append(f"{ev} 官方合法字段：{', '.join(all_fields)}")
        if hints:
            findings.append({
                "id": "PY-EVENT-KEYERROR",
                "title": f"事件字段 KeyError: {bad_key!r}",
                "evidence": m.group(0),
                "rule_ids": ["PY-EVENT-001"],
                "fix": "；".join(hints),
            })

    # 3. 通用 3.11 + 经典故障规则匹配
    seen_ids = set()
    for rule in _DIAGNOSTIC_RULES:
        m = rule["pattern"].search(text)
        if m and rule["id"] not in seen_ids:
            seen_ids.add(rule["id"])
            findings.append({
                "id": rule["id"],
                "title": rule["title"],
                "evidence": m.group(0)[:160],
                "rule_ids": list(rule["rule_ids"]),
                "fix": rule["fix"],
            })

    return {
        "status": "matched" if findings else "unmatched",
        "finding_count": len(findings),
        "findings": findings,
        "next_step": (
            "按 fix 与 rule_ids 修复后，用 validate_artifacts 复核改动产物。"
            if findings
            else "未命中已知离线模式；请截取完整 Traceback、关联事件名或 JSON 文件路径后使用 search_api / search_docs 排查。"
        ),
    }


__all__ = ["diagnose_log"]
