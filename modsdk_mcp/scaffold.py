# -*- coding: utf-8 -*-
"""ModSDK 3.11 极简双包 AddOn 脚手架（支持固定/随机后缀与 3.11 样板）。"""

from __future__ import annotations

import json
import re
import uuid
from typing import Any, Dict, List, Optional, Sequence, Tuple

_MOD_ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")


def _to_camel(mod_id: str) -> str:
    return "".join(part.capitalize() for part in mod_id.split("_") if part) or "DemoMod"


def _dump_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def _parse_triplet(version: str, field_name: str = "version") -> List[int]:
    if not isinstance(version, str) or not _VERSION_RE.fullmatch(version.strip()):
        raise ValueError(f"{field_name} 必须是三段式非负整数（如 '1.0.0'），当前为 {version!r}")
    return [int(x) for x in version.strip().split(".")]


def _make_manifest(
    name: str,
    description: str,
    module_type: str,
    header_uuid: str,
    module_uuid: str,
    version_triplet: List[int],
    min_engine_version: List[int],
    dependency_uuid: Optional[str] = None,
) -> Dict[str, Any]:
    manifest: Dict[str, Any] = {
        "format_version": 2,
        "header": {
            "name": name,
            "description": description,
            "uuid": header_uuid,
            "version": version_triplet,
            "min_engine_version": min_engine_version,
        },
        "modules": [
            {
                "type": module_type,
                "uuid": module_uuid,
                "version": version_triplet,
            }
        ],
    }
    if dependency_uuid:
        manifest["dependencies"] = [{"uuid": dependency_uuid, "version": version_triplet}]
    return manifest


def scaffold_addon(
    mod_name: str,
    mod_id: str,
    author: str = "Author",
    description: str = "ModSDK 3.11 AddOn",
    version: str = "1.0.0",
    min_engine_version: Optional[Sequence[int]] = None,
    pack_dir_mode: str = "fixed",
    include_ui: bool = False,
    include_worldgen: bool = False,
    include_connected_texture: bool = False,
) -> Dict[str, Any]:
    """生成完整双包工程文本映射（不直接写盘），所有产出保证通过 validate_artifacts。"""
    if not isinstance(mod_name, str) or not mod_name.strip():
        raise ValueError("mod_name 不能为空")
    if not isinstance(mod_id, str) or not _MOD_ID_RE.fullmatch(mod_id.strip()):
        raise ValueError(f"mod_id 必须是小写字母开头的合法 Python 标识符（仅含小写字母/数字/下划线），当前为 {mod_id!r}")
    mod_id = mod_id.strip()
    if pack_dir_mode not in ("fixed", "random_hex"):
        raise ValueError("pack_dir_mode 仅支持 'fixed' 或 'random_hex'")

    ver_triplet = _parse_triplet(version)
    if min_engine_version is None:
        min_eng = [1, 21, 0]
    else:
        min_eng = [int(x) for x in min_engine_version]
        if len(min_eng) != 3 or any(x < 0 for x in min_eng):
            raise ValueError("min_engine_version 必须是 3 个非负整数")

    suffix_b = f"_{uuid.uuid4().hex[:8]}" if pack_dir_mode == "random_hex" else ""
    suffix_r = f"_{uuid.uuid4().hex[:8]}" if pack_dir_mode == "random_hex" else ""
    root = f"{mod_id}/"
    bp = f"{root}behavior_pack{suffix_b}/"
    rp = f"{root}resource_pack{suffix_r}/"
    script_pkg = f"{mod_id}_Script"
    sp = f"{bp}{script_pkg}/"
    cls = _to_camel(mod_id)

    bh_uuid, bm_uuid, rh_uuid, rm_uuid = [str(uuid.uuid4()) for _ in range(4)]

    files: Dict[str, str] = {
        f"{bp}manifest.json": _dump_json(
            _make_manifest(f"{mod_name} (BP)", description, "data", bh_uuid, bm_uuid, ver_triplet, min_eng, rh_uuid)
        ),
        f"{rp}manifest.json": _dump_json(
            _make_manifest(f"{mod_name} (RP)", description, "resources", rh_uuid, rm_uuid, ver_triplet, min_eng)
        ),
        f"{bp}entities/.gitkeep": "",
        f"{rp}textures/item_texture.json": _dump_json({
            "resource_pack_name": f"{mod_id}_rp",
            "texture_name": "atlas.items",
            "texture_data": {},
        }),
        f"{rp}texts/languages.json": _dump_json(["zh_CN"]),
        f"{rp}texts/zh_CN.lang": f"pack.name={mod_name}\npack.description={description}\n",
        f"{sp}__init__.py": "# -*- coding: utf-8 -*-\n",
        f"{sp}modConfig.py": (
            "# -*- coding: utf-8 -*-\n"
            f'MOD_NAME = "{mod_id}"\n'
            f'MOD_VERSION = "{version}"\n'
            f'AUTHOR = "{author}"\n'
            f'SERVER_SYSTEM_NAME = "{cls}ServerSystem"\n'
            f'CLIENT_SYSTEM_NAME = "{cls}ClientSystem"\n'
            f'SERVER_SYSTEM_CLS_PATH = "{script_pkg}.serverSystem.{cls}ServerSystem"\n'
            f'CLIENT_SYSTEM_CLS_PATH = "{script_pkg}.clientSystem.{cls}ClientSystem"\n'
        ),
        f"{sp}modMain.py": (
            "# -*- coding: utf-8 -*-\n"
            "from mod.common.mod import Mod\n"
            "import mod.server.extraServerApi as serverApi\n"
            "import mod.client.extraClientApi as clientApi\n"
            "from modConfig import (\n"
            "    MOD_NAME, MOD_VERSION,\n"
            "    SERVER_SYSTEM_NAME, SERVER_SYSTEM_CLS_PATH,\n"
            "    CLIENT_SYSTEM_NAME, CLIENT_SYSTEM_CLS_PATH,\n"
            ")\n\n\n"
            f"@Mod.Binding(name=MOD_NAME, version=MOD_VERSION)\n"
            f"class {cls}Mod(object):\n"
            "    @Mod.InitServer()\n"
            "    def init_server(self):\n"
            "        serverApi.RegisterSystem(MOD_NAME, SERVER_SYSTEM_NAME, SERVER_SYSTEM_CLS_PATH)\n\n"
            "    @Mod.DestroyServer()\n"
            "    def destroy_server(self):\n"
            "        pass\n\n"
            "    @Mod.InitClient()\n"
            "    def init_client(self):\n"
            "        clientApi.RegisterSystem(MOD_NAME, CLIENT_SYSTEM_NAME, CLIENT_SYSTEM_CLS_PATH)\n\n"
            "    @Mod.DestroyClient()\n"
            "    def destroy_client(self):\n"
            "        pass\n"
        ),
        f"{sp}serverSystem.py": (
            "# -*- coding: utf-8 -*-\n"
            "import mod.server.extraServerApi as serverApi\n"
            "from modConfig import MOD_NAME, CLIENT_SYSTEM_NAME\n\n"
            "ServerSystem = serverApi.GetServerSystemCls()\n\n\n"
            f"class {cls}ServerSystem(ServerSystem):\n"
            "    def __init__(self, namespace, systemName):\n"
            "        ServerSystem.__init__(self, namespace, systemName)\n"
            "        self.ListenForEvent(\n"
            "            serverApi.GetEngineNamespace(),\n"
            "            serverApi.GetEngineSystemName(),\n"
            '            "ClientLoadAddonsFinishServerEvent",\n'
            "            self,\n"
            "            self.on_player_ready,\n"
            "        )\n\n"
            "    def on_player_ready(self, args):\n"
            '        player_id = args.get("playerId")\n'
            "        if player_id:\n"
            '            self.NotifyToClient(player_id, "WelcomeReadyEvent", {"mod": MOD_NAME})\n\n'
            "    def Destroy(self):\n"
            "        self.UnListenAllEvents()\n"
        ),
        f"{sp}clientSystem.py": (
            "# -*- coding: utf-8 -*-\n"
            "import mod.client.extraClientApi as clientApi\n"
            "from modConfig import MOD_NAME, SERVER_SYSTEM_NAME\n\n"
            "ClientSystem = clientApi.GetClientSystemCls()\n\n\n"
            f"class {cls}ClientSystem(ClientSystem):\n"
            "    def __init__(self, namespace, systemName):\n"
            "        ClientSystem.__init__(self, namespace, systemName)\n"
            '        self.ListenForEvent(MOD_NAME, SERVER_SYSTEM_NAME, "WelcomeReadyEvent", self, self.on_welcome)\n\n'
            "    def on_welcome(self, args):\n"
            '        print("[{}] client ready".format(args.get("mod", MOD_NAME)))\n\n'
            "    def Destroy(self):\n"
            "        self.UnListenAllEvents()\n"
        ),
    }

    terrain_texture_data: Dict[str, Any] = {}

    if include_connected_texture:
        base_key = f"{mod_id}_ct_glass_base"
        sheet_key = f"{mod_id}_ct_glass_sheet"
        terrain_texture_data[base_key] = {"textures": f"textures/blocks/{base_key}"}
        terrain_texture_data[sheet_key] = {
            "textures": f"textures/blocks/{sheet_key}",
            "netease:ct_layout": "omnidirectional",
        }
        files[f"{bp}netease_blocks/ct_glass.json"] = _dump_json({
            "format_version": "1.21.130",
            "minecraft:block": {
                "description": {
                    "identifier": f"{mod_id}:ct_glass",
                    "menu_category": {"category": "construction"},
                },
                "components": {
                    "minecraft:geometry": "minecraft:geometry.full_block",
                    "minecraft:material_instances": {
                        "*": {"texture": base_key, "render_method": "blend"}
                    },
                    "netease:connected_texture": {
                        "material_instances": {"*": sheet_key},
                        "connects_to": [f"{mod_id}:ct_glass", "minecraft:glass"],
                    },
                },
            },
        })

    files[f"{rp}textures/terrain_texture.json"] = _dump_json({
        "resource_pack_name": f"{mod_id}_rp",
        "texture_name": "atlas.terrain",
        "texture_data": terrain_texture_data,
    })

    if include_worldgen:
        files[f"{bp}netease_dimension/dm500.json"] = _dump_json({
            "format_version": "1.21.120",
            "netease:dimension_info": {
                "components": {
                    "netease:dimension_type": "minecraft:overworld",
                    "netease:height": {"min": -64, "max": 256},
                    "netease:generator": {
                        "type": "data_driven",
                        "terrain_settings": f"{mod_id}:main_terrain",
                        "biome_source": f"{mod_id}:main_biomes",
                    },
                }
            },
        })
        files[f"{bp}netease_worldgen/terrain_settings/main_terrain.json"] = _dump_json({
            "format_version": "1.21.120",
            "netease:terrain_settings": {
                "description": {"identifier": f"{mod_id}:main_terrain"},
                "sea_level": 63,
                "cell_size": {"x": 4, "y": 8, "z": 4},
                "fill_block": "minecraft:stone",
                "fluid_block": "minecraft:water",
                "router": {
                    "final_density": {
                        "type": "add",
                        "left": {
                            "type": "gradient",
                            "axis": "y",
                            "tiling": "clamp_to_edge",
                            "from_coordinate": 40,
                            "to_coordinate": 90,
                            "from_value": 1.0,
                            "to_value": -1.0,
                        },
                        "right": {"type": "beardifier"},
                    }
                },
            },
        })
        files[f"{bp}netease_worldgen/biome_sources/main_biomes.json"] = _dump_json({
            "format_version": "1.21.120",
            "netease:biome_source": {
                "description": {"identifier": f"{mod_id}:main_biomes"},
                "placement": {
                    "source": {"type": "fixed", "biome": "minecraft:plains"}
                },
            },
        })

    if include_ui:
        ui_ns = f"{mod_id}_hud"
        files[f"{rp}ui/_ui_defs.json"] = _dump_json({"ui_defs": [f"ui/{ui_ns}.json"]})
        files[f"{rp}ui/{ui_ns}.json"] = _dump_json({
            "namespace": ui_ns,
            "main": {
                "type": "panel",
                "size": ["100%", "100%"],
                "controls": [
                    {
                        "title@common.label": {
                            "text": mod_name,
                            "anchor_from": "top_middle",
                            "anchor_to": "top_middle",
                            "offset": [0, 12],
                        }
                    }
                ],
            },
        })
        files[f"{sp}hudScreen.py"] = (
            "# -*- coding: utf-8 -*-\n"
            "import mod.client.extraClientApi as clientApi\n\n"
            "ScreenNode = clientApi.GetScreenNodeCls()\n\n\n"
            f"class {cls}HudScreen(ScreenNode):\n"
            "    def __init__(self, namespace, name, param):\n"
            "        ScreenNode.__init__(self, namespace, name, param)\n\n"
            "    def Create(self):\n"
            "        pass\n"
        )

    return {
        "files_written": False,
        "project_root": root,
        "script_package": script_pkg,
        "behavior_pack_dir": bp,
        "resource_pack_dir": rp,
        "files": files,
    }


__all__ = ["scaffold_addon"]
