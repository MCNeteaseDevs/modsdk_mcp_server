# -*- coding: utf-8 -*-
"""Streamable HTTP (/mcp) 与向后兼容 SSE (/sse) 传输测试。"""

import unittest

from starlette.testclient import TestClient

from modsdk_mcp.server import create_http_app


class HttpAppTest(unittest.TestCase):
    def test_health_endpoint(self):
        with TestClient(create_http_app()) as client:
            resp = client.get("/health")
        self.assertEqual(200, resp.status_code)
        data = resp.json()
        self.assertEqual("ok", data["status"])
        self.assertEqual("3.11", data["modsdk_version"])
        self.assertEqual("1.26.20", data["bedrock_version"])
        self.assertEqual(11, data["tool_count"])

    def test_streamable_http_mcp_endpoint_initialize(self):
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "test-client", "version": "1.0"},
            },
        }
        headers = {"Accept": "application/json, text/event-stream"}
        with TestClient(create_http_app()) as client:
            resp = client.post("/mcp", json=payload, headers=headers)
        self.assertEqual(200, resp.status_code, resp.text)
        self.assertIn("minecraft-modsdk", resp.text)

    def test_legacy_sse_messages_invalid_session(self):
        with TestClient(create_http_app()) as client:
            resp = client.post("/messages/?session_id=bad", json={})
        self.assertEqual(400, resp.status_code)
        self.assertIn("Invalid session ID", resp.text)


if __name__ == "__main__":
    unittest.main()
