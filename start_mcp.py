# -*- coding: utf-8 -*-
"""
ModSDK 3.11 MCP Server 启动脚本（通用入口）

用法:
  python start_mcp.py          # stdio 模式（默认）
  python start_mcp.py --http   # Streamable HTTP (/mcp) + 兼容 SSE (/sse)
  python start_mcp.py --sse    # 同 --http
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modsdk_mcp.server import run, run_http

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("--http", "--sse"):
        run_http()
    else:
        run()
