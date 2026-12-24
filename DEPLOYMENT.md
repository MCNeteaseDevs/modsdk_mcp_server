# NetEase ModSDK MCP Server V3.0 — 部署指南

面向 **ModSDK 3.11 / BE 1.26.20** 的离线知识与编译器级校验服务（仓库总体积约 `9.8 MB`）。

## 前置准备

- **Python ≥ 3.10**
- 安装依赖：
  ```bash
  pip install -r requirements.txt
  ```

### 核心目录结构

```text
modsdk_mcp_server/
├── modsdk_mcp/              # MCP Server 核心（11 个正交工具 + Streamable HTTP/SSE/stdio）
│   ├── __init__.py
│   ├── __main__.py
│   ├── server.py
│   ├── docs_reader.py
│   ├── standards.py
│   ├── guidance.py
│   ├── schemas.py
│   ├── validation.py
│   ├── diagnostics.py
│   └── scaffold.py
├── docs/                    # ModSDK 3.11 + Apollo + PresetAPI + ShaderSDK + 51 篇精选教程
├── standard/registry/       # 注册表 v2.0、规则、Schema 蓝图与 456 项白名单快照
├── tools/sync_official_docs.py
├── start_mcp.py
├── Dockerfile
└── docker-compose.yml
```

## 1. stdio 模式（推荐本地使用）

通用配置（以绝对路径启动，无需依赖工作目录）：

```json
{
  "mcpServers": {
    "modsdk-mcp-server": {
      "command": "python",
      "args": ["<PROJECT_ROOT>/start_mcp.py"]
    }
  }
}
```

- **Claude Desktop**: `%APPDATA%\Claude\claude_desktop_config.json`（macOS：`~/Library/Application Support/Claude/claude_desktop_config.json`）
- **Cursor / VS Code**: `.cursor/mcp.json` 或 `.vscode/mcp.json`
- **Claude Code**: `claude mcp add "modsdk-mcp-server" -- python "<PROJECT_ROOT>/start_mcp.py"`

## 2. HTTP 模式（Streamable HTTP + 兼容 SSE）

```bash
python start_mcp.py --http
# 默认监听 http://0.0.0.0:8000
```

可用端点：
- **Streamable HTTP**：`http://localhost:8000/mcp`
- **SSE（向后兼容）**：`http://localhost:8000/sse` 与 `/messages/`
- **健康检查**：`http://localhost:8000/health`

## 3. Docker 部署

```bash
docker compose build
docker compose up -d
curl http://localhost:8000/health
```

## 环境变量

| 变量名 | 说明 | 默认值 |
|---|---|---|
| `MODSDK_DOCS_PATH` | 离线文档目录 | `./docs` |
| `MCP_HOST` | HTTP 监听地址 | `0.0.0.0` |
| `MCP_PORT` | HTTP 监听端口 | `8000` |
