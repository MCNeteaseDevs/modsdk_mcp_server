# -*- coding: utf-8 -*-
"""MCP 工具、Resource 与生成器的本地契约测试。"""

import asyncio
import json
import unittest

from modsdk_mcp.server import (
    _health_payload,
    call_tool,
    list_resources,
    list_tools,
    read_resource,
)


LEGACY_TOOL_NAMES = {
    "search_docs",
    "search_api",
    "get_api_detail",
    "get_document",
    "get_document_section",
    "list_documents",
    "get_document_structure",
    "reload_documents",
    "generate_mod_project",
    "generate_server_system",
    "generate_client_system",
    "generate_event_listener",
    "generate_custom_command",
    "generate_custom_item",
    "generate_custom_block",
    "generate_item_json",
    "generate_block_json",
    "generate_recipe_json",
    "generate_entity_json",
    "generate_loot_table_json",
    "generate_spawn_rules_json",
    "generate_sword_json",
    "generate_pickaxe_json",
    "generate_axe_json",
    "generate_shovel_json",
    "generate_hoe_json",
    "generate_food_json",
    "generate_armor_json",
    "generate_bow_json",
    "generate_throwable_json",
    "review_code",
    "search_components",
    "get_component_details",
    "list_components",
    "get_best_practices",
    "get_architecture_pattern",
    "browse_api_category",
}


def run(coro):
    return asyncio.run(coro)


def assert_array_items(testcase, value, path="schema"):
    if isinstance(value, dict):
        if value.get("type") == "array":
            testcase.assertIn("items", value, path)
        for key, child in value.items():
            assert_array_items(testcase, child, "{}.{}".format(path, key))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            assert_array_items(testcase, child, "{}[{}]".format(path, index))


def first_payload(contents):
    try:
        return json.loads(contents[0].text)
    except (TypeError, ValueError):
        return None


class McpContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tools = run(list_tools())

    def test_legacy_37_tools_and_guidance_make_38(self):
        names = {tool.name for tool in self.tools}
        self.assertEqual(38, len(names))
        self.assertEqual(LEGACY_TOOL_NAMES, names - {"get_development_guidance"})

    def test_every_array_schema_has_items(self):
        for tool in self.tools:
            assert_array_items(self, tool.inputSchema, tool.name)

    def test_health_payload_reports_current_offline_snapshot(self):
        payload = _health_payload()
        self.assertEqual("ok", payload["status"])
        self.assertEqual("3.9", payload["modsdk_version"])
        self.assertEqual("1.21.120", payload["bedrock_version"])
        self.assertEqual(45, payload["rule_count"])
        self.assertGreater(payload["detector_count"], 0)
        self.assertGreater(payload["document_count"], 0)
        self.assertTrue(payload["snapshot_time"])
        self.assertEqual("unreviewed", payload["runtime_evidence_status"])

    def test_guidance_schema_version_error_and_rule_limit(self):
        result = run(call_tool("get_development_guidance", {
            "goal": "生成服务端 Python 事件监听器",
            "domain": "python",
            "side": "server",
            "target_version": "current",
            "max_rules": 3,
        }))
        payload = json.loads(result[0].text)
        self.assertEqual(
            ["schema_version", "request", "target", "strategy", "rules", "source_boundaries", "verify_next"],
            list(payload),
        )
        self.assertLessEqual(len(payload["rules"]), 3)
        self.assertEqual("3.9", payload["target"]["version"])

        unknown = first_payload(run(call_tool("get_development_guidance", {
            "goal": "测试",
            "target_version": "9.9",
        })))
        self.assertEqual("blocked", unknown["status"])
        self.assertIn("GUIDANCE_REQUEST_INVALID", {item["code"] for item in unknown["issues"]})

    def test_guidance_resources_are_listed_and_readable(self):
        resources = run(list_resources())
        uris = {str(resource.uri) for resource in resources}
        for uri in (
            "modsdk-guidance://versions",
            "modsdk-guidance://index",
            "modsdk-guidance://sources",
        ):
            self.assertIn(uri, uris)
            payload = json.loads(run(read_resource(uri)))
            self.assertEqual("1.0", payload["schema_version"])

        rule_uri = next(uri for uri in uris if uri.startswith("modsdk-guidance://rules/"))
        rule = json.loads(run(read_resource(rule_uri)))
        self.assertIn("id", rule)
        self.assertIn("source_ids", rule)

    def test_guide_resources_are_listed_and_readable(self):
        resources = run(list_resources())
        guide_uris = {
            str(resource.uri)
            for resource in resources
            if str(resource.uri).startswith("guide://")
        }
        self.assertEqual({
            "guide://json-ui",
            "guide://custom-dimension",
            "guide://custom-block",
            "guide://custom-entity",
            "guide://custom-item",
            "guide://particle-effect",
        }, guide_uris)

        for uri in guide_uris:
            with self.subTest(uri=uri):
                content = run(read_resource(uri))
                self.assertTrue(content.strip())
                self.assertNotIn("路径不存在", content)
                self.assertNotIn("未找到网易官方教程文档目录", content)

    def test_search_api_renders_parameter_comments(self):
        contents = run(call_tool("search_api", {
            "query": "RemovePlayerAnimationFromState",
        }))
        self.assertIn("动画控制器名称", contents[0].text)
        self.assertIn("动画状态名称", contents[0].text)
        self.assertIn("要移除的动画名称", contents[0].text)

    def test_api_index_resource_description_uses_current_total(self):
        from modsdk_mcp.docs_reader import get_docs_reader

        expected_total = get_docs_reader().get_api_entry_count()
        resource = next(
            item for item in run(list_resources())
            if str(item.uri) == "api-index://full"
        )
        self.assertIn("{}个API/事件".format(expected_total), resource.description)
        self.assertNotIn("1879个API/事件", resource.description)

    def test_review_code_success_warning_and_blocked(self):
        clean_code = "# -*- coding: utf-8 -*-\nimport mod.server.extraServerApi as serverApi\n"
        clean = first_payload(run(call_tool("review_code", {
            "code": clean_code,
            "filename": "server.py",
            "side": "server",
        })))
        self.assertEqual("ok", clean["status"])

        noisy_code = (
            "# -*- coding: utf-8 -*-\n"
            "from __future__ import print_function\n"
            "def OnTickServer(self):\n"
            "    print('[Demo] tick')\n"
        )
        warning = first_payload(run(call_tool("review_code", {
            "code": noisy_code,
            "filename": "server.py",
            "side": "server",
        })))
        self.assertEqual("warning", warning["status"])

        forbidden_line = 'value = u"blocked"'
        blocked_code = "# -*- coding: utf-8 -*-\n{}\n".format(forbidden_line)
        result = run(call_tool("review_code", {"code": blocked_code, "filename": "sample.py"}))
        blocked = first_payload(result)
        self.assertEqual("blocked", blocked["status"])
        self.assertIn("critical", {item["severity"] for item in blocked["issues"]})
        self.assertNotIn(forbidden_line, result[0].text)

        alias = first_payload(run(call_tool("review_code", {
            "code": clean_code,
            "filename": "server.py",
            "side": "server",
            "target_version": "BE1.21.120",
        })))
        self.assertEqual("ok", alias["status"])

        unsupported = first_payload(run(call_tool("review_code", {
            "code": clean_code,
            "filename": "server.py",
            "target_version": "9.9",
        })))
        self.assertEqual("blocked", unsupported["status"])
        self.assertIn("TARGET_VERSION_UNSUPPORTED", {item["code"] for item in unsupported["issues"]})

        invalid_side = first_payload(run(call_tool("review_code", {
            "code": clean_code,
            "filename": "server.py",
            "side": "invalid",
        })))
        self.assertIn("SIDE_INVALID", {item["code"] for item in invalid_side["issues"]})

    def test_event_generator_requires_verified_or_explicit_contract(self):
        official = run(call_tool("generate_event_listener", {
            "event_name": "ServerItemUseOnEvent",
            "event_kind": "official",
            "side": "server",
        }))
        self.assertIn('args: 事件参数', official[0].text)
        self.assertIn('entityId', official[0].text)

        unknown = first_payload(run(call_tool("generate_event_listener", {
            "event_name": "UnknownOfficialEvent",
            "event_kind": "official",
            "side": "server",
        })))
        self.assertEqual("blocked", unknown["status"])

        custom_missing = first_payload(run(call_tool("generate_event_listener", {
            "event_name": "MyEvent",
            "event_kind": "custom",
            "side": "server",
        })))
        self.assertEqual("blocked", custom_missing["status"])

        custom = run(call_tool("generate_event_listener", {
            "event_name": "MyEvent",
            "event_kind": "custom",
            "side": "server",
            "params": {"playerId": "玩家实体 ID"},
        }))
        self.assertIn("playerId", custom[0].text)

    def test_project_template_has_complete_single_root_layout(self):
        from modsdk_mcp.templates import generate_mod_project

        files = generate_mod_project(mod_name="测试模组", mod_id="demo", version="2.3.4")
        self.assertTrue(all(path.startswith("demo/") for path in files))
        pack_dirs = {path.split("/")[1] for path in files}
        self.assertEqual(2, len(pack_dirs))
        behavior_dir = next(name for name in pack_dirs if name.startswith("behavior_pack_"))
        resource_dir = next(name for name in pack_dirs if name.startswith("resource_pack_"))
        self.assertRegex(behavior_dir, r"^behavior_pack_[0-9a-f]{8}$")
        self.assertRegex(resource_dir, r"^resource_pack_[0-9a-f]{8}$")
        self.assertEqual("", files["demo/" + behavior_dir + "/entities/"])
        behavior = json.loads(files["demo/" + behavior_dir + "/manifest.json"])
        resource = json.loads(files["demo/" + resource_dir + "/manifest.json"])
        another = generate_mod_project(mod_name="测试模组", mod_id="demo")
        self.assertNotEqual(pack_dirs, {path.split("/")[1] for path in another})
        self.assertIn("demo/" + behavior_dir + "/demo_Script/modMain.py", files)
        self.assertEqual("data", behavior["modules"][0]["type"])
        self.assertEqual("resources", resource["modules"][0]["type"])
        self.assertEqual([2, 3, 4], behavior["header"]["version"])
        self.assertEqual(resource["header"]["uuid"], behavior["dependencies"][0]["uuid"])
        self.assertEqual(resource["header"]["version"], behavior["dependencies"][0]["version"])
        identifiers = [manifest[section]["uuid"] if section == "header" else manifest[section][0]["uuid"]
                       for manifest in (behavior, resource) for section in ("header", "modules")]
        self.assertEqual(4, len(set(identifiers)))
        for path, content in files.items():
            if path.endswith(".py"):
                compile(content, path, "exec")
        result = run(call_tool("generate_mod_project", {"mod_name": "测试模组", "mod_id": "demo"}))
        self.assertIn('"files_written": false', result[0].text)
        self.assertIn('```json', result[0].text)
        self.assertRegex(result[0].text, r'demo/behavior_pack_[0-9a-f]{8}/entities/')
        self.assertFalse(first_payload(result) and first_payload(result).get("status") == "blocked")

    def test_project_rejects_invalid_paths_and_versions(self):
        for arguments in ({"mod_id": "../escape"}, {"mod_id": "demo", "version": "1.0"}):
            result = first_payload(run(call_tool("generate_mod_project", dict(mod_name="Demo", **arguments))))
            self.assertEqual("blocked", result["status"])
            self.assertIn("PROJECT_ARGUMENT_INVALID", {issue["code"] for issue in result["issues"]})

    def test_all_generators_return_non_blocked_representative_output(self):
        samples = {
            "generate_mod_project": {"mod_name": "Demo", "mod_id": "demo"},
            "generate_server_system": {"mod_name": "Demo", "class_name": "Demo"},
            "generate_client_system": {"mod_name": "Demo", "class_name": "Demo"},
            "generate_event_listener": {"event_name": "ServerItemUseOnEvent", "side": "server"},
            "generate_custom_command": {"command_name": "demo"},
            "generate_custom_item": {"item_id": "demo_item", "namespace": "demo"},
            "generate_custom_block": {"block_id": "demo_block", "namespace": "demo"},
            "generate_item_json": {"namespace": "demo", "item_id": "demo_item"},
            "generate_block_json": {"namespace": "demo", "block_id": "demo_block"},
            "generate_recipe_json": {"recipe_type": "shaped", "namespace": "demo", "recipe_id": "demo_recipe"},
            "generate_entity_json": {"namespace": "demo", "entity_id": "demo_entity"},
            "generate_loot_table_json": {"pools": []},
            "generate_spawn_rules_json": {"namespace": "demo", "entity_id": "demo_entity"},
            "generate_sword_json": {"namespace": "demo", "item_id": "demo_sword"},
            "generate_pickaxe_json": {"namespace": "demo", "item_id": "demo_pickaxe"},
            "generate_axe_json": {"namespace": "demo", "item_id": "demo_axe"},
            "generate_shovel_json": {"namespace": "demo", "item_id": "demo_shovel"},
            "generate_hoe_json": {"namespace": "demo", "item_id": "demo_hoe"},
            "generate_food_json": {"namespace": "demo", "item_id": "demo_food"},
            "generate_armor_json": {"namespace": "demo", "item_id": "demo_armor"},
            "generate_bow_json": {"namespace": "demo", "item_id": "demo_bow"},
            "generate_throwable_json": {
                "namespace": "demo",
                "item_id": "demo_throwable",
                "projectile_entity": "demo:projectile",
            },
        }
        for tool_name, arguments in samples.items():
            with self.subTest(tool=tool_name):
                contents = run(call_tool(tool_name, arguments))
                payload = first_payload(contents)
                self.assertFalse(payload and payload.get("status") == "blocked", contents[0].text)
                self.assertTrue(contents[0].text.strip())

    def test_block_profiles_and_critical_non_leakage(self):
        for profile in ("legacy_1_10", "scalar_1_16", "modern_1_19_20"):
            contents = run(call_tool("generate_block_json", {
                "namespace": "demo",
                "block_id": "profile_block",
                "format_profile": profile,
            }))
            payload = first_payload(contents)
            self.assertFalse(payload and payload.get("status") == "blocked", profile)

        blocked = run(call_tool("generate_block_json", {
            "namespace": "demo",
            "block_id": "bad_block",
            "format_profile": "legacy_1_10",
            "components": {
                "minecraft:destructible_by_mining": {"seconds_to_destroy": 1.0},
            },
        }))
        self.assertEqual(1, len(blocked))
        payload = json.loads(blocked[0].text)
        self.assertEqual("blocked", payload["status"])
        self.assertNotIn('```json', blocked[0].text)

    def test_architecture_examples_pass_unified_validation(self):
        listing = run(call_tool("get_architecture_pattern", {}))
        self.assertIn("可用架构模式", listing[0].text)
        for name in ("跨端通信", "组件使用", "UI开发流程", "实体创建与管理", "定时任务", "物品掉落与生成"):
            with self.subTest(pattern=name):
                contents = run(call_tool("get_architecture_pattern", {"pattern_name": name}))
                payload = first_payload(contents)
                self.assertFalse(payload and payload.get("status") == "blocked", contents[0].text)

    def test_best_practices_are_registry_compatibility_projections(self):
        expected_rule_ids = {
            "python27_compatibility": "PY-COMPAT-001",
            "client_server_separation": "ARCH-SIDE-001",
            "performance": "ARCH-TICK-001",
            "ui_development": "UI-LIFE-001",
            "modsdk_39_migration": "ARCH-API-001",
        }
        for category, rule_id in expected_rule_ids.items():
            with self.subTest(category=category):
                contents = run(call_tool("get_best_practices", {"category": category}))
                self.assertIn("standard/registry", contents[0].text)
                self.assertIn(rule_id, contents[0].text)

        legacy = run(call_tool("get_best_practices", {"category": "modsdk_38_migration"}))
        self.assertIn("3.8 历史迁移入口", legacy[0].text)


if __name__ == "__main__":
    unittest.main()
