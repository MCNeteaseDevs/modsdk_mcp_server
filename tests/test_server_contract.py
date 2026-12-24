# -*- coding: utf-8 -*-
"""MCP V3.0 工具契约、全手册检索、蓝图与脚手架自校验测试。"""

import asyncio
import json
import unittest

from modsdk_mcp.schemas import get_all_patterns
from modsdk_mcp.server import _health_payload, call_tool, list_resources, list_tools, read_resource
from modsdk_mcp.standards import get_python_module_whitelist
from modsdk_mcp.validation import Artifact, validate_artifacts


def run(coro):
    return asyncio.run(coro)


def assert_array_items(tc, value, path="schema"):
    if isinstance(value, dict):
        if value.get("type") == "array":
            tc.assertIn("items", value, path)
        for k, v in value.items():
            assert_array_items(tc, v, f"{path}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            assert_array_items(tc, v, f"{path}[{i}]")


class McpV3ContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tools = run(list_tools())

    def test_exactly_11_orthogonal_tools_and_valid_schemas(self):
        expected = {
            "get_development_guidance",
            "get_version_changes",
            "search_api",
            "get_api_detail",
            "browse_api_category",
            "search_docs",
            "read_doc",
            "query_schema",
            "validate_artifacts",
            "diagnose_runtime_log",
            "scaffold_addon",
        }
        self.assertEqual(expected, {t.name for t in self.tools})
        for tool in self.tools:
            assert_array_items(self, tool.inputSchema, tool.name)

    def test_health_payload_targets_311(self):
        h = _health_payload()
        self.assertEqual("ok", h["status"])
        self.assertEqual("3.11", h["modsdk_version"])
        self.assertEqual("1.26.20", h["bedrock_version"])
        self.assertEqual(11, h["tool_count"])
        self.assertEqual(456, h["whitelist_count"])
        self.assertGreater(h["book_counts"].get("ModAPI", 0), 1900)
        self.assertGreater(h["book_counts"].get("PresetAPI", 0), 600)
        self.assertGreater(h["book_counts"].get("Apollo", 0), 150)
        self.assertGreater(h["book_counts"].get("ShaderSDK", 0), 5)

    def test_311_new_apis_and_multi_books_readable(self):
        for api_name in ("CanSeeNew", "SetPlayerSurfaceFriction", "SetClientVisualSmoothing", "GetBlockStates", "SetRedstoneSourceStrength", "SetFreezeAnimation"):
            with self.subTest(api=api_name):
                res = run(call_tool("get_api_detail", {"name": api_name, "book": "ModAPI"}))
                self.assertIn(api_name, res[0].text)
                self.assertIn("参数：", res[0].text if api_name != "GetBlockStates" else res[0].text)

        apollo = run(call_tool("search_api", {"query": "Friend", "book": "Apollo"}))
        self.assertIn("Apollo", apollo[0].text)
        changes = json.loads(run(call_tool("get_version_changes", {"section": "overview"}))[0].text)
        self.assertEqual("3.10", changes["from_version"])
        self.assertEqual("3.11", changes["to_version"])
        self.assertGreaterEqual(changes["counts"]["api"]["added"], 15)

    def test_all_resources_are_readable(self):
        resources = run(list_resources())
        uris = {str(r.uri) for r in resources}
        for key in (
            "modsdk-guidance://versions",
            "modsdk-guidance://index",
            "modsdk-guidance://sources",
            "modsdk-guidance://changes",
            "api-index://full",
            "api-index://ModAPI",
            "guide://worldgen",
            "guide://connected-texture",
            "guide://json-ui",
            "guide://audit-whitelist",
        ):
            self.assertIn(key, uris)
            text = run(read_resource(key))
            self.assertTrue(text.strip(), key)
            self.assertNotIn("尚未同步", text, key)

    def test_all_patterns_pass_validation(self):
        wl = get_python_module_whitelist()
        for pattern in get_all_patterns():
            with self.subTest(pattern=pattern["id"]):
                artifacts = [
                    Artifact(content, fname, "auto", "auto", "3.11")
                    for fname, content in pattern["files"].items()
                ]
                rep = validate_artifacts(artifacts, whitelist=wl)
                self.assertFalse(rep.blocked, f"{pattern['id']}: {rep.to_dict()}")

    def test_scaffold_addon_fixed_and_random_with_311_features(self):
        for mode in ("fixed", "random_hex"):
            res = json.loads(run(call_tool("scaffold_addon", {
                "mod_name": "测试三一一",
                "mod_id": "demo_311",
                "pack_dir_mode": mode,
                "include_ui": True,
                "include_worldgen": True,
                "include_connected_texture": True,
            }))[0].text)
            self.assertEqual("ok", res["status"], res.get("validation"))
            self.assertFalse(res["files_written"])
            files = res["files"]
            self.assertTrue(any(p.endswith("netease_dimension/dm500.json") for p in files))
            self.assertTrue(any(p.endswith("netease_blocks/ct_glass.json") for p in files))
            self.assertTrue(any(p.endswith("ui/_ui_defs.json") for p in files))
            self.assertTrue(any(p.endswith("entities/.gitkeep") for p in files))


if __name__ == "__main__":
    unittest.main()
