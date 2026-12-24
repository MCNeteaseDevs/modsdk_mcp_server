# NetEase ModSDK MCP Server V3.0

面向 **ModSDK 3.11 / BE 1.26.20** 的离线编译器级知识与静态校验底座。

基于网易全新文档站 `https://mc.163.com/newdev/docs/` 与官方结构化总索引 `api-index.json` 构建，运行时完全离线，一次性覆盖：
- **ModAPI 3.11**（1,721 接口 / 302 事件 / 75 枚举）
- **Apollo**（185 接口 / 26 事件）、**PresetAPI**（631 接口）、**ShaderSDK**（11 接口）
- **精选官方纯 Markdown 教程**（51 篇，含 3.11 数据驱动世界生成 9 篇、连接纹理、物品分页分组、通用设置、JSON UI、物理指南、审核细则）
- **Python 模块白名单**（456 个精确模块路径）

## 11 个正交核心工具

| 工具 | 职责 |
|---|---|
| `get_development_guidance` | 按目标、领域、端侧和语义版本范围返回规则与证据边界 |
| `get_version_changes` | 查询 3.10 → 3.11 同源完整差异与迁移说明 |
| `search_api` | 全手册结构化检索（支持 `book` / `side` / `entry_type` 过滤） |
| `get_api_detail` | 按精确名称获取参数签名、返回值、分组备注与代码示例 |
| `browse_api_category` | 浏览手册与分类目录树 |
| `search_docs` | 检索精选纯 Markdown 官方教程与枚举值 |
| `read_doc` | 列目录 / 读全文 / 读指定章节 |
| `query_schema` | 查询 3.11 结构化 JSON 组件 Schema 与可校验架构蓝图（含 ModPC-MCP-Tool 探针） |
| `validate_artifacts` | 单文件与跨文件工程图静态门禁（数据驱动事件字段、单端 API、3.11 参数陷阱、WorldGen 全图/环检/`beardifier`、连接纹理跨包 `ct_layout`、CompoundItem 分轨、双包 manifest UUID） |
| `diagnose_runtime_log` | 纯离线运行报错、审核错误码、白名单与 3.11 故障归因 |
| `scaffold_addon` | 生成可通过 `validate_artifacts` 的双包 AddOn 骨架（可选 3.11 世界生成 / 连接纹理 / UI 样板） |

## 快速启动

```bash
pip install -r requirements.txt

# stdio 模式（默认，适合 Cursor / Claude / Codex / Antigravity）
python start_mcp.py

# HTTP 模式（同时暴露 Streamable HTTP /mcp 与向后兼容 SSE /sse）
python start_mcp.py --http
```

## 同步官方 3.11 文档

```bash
python tools/sync_official_docs.py --workers 10
```

## 运行测试

```bash
python -m unittest discover -s tests -v
```
