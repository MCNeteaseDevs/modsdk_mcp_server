# -*- coding: utf-8 -*-
"""编译器级静态校验引擎测试（覆盖 Issue #15 根治、3.11 全新特性与跨文件图联检）。"""

import json
import unittest

from modsdk_mcp.standards import get_python_module_whitelist
from modsdk_mcp.validation import Artifact, validate_artifacts, validate_json, validate_python


WL = get_python_module_whitelist()


class PythonValidationTest(unittest.TestCase):
    def test_issue_15_client_item_use_on_event_fixed(self):
        # 官方正确写法：entityId + 3.11 新增 isFirstUse -> 必须通过！
        ok_code = (
            "# -*- coding: utf-8 -*-\n"
            "import mod.client.extraClientApi as clientApi\n"
            "ClientSystem = clientApi.GetClientSystemCls()\n"
            "class DemoClient(ClientSystem):\n"
            "    def __init__(self, ns, sn):\n"
            "        ClientSystem.__init__(self, ns, sn)\n"
            "        self.ListenForEvent(clientApi.GetEngineNamespace(), clientApi.GetEngineSystemName(), 'ClientItemUseOnEvent', self, self.on_use)\n"
            "    def on_use(self, args):\n"
            "        pid = args['entityId']\n"
            "        first = args.get('isFirstUse', True)\n"
            "        return (pid, first)\n"
        )
        rep = validate_python(ok_code, "client.py", side="client", whitelist=WL)
        self.assertFalse(rep.blocked, rep.to_dict())

        # 错误写法：使用不存在的 playerId -> 必须阻断并建议 entityId！
        bad_code = ok_code.replace("args['entityId']", "args['playerId']")
        bad_rep = validate_python(bad_code, "client.py", side="client", whitelist=WL)
        self.assertTrue(bad_rep.blocked)
        mismatch = [i for i in bad_rep.issues if i.code == "PY_EVENT_FIELD_MISMATCH"]
        self.assertEqual(1, len(mismatch))
        self.assertEqual("entityId", mismatch[0].details.get("replacement"))

    def test_unknown_engine_event_warns_with_candidates(self):
        code = (
            "# -*- coding: utf-8 -*-\n"
            "import mod.server.extraServerApi as serverApi\n"
            "class DemoServer(object):\n"
            "    def init(self):\n"
            "        self.ListenForEvent(serverApi.GetEngineNamespace(), serverApi.GetEngineSystemName(), 'EntityDeathEvent', self, self.on_die)\n"
            "    def on_die(self, args):\n"
            "        return args.get('id')\n"
        )
        rep = validate_python(code, "server.py", side="server", whitelist=WL)
        codes = {i.code for i in rep.issues}
        self.assertIn("PY_EVENT_NAME_UNKNOWN", codes)

    def test_python27_encoding_unicode_whitelist_and_cross_side(self):
        rep = validate_python("x = f'{1}'\n", "a.py", side="server", whitelist=WL)
        codes = {i.code for i in rep.issues}
        self.assertIn("PY_ENCODING_MISSING", codes)
        self.assertIn("PY3_FSTRING", codes)

        u_rep = validate_python("# -*- coding: utf-8 -*-\nx = u'hi'\n", "a.py", whitelist=WL)
        self.assertIn("PY_UNICODE_PREFIX", {i.code for i in u_rep.issues})

        cross_rep = validate_python("# -*- coding: utf-8 -*-\nimport mod.server.extraServerApi\n", "client.py", side="client", whitelist=WL)
        self.assertIn("PY_CROSS_SIDE_IMPORT", {i.code for i in cross_rep.issues})

        wl_rep = validate_python("# -*- coding: utf-8 -*-\nimport requests\n", "server.py", side="server", whitelist=WL)
        self.assertIn("PY_IMPORT_NOT_WHITELISTED", {i.code for i in wl_rep.issues})

        # 高频 print 仅告警不阻断
        p_rep = validate_python("# -*- coding: utf-8 -*-\ndef OnTick(self):\n    print('x')\n", "s.py", side="server", whitelist=WL)
        self.assertFalse(p_rep.blocked)
        self.assertTrue(p_rep.has_warnings)

    def test_311_api_contract_traps(self):
        # 客户端调用服务端独占 API
        c_rep = validate_python(
            "# -*- coding: utf-8 -*-\nimport mod.client.extraClientApi as clientApi\nclientApi.GetEngineCompFactory().CreateRedStone('0').SetRedstoneSourceStrength(0, (1,1,1), 8)\n",
            "client.py", side="client", whitelist=WL,
        )
        self.assertIn("PY_API_WRONG_SIDE", {i.code for i in c_rep.issues})

        # SetClientVisualSmoothing 禁传 commonblock + linear 禁传 bufferDelayMs
        sm_rep = validate_python(
            "# -*- coding: utf-8 -*-\ncomp.SetClientVisualSmoothing(True, {'renderMode': 'commonblock', 'smoothingMode': 'linear', 'bufferDelayMs': 130})\n",
            "client.py", side="client", whitelist=WL,
        )
        sm_codes = [i.code for i in sm_rep.issues if i.code == "PY_API_311_SMOOTHING_CONTRACT"]
        self.assertEqual(2, len(sm_codes))

        # SetRemoteVisualSync 未知 params key
        sync_rep = validate_python(
            "# -*- coding: utf-8 -*-\ncomp.SetRemoteVisualSync(80.0, 10, {'badKey': True})\n",
            "server.py", side="server", whitelist=WL,
        )
        self.assertIn("PY_API_311_SYNC_PARAMS", {i.code for i in sync_rep.issues})

        # SetCameraDistanceFixed 退档重置告警
        cam_rep = validate_python(
            "# -*- coding: utf-8 -*-\ncomp.SetCameraDistanceFixed(True)\n",
            "client.py", side="client", whitelist=WL,
        )
        self.assertIn("PY_API_311_CAMERA_RESET", {i.code for i in cam_rep.issues})


class JsonAndCrossFileValidationTest(unittest.TestCase):
    def test_connected_texture_single_and_cross_pack(self):
        bad_block = json.dumps({
            "format_version": "1.19.20",
            "minecraft:block": {
                "description": {"identifier": "demo:ct"},
                "components": {
                    "netease:connected_texture": {
                        "material_instances": {"*": "s1"},
                        "rules": [{"sheet": "s1"}],
                        "connection_states": {"up": "a"},
                    }
                },
            },
        })
        rep = validate_json(bad_block, "behavior_pack/netease_blocks/ct.json")
        codes = {i.code for i in rep.issues}
        self.assertIn("JSON_CT_FORMAT_VERSION", codes)
        self.assertIn("JSON_CT_MISSING_GEOMETRY", codes)
        self.assertIn("JSON_CT_MISSING_MATERIAL_INSTANCES", codes)
        self.assertIn("JSON_CT_MODE_CONFLICT", codes)
        self.assertIn("JSON_CT_CONNECTION_STATES", codes)

        # 跨包：sheet 未在 terrain_texture.json 声明 ct_layout
        good_block = json.dumps({
            "format_version": "1.21.130",
            "minecraft:block": {
                "description": {"identifier": "demo:ct_glass"},
                "components": {
                    "minecraft:geometry": "minecraft:geometry.full_block",
                    "minecraft:material_instances": {"*": {"texture": "base"}},
                    "netease:connected_texture": {"material_instances": {"*": "missing_sheet"}},
                },
            },
        })
        tt = json.dumps({"texture_data": {"base": {"textures": "textures/blocks/base"}}})
        graph_rep = validate_artifacts([
            Artifact(good_block, "behavior_pack/netease_blocks/ct_glass.json"),
            Artifact(tt, "resource_pack/textures/terrain_texture.json"),
        ])
        self.assertIn("PROJ_CT_SHEET_UNDECLARED", {i.code for i in graph_rep.issues})

    def test_worldgen_single_and_cross_file_graph(self):
        bad_dim = json.dumps({
            "format_version": "1.21.120",
            "netease:dimension_info": {
                "components": {
                    "netease:dimension_type": "minecraft:end",
                    "netease:height": {"min": -64.0, "max": 300},
                    "netease:generator": {"type": "data_driven"},
                }
            },
        })
        rep = validate_json(bad_dim, "behavior_pack/netease_dimension/dm0500.json")
        codes = {i.code for i in rep.issues}
        self.assertIn("JSON_WG_DIM_LEADING_ZERO", codes)
        self.assertIn("JSON_WG_DIM_TYPE_INVALID", codes)
        self.assertIn("JSON_WG_TERRAIN_SETTINGS_MISSING", codes)
        self.assertIn("JSON_WG_HEIGHT_INVALID", codes)

        # 目录复数 ↔ 根键单数 + multiply 拼写错 + 缺 beardifier + 悬空引用
        bad_terrain = json.dumps({
            "netease:terrain_settings": {
                "description": {"identifier": "demo:t1"},
                "router": {
                    "final_density": {"type": "multiply", "left": 1, "right": {"type": "noise", "noise": "demo:missing_noise"}}
                },
            }
        })
        bad_jigsaw = json.dumps({
            "minecraft:jigsaw": {
                "description": {"identifier": "demo:tower"},
                "terrain_adaptation": "beard_thin",
                "start_height": {"relative_to_sea_level": 0},
            }
        })
        bad_root = json.dumps({"netease:terrain_setting": {"description": {"identifier": "demo:t2"}}})
        grep = validate_artifacts([
            Artifact(bad_terrain, "bp/netease_worldgen/terrain_settings/t1.json"),
            Artifact(bad_root, "bp/netease_worldgen/terrain_settings/t2.json"),
            Artifact(bad_jigsaw, "bp/worldgen/structures/tower.json"),
        ])
        gcodes = {i.code for i in grep.issues}
        self.assertIn("JSON_WG_DENSITY_OP_TYPO", gcodes)
        self.assertIn("JSON_WG_ROOT_KEY_MISMATCH", gcodes)
        self.assertIn("JSON_WG_START_HEIGHT_KEY", gcodes)
        self.assertIn("PROJ_WG_DANGLING_REF", gcodes)
        self.assertIn("PROJ_WG_MISSING_BEARDIFIER", gcodes)

    def test_compound_item_dual_track(self):
        # 传统 netease_items_beh/ 下 1.20.50 仍被阻断
        ci = json.dumps({
            "format_version": "1.20.50",
            "minecraft:item": {
                "description": {"identifier": "demo:comp_sword"},
                "components": {"minecraft:damage": 7},
            },
        })
        legacy_rep = validate_json(ci, "behavior_pack/netease_items_beh/comp_sword.json")
        self.assertTrue(legacy_rep.blocked)

        # 非 netease_items_* 目录下的 CompoundItem 放行并给 info 提醒
        ci_rep = validate_json(ci, "behavior_pack/items/comp_sword.json")
        self.assertFalse(ci_rep.blocked)
        self.assertIn("JSON_ITEM_COMPOUND_ITEM_NOTICE", {i.code for i in ci_rep.issues})


if __name__ == "__main__":
    unittest.main()
