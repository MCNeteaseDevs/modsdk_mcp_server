# -*- coding: utf-8 -*-
"""ModSDK 3.11 编译器级静态校验引擎。

核心设计：
- 零手写事件字段黑名单：事件与端侧契约直接从仓库 docs/events.json 与 docs/interface.json 动态加载。
- 完整的单文件 Python/JSON 静态分析（含 Python 2.7、456 精确白名单、3.11 API 陷阱、世界生成、连接纹理、CompoundItem 分轨）。
- 支持跨文件工程图联检（WorldGen 符号与环检/beardifier、连接纹理跨包 terrain_texture.json 预算、双包 manifest UUID 互绑）。
"""

from __future__ import annotations

import ast
import difflib
import io
import json
import re
import tokenize
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import (
    Any,
    Callable,
    Dict,
    FrozenSet,
    Iterable,
    List,
    Mapping,
    Optional,
    Sequence,
    Set,
    Tuple,
    Union,
)

from .standards import get_version_profile

_DOCS_ROOT = Path(__file__).resolve().parents[1] / "docs"
CURRENT_TARGET_VERSION = get_version_profile()["version"]
SEVERITY_CRITICAL = "critical"
SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"
SEVERITY_INFO = "info"

DEFAULT_IMPORT_WHITELIST: FrozenSet[str] = frozenset({
    "__future__", "_md5", "_random", "abc", "ast", "base64", "binascii", "bisect",
    "calendar", "collections", "contextlib", "copy", "cStringIO", "datetime", "fnmatch",
    "functools", "gzip", "hashlib", "heapq", "io", "itertools", "json", "keyword",
    "logging", "math", "mod.client.extraClientApi", "mod.common.mod",
    "mod.server.extraServerApi", "mod_log", "posixpath", "Queue", "random", "re",
    "singleton", "string", "struct", "threading", "time", "traceback", "types",
    "uuid", "warnings", "weakref", "zlib",
})

BLOCK_FORMAT_PROFILES: Mapping[str, str] = {
    "legacy_1_10": "1.10.0",
    "scalar_1_16": "1.16.0",
    "modern_1_19_20": "1.19.20",
    "modern_1_21_130": "1.21.130",
}

WORLDGEN_DIR_TO_ROOT_KEY: Mapping[str, str] = {
    "terrain_settings": "netease:terrain_settings",
    "density_functions": "netease:density_function",
    "noises": "netease:noise",
    "noise_chains": "netease:noise_chain",
    "biome_sources": "netease:biome_source",
    "surface_palettes": "netease:surface_palette",
    "carvers": "netease:carver",
}

VALID_BIOME_SOURCE_TYPES: FrozenSet[str] = frozenset({
    "fixed", "checkerboard", "weighted_pool", "multi_noise", "partitioned", "node_chain",
})

VALID_DIMENSION_TYPES: FrozenSet[str] = frozenset({
    "minecraft:overworld", "minecraft:nether", "minecraft:the_end",
})

VALID_GENERATOR_TYPES: FrozenSet[str] = frozenset({
    "data_driven", "overworld", "nether", "the_end", "flat", "void", "legacy",
})

VALID_TERRAIN_ADAPTATIONS: FrozenSet[str] = frozenset({
    "none", "beard_thin", "beard_box", "bury", "encapsulate",
})

CT_LAYOUT_CELL_COUNT: Mapping[str, int] = {
    "horizontal": 4,
    "vertical": 4,
    "cross": 16,
    "rectangle": 16,
    "omnidirectional": 64,
}

_DIRECTION_FACES: FrozenSet[str] = frozenset({"down", "up", "north", "south", "west", "east"})
_IDENTIFIER_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]*:[a-z0-9][a-z0-9_./-]*$")
_MODULE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*$")

TextValue = Union[str, bytes]


# ============================================================================
# 数据驱动权威索引（来自 docs/events.json 与 docs/interface.json）
# ============================================================================

@lru_cache(maxsize=4)
def load_event_schema_index(docs_path_str: Optional[str] = None) -> Dict[str, Dict[str, FrozenSet[str]]]:
    """返回 {event_name: {side: frozenset(param_names)}}。"""
    base = Path(docs_path_str) if docs_path_str else _DOCS_ROOT
    events_file = base / "events.json"
    if not events_file.exists():
        return {}
    try:
        raw = json.loads(events_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    index: Dict[str, Dict[str, FrozenSet[str]]] = {}
    for entries in raw.values():
        for entry in entries:
            if entry.get("book", "ModAPI") != "ModAPI":
                continue
            name = entry.get("name", "")
            if not name:
                continue
            side = entry.get("side", "通用")
            params = frozenset(
                p["param_name"]
                for p in entry.get("param", [])
                if isinstance(p, dict) and p.get("param_name")
            )
            index.setdefault(name, {})[side] = params
    return index


@lru_cache(maxsize=4)
def load_api_side_index(docs_path_str: Optional[str] = None) -> Tuple[FrozenSet[str], FrozenSet[str]]:
    """返回 (exclusively_server_methods, exclusively_client_methods)。"""
    base = Path(docs_path_str) if docs_path_str else _DOCS_ROOT
    iface_file = base / "interface.json"
    if not iface_file.exists():
        return frozenset(), frozenset()
    try:
        raw = json.loads(iface_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return frozenset(), frozenset()
    method_sides: Dict[str, Set[str]] = {}
    for entries in raw.values():
        for entry in entries:
            if entry.get("book", "ModAPI") != "ModAPI":
                continue
            name = entry.get("name", "")
            side = entry.get("side", "")
            if len(name) < 6 or not re.match(r"^[A-Z][A-Za-z0-9]+$", name):
                continue
            if side == "服务端":
                method_sides.setdefault(name, set()).add("server")
            elif side == "客户端":
                method_sides.setdefault(name, set()).add("client")
            elif side == "服务端/客户端":
                method_sides.setdefault(name, set()).update({"server", "client"})
    # 排除高频通用名称以免误报自定义方法
    ambiguous = {"Create", "Destroy", "Update", "Remove", "Reset", "Clear", "Enable", "Disable", "Close", "Open"}
    server_only = frozenset(
        name for name, sides in method_sides.items() if sides == {"server"} and name not in ambiguous
    )
    client_only = frozenset(
        name for name, sides in method_sides.items() if sides == {"client"} and name not in ambiguous
    )
    return server_only, client_only


# ============================================================================
# 数据模型与检测器注册表
# ============================================================================

@dataclass(frozen=True)
class Artifact:
    content: TextValue
    filename: str = "unknown"
    artifact_type: str = "auto"
    side: str = "auto"
    target_version: str = "current"
    format_profile: Optional[str] = None
    project_modules: Tuple[str, ...] = ()
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "project_modules", tuple(self.project_modules or ()))

    @property
    def kind(self) -> str:
        t = (self.artifact_type or "auto").lower()
        if t in {"python", "py"}:
            return "python"
        if t in {
            "json", "json_ui", "item", "block", "manifest_json",
            "behavior_json", "resource_json", "ui_json", "ui_defs_json", "worldgen_json",
        }:
            return "json"
        if t != "auto":
            return t
        low = self.filename.lower()
        if low.endswith((".py", ".pyw")):
            return "python"
        if low.endswith(".json"):
            return "json"
        return "text"


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    message: str
    filename: str
    line: int = 1
    column: int = 1
    severity: str = SEVERITY_CRITICAL
    detector: str = ""
    suggestion: str = ""
    details: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        result: Dict[str, Any] = {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "filename": self.filename,
            "line": self.line,
            "column": self.column,
            "detector": self.detector,
        }
        if self.suggestion:
            result["suggestion"] = self.suggestion
        if self.details:
            result["details"] = dict(self.details)
        return result


@dataclass(frozen=True)
class ValidationReport:
    artifacts: Tuple[Artifact, ...]
    issues: Tuple[ValidationIssue, ...] = ()

    @property
    def blocked(self) -> bool:
        return any(i.severity in {SEVERITY_ERROR, SEVERITY_CRITICAL} for i in self.issues)

    @property
    def has_warnings(self) -> bool:
        return any(i.severity == SEVERITY_WARNING for i in self.issues)

    @property
    def errors(self) -> Tuple[ValidationIssue, ...]:
        return tuple(i for i in self.issues if i.severity in {SEVERITY_ERROR, SEVERITY_CRITICAL})

    @property
    def warnings(self) -> Tuple[ValidationIssue, ...]:
        return tuple(i for i in self.issues if i.severity == SEVERITY_WARNING)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "blocked": self.blocked,
            "has_warnings": self.has_warnings,
            "artifact_count": len(self.artifacts),
            "issue_count": len(self.issues),
            "artifacts": [
                {"filename": a.filename, "artifact_type": a.artifact_type, "kind": a.kind}
                for a in self.artifacts
            ],
            "issues": [i.to_dict() for i in self.issues],
        }


@dataclass(frozen=True)
class _ImportRef:
    module: str
    line: int
    column: int


@dataclass
class _PythonAnalysis:
    text: str
    lines: List[str]
    tokens: List[tokenize.TokenInfo]
    tree: Optional[ast.AST]
    imports: List[_ImportRef]
    token_error: Optional[BaseException] = None
    tokenized_until: Tuple[int, int] = (0, 0)


@dataclass
class ValidationContext:
    whitelist: FrozenSet[str] = DEFAULT_IMPORT_WHITELIST
    event_index: Optional[Mapping[str, Mapping[str, FrozenSet[str]]]] = None
    api_sides: Optional[Tuple[FrozenSet[str], FrozenSet[str]]] = None
    _text_cache: Dict[int, str] = field(default_factory=dict)
    _python_cache: Dict[int, _PythonAnalysis] = field(default_factory=dict)
    _json_cache: Dict[int, Any] = field(default_factory=dict)

    def text(self, artifact: Artifact) -> str:
        key = id(artifact)
        if key not in self._text_cache:
            content = artifact.content
            if isinstance(content, bytes):
                enc = "utf-8-sig" if content.startswith(b"\xef\xbb\xbf") else "utf-8"
                self._text_cache[key] = content.decode(enc)
            else:
                self._text_cache[key] = content.lstrip("\ufeff")
        return self._text_cache[key]

    def python(self, artifact: Artifact) -> _PythonAnalysis:
        key = id(artifact)
        if key not in self._python_cache:
            self._python_cache[key] = _analyze_python(self.text(artifact), artifact.filename)
        return self._python_cache[key]

    def json_value(self, artifact: Artifact) -> Any:
        key = id(artifact)
        if key not in self._json_cache:
            text = self.text(artifact)

            def reject_constant(val: str) -> None:
                pos = text.find(val)
                raise json.JSONDecodeError(f"JSON 不允许非标准数值 {val}", text, max(0, pos))

            self._json_cache[key] = json.loads(text, parse_constant=reject_constant)
        return self._json_cache[key]

    def get_event_index(self) -> Mapping[str, Mapping[str, FrozenSet[str]]]:
        if self.event_index is not None:
            return self.event_index
        return load_event_schema_index()

    def get_api_sides(self) -> Tuple[FrozenSet[str], FrozenSet[str]]:
        if self.api_sides is not None:
            return self.api_sides
        return load_api_side_index()


Detector = Callable[[Artifact, ValidationContext], Iterable[ValidationIssue]]


@dataclass(frozen=True)
class DetectorSpec:
    name: str
    artifact_types: Tuple[str, ...]
    detector: Detector


DETECTOR_REGISTRY: "OrderedDict[str, DetectorSpec]" = OrderedDict()


def register_detector(name: str, artifact_types: Sequence[str]) -> Callable[[Detector], Detector]:
    def decorator(detector: Detector) -> Detector:
        if name in DETECTOR_REGISTRY:
            raise ValueError(f"detector already registered: {name}")
        DETECTOR_REGISTRY[name] = DetectorSpec(name, tuple(artifact_types), detector)
        return detector

    return decorator


def get_registered_detectors() -> Tuple[DetectorSpec, ...]:
    return tuple(DETECTOR_REGISTRY.values())


# ============================================================================
# 公共辅助函数
# ============================================================================

def _issue(
    artifact: Artifact,
    code: str,
    message: str,
    detector: str,
    line: int = 1,
    column: int = 1,
    severity: str = SEVERITY_CRITICAL,
    suggestion: str = "",
    details: Optional[Mapping[str, Any]] = None,
) -> ValidationIssue:
    return ValidationIssue(
        code=code,
        message=message,
        filename=artifact.filename,
        line=max(1, int(line)),
        column=max(1, int(column)),
        severity=severity,
        detector=detector,
        suggestion=suggestion,
        details=dict(details or {}),
    )


def _norm_path(path: str) -> str:
    return (path or "").replace("\\", "/")


def _json_basename(artifact: Artifact) -> str:
    return _norm_path(artifact.filename).rsplit("/", 1)[-1].lower()


def _json_location(text: str, key: str, value: Optional[str] = None) -> Tuple[int, int]:
    needle = f'"{key}"'
    pos = text.find(needle)
    if value is not None:
        vpos = text.find(f'"{value}"')
        if vpos != -1:
            pos = vpos
    if pos == -1:
        return 1, 1
    return text.count("\n", 0, pos) + 1, pos - text.rfind("\n", 0, pos)


def _parse_version_tuple(version: Any) -> Optional[Tuple[int, ...]]:
    if not isinstance(version, str):
        return None
    parts = version.strip().split(".")
    if not parts or any(not p.isdigit() for p in parts):
        return None
    nums = [int(p) for p in parts]
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums[:3])


def _is_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _is_strict_int(val: Any) -> bool:
    return type(val) is int


def _is_valid_uuid_str(val: Any) -> bool:
    if not isinstance(val, str) or not val.strip():
        return False
    try:
        return str(uuid.UUID(val)) == val.lower()
    except (ValueError, AttributeError, TypeError):
        return False


def _is_semver_int_list(val: Any) -> bool:
    return isinstance(val, list) and len(val) == 3 and all(type(p) is int and p >= 0 for p in val)


def _version_tuple(target_version: str) -> Tuple[int, ...]:
    if not target_version or target_version in ("current", "latest"):
        return tuple(int(p) for p in CURRENT_TARGET_VERSION.split("."))
    m = re.search(r"(\d+)\.(\d+)", str(target_version))
    if not m:
        return (3, 11)
    return int(m.group(1)), int(m.group(2))


def _module_is_allowed(module: str, whitelist: FrozenSet[str], project_modules: Tuple[str, ...]) -> bool:
    if module in whitelist:
        return True
    for root in project_modules:
        if module == root or module.startswith(root + "."):
            return True
    return False


def _infer_side(artifact: Artifact, imports: Sequence[_ImportRef] = ()) -> str:
    explicit = (artifact.side or "auto").lower()
    if explicit in ("client", "server", "common", "cross_side"):
        return explicit
    norm = _norm_path(artifact.filename).lower()
    base = norm.rsplit("/", 1)[-1]
    if any(k in base for k in ("client", "screen", "hud")):
        return "client"
    if any(k in base for k in ("server",)):
        return "server"
    has_c = any(ref.module.startswith("mod.client") for ref in imports)
    has_s = any(ref.module.startswith("mod.server") for ref in imports)
    if has_c and not has_s:
        return "client"
    if has_s and not has_c:
        return "server"
    return "unknown"


# ============================================================================
# Python 静态分析（Tokenize + AST + Python 2.7 print statement 兼容）
# ============================================================================

def _normalize_python2_print_statements(source: str) -> str:
    lines = source.splitlines(True)
    out: List[str] = []
    for line in lines:
        m = re.match(r"^([ \t]*print\s+)(?!\()([^\r\n#]+)(.*)$", line)
        if m:
            prefix, expr, rest = m.group(1), m.group(2).rstrip(), m.group(3)
            if expr.startswith(">>"):
                out.append(line)
            else:
                out.append(f"{prefix.rstrip()}({expr}){rest}")
                if line.endswith("\r\n"):
                    out[-1] += "\r\n"
                elif line.endswith("\n"):
                    out[-1] += "\n"
        else:
            out.append(line)
    return "".join(out)


def _imports_from_ast(tree: ast.AST) -> List[_ImportRef]:
    refs: List[_ImportRef] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                refs.append(_ImportRef(alias.name, node.lineno, node.col_offset + 1))
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                refs.append(_ImportRef(node.module, node.lineno, node.col_offset + 1))
                for alias in node.names:
                    if alias.name != "*":
                        refs.append(_ImportRef(f"{node.module}.{alias.name}", node.lineno, node.col_offset + 1))
    return refs


def _imports_from_tokens(tokens: Sequence[tokenize.TokenInfo]) -> List[_ImportRef]:
    refs: List[_ImportRef] = []
    idx = 0
    n = len(tokens)
    while idx < n:
        tok = tokens[idx]
        if tok.type == tokenize.NAME and tok.string == "import":
            j = idx + 1
            while j < n and tokens[j].type not in (tokenize.NEWLINE, tokenize.NL, tokenize.ENDMARKER):
                if tokens[j].type == tokenize.NAME and tokens[j].string != "as":
                    parts = [tokens[j].string]
                    k = j + 1
                    while k + 1 < n and tokens[k].string == "." and tokens[k + 1].type == tokenize.NAME:
                        parts.append(tokens[k + 1].string)
                        k += 2
                    refs.append(_ImportRef(".".join(parts), tokens[j].start[0], tokens[j].start[1] + 1))
                    j = k
                    if j < n and tokens[j].string == "as":
                        j += 2
                else:
                    j += 1
        elif tok.type == tokenize.NAME and tok.string == "from":
            j = idx + 1
            parts: List[str] = []
            while j < n and tokens[j].type == tokenize.NAME and tokens[j].string != "import":
                parts.append(tokens[j].string)
                j += 1
                if j < n and tokens[j].string == ".":
                    j += 1
                else:
                    break
            if parts and j < n and tokens[j].string == "import":
                refs.append(_ImportRef(".".join(parts), tok.start[0], tok.start[1] + 1))
        idx += 1
    return refs


def _analyze_python(text: str, filename: str) -> _PythonAnalysis:
    lines = text.splitlines()
    tokens: List[tokenize.TokenInfo] = []
    tok_err: Optional[BaseException] = None
    last_pos = (0, 0)
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            tokens.append(tok)
            last_pos = tok.end
    except (tokenize.TokenError, IndentationError) as exc:
        tok_err = exc

    tree: Optional[ast.AST] = None
    try:
        tree = ast.parse(text, filename=filename)
    except SyntaxError:
        try:
            tree = ast.parse(_normalize_python2_print_statements(text), filename=filename)
        except SyntaxError:
            tree = None

    imports = _imports_from_ast(tree) if tree is not None else _imports_from_tokens(tokens)
    return _PythonAnalysis(text, lines, tokens, tree, imports, tok_err, last_pos)


def _constant_string(node: Optional[ast.AST]) -> Optional[str]:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if hasattr(ast, "Index") and isinstance(node, getattr(ast, "Index")):
        return _constant_string(node.value)
    return None


def _dotted_name(node: ast.AST) -> Optional[str]:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted_name(node.value)
        return f"{base}.{node.attr}" if base else None
    return None


# ============================================================================
# Python 检测器
# ============================================================================

@register_detector("python.encoding", ("python",))
def _detect_python_encoding(artifact: Artifact, context: ValidationContext) -> Iterable[ValidationIssue]:
    lines = context.python(artifact).lines
    if not lines:
        return []
    coding_re = re.compile(r"coding[:=]\s*([-\w.]+)", re.I)
    for line in lines[:2]:
        m = coding_re.search(line)
        if m:
            enc = m.group(1).lower().replace("_", "-")
            if enc not in ("utf-8", "utf8"):
                return [_issue(artifact, "PY_ENCODING_NOT_UTF8", f"编码声明必须为 UTF-8，当前为 {m.group(1)}", "python.encoding")]
            return []
    return [_issue(artifact, "PY_ENCODING_MISSING", "Python 源文件前两行缺少 UTF-8 编码声明", "python.encoding", suggestion="# -*- coding: utf-8 -*-")]


@register_detector("python.tokenize", ("python",))
def _detect_python_tokenize(artifact: Artifact, context: ValidationContext) -> Iterable[ValidationIssue]:
    err = context.python(artifact).token_error
    if err is None:
        return []
    line = getattr(err, "lineno", 1) or 1
    if isinstance(err, tokenize.TokenError) and len(err.args) >= 2 and isinstance(err.args[1], tuple):
        line = err.args[1][0]
    return [_issue(artifact, "PY_TOKENIZE_ERROR", f"词法解析失败：{err}", "python.tokenize", line=line)]


@register_detector("python.unicode_prefix", ("python",))
def _detect_unicode_prefix(artifact: Artifact, context: ValidationContext) -> Iterable[ValidationIssue]:
    issues: List[ValidationIssue] = []
    prefix_re = re.compile(r"^(?:ur|ru|u)", re.I)
    for tok in context.python(artifact).tokens:
        if tok.type != tokenize.STRING:
            continue
        q_idx = len(tok.string)
        for i, ch in enumerate(tok.string):
            if ch in ("'", '"'):
                q_idx = i
                break
        prefix = tok.string[:q_idx]
        if prefix and prefix_re.fullmatch(prefix):
            issues.append(_issue(
                artifact,
                "PY_UNICODE_PREFIX",
                f"禁止使用字符串前缀 {prefix!r}（请直接使用 UTF-8 无前缀字符串）",
                "python.unicode_prefix",
                line=tok.start[0],
                column=tok.start[1] + 1,
            ))
    return issues


@register_detector("python.python3_syntax", ("python",))
def _detect_python3_syntax(artifact: Artifact, context: ValidationContext) -> Iterable[ValidationIssue]:
    analysis = context.python(artifact)
    issues: List[ValidationIssue] = []

    fstring_start_tok = getattr(tokenize, "FSTRING_START", None)
    for tok in analysis.tokens:
        if fstring_start_tok is not None and tok.type == fstring_start_tok:
            issues.append(_issue(
                artifact, "PY3_FSTRING", "Python 2.7 不支持 f-string，请改用 .format() 或 %",
                "python.python3_syntax", line=tok.start[0], column=tok.start[1] + 1,
            ))
        elif tok.type == tokenize.STRING:
            q_idx = min((tok.string.find(q) for q in ("'", '"') if q in tok.string), default=len(tok.string))
            prefix = tok.string[:q_idx].lower()
            if "f" in prefix:
                issues.append(_issue(
                    artifact, "PY3_FSTRING", "Python 2.7 不支持 f-string，请改用 .format() 或 %",
                    "python.python3_syntax", line=tok.start[0], column=tok.start[1] + 1,
                ))
        elif tok.type == tokenize.OP and tok.string == ":=":
            issues.append(_issue(
                artifact, "PY3_WALRUS", "Python 2.7 不支持海象运算符 :=",
                "python.python3_syntax", line=tok.start[0], column=tok.start[1] + 1,
            ))

    tree = analysis.tree
    if tree is None:
        return issues

    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef):
            issues.append(_issue(artifact, "PY3_ASYNC", "Python 2.7 不支持 async def", "python.python3_syntax", node.lineno, node.col_offset + 1))
        elif isinstance(node, ast.Await):
            issues.append(_issue(artifact, "PY3_AWAIT", "Python 2.7 不支持 await", "python.python3_syntax", node.lineno, node.col_offset + 1))
        elif isinstance(node, ast.AnnAssign):
            issues.append(_issue(artifact, "PY3_TYPE_ANNOTATION", "Python 2.7 不支持变量类型注解", "python.python3_syntax", node.lineno, node.col_offset + 1))
        elif isinstance(node, ast.FunctionDef):
            if node.returns is not None or any(a.annotation is not None for a in node.args.args):
                issues.append(_issue(artifact, "PY3_TYPE_ANNOTATION", "Python 2.7 不支持函数类型注解", "python.python3_syntax", node.lineno, node.col_offset + 1))
        elif hasattr(ast, "Match") and isinstance(node, getattr(ast, "Match")):
            issues.append(_issue(artifact, "PY3_MATCH_CASE", "Python 2.7 不支持 match/case", "python.python3_syntax", node.lineno, node.col_offset + 1))
        elif isinstance(node, ast.Nonlocal):
            issues.append(_issue(artifact, "PY3_NONLOCAL", "Python 2.7 不支持 nonlocal", "python.python3_syntax", node.lineno, node.col_offset + 1))
    return issues


@register_detector("python.import_whitelist", ("python",))
def _detect_import_whitelist(artifact: Artifact, context: ValidationContext) -> Iterable[ValidationIssue]:
    issues: List[ValidationIssue] = []
    seen_parent: Dict[Tuple[str, int], bool] = {}
    analysis = context.python(artifact)
    # 收集精确导入，避免 from mod.server import extraServerApi 同时误报父包
    exact_refs: List[_ImportRef] = []
    from_parents: Set[Tuple[str, int]] = set()
    if analysis.tree is not None:
        for node in ast.walk(analysis.tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    exact_refs.append(_ImportRef(alias.name, node.lineno, node.col_offset + 1))
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                # 只要存在子项命中白名单或父模块命中白名单即合法
                for alias in node.names:
                    if alias.name == "*":
                        exact_refs.append(_ImportRef(node.module, node.lineno, node.col_offset + 1))
                    else:
                        full = f"{node.module}.{alias.name}"
                        if _module_is_allowed(full, context.whitelist, artifact.project_modules):
                            from_parents.add((node.module, node.lineno))
                            continue
                        if _module_is_allowed(node.module, context.whitelist, artifact.project_modules):
                            from_parents.add((node.module, node.lineno))
                            continue
                        exact_refs.append(_ImportRef(full, node.lineno, node.col_offset + 1))
    else:
        exact_refs = analysis.imports

    for ref in exact_refs:
        if (ref.module, ref.line) in seen_parent:
            continue
        if not _module_is_allowed(ref.module, context.whitelist, artifact.project_modules):
            seen_parent[(ref.module, ref.line)] = True
            issues.append(_issue(
                artifact,
                "PY_IMPORT_NOT_WHITELISTED",
                f"模块 {ref.module!r} 不在网易 456 项精确白名单内（默认拒绝）",
                "python.import_whitelist",
                line=ref.line,
                column=ref.column,
                suggestion="改用白名单内模块，或在 project_modules 中显式声明组件自身根包",
                details={"module": ref.module},
            ))
    return issues


@register_detector("python.cross_side_import", ("python",))
def _detect_cross_side_import(artifact: Artifact, context: ValidationContext) -> Iterable[ValidationIssue]:
    analysis = context.python(artifact)
    side = _infer_side(artifact, analysis.imports)
    issues: List[ValidationIssue] = []
    for ref in analysis.imports:
        if side == "client" and ref.module.startswith("mod.server"):
            issues.append(_issue(
                artifact, "PY_CROSS_SIDE_IMPORT",
                f"客户端脚本禁止导入服务端模块 {ref.module}",
                "python.cross_side_import", line=ref.line, column=ref.column,
            ))
        elif side == "server" and ref.module.startswith("mod.client"):
            issues.append(_issue(
                artifact, "PY_CROSS_SIDE_IMPORT",
                f"服务端脚本禁止导入客户端模块 {ref.module}",
                "python.cross_side_import", line=ref.line, column=ref.column,
            ))
        elif side == "common" and (ref.module.startswith("mod.server") or ref.module.startswith("mod.client")):
            issues.append(_issue(
                artifact, "PY_CROSS_SIDE_IMPORT",
                f"共享层模块禁止在导入期依赖单端模块 {ref.module}",
                "python.cross_side_import", line=ref.line, column=ref.column,
            ))
    return issues


@register_detector("python.dynamic_import", ("python",))
def _detect_dynamic_import(artifact: Artifact, context: ValidationContext) -> Iterable[ValidationIssue]:
    tree = context.python(artifact).tree
    if tree is None:
        return []
    forbidden = {"__import__", "importlib.import_module", "imp.load_source", "imp.load_module", "imp.load_dynamic"}
    issues: List[ValidationIssue] = []
    aliases: Dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            dotted = _dotted_name(node.value)
            if dotted in forbidden:
                aliases[node.targets[0].id] = dotted
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            dotted = _dotted_name(node.func)
            resolved = aliases.get(dotted, dotted) if dotted else None
            if resolved in forbidden:
                issues.append(_issue(
                    artifact, "PY_DYNAMIC_IMPORT",
                    f"禁止动态导入 {resolved}（绕过静态白名单审查）",
                    "python.dynamic_import", line=node.lineno, column=node.col_offset + 1,
                ))
    return issues


@dataclass(frozen=True)
class _EventCallRef:
    event_name: str
    is_engine_event: bool
    callback_name: str
    owner_class: Optional[str]
    line: int


class _EventBindingVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.class_stack: List[str] = []
        self.functions: Dict[Tuple[Optional[str], str], ast.FunctionDef] = {}
        self.calls: List[_EventCallRef] = []

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.class_stack.append(node.name)
        self.generic_visit(node)
        self.class_stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        owner = self.class_stack[-1] if self.class_stack else None
        self.functions[(owner, node.name)] = node
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        if isinstance(node.func, ast.Attribute) and node.func.attr == "ListenForEvent" and len(node.args) >= 5:
            ns_expr = node.args[0]
            ev_name = _constant_string(node.args[2])
            cb_node = node.args[4]
            cb_name: Optional[str] = None
            owner = self.class_stack[-1] if self.class_stack else None
            if isinstance(cb_node, ast.Attribute) and isinstance(cb_node.value, ast.Name) and cb_node.value.id == "self":
                cb_name = cb_node.attr
            elif isinstance(cb_node, ast.Name):
                cb_name = cb_node.id
                owner = None
            ns_dotted = _dotted_name(ns_expr) or ""
            ns_str = _constant_string(ns_expr)
            is_engine = (
                "GetEngineNamespace" in ast.dump(ns_expr)
                or ns_dotted.endswith("GetEngineNamespace")
                or ns_str == "Minecraft"
            )
            if ev_name and cb_name:
                self.calls.append(_EventCallRef(ev_name, is_engine, cb_name, owner, node.lineno))
        self.generic_visit(node)


def _extract_payload_accesses(func: ast.FunctionDef) -> List[Tuple[str, int, int]]:
    args = func.args.args
    if not args:
        return []
    payload = args[1].arg if len(args) >= 2 and args[0].arg == "self" else args[0].arg
    accesses: List[Tuple[str, int, int]] = []

    class Inner(ast.NodeVisitor):
        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            return

        def visit_Lambda(self, node: ast.Lambda) -> None:
            return

        def visit_ClassDef(self, node: ast.ClassDef) -> None:
            return

        def visit_Subscript(self, node: ast.Subscript) -> None:
            if isinstance(node.value, ast.Name) and node.value.id == payload:
                k = _constant_string(node.slice)
                if k:
                    accesses.append((k, node.lineno, node.col_offset + 1))
            self.generic_visit(node)

        def visit_Call(self, node: ast.Call) -> None:
            if (
                isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == payload
                and node.func.attr in ("get", "pop", "setdefault", "has_key")
                and node.args
            ):
                k = _constant_string(node.args[0])
                if k:
                    accesses.append((k, node.lineno, node.col_offset + 1))
            self.generic_visit(node)

    inner = Inner()
    for stmt in func.body:
        inner.visit(stmt)
    return accesses


def _suggest_event_field(bad_field: str, valid_fields: FrozenSet[str]) -> Optional[str]:
    synonyms = {
        "playerId": ("entityId", "id"),
        "entityId": ("playerId", "id"),
        "id": ("entityId", "playerId"),
        "cancel": ("ret",),
        "ret": ("cancel",),
    }
    for cand in synonyms.get(bad_field, ()):
        if cand in valid_fields:
            return cand
    close = difflib.get_close_matches(bad_field, sorted(valid_fields), n=1, cutoff=0.6)
    return close[0] if close else None


@register_detector("python.event_fields", ("python",))
def _detect_event_fields(artifact: Artifact, context: ValidationContext) -> Iterable[ValidationIssue]:
    """数据驱动事件字段校验：直接查 docs/events.json 权威真值表（根治 Issue #15）。"""
    analysis = context.python(artifact)
    tree = analysis.tree
    if tree is None:
        return []
    event_index = context.get_event_index()
    if not event_index:
        return []

    visitor = _EventBindingVisitor()
    visitor.visit(tree)
    side = _infer_side(artifact, analysis.imports)
    issues: List[ValidationIssue] = []

    for ref in visitor.calls:
        side_map = event_index.get(ref.event_name)
        if not side_map:
            if ref.is_engine_event:
                close = difflib.get_close_matches(ref.event_name, sorted(event_index.keys()), n=3, cutoff=0.55)
                sug = f"未在 ModSDK 3.11 官方事件表找到 {ref.event_name}。相近事件：{', '.join(close)}" if close else "请核对官方事件名称"
                issues.append(_issue(
                    artifact,
                    "PY_EVENT_NAME_UNKNOWN",
                    f"官方命名空间下未找到事件 {ref.event_name!r}",
                    "python.event_fields",
                    line=ref.line,
                    severity=SEVERITY_WARNING,
                    suggestion=sug,
                    details={"event": ref.event_name, "candidates": close},
                ))
            continue

        # 按端侧精准选择参数集
        target_side_label = "服务端" if side == "server" else "客户端" if side == "client" else None
        if target_side_label and target_side_label in side_map:
            valid_fields = side_map[target_side_label]
        else:
            merged: Set[str] = set()
            for fs in side_map.values():
                merged.update(fs)
            valid_fields = frozenset(merged)

        if not valid_fields:
            continue

        func = visitor.functions.get((ref.owner_class, ref.callback_name))
        if func is None:
            continue

        for field_name, line, col in _extract_payload_accesses(func):
            if field_name in valid_fields:
                continue
            replacement = _suggest_event_field(field_name, valid_fields)
            sug = f"将 {field_name!r} 改为 {replacement!r}" if replacement else f"合法字段：{', '.join(sorted(valid_fields))}"
            issues.append(_issue(
                artifact,
                "PY_EVENT_FIELD_MISMATCH",
                f"{ref.event_name} 使用不存在的字段 {field_name!r}" + (f"，应为 {replacement!r}" if replacement else ""),
                "python.event_fields",
                line=line,
                column=col,
                suggestion=sug,
                details={"event": ref.event_name, "field": field_name, "replacement": replacement, "valid_fields": sorted(valid_fields)},
            ))
    return issues


@register_detector("python.api_contract", ("python",))
def _detect_api_contract(artifact: Artifact, context: ValidationContext) -> Iterable[ValidationIssue]:
    """数据驱动单端独占 API 误调检测 + 3.11 确定性参数陷阱检测。"""
    analysis = context.python(artifact)
    tree = analysis.tree
    if tree is None:
        return []
    side = _infer_side(artifact, analysis.imports)
    server_only, client_only = context.get_api_sides()

    # 收集当前文件自定义方法，避免误伤同名业务方法
    defined_methods = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    issues: List[ValidationIssue] = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        method_name: Optional[str] = None
        if isinstance(node.func, ast.Attribute):
            method_name = node.func.attr
        elif isinstance(node.func, ast.Name):
            method_name = node.func.id
        if not method_name or method_name in defined_methods:
            continue

        # 1. 跨端独占 API 检测
        if side == "client" and method_name in server_only:
            issues.append(_issue(
                artifact, "PY_API_WRONG_SIDE",
                f"客户端代码中调用了服务端独占 API {method_name}",
                "python.api_contract", line=node.lineno, column=node.col_offset + 1,
                suggestion="通过 NotifyToServer 交由服务端系统执行",
            ))
        elif side == "server" and method_name in client_only:
            issues.append(_issue(
                artifact, "PY_API_WRONG_SIDE",
                f"服务端代码中调用了客户端独占 API {method_name}",
                "python.api_contract", line=node.lineno, column=node.col_offset + 1,
                suggestion="通过 NotifyToClient 交由客户端系统执行",
            ))

        # 2. 3.11 SetClientVisualSmoothing 参数陷阱
        if method_name == "SetClientVisualSmoothing" and len(node.args) >= 2 and isinstance(node.args[1], ast.Dict):
            kv = {
                _constant_string(k): v
                for k, v in zip(node.args[1].keys, node.args[1].values)
                if _constant_string(k) is not None
            }
            rm = _constant_string(kv.get("renderMode"))
            if rm == "commonblock":
                issues.append(_issue(
                    artifact, "PY_API_311_SMOOTHING_CONTRACT",
                    "SetClientVisualSmoothing 禁止显式传 renderMode=\"commonblock\"（CommonBlock 模式必须省略该键）",
                    "python.api_contract", line=node.lineno, column=node.col_offset + 1,
                ))
            sm = _constant_string(kv.get("smoothingMode")) or "linear"
            if sm == "linear" and "bufferDelayMs" in kv:
                issues.append(_issue(
                    artifact, "PY_API_311_SMOOTHING_CONTRACT",
                    "SetClientVisualSmoothing 在 smoothingMode=\"linear\" 下传入 bufferDelayMs 会返回 False",
                    "python.api_contract", line=node.lineno, column=node.col_offset + 1,
                ))

        # 3. 3.11 SetRemoteVisualSync params 字典未知键
        if method_name == "SetRemoteVisualSync" and len(node.args) >= 3 and isinstance(node.args[2], ast.Dict):
            allowed = {"adaptive", "adaptiveStrength"}
            for k in node.args[2].keys:
                ks = _constant_string(k)
                if ks is not None and ks not in allowed:
                    issues.append(_issue(
                        artifact, "PY_API_311_SYNC_PARAMS",
                        f"SetRemoteVisualSync params 包含未知键 {ks!r}（仅允许 adaptive / adaptiveStrength）",
                        "python.api_contract", line=node.lineno, column=node.col_offset + 1,
                    ))

        # 4. 3.11 SetCameraDistanceFixed 退档重置告警
        if method_name == "SetCameraDistanceFixed":
            issues.append(_issue(
                artifact, "PY_API_311_CAMERA_RESET",
                "ModSDK 3.11 起 SetCameraDistanceFixed 在退出/切换存档后会自动重置，需在进档后重新调用",
                "python.api_contract", line=node.lineno, column=node.col_offset + 1,
                severity=SEVERITY_WARNING,
                suggestion="在 OnLocalPlayerStopLoading 中按玩法状态重新调用",
            ))
    return issues


@register_detector("python.high_frequency_print", ("python",))
def _detect_high_frequency_print(artifact: Artifact, context: ValidationContext) -> Iterable[ValidationIssue]:
    tree = context.python(artifact).tree
    if tree is None:
        return []
    issues: List[ValidationIssue] = []

    class V(ast.NodeVisitor):
        def __init__(self) -> None:
            self.hf = 0
            self.loops = 0

        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            norm = re.sub(r"[^a-z0-9]", "", node.name.lower())
            is_hf = any(m in norm for m in ("tick", "frame", "onupdate", "onrender"))
            self.hf += int(is_hf)
            self.generic_visit(node)
            self.hf -= int(is_hf)

        def visit_For(self, node: ast.For) -> None:
            self.loops += 1
            self.generic_visit(node)
            self.loops -= 1

        def visit_While(self, node: ast.While) -> None:
            self.loops += 1
            self.generic_visit(node)
            self.loops -= 1

        def visit_Call(self, node: ast.Call) -> None:
            if isinstance(node.func, ast.Name) and node.func.id == "print" and (self.hf or self.loops):
                issues.append(_issue(
                    artifact, "PY_PRINT_HIGH_FREQUENCY",
                    "高频回调或循环中使用 print，可能造成日志刷屏",
                    "python.high_frequency_print", line=node.lineno, column=node.col_offset + 1,
                    severity=SEVERITY_WARNING,
                ))
            self.generic_visit(node)

    V().visit(tree)
    return issues


# ============================================================================
# JSON 检测器
# ============================================================================

@register_detector("json.parse", ("json",))
def _detect_json_parse(artifact: Artifact, context: ValidationContext) -> Iterable[ValidationIssue]:
    try:
        context.json_value(artifact)
    except json.JSONDecodeError as exc:
        return [_issue(artifact, "JSON_PARSE_ERROR", f"JSON 解析失败：{exc.msg}", "json.parse", exc.lineno, exc.colno)]
    return []


@register_detector("json.duplicate_keys", ("json",))
def _detect_json_duplicate_keys(artifact: Artifact, context: ValidationContext) -> Iterable[ValidationIssue]:
    text = context.text(artifact)
    dups: List[str] = []

    def hook(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
        seen: Set[str] = set()
        out: Dict[str, Any] = {}
        for k, v in pairs:
            if k in seen:
                dups.append(k)
            seen.add(k)
            out[k] = v
        return out

    try:
        json.loads(text, object_pairs_hook=hook)
    except json.JSONDecodeError:
        return []
    return [
        _issue(
            artifact, "JSON_DUPLICATE_KEY",
            f"JSON 对象存在重复键 {k!r}（后写会静默覆盖先写）",
            "json.duplicate_keys", *_json_location(text, k), details={"key": k},
        )
        for k in dups
    ]


def _json_root_type(data: Any, artifact: Artifact) -> str:
    req = (artifact.artifact_type or "auto").lower()
    if req in ("item", "block", "manifest_json", "worldgen_json"):
        return req
    base = _json_basename(artifact)
    if base in ("manifest.json", "pack_manifest.json"):
        return "manifest_json"
    norm = _norm_path(artifact.filename).lower()
    if "/netease_worldgen/" in norm or "/netease_dimension/" in norm or "/worldgen/structures/" in norm:
        return "worldgen_json"
    if isinstance(data, dict):
        if "minecraft:item" in data:
            return "item"
        if "minecraft:block" in data:
            return "block"
    return "json"


@register_detector("json.manifest", ("json",))
def _detect_json_manifest(artifact: Artifact, context: ValidationContext) -> Iterable[ValidationIssue]:
    try:
        data = context.json_value(artifact)
    except json.JSONDecodeError:
        return []
    if _json_root_type(data, artifact) != "manifest_json" or not isinstance(data, dict):
        return []
    text = context.text(artifact)
    issues: List[ValidationIssue] = []
    if _json_basename(artifact) == "pack_manifest.json":
        issues.append(_issue(
            artifact, "JSON_MANIFEST_LEGACY_FILENAME",
            "pack_manifest.json 为旧命名，请统一使用 manifest.json",
            "json.manifest", severity=SEVERITY_WARNING,
        ))
    fv = data.get("format_version")
    if type(fv) is not int or fv != 2:
        issues.append(_issue(
            artifact, "JSON_MANIFEST_FORMAT_VERSION",
            f"manifest.json 必须设置整数 \"format_version\": 2，当前为 {fv!r}",
            "json.manifest", *_json_location(text, "format_version"),
        ))
    header = data.get("header")
    h_uuid: Optional[str] = None
    if not isinstance(header, dict):
        issues.append(_issue(artifact, "JSON_MANIFEST_HEADER_MISSING", "manifest.json 缺少 header 对象", "json.manifest"))
    else:
        raw_hu = header.get("uuid")
        if not _is_valid_uuid_str(raw_hu):
            issues.append(_issue(artifact, "JSON_MANIFEST_UUID_INVALID", f"header.uuid 无效：{raw_hu!r}", "json.manifest", *_json_location(text, "uuid")))
        else:
            h_uuid = raw_hu.lower()
        if not _is_semver_int_list(header.get("version")):
            issues.append(_issue(artifact, "JSON_MANIFEST_VERSION_INVALID", "header.version 必须为三元非负整数数组", "json.manifest", *_json_location(text, "version")))
        if not _is_semver_int_list(header.get("min_engine_version")):
            issues.append(_issue(artifact, "JSON_MANIFEST_MIN_ENGINE_VERSION", "header.min_engine_version 必须为三元非负整数数组", "json.manifest", *_json_location(text, "min_engine_version")))

    modules = data.get("modules")
    seen_uuids = {h_uuid} if h_uuid else set()
    allowed_types = {"data", "resources", "client_data", "script", "skin_pack", "world_template"}
    if not isinstance(modules, list) or not modules:
        issues.append(_issue(artifact, "JSON_MANIFEST_MODULES_MISSING", "manifest.json 必须包含非空 modules 数组", "json.manifest"))
    else:
        for mod in modules:
            if not isinstance(mod, dict):
                issues.append(_issue(artifact, "JSON_MANIFEST_MODULES_MISSING", "modules 元素必须为对象", "json.manifest"))
                continue
            if mod.get("type") not in allowed_types:
                issues.append(_issue(artifact, "JSON_MANIFEST_MODULE_TYPE", f"modules[].type 不受支持：{mod.get('type')!r}", "json.manifest"))
            mu = mod.get("uuid")
            if not _is_valid_uuid_str(mu):
                issues.append(_issue(artifact, "JSON_MANIFEST_UUID_INVALID", f"modules[].uuid 无效：{mu!r}", "json.manifest"))
            elif mu.lower() in seen_uuids:
                issues.append(_issue(artifact, "JSON_MANIFEST_UUID_DUPLICATE", f"UUID 重复：{mu!r}", "json.manifest"))
            else:
                seen_uuids.add(mu.lower())
            if not _is_semver_int_list(mod.get("version")):
                issues.append(_issue(artifact, "JSON_MANIFEST_VERSION_INVALID", "modules[].version 必须为三元非负整数数组", "json.manifest"))

    if "dependencies" in data:
        deps = data.get("dependencies")
        if not isinstance(deps, list):
            issues.append(_issue(artifact, "JSON_MANIFEST_DEPENDENCIES_INVALID", "dependencies 必须为数组", "json.manifest"))
        else:
            for dep in deps:
                if not isinstance(dep, dict):
                    continue
                du = dep.get("uuid")
                if not _is_valid_uuid_str(du):
                    issues.append(_issue(artifact, "JSON_MANIFEST_UUID_INVALID", f"dependencies[].uuid 无效：{du!r}", "json.manifest"))
                elif h_uuid and du.lower() == h_uuid:
                    issues.append(_issue(artifact, "JSON_MANIFEST_SELF_DEPENDENCY", "dependencies[].uuid 不能指向自身 header.uuid", "json.manifest"))
                if not _is_semver_int_list(dep.get("version")):
                    issues.append(_issue(artifact, "JSON_MANIFEST_VERSION_INVALID", "dependencies[].version 必须为三元非负整数数组", "json.manifest"))
    return issues


@register_detector("json.identifier", ("json",))
def _detect_json_identifier(artifact: Artifact, context: ValidationContext) -> Iterable[ValidationIssue]:
    try:
        data = context.json_value(artifact)
    except json.JSONDecodeError:
        return []
    if _json_basename(artifact) == "languages.json":
        if not isinstance(data, list) or not data or any(not isinstance(x, str) or not x.strip() for x in data):
            return [_issue(artifact, "JSON_LANGUAGES_INVALID", "texts/languages.json 必须为非空语言字符串数组", "json.identifier")]
        return []
    if not isinstance(data, dict):
        return [_issue(artifact, "JSON_ROOT_NOT_OBJECT", "JSON 根节点必须是对象", "json.identifier")]

    issues: List[ValidationIssue] = []
    for root_name, root in data.items():
        if not root_name.startswith("minecraft:") or not isinstance(root, dict):
            continue
        desc = root.get("description")
        ident = desc.get("identifier") if isinstance(desc, dict) else None
        if not isinstance(ident, str) or not ident:
            if root_name in ("minecraft:item", "minecraft:block"):
                issues.append(_issue(artifact, "JSON_IDENTIFIER_MISSING", f"{root_name} 缺少 description.identifier", "json.identifier", *_json_location(context.text(artifact), "description")))
        elif not _IDENTIFIER_RE.fullmatch(ident):
            issues.append(_issue(
                artifact, "JSON_IDENTIFIER_INVALID",
                f"identifier 必须是小写 namespace:id：{ident}",
                "json.identifier", *_json_location(context.text(artifact), "identifier", ident),
            ))
    return issues


_UNSUPPORTED_116_ITEM_COMPONENTS: Mapping[str, str] = {
    "minecraft:durability": "请改用 \"minecraft:max_damage\"",
    "minecraft:damage": "请改用 \"netease:weapon.attack_damage\"",
    "minecraft:digger": "请改用 \"netease:weapon\"",
    "minecraft:weapon": "请改用 \"netease:weapon\"",
    "minecraft:armor": "请改用 \"netease:armor\"",
    "minecraft:wearable": "请改用 \"netease:armor\" + attachables",
    "minecraft:enchantable": "请改用 \"netease:weapon.enchantment\" 或 \"netease:armor.enchantment\"",
    "minecraft:repairable": "请改用 \"netease:weapon.level\"",
    "minecraft:shooter": "请改用 custom_item_type: \"ranged_weapon\" + use_duration",
    "minecraft:throwable": "请改用 custom_item_type: \"projectile_item\" + netease:projectile",
    "minecraft:cooldown": "请改用 \"netease:cooldown\"",
    "minecraft:fuel": "请改用 \"netease:fuel\"",
}
_CLIENT_ITEM_COMPS = frozenset({"minecraft:icon", "minecraft:use_animation", "minecraft:hover_text_color", "netease:frame_animation", "netease:frame_anim_in_scene"})
_SERVER_ITEM_COMPS = frozenset({"minecraft:max_stack_size", "minecraft:max_damage", "minecraft:hand_equipped", "minecraft:stacked_by_data", "minecraft:food", "minecraft:seed", "minecraft:use_duration", "netease:weapon", "netease:armor", "netease:projectile", "netease:cooldown", "netease:fuel", "netease:egg", "netease:bucket", "netease:shield"})


@register_detector("json.item_format", ("json",))
def _detect_item_format(artifact: Artifact, context: ValidationContext) -> Iterable[ValidationIssue]:
    """物品分轨校验：严格守护传统 1.10 netease_items_*，同时兼容 3.11 CompoundItem。"""
    try:
        data = context.json_value(artifact)
    except json.JSONDecodeError:
        return []
    if _json_root_type(data, artifact) != "item" or not isinstance(data, dict):
        return []
    item_obj = data.get("minecraft:item")
    if not isinstance(item_obj, dict):
        return []

    text = context.text(artifact)
    version = data.get("format_version")
    vt = _parse_version_tuple(version)
    norm = _norm_path(artifact.filename).lower()
    is_legacy_netease_dir = "/netease_items_beh/" in norm or "/netease_items_res/" in norm
    is_resource = artifact.side.lower() == "client" or "/netease_items_res/" in norm
    is_behavior = artifact.side.lower() == "server" or "/netease_items_beh/" in norm

    # 3.11 起 CompoundItem（国际版组件化物品，非 netease_items_* 目录且 format_version >= 1.16.100）
    if not is_legacy_netease_dir and vt is not None and vt >= (1, 16, 100):
        return [
            _issue(
                artifact,
                "JSON_ITEM_COMPOUND_ITEM_NOTICE",
                f"检测到高版本组件化物品 (CompoundItem, format_version={version})：3.11 起可注册进中国版自定义分页/分组，请实机核验组件行为",
                "json.item_format",
                severity=SEVERITY_INFO,
            )
        ]

    issues: List[ValidationIssue] = []
    if version != "1.10":
        issues.append(_issue(
            artifact, "JSON_ITEM_FORMAT_VERSION",
            f"传统网易物品 JSON 必须使用 format_version \"1.10\"，当前为 {version!r}",
            "json.item_format", *_json_location(text, "format_version"),
        ))
        return issues

    desc = item_obj.get("description") if isinstance(item_obj.get("description"), dict) else {}
    comps = item_obj.get("components")
    if not isinstance(comps, dict):
        return issues

    for comp_key, hint in _UNSUPPORTED_116_ITEM_COMPONENTS.items():
        if comp_key in comps:
            issues.append(_issue(
                artifact, "JSON_ITEM_UNSUPPORTED_COMPONENT",
                f"网易 1.10 物品不支持 {comp_key}",
                "json.item_format", *_json_location(text, comp_key), suggestion=hint,
            ))
    if "minecraft:max_damage" in comps and comps.get("minecraft:stacked_by_data") is True:
        issues.append(_issue(
            artifact, "JSON_ITEM_DAMAGE_STACKED_CONFLICT",
            "禁止 minecraft:max_damage 与 minecraft:stacked_by_data 并存",
            "json.item_format", *_json_location(text, "minecraft:stacked_by_data"),
        ))
    if is_behavior or (not is_resource and bool(_SERVER_ITEM_COMPS.intersection(comps))):
        for cc in sorted(_CLIENT_ITEM_COMPS.intersection(comps)):
            issues.append(_issue(
                artifact, "JSON_ITEM_CLIENT_COMPONENT_IN_BEHAVIOR",
                f"{cc} 为资源包专用组件，不能写入行为包物品",
                "json.item_format", *_json_location(text, cc),
            ))
    if is_resource:
        for sc in sorted(_SERVER_ITEM_COMPS.intersection(comps)):
            issues.append(_issue(
                artifact, "JSON_ITEM_SERVER_COMPONENT_IN_RESOURCE",
                f"{sc} 为行为包组件，不能写入资源包物品",
                "json.item_format", *_json_location(text, sc),
            ))
    if "minecraft:use_duration" in comps:
        dv = comps["minecraft:use_duration"]
        if not _is_strict_int(dv) or dv <= 0:
            issues.append(_issue(
                artifact, "JSON_ITEM_USE_DURATION_TICKS",
                f"1.10 minecraft:use_duration 须为正整数 tick，当前为 {dv!r}",
                "json.item_format", *_json_location(text, "minecraft:use_duration"),
            ))
    if "netease:weapon" in comps:
        w = comps["netease:weapon"]
        if desc.get("custom_item_type") != "weapon":
            issues.append(_issue(artifact, "JSON_ITEM_WEAPON_CONTRACT", "使用 netease:weapon 须声明 custom_item_type: \"weapon\"", "json.item_format"))
        if not isinstance(w, dict) or w.get("type") not in {"sword", "pickaxe", "hatchet", "shovel", "hoe"}:
            issues.append(_issue(artifact, "JSON_ITEM_WEAPON_CONTRACT", f"netease:weapon.type 无效（斧头须为 hatchet）：{w.get('type') if isinstance(w, dict) else None!r}", "json.item_format"))
    if "netease:armor" in comps:
        a = comps["netease:armor"]
        if desc.get("custom_item_type") != "armor":
            issues.append(_issue(artifact, "JSON_ITEM_ARMOR_CONTRACT", "使用 netease:armor 须声明 custom_item_type: \"armor\"", "json.item_format"))
        if not isinstance(a, dict) or not _is_strict_int(a.get("armor_slot")) or a.get("armor_slot") not in {0, 1, 2, 3}:
            issues.append(_issue(artifact, "JSON_ITEM_ARMOR_CONTRACT", "netease:armor.armor_slot 须为 0/1/2/3", "json.item_format"))
    return issues


@register_detector("json.biome_namespace", ("json",))
def _detect_biome_namespace(artifact: Artifact, context: ValidationContext) -> Iterable[ValidationIssue]:
    if _version_tuple(artifact.target_version) < (3, 9):
        return []
    try:
        data = context.json_value(artifact)
    except json.JSONDecodeError:
        return []
    issues: List[ValidationIssue] = []

    def walk(val: Any) -> None:
        if isinstance(val, dict):
            for k, v in val.items():
                if k == "biome_type" and not (isinstance(v, str) and _IDENTIFIER_RE.fullmatch(v)):
                    issues.append(_issue(artifact, "JSON_BIOME_TYPE_NAMESPACE", f"biome_type 必须带命名空间：{v!r}", "json.biome_namespace"))
                walk(v)
        elif isinstance(val, list):
            for item in val:
                walk(item)

    walk(data)
    return issues


@register_detector("json.block_profile", ("json",))
def _detect_block_profile(artifact: Artifact, context: ValidationContext) -> Iterable[ValidationIssue]:
    try:
        data = context.json_value(artifact)
    except json.JSONDecodeError:
        return []
    if _json_root_type(data, artifact) != "block" or not isinstance(data, dict):
        return []
    text = context.text(artifact)
    fv = data.get("format_version")
    vt = _parse_version_tuple(fv)
    block = data.get("minecraft:block")
    comps = block.get("components") if isinstance(block, dict) else None
    if not isinstance(comps, dict):
        return []

    legacy_shapes = {
        "minecraft:destroy_time": "value",
        "minecraft:explosion_resistance": "value",
        "minecraft:block_light_emission": "emission",
        "minecraft:block_light_absorption": "value",
    }
    modern_comps = ("minecraft:destructible_by_mining", "minecraft:destructible_by_explosion", "minecraft:light_emission", "minecraft:light_dampening")

    issues: List[ValidationIssue] = []
    if fv == "1.10.0":
        for ck, vk in legacy_shapes.items():
            if ck in comps:
                v = comps[ck]
                if not isinstance(v, dict) or not _is_number(v.get(vk)):
                    issues.append(_issue(artifact, "JSON_BLOCK_COMPONENT_SHAPE_CONFLICT", f"{ck} 在 1.10.0 须为含数值 {vk} 的对象", "json.block_profile", *_json_location(text, ck)))
                elif ck == "minecraft:block_light_emission" and not (0.0 <= float(v[vk]) <= 1.0):
                    issues.append(_issue(artifact, "JSON_BLOCK_LIGHT_EMISSION_RANGE", f"1.10.0 block_light_emission.emission 须在 [0.0, 1.0]，当前 {v[vk]!r}", "json.block_profile", *_json_location(text, ck)))
        for mc in modern_comps:
            if mc in comps:
                issues.append(_issue(artifact, "JSON_BLOCK_COMPONENT_SHAPE_CONFLICT", f"{mc} 不能用于 1.10.0 方块", "json.block_profile", *_json_location(text, mc)))
    elif fv == "1.16.0":
        for ck in legacy_shapes:
            if ck in comps:
                v = comps[ck]
                if not _is_number(v):
                    issues.append(_issue(artifact, "JSON_BLOCK_COMPONENT_SHAPE_CONFLICT", f"{ck} 在 1.16.0 须为数值", "json.block_profile", *_json_location(text, ck)))
                elif ck == "minecraft:block_light_emission" and not (0.0 <= float(v) <= 1.0):
                    issues.append(_issue(artifact, "JSON_BLOCK_LIGHT_EMISSION_RANGE", f"1.16.0 block_light_emission 须在 [0.0, 1.0]，当前 {v!r}", "json.block_profile", *_json_location(text, ck)))
        for mc in modern_comps:
            if mc in comps:
                issues.append(_issue(artifact, "JSON_BLOCK_COMPONENT_SHAPE_CONFLICT", f"{mc} 不能用于 1.16.0 方块", "json.block_profile", *_json_location(text, mc)))
    elif vt is not None and vt >= (1, 19, 20):
        for ck in legacy_shapes:
            if ck in comps:
                issues.append(_issue(artifact, "JSON_BLOCK_COMPONENT_SHAPE_CONFLICT", f"{ck} 为旧版组件，不能用于 {fv} 现代方块", "json.block_profile", *_json_location(text, ck)))
        for sk in ("minecraft:light_emission", "minecraft:light_dampening"):
            if sk in comps and not _is_number(comps[sk]):
                issues.append(_issue(artifact, "JSON_BLOCK_COMPONENT_SHAPE_CONFLICT", f"{sk} 须为数值", "json.block_profile", *_json_location(text, sk)))
    return issues


@register_detector("json.connected_texture", ("json",))
def _detect_connected_texture(artifact: Artifact, context: ValidationContext) -> Iterable[ValidationIssue]:
    """3.11 netease:connected_texture 单文件契约校验。"""
    try:
        data = context.json_value(artifact)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, dict) or "minecraft:block" not in data:
        return []
    block = data.get("minecraft:block")
    comps = block.get("components") if isinstance(block, dict) else None
    if not isinstance(comps, dict) or "netease:connected_texture" not in comps:
        return []

    issues: List[ValidationIssue] = []
    vt = _parse_version_tuple(data.get("format_version"))
    if vt is None or vt < (1, 21, 130):
        issues.append(_issue(
            artifact, "JSON_CT_FORMAT_VERSION",
            f"netease:connected_texture 要求方块 format_version >= 1.21.130，当前为 {data.get('format_version')!r}",
            "json.connected_texture",
        ))
    if "minecraft:geometry" not in comps:
        issues.append(_issue(
            artifact, "JSON_CT_MISSING_GEOMETRY",
            "netease:connected_texture 必须同时配置 minecraft:geometry（仅 unit_cube 不生效）",
            "json.connected_texture",
        ))
    if "minecraft:material_instances" not in comps:
        issues.append(_issue(
            artifact, "JSON_CT_MISSING_MATERIAL_INSTANCES",
            "netease:connected_texture 必须同时配置 minecraft:material_instances",
            "json.connected_texture",
        ))

    ct = comps.get("netease:connected_texture")
    if not isinstance(ct, dict):
        issues.append(_issue(artifact, "JSON_CT_INVALID_SHAPE", "netease:connected_texture 必须是对象", "json.connected_texture"))
        return issues

    has_short = "material_instances" in ct or "connects_to" in ct
    has_rules = "rules" in ct
    if has_short and has_rules:
        issues.append(_issue(
            artifact, "JSON_CT_MODE_CONFLICT",
            "netease:connected_texture 的简写模式 (material_instances/connects_to) 与规则模式 (rules) 严禁混用",
            "json.connected_texture",
        ))
    elif not has_short and not has_rules:
        issues.append(_issue(
            artifact, "JSON_CT_MODE_MISSING",
            "netease:connected_texture 必须配置 material_instances 或 rules 之一",
            "json.connected_texture",
        ))

    if isinstance(ct.get("material_instances"), dict) and len(ct["material_instances"]) > 32:
        issues.append(_issue(artifact, "JSON_CT_LIMIT_EXCEEDED", "material_instances 最多 32 项", "json.connected_texture"))
    if isinstance(ct.get("connects_to"), list) and len(ct["connects_to"]) > 16:
        issues.append(_issue(artifact, "JSON_CT_LIMIT_EXCEEDED", "顶层 connects_to 最多 16 项", "json.connected_texture"))

    if "connection_states" in ct:
        cs = ct["connection_states"]
        if not isinstance(cs, dict) or set(cs.keys()) != _DIRECTION_FACES:
            issues.append(_issue(
                artifact, "JSON_CT_CONNECTION_STATES",
                "connection_states 必须恰好包含 down/up/north/south/west/east 六个键",
                "json.connected_texture",
            ))

    if isinstance(ct.get("rules"), list):
        if len(ct["rules"]) > 32:
            issues.append(_issue(artifact, "JSON_CT_LIMIT_EXCEEDED", "rules 最多 32 条", "json.connected_texture"))
        for r in ct["rules"]:
            if not isinstance(r, dict):
                continue
            if not isinstance(r.get("sheet"), str) or not r["sheet"].strip():
                issues.append(_issue(artifact, "JSON_CT_RULE_SHEET_MISSING", "rules 条目缺少必填字符串字段 sheet", "json.connected_texture"))
            on = r.get("on")
            if isinstance(on, dict):
                if isinstance(on.get("instances"), list) and len(on["instances"]) > 16:
                    issues.append(_issue(artifact, "JSON_CT_LIMIT_EXCEEDED", "rules.on.instances 最多 16 项", "json.connected_texture"))
                for fkey in ("faces", "world_faces"):
                    if isinstance(on.get(fkey), list):
                        bad = [f for f in on[fkey] if f not in _DIRECTION_FACES]
                        if bad:
                            issues.append(_issue(artifact, "JSON_CT_INVALID_FACE", f"rules.on.{fkey} 包含非法朝向：{bad}", "json.connected_texture"))
            for c_item in r.get("connects_to", []) if isinstance(r.get("connects_to"), list) else []:
                if isinstance(c_item, dict):
                    if c_item.get("at") is not None and c_item["at"] not in ("neighbour", "in_front"):
                        issues.append(_issue(artifact, "JSON_CT_INVALID_AT", f"connects_to.at 仅支持 neighbour/in_front，当前 {c_item['at']!r}", "json.connected_texture"))
                    if isinstance(c_item.get("states"), dict) and len(c_item["states"]) > 16:
                        issues.append(_issue(artifact, "JSON_CT_LIMIT_EXCEEDED", "connects_to.states 最多 16 项", "json.connected_texture"))
                    if isinstance(c_item.get("agree_on"), list) and len(c_item["agree_on"]) > 16:
                        issues.append(_issue(artifact, "JSON_CT_LIMIT_EXCEEDED", "connects_to.agree_on 最多 16 项", "json.connected_texture"))
    return issues


def _walk_density_node(node: Any, artifact: Artifact, issues: List[ValidationIssue]) -> None:
    if not isinstance(node, dict):
        return
    ntype = node.get("type")
    if ntype == "multiply":
        issues.append(_issue(
            artifact, "JSON_WG_DENSITY_OP_TYPO",
            "密度函数乘法算子为 \"mul\" 而非 \"multiply\"",
            "json.worldgen", suggestion='将 "type": "multiply" 改为 "type": "mul"',
        ))
    elif ntype == "div":
        r = node.get("right")
        if _is_number(r) and float(r) == 0.0:
            issues.append(_issue(
                artifact, "JSON_WG_DIV_BY_ZERO",
                "密度函数 div 存在常量除零（引擎不做除零保护，会产生 inf/NaN）",
                "json.worldgen",
            ))
    elif ntype == "pow":
        left, right = node.get("left"), node.get("right")
        if _is_number(left) and float(left) < 0 and _is_number(right) and float(right) != int(right):
            issues.append(_issue(
                artifact, "JSON_WG_POW_NAN",
                "密度函数 pow 负底数配非整数指数会产生 NaN",
                "json.worldgen",
            ))
    for v in node.values():
        if isinstance(v, dict):
            _walk_density_node(v, artifact, issues)
        elif isinstance(v, list):
            for item in v:
                _walk_density_node(item, artifact, issues)


@register_detector("json.worldgen", ("json",))
def _detect_worldgen(artifact: Artifact, context: ValidationContext) -> Iterable[ValidationIssue]:
    """3.11 数据驱动世界生成（netease_dimension / netease_worldgen / worldgen/structures）校验。"""
    try:
        data = context.json_value(artifact)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, dict):
        return []

    norm = _norm_path(artifact.filename).lower()
    base = _json_basename(artifact)
    issues: List[ValidationIssue] = []

    # 1. netease_dimension/dm<N>.json
    if "/netease_dimension/" in norm or "netease:dimension_info" in data:
        if base.startswith("dm") and base.endswith(".json"):
            num_part = base[2:-5]
            if not num_part.isdigit():
                issues.append(_issue(artifact, "JSON_WG_DIM_FILENAME", f"维度文件名无效：{base}（须为 dm<整数>.json）", "json.worldgen"))
            elif len(num_part) > 1 and num_part.startswith("0"):
                issues.append(_issue(artifact, "JSON_WG_DIM_LEADING_ZERO", f"维度文件名禁止前导零：{base}", "json.worldgen"))
            else:
                dim_id = int(num_part)
                if dim_id <= 2 or 3 <= dim_id <= 20:
                    issues.append(_issue(
                        artifact, "JSON_WG_DIM_ID_RESERVED",
                        f"维度编号 dm{dim_id} 不可用或为网易预留号（新建自定义维度须 >= dm21）",
                        "json.worldgen",
                    ))
        dim_info = data.get("netease:dimension_info")
        comps = dim_info.get("components") if isinstance(dim_info, dict) else None
        if not isinstance(comps, dict):
            issues.append(_issue(artifact, "JSON_WG_DIM_MISSING_COMPONENTS", "netease:dimension_info 缺少 components 对象", "json.worldgen"))
            return issues
        dtype = comps.get("netease:dimension_type")
        if dtype is not None and dtype not in VALID_DIMENSION_TYPES:
            issues.append(_issue(
                artifact, "JSON_WG_DIM_TYPE_INVALID",
                f"netease:dimension_type 无效：{dtype!r}（仅支持 minecraft:overworld/nether/the_end）",
                "json.worldgen",
            ))
        gen = comps.get("netease:generator")
        gen_type = gen.get("type") if isinstance(gen, dict) else None
        if gen is not None:
            if not isinstance(gen, dict) or gen_type not in VALID_GENERATOR_TYPES:
                issues.append(_issue(artifact, "JSON_WG_GENERATOR_TYPE_INVALID", f"netease:generator.type 无效：{gen_type!r}", "json.worldgen"))
            elif gen_type == "data_driven" and not gen.get("terrain_settings"):
                issues.append(_issue(artifact, "JSON_WG_TERRAIN_SETTINGS_MISSING", "data_driven 生成器必须指定 terrain_settings", "json.worldgen"))
        if "netease:height" in comps:
            if gen_type != "data_driven":
                issues.append(_issue(artifact, "JSON_WG_HEIGHT_REQUIRES_DATA_DRIVEN", "netease:height 仅可用于 netease:generator.type = \"data_driven\"", "json.worldgen"))
            h = comps["netease:height"]
            if not isinstance(h, dict):
                issues.append(_issue(artifact, "JSON_WG_HEIGHT_INVALID", "netease:height 必须是含 min/max 整数的对象", "json.worldgen"))
            else:
                hmin, hmax = h.get("min"), h.get("max")
                if not (_is_strict_int(hmin) and _is_strict_int(hmax)):
                    issues.append(_issue(artifact, "JSON_WG_HEIGHT_INVALID", "netease:height.min/max 必须为严格整数（禁浮点数）", "json.worldgen"))
                elif not (-512 <= hmin <= 512 and -512 <= hmax <= 512):
                    issues.append(_issue(artifact, "JSON_WG_HEIGHT_INVALID", f"netease:height 须在 [-512, 512] 范围内，当前 ({hmin}, {hmax})", "json.worldgen"))
                elif hmin % 16 != 0 or hmax % 16 != 0:
                    issues.append(_issue(artifact, "JSON_WG_HEIGHT_INVALID", f"netease:height.min/max 必须为 16 的整数倍，当前 ({hmin}, {hmax})", "json.worldgen"))
                elif hmax <= hmin:
                    issues.append(_issue(artifact, "JSON_WG_HEIGHT_INVALID", f"netease:height 必须满足 max > min，当前 ({hmin}, {hmax})", "json.worldgen"))

    # 2. netease_worldgen/<plural>/*.json 目录复数 ↔ 根键单数
    if "/netease_worldgen/" in norm:
        after = norm.split("/netease_worldgen/", 1)[1]
        subdir = after.split("/", 1)[0] if "/" in after else ""
        expected_root = WORLDGEN_DIR_TO_ROOT_KEY.get(subdir)
        if expected_root and expected_root not in data:
            issues.append(_issue(
                artifact, "JSON_WG_ROOT_KEY_MISMATCH",
                f"netease_worldgen/{subdir}/ 下文件根键必须为 {expected_root!r}（否则引擎静默跳过）",
                "json.worldgen",
            ))

    # 3. 密度表达式 AST 静态扫描
    for rk in ("netease:terrain_settings", "netease:density_function"):
        if rk in data and isinstance(data[rk], dict):
            _walk_density_node(data[rk], artifact, issues)

    # 4. biome_sources 校验
    if "netease:biome_source" in data and isinstance(data["netease:biome_source"], dict):
        bs = data["netease:biome_source"]
        src = (bs.get("placement") or {}).get("source") if isinstance(bs.get("placement"), dict) else None
        if isinstance(src, dict):
            st = src.get("type")
            if st not in VALID_BIOME_SOURCE_TYPES:
                issues.append(_issue(
                    artifact, "JSON_WG_BIOME_SOURCE_TYPE",
                    f"placement.source.type 无效：{st!r}（允许：{', '.join(sorted(VALID_BIOME_SOURCE_TYPES))}）",
                    "json.worldgen",
                ))
            bname = src.get("biome")
            if isinstance(bname, str) and not _IDENTIFIER_RE.fullmatch(bname):
                issues.append(_issue(artifact, "JSON_WG_BIOME_NAMESPACE", f"群系名必须带命名空间：{bname!r}", "json.worldgen"))
            for item in src.get("biomes", []) if isinstance(src.get("biomes"), list) else []:
                bi = item if isinstance(item, str) else item.get("biome") if isinstance(item, dict) else None
                if isinstance(bi, str) and not _IDENTIFIER_RE.fullmatch(bi):
                    issues.append(_issue(artifact, "JSON_WG_BIOME_NAMESPACE", f"群系名必须带命名空间：{bi!r}", "json.worldgen"))

    # 5. Jigsaw 结构地形适配
    if "minecraft:jigsaw" in data and isinstance(data["minecraft:jigsaw"], dict):
        jg = data["minecraft:jigsaw"]
        ta = jg.get("terrain_adaptation")
        if ta is not None and ta not in VALID_TERRAIN_ADAPTATIONS:
            issues.append(_issue(artifact, "JSON_WG_TERRAIN_ADAPTATION", f"terrain_adaptation 无效：{ta!r}", "json.worldgen"))
        sh = jg.get("start_height")
        if isinstance(sh, dict) and "relative_to_sea_level" in sh:
            issues.append(_issue(
                artifact, "JSON_WG_START_HEIGHT_KEY",
                "Jigsaw start_height 相对海平面键应为 \"from_sea\"（而非 \"relative_to_sea_level\"）",
                "json.worldgen",
            ))
        if not jg.get("biome_filters"):
            issues.append(_issue(
                artifact, "JSON_WG_JIGSAW_NO_BIOME_FILTER",
                "Jigsaw 结构未配置 biome_filters，可能串入原版维度所有群系",
                "json.worldgen", severity=SEVERITY_WARNING,
            ))
    return issues


# ============================================================================
# 跨文件工程图联检（WorldGen 引用图/beardifier、连接纹理跨包、双包 Manifest）
# ============================================================================

def _collect_str_refs(obj: Any, out: Set[str]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("terrain_settings", "biome_source", "noise", "palette", "default_palette") and isinstance(v, str):
                out.add(v)
            elif k == "carvers" and isinstance(v, list):
                for c in v:
                    if isinstance(c, str):
                        out.add(c)
            else:
                _collect_str_refs(v, out)
    elif isinstance(obj, list):
        for item in obj:
            _collect_str_refs(item, out)


def _contains_beardifier(obj: Any) -> bool:
    if isinstance(obj, dict):
        if obj.get("type") == "beardifier":
            return True
        return any(_contains_beardifier(v) for v in obj.values())
    if isinstance(obj, list):
        return any(_contains_beardifier(i) for i in obj)
    return False


def _validate_cross_file_graph(artifacts: Sequence[Artifact], context: ValidationContext) -> List[ValidationIssue]:
    parsed: List[Tuple[Artifact, Any]] = []
    for a in artifacts:
        if a.kind != "json":
            continue
        try:
            parsed.append((a, context.json_value(a)))
        except json.JSONDecodeError:
            continue
    if len(parsed) < 2:
        return []

    issues: List[ValidationIssue] = []

    # 1. 双包 manifest.json UUID 互绑联检
    manifests_data: List[Tuple[Artifact, Dict[str, Any]]] = []
    manifests_res: List[Tuple[Artifact, Dict[str, Any]]] = []
    for a, data in parsed:
        if not isinstance(data, dict) or _json_basename(a) != "manifest.json":
            continue
        mtypes = {m.get("type") for m in data.get("modules", []) if isinstance(m, dict)}
        if "data" in mtypes:
            manifests_data.append((a, data))
        if "resources" in mtypes:
            manifests_res.append((a, data))
    if manifests_data and manifests_res:
        res_uuids = {
            (d.get("header") or {}).get("uuid", "").lower()
            for _, d in manifests_res
            if isinstance(d.get("header"), dict)
        }
        for ba, bd in manifests_data:
            deps = bd.get("dependencies")
            if not isinstance(deps, list) or not any(
                isinstance(dp, dict) and str(dp.get("uuid", "")).lower() in res_uuids for dp in deps
            ):
                issues.append(_issue(
                    ba, "PROJ_MANIFEST_DEPENDENCY_MISSING",
                    "行为包 manifest.json 的 dependencies 未绑定配套资源包 header.uuid",
                    "project.cross_file_graph", severity=SEVERITY_WARNING,
                ))

    # 2. 连接纹理跨包 terrain_texture.json 联检
    terrain_tex_data: Optional[Dict[str, Any]] = None
    for a, data in parsed:
        if isinstance(data, dict) and _json_basename(a) == "terrain_texture.json":
            terrain_tex_data = data.get("texture_data") if isinstance(data.get("texture_data"), dict) else None
            break
    if terrain_tex_data is not None:
        # 校验声明了 ct_layout 的变体 × 格位数 <= 256
        for tkey, tval in terrain_tex_data.items():
            if not isinstance(tval, dict) or "netease:ct_layout" not in tval:
                continue
            layout = tval["netease:ct_layout"]
            if layout not in CT_LAYOUT_CELL_COUNT:
                issues.append(_issue(
                    Artifact("", "terrain_texture.json", "resource_json"),
                    "PROJ_CT_LAYOUT_INVALID",
                    f"terrain_texture.json 中 {tkey!r} 的 netease:ct_layout 无效：{layout!r}",
                    "project.cross_file_graph",
                ))
                continue
            tex = tval.get("textures")
            var_count = len(tex["variations"]) if isinstance(tex, dict) and isinstance(tex.get("variations"), list) else 1
            if var_count * CT_LAYOUT_CELL_COUNT[layout] > 256:
                issues.append(_issue(
                    Artifact("", "terrain_texture.json", "resource_json"),
                    "PROJ_CT_VARIATION_BUDGET",
                    f"terrain_texture.json 中 {tkey!r} 变体数({var_count}) × 格位({CT_LAYOUT_CELL_COUNT[layout]}) 超过 256 上限",
                    "project.cross_file_graph",
                    severity=SEVERITY_WARNING,
                ))
        for a, data in parsed:
            if not isinstance(data, dict) or "minecraft:block" not in data:
                continue
            comps = (data["minecraft:block"].get("components") if isinstance(data["minecraft:block"], dict) else None) or {}
            ct = comps.get("netease:connected_texture")
            if not isinstance(ct, dict):
                continue
            sheets: Set[str] = set()
            if isinstance(ct.get("material_instances"), dict):
                for v in ct["material_instances"].values():
                    if isinstance(v, str):
                        sheets.add(v)
                    elif isinstance(v, dict) and isinstance(v.get("sheet"), str):
                        sheets.add(v["sheet"])
            for r in ct.get("rules", []) if isinstance(ct.get("rules"), list) else []:
                if isinstance(r, dict) and isinstance(r.get("sheet"), str):
                    sheets.add(r["sheet"])
            for s in sorted(sheets):
                entry = terrain_tex_data.get(s)
                if not isinstance(entry, dict) or "netease:ct_layout" not in entry:
                    issues.append(_issue(
                        a, "PROJ_CT_SHEET_UNDECLARED",
                        f"连接纹理引用的贴图 {s!r} 未在 terrain_texture.json 中声明 netease:ct_layout",
                        "project.cross_file_graph",
                    ))

    # 3. WorldGen 跨文件符号表、悬空引用、循环引用与 beardifier 联检
    wg_defs: Dict[str, Tuple[Artifact, Dict[str, Any]]] = {}
    wg_edges: Dict[str, Set[str]] = {}
    local_namespaces: Set[str] = set()
    jigsaw_needs_beardifier: List[Artifact] = []
    terrains: List[Tuple[Artifact, Dict[str, Any]]] = []

    for a, data in parsed:
        if not isinstance(data, dict):
            continue
        if "minecraft:jigsaw" in data and isinstance(data["minecraft:jigsaw"], dict):
            ta = data["minecraft:jigsaw"].get("terrain_adaptation")
            if ta and ta != "none":
                jigsaw_needs_beardifier.append(a)
        for rk in WORLDGEN_DIR_TO_ROOT_KEY.values():
            if rk in data and isinstance(data[rk], dict):
                body = data[rk]
                ident = (body.get("description") or {}).get("identifier") if isinstance(body.get("description"), dict) else None
                if isinstance(ident, str) and ":" in ident:
                    wg_defs[ident] = (a, body)
                    local_namespaces.add(ident.split(":", 1)[0])
                    refs: Set[str] = set()
                    _collect_str_refs(body, refs)
                    # 允许文档内 inline_noises / functions 局部名
                    local_names = set((body.get("inline_noises") or {}).keys()) | set((body.get("functions") or {}).keys())
                    wg_edges[ident] = {r for r in refs if r not in local_names}
                if rk == "netease:terrain_settings":
                    terrains.append((a, body))
        if "netease:dimension_info" in data and isinstance(data["netease:dimension_info"], dict):
            gen = ((data["netease:dimension_info"].get("components") or {}).get("netease:generator"))
            if isinstance(gen, dict) and gen.get("type") == "data_driven":
                for key in ("terrain_settings", "biome_source"):
                    ref = gen.get(key)
                    if isinstance(ref, str) and wg_defs and ref not in wg_defs:
                        issues.append(_issue(
                            a, "PROJ_WG_DANGLING_REF",
                            f"维度引用了当前包内未定义的 {key}: {ref!r}",
                            "project.cross_file_graph",
                        ))

    # 悬空引用检查（仅对本包已定义的命名空间）
    for src_id, refs in wg_edges.items():
        src_art, _ = wg_defs[src_id]
        for ref in sorted(refs):
            if ":" in ref and ref.split(":", 1)[0] in local_namespaces and ref not in wg_defs:
                issues.append(_issue(
                    src_art, "PROJ_WG_DANGLING_REF",
                    f"{src_id!r} 引用了不存在的同命名空间配置 {ref!r}",
                    "project.cross_file_graph",
                ))

    # DFS 循环引用检测
    visiting: Set[str] = set()
    visited: Set[str] = set()

    def dfs(node: str) -> None:
        if node in visited:
            return
        if node in visiting:
            art, _ = wg_defs[node]
            issues.append(_issue(
                art, "PROJ_WG_CYCLE",
                f"世界生成配置存在循环引用：{node!r}",
                "project.cross_file_graph",
            ))
            return
        visiting.add(node)
        for nxt in wg_edges.get(node, ()):
            if nxt in wg_defs:
                dfs(nxt)
        visiting.remove(node)
        visited.add(node)

    for def_id in list(wg_defs):
        dfs(def_id)

    # Jigsaw terrain_adaptation 需要 beardifier
    if jigsaw_needs_beardifier and terrains:
        has_beardifier = any(_contains_beardifier(body.get("router", {}).get("final_density")) for _, body in terrains)
        if not has_beardifier:
            for ja in jigsaw_needs_beardifier:
                issues.append(_issue(
                    ja, "PROJ_WG_MISSING_BEARDIFIER",
                    "Jigsaw 结构启用了 terrain_adaptation，但 terrain_settings.router.final_density 未包含 {\"type\": \"beardifier\"}",
                    "project.cross_file_graph",
                    severity=SEVERITY_WARNING,
                ))

    return issues


# ============================================================================
# 公共校验入口
# ============================================================================

def validate_artifact(
    artifact: Artifact,
    whitelist: Optional[Iterable[str]] = None,
    event_index: Optional[Mapping[str, Mapping[str, FrozenSet[str]]]] = None,
    api_sides: Optional[Tuple[FrozenSet[str], FrozenSet[str]]] = None,
) -> ValidationReport:
    if not isinstance(artifact.content, (str, bytes)):
        return ValidationReport(
            (artifact,),
            (_issue(artifact, "ARTIFACT_CONTENT_TYPE", "生成物内容必须为 str 或 UTF-8 bytes", "pipeline.input"),),
        )
    effective_wl = DEFAULT_IMPORT_WHITELIST if whitelist is None else frozenset(whitelist)
    ctx = ValidationContext(whitelist=effective_wl, event_index=event_index, api_sides=api_sides)
    try:
        if isinstance(artifact.content, str):
            artifact.content.encode("utf-8")
        ctx.text(artifact)
    except (UnicodeDecodeError, UnicodeEncodeError) as exc:
        return ValidationReport((artifact,), (_issue(artifact, "ARTIFACT_NOT_UTF8", f"非有效 UTF-8：{exc}", "pipeline.encoding"),))

    issues: List[ValidationIssue] = []
    for spec in DETECTOR_REGISTRY.values():
        if artifact.kind not in spec.artifact_types and "*" not in spec.artifact_types:
            continue
        issues.extend(spec.detector(artifact, ctx))

    unique: Dict[Tuple[str, str, int, int, str], ValidationIssue] = OrderedDict()
    for i in issues:
        unique.setdefault((i.filename, i.code, i.line, i.column, i.message), i)
    return ValidationReport((artifact,), tuple(unique.values()))


def validate_artifacts(
    artifacts: Iterable[Artifact],
    whitelist: Optional[Iterable[str]] = None,
    event_index: Optional[Mapping[str, Mapping[str, FrozenSet[str]]]] = None,
    api_sides: Optional[Tuple[FrozenSet[str], FrozenSet[str]]] = None,
) -> ValidationReport:
    artifact_tuple = tuple(artifacts)
    effective_wl = DEFAULT_IMPORT_WHITELIST if whitelist is None else frozenset(whitelist)
    ctx = ValidationContext(whitelist=effective_wl, event_index=event_index, api_sides=api_sides)
    issues: List[ValidationIssue] = []
    for art in artifact_tuple:
        issues.extend(validate_artifact(art, whitelist=effective_wl, event_index=event_index, api_sides=api_sides).issues)
    issues.extend(_validate_cross_file_graph(artifact_tuple, ctx))
    unique: Dict[Tuple[str, str, int, int, str], ValidationIssue] = OrderedDict()
    for i in issues:
        unique.setdefault((i.filename, i.code, i.line, i.column, i.message), i)
    return ValidationReport(artifact_tuple, tuple(unique.values()))


def validate_python(
    code: TextValue,
    filename: str = "unknown.py",
    side: str = "auto",
    target_version: str = "current",
    project_modules: Optional[Iterable[str]] = None,
    whitelist: Optional[Iterable[str]] = None,
) -> ValidationReport:
    return validate_artifact(
        Artifact(code, filename, "python", side, target_version, project_modules=tuple(project_modules or ())),
        whitelist=whitelist,
    )


def validate_json(
    text: TextValue,
    filename: str = "unknown.json",
    artifact_type: str = "json",
    target_version: str = "current",
    format_profile: Optional[str] = None,
) -> ValidationReport:
    return validate_artifact(Artifact(text, filename, artifact_type, target_version=target_version, format_profile=format_profile))


__all__ = [
    "Artifact",
    "BLOCK_FORMAT_PROFILES",
    "CURRENT_TARGET_VERSION",
    "DEFAULT_IMPORT_WHITELIST",
    "DETECTOR_REGISTRY",
    "DetectorSpec",
    "SEVERITY_CRITICAL",
    "SEVERITY_ERROR",
    "SEVERITY_INFO",
    "SEVERITY_WARNING",
    "ValidationContext",
    "ValidationIssue",
    "ValidationReport",
    "get_registered_detectors",
    "load_api_side_index",
    "load_event_schema_index",
    "register_detector",
    "validate_artifact",
    "validate_artifacts",
    "validate_json",
    "validate_python",
]
