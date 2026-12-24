# -*- coding: utf-8 -*-
"""从 standard/registry/schemas 加载结构化组件 Schema 与架构蓝图。"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REGISTRY_SCHEMAS_ROOT = Path(__file__).resolve().parents[1] / "standard" / "registry" / "schemas"


@lru_cache(maxsize=1)
def _load_components() -> Tuple[Dict[str, Any], ...]:
    path = REGISTRY_SCHEMAS_ROOT / "components.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    return tuple(payload.get("components", []))


@lru_cache(maxsize=1)
def _load_patterns() -> Tuple[Dict[str, Any], ...]:
    path = REGISTRY_SCHEMAS_ROOT / "patterns.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    return tuple(payload.get("patterns", []))


def list_schema_domains() -> List[str]:
    return sorted({str(item.get("domain", "")) for item in _load_components() if item.get("domain")})


def query_schemas(
    query: str = "",
    domain: str = "all",
) -> List[Dict[str, Any]]:
    q = (query or "").strip().casefold()
    dom = (domain or "all").strip().casefold()
    results: List[Dict[str, Any]] = []
    for item in _load_components():
        if dom != "all" and str(item.get("domain", "")).casefold() != dom:
            continue
        if q:
            haystack = " ".join(
                [
                    str(item.get("id", "")),
                    str(item.get("name", "")),
                    str(item.get("domain", "")),
                    str(item.get("description", "")),
                    json.dumps(item.get("properties", {}), ensure_ascii=False),
                ]
            ).casefold()
            if q not in haystack:
                continue
        results.append(item)
    return results


def list_patterns() -> List[Dict[str, Any]]:
    return [
        {
            "id": p["id"],
            "title": p["title"],
            "tags": list(p.get("tags", [])),
            "description": p.get("description", ""),
            "files": sorted(p.get("files", {}).keys()),
        }
        for p in _load_patterns()
    ]


def get_pattern(pattern_id: str) -> Optional[Dict[str, Any]]:
    target = (pattern_id or "").strip().casefold()
    if not target:
        return None
    for p in _load_patterns():
        if p["id"].casefold() == target:
            return p
    for p in _load_patterns():
        hay = " ".join([p["id"], p["title"], " ".join(p.get("tags", []))]).casefold()
        if target in hay:
            return p
    return None


def get_all_patterns() -> Tuple[Dict[str, Any], ...]:
    return _load_patterns()


def format_schema_query_markdown(
    query: str = "",
    domain: str = "all",
    pattern: str = "",
) -> str:
    if pattern:
        if pattern.strip().lower() in ("list", "all", "*"):
            lines = ["## 可用架构蓝图 (ModSDK 3.11)", ""]
            for p in list_patterns():
                lines.append(f"- `{p['id']}` — **{p['title']}**：{p['description']}")
            return "\n".join(lines)
        found = get_pattern(pattern)
        if not found:
            avail = ", ".join(f"`{p['id']}`" for p in list_patterns())
            return f"未找到蓝图 `{pattern}`。可用蓝图：{avail}"
        lines = [
            f"## 蓝图：{found['title']} (`{found['id']}`)",
            "",
            found.get("description", ""),
            "",
        ]
        for fname, content in found.get("files", {}).items():
            lang = "json" if fname.endswith(".json") else "python"
            lines.extend([f"### `{fname}`", "", f"```{lang}", content.rstrip(), "```", ""])
        return "\n".join(lines)

    matches = query_schemas(query=query, domain=domain)
    if not matches:
        domains = ", ".join(f"`{d}`" for d in list_schema_domains())
        return f"未匹配到 Schema（query=`{query}`, domain=`{domain}`）。可用 domain：{domains}"
    lines = [f"## ModSDK 3.11 结构化 Schema ({len(matches)} 条)", ""]
    for item in matches:
        lines.extend([
            f"### `{item['id']}` — {item['name']}",
            f"- 域：`{item['domain']}` | 最低版本：`{item['min_format_version']}` | 包侧：`{item['pack_side']}`",
            f"- 说明：{item['description']}",
        ])
        props = item.get("properties") or {}
        if props:
            lines.append("- 字段：")
            for k, v in props.items():
                lines.append(f"  - `{k}`: {v}")
        constraints = item.get("constraints") or []
        if constraints:
            lines.append("- 约束：")
            for c in constraints:
                lines.append(f"  - {c}")
        example = item.get("minimal_example")
        if example is not None:
            lines.extend(["```json", json.dumps(example, ensure_ascii=False, indent=2), "```"])
        lines.append("")
    return "\n".join(lines)


__all__ = [
    "format_schema_query_markdown",
    "get_all_patterns",
    "get_pattern",
    "list_patterns",
    "list_schema_domains",
    "query_schemas",
]
