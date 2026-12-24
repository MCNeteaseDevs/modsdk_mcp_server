# 本地 Docker 测试指南 (V3.0)

本文档用于在本地构建并验证 **ModSDK 3.11 MCP Server V3.0** 容器镜像（支持 Streamable HTTP `/mcp` 与兼容 SSE `/sse`）。

## 1. 构建并启动

```powershell
docker compose build
docker compose up -d
docker compose logs -f
```

## 2. 健康检查与协议验证

```powershell
curl http://localhost:8000/health
```

预期返回 JSON 包含：
- `"status": "ok"`
- `"schema_version": "2.0"`
- `"modsdk_version": "3.11"`
- `"bedrock_version": "1.26.20"`
- `"tool_count": 11`
- `"whitelist_count": 456`

## 3. 客户端接入

- **Streamable HTTP**（推荐）：`http://localhost:8000/mcp`
- **SSE**（兼容旧客户端）：`http://localhost:8000/sse`

## 4. 停止与清理

```powershell
docker compose down
```
