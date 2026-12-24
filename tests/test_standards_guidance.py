# -*- coding: utf-8 -*-
"""注册表 v2.0 与 get_development_guidance 契约测试。"""

import json
import unittest

from modsdk_mcp.guidance import GUIDANCE_SCHEMA_VERSION, GUIDANCE_TOP_LEVEL_FIELDS, build_guidance, render_guidance_json
from modsdk_mcp.standards import (
    get_python_module_whitelist,
    get_registry,
    get_version_profile,
    is_python_module_allowed,
    validate_registry,
)


class StandardsGuidanceTest(unittest.TestCase):
    def test_registry_is_valid_and_targets_311(self):
        summary = validate_registry()
        self.assertEqual("2.0", summary["schema_version"])
        self.assertEqual(456, summary["python_module_count"])
        self.assertGreaterEqual(summary["rule_count"], 70)
        profile = get_version_profile("current")
        self.assertEqual("3.11", profile["version"])
        self.assertEqual("1.26.20", profile["bedrock_version"])
        self.assertEqual("beta", profile["status"])

    def test_semver_range_filtering(self):
        reg = get_registry()
        rules_310 = {r["id"] for r in reg.list_rules(version="3.10")}
        rules_311 = {r["id"] for r in reg.list_rules(version="3.11")}
        self.assertIn("SDK-RELEASE-310", rules_310)
        self.assertNotIn("SDK-RELEASE-310", rules_311)
        self.assertIn("SDK-RELEASE-311", rules_311)
        self.assertIn("WG-311-DIR-001", rules_311)
        self.assertNotIn("WG-311-DIR-001", rules_310)
        self.assertIn("CT-311-BLOCK-001", rules_311)
        # 基础规则在两版均生效
        self.assertIn("PY-COMPAT-001", rules_310)
        self.assertIn("PY-COMPAT-001", rules_311)

    def test_exact_whitelist(self):
        wl = get_python_module_whitelist()
        self.assertEqual(456, len(wl))
        self.assertTrue(is_python_module_allowed("json"))
        self.assertTrue(is_python_module_allowed("ast"))
        self.assertTrue(is_python_module_allowed("mod.server.extraServerApi"))
        self.assertFalse(is_python_module_allowed("os"))
        self.assertFalse(is_python_module_allowed("mod.server.nonexistent"))
        self.assertTrue(is_python_module_allowed("demo.client", local_module_roots=["demo"]))
        self.assertFalse(is_python_module_allowed("demo_extra.client", local_module_roots=["demo"]))

    def test_guidance_schema_and_determinism(self):
        g = build_guidance(request="3.11 数据驱动世界生成 dm500 netease:height", limit=5)
        self.assertEqual(GUIDANCE_SCHEMA_VERSION, g["schema_version"])
        self.assertEqual(GUIDANCE_TOP_LEVEL_FIELDS, tuple(g.keys()))
        self.assertEqual("3.11", g["target"]["version"])
        self.assertLessEqual(len(g["rules"]), 5)
        ids = {r["id"] for r in g["rules"]}
        self.assertTrue(ids & {"WG-311-DIR-001", "WG-311-DIM-001", "WG-311-GRAPH-001"})
        j1 = render_guidance_json("连接纹理", limit=3)
        j2 = render_guidance_json("连接纹理", limit=3)
        self.assertEqual(j1, j2)
        json.loads(j1)

    def test_guidance_rejects_local_paths_and_unknown_filters(self):
        with self.assertRaises(ValueError):
            build_guidance(request=r"检查 C:\Users\dev\project\mod.py")
        with self.assertRaises(ValueError):
            build_guidance(request="test", version="9.9")


if __name__ == "__main__":
    unittest.main()
