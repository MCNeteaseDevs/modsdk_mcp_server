---
source_url: "https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/1-json-zujian.html"
last_modified: ""
sdk_version: "3.11"
synced_from: "NetEase newdev official docs"
---

# JSON组件

## format_version

基岩版自定义方块的json结构曾经过多次调整，当填写format_version时，需要按照对应版本的json结构编写components。

例如`minecraft:destroy_time`，在1.10.0中为

```json
"minecraft:destroy_time": {
    "value": 4.0
}
```

而在1.16.0的版本中为

```json
"minecraft:destroy_time": 4.0
```

而在1.19.20以上的版本中为

```json
"minecraft:destructible_by_mining": {
    "seconds_to_destroy": 4.0
}
```

## description

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| identifier | str |  | 包括命名空间及物品名。需要全局唯一。建议使用mod名称作为命名空间 |
| register_to_create_menu | bool | false | 是否注册到创造栏 |
| category | str | Nature | 注册到创造栏的分类，可选的值有： Construction Nature Equipment Items |

## components

目前行为包中自定义方块json中支持的component包括原版component和网易独有的component。minecraft开头的为原版component，netease开头的为网易独有component。

对于原版component，你可以在上方的format_version解释中找到更多的参数及解释。

### minecraft:loot

可用于使用loot table控制掉落物

可参考[CustomBlocksMod](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/13-mozu-sdk-biancheng/60-demo-shili.html#CustomBlocksMod)的customblocks:customblocks_test_ore方块

### minecraft:friction

可用于设置方块的摩擦力，取值范围为(0.0-0.9)。`注意此摩擦力和原版方块的摩擦力不是同一个摩擦力`

### minecraft:max_stack_size

可用于设置方块物品最大堆叠数量，`注意：该值不能超过64`

### minecraft:destroy_time

可用于控制挖掘所需的时间。该值的含义与[官方wiki](https://minecraft-zh.gamepedia.com/%E6%8C%96%E6%8E%98#.E6.96.B9.E5.9D.97.E7.A1.AC.E5.BA.A6)的“硬度”一致

主要用于[挖掘](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/2-gongneng.html#wajue)的功能

### minecraft:destructible_by_mining

可用于控制挖掘所需的时间。该值的含义与[官方wiki](https://minecraft-zh.gamepedia.com/%E6%8C%96%E6%8E%98#.E6.96.B9.E5.9D.97.E7.A1.AC.E5.BA.A6)的“硬度”一致

- 如果设置为 `true`，方块会采用默认的破坏时间。

- 如果设置为 `false`，方块将不可被挖掘破坏。

- 如果省略该组件，则方块同样会使用默认的破坏时间。

- 如果类型为object，则是以下参数：

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| seconds_to_destroy | 浮点数 | 0.0 | 设置方块的硬度，实际破坏时间 = 1.5 × seconds_to_destroy。 |

此组件需要在`format_version`大于等于1.19.20的方块行为中代替[minecraft:destroy_time](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/1-json-zujian.html###minecraft:destroy_time)使用。

主要用于[挖掘](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/2-gongneng.html#wajue)的功能

### minecraft:block_light_emission

可用于设置方块亮度，取值范围为[0, 1]。关于亮度及方块光源可参考[官方wiki](https://minecraft-zh.gamepedia.com/%E4%BA%AE%E5%BA%A6)

主要用于[亮度](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/2-gongneng.html#liangdu)的功能

### minecraft:light_emission

可用于设置方块亮度, 取值范围为[0, 15]。此组件需要在`format_version`大于等于1.19.20的方块行为中代替 [minecraft:block_light_emission](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/1-json-zujian.html###minecraft:block_light_emission)使用。 关于亮度及方块光源可参考[官方wiki](https://minecraft-zh.gamepedia.com/%E4%BA%AE%E5%BA%A6)

主要用于[亮度](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/2-gongneng.html#liangdu)的功能

### minecraft:explosion_resistance

可用于设置爆炸抗性。原版方块的爆炸抗性见[官方wiki](https://minecraft-zh.gamepedia.com/%E7%88%86%E7%82%B8#.E7.88.86.E7.82.B8.E6.8A.97.E6.80.A7)

### minecraft:destructible_by_explosion

可用于控制挖掘所需的时间。该值的含义与[官方wiki](https://minecraft-zh.gamepedia.com/%E6%8C%96%E6%8E%98#.E6.96.B9.E5.9D.97.E7.A1.AC.E5.BA.A6)的“硬度”一致

- 如果设置为 `true`，方块会采用默认的爆炸抗性。

- 如果设置为 `false`，方块将不可被爆炸破坏。

- 如果省略该组件，则方块同样会使用默认的爆炸抗性。

- 如果类型为object，则是以下参数：

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| explosion_resistance | 浮点数 | 0.0 | 设置方块的爆炸抗性，实际爆炸抗性 = 5 × explosion_resistance。 |

此组件需要在`format_version`大于等于1.19.20的方块行为中代替[minecraft:explosion_resistance](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/1-json-zujian.html###minecraft:explosion_resistance)使用。

原版方块的爆炸抗性见[官方wiki](https://minecraft-zh.gamepedia.com/%E7%88%86%E7%82%B8#.E7.88.86.E7.82.B8.E6.8A.97.E6.80.A7)

### minecraft:block_light_absorption

可用于设置方块的透光率。具体可参考[官方wiki](https://minecraft-zh.gamepedia.com/%E4%BA%AE%E5%BA%A6#.E9.98.BB.E7.A2.8D.E5.85.89.E7.85.A7.E7.9A.84.E6.96.B9.E5.9D.97)

默认为不透光。

主要用于[亮度](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/2-gongneng.html#liangdu)的功能

### minecraft:light_dampening

可用于设置方块吸光程度, 取值范围为[0, 15]。此组件需要在 `format_version`大于等于1.19.20的方块行为中代替[minecraft:block_light_absorption](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/1-json-zujian.html###minecraft:block_light_absorption)使用。 关于亮度及方块光源可参考[官方wiki](https://minecraft-zh.gamepedia.com/%E4%BA%AE%E5%BA%A6)

主要用于[亮度](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/2-gongneng.html#liangdu)的功能

### minecraft:map_color

可用于设置方块显示在地图上的颜色

### minecraft:display_name

指定语言文件键，用于映射鼠标悬停在物品栏和快捷栏中的方块物品上时显示的文本。如果给定的字符串无法解析为本地字符串，则将显示给定的原始字符串。使用需要方块行为的 `format_version`大于等于1.19.60。

### netease:portal

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| particle_east_west | string |  | 可选，对应于粒子json文件中的identifier，用于控制方块与Z轴同向时播放的粒子特效 |
| particle_north_south | string |  | 可选，对应于粒子json文件中的identifier，用于控制方块与X轴同向时播放的粒子特效 |
| target_dimension | int |  | 必须设置，用于控制进入传送门方块后到达的目标维度 |

- **自定义传送门方块的base_block需要设为portal。**

- 粒子特效应放置于`resource/particles`，粒子特效编写可参考[官方关于粒子组件的说明](https://learn.microsoft.com/en-us/minecraft/creator/reference/content/particlesreference/particlecomponentlist?view=minecraft-bedrock-stable)。

- **目标维度为0或3-20的整数或者大于21的新版自定义维度的数值，1（下界）和2（末地）会被视作0来处理。**

### netease:mob_spawner

可在netease:mob_spawner组件中设置刷怪的类型，目前支持原生生物、微软自定义生物。

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| type | string |  | 必须设置，用于控制生成的生物类型 |

- 原生生物type为"minecraft:Namespaced ID"，如"minecraft:parrot"，Namespaced ID可参考[官方wiki](https://zh.minecraft.wiki/w/%E5%9F%BA%E5%B2%A9%E7%89%88%E6%95%B0%E6%8D%AE%E5%80%BC/%E5%AE%9E%E4%BD%93ID)中各Mob的详细信息。

- 微软自定义生物type为"minecraft:entity"中"description"的"identifier"项，可参考[自定义生物文档](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/3-zidingyishengwu/01-zidingyijichushengwu.html)及[CustomBlocksMod](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/13-mozu-sdk-biancheng/60-demo-shili.html#CustomBlocksMod)中的customblocks_test_mobspawner1.json。

- 自定义刷怪箱方块的base_block需要设为mob_spawner。

### netease:water_destory

可在netease:water_destory组件中设置是否无法摆放在水源和流水方块中，如果设置为true，会被流水摧毁。

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| value | bool |  | 必须设置，用于设置无法摆放在水源和流水方块中 |

- 可以在方块的loottable中设置被水流摧毁后的掉落物

### netease:water_only

可在netease:water_only组件中设置是否必须放置在水中。

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| value | bool |  | 必须设置，用于设置是否必须放在水中。 |

### netease:water_source

可在netease:water_source组件中设置是否在水源方块中表现为含水。

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| value | bool |  | 必须设置，是否在水源方块中表现为含水。 |

### netease:water_flow_source

可在netease:water_flow_source组件中设置是否在水源和流水方块中表现为含水。

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| value | bool |  | 必须设置，是否在水源和流水方块中表现为含水。 |

### netease:snow_recover_able

可在netease:snow_recover_able组件中设置方块是否能含雪。

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| value | bool |  | 必须设置，用于设置方块是否能含雪 |

- 目前自定义含雪方块和方块实体不兼容(包括自定义方块实体，自定义刷怪箱等)，请不要一起使用。

### netease:can_built_over

可在netease:can_built_over组件中设置在放置其他方块时，如果该位置已有含netease:can_built_over配置的方块，其他方块能否和放置在此方块中。

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| value | bool |  | 必须设置，用于设置在放置其他方块时，如果该位置已有含netease:can_built_over配置的方块，其他方块能否和放置在此方块中 |

### netease:tier

用于设置与挖掘相关的属性

主要用于[挖掘](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/2-gongneng.html#wajue)的功能

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| digger | string |  | 必须设置。表示方块使用此工具挖掘时有速度加成。 可选的值有： shovel：铲 pickaxe：镐 hatchet：斧 hoe：锄 |
| destroy_special | bool | false | 可选。当设置为true时，表示只有使用digger设置的工具进行挖掘才会产生掉落物。 |
| level | int | 0 | 可选。当destroy_special为true时才会生效。表示挖掘所需的工具等级，若手持工具等级小于该值，则不会产生掉落物。 原版工具的等级： 空手/其他非工具物品：0 木制/金制工具：0 石制工具：1 铁制工具：2 钻石工具：3 |

### netease:aabb

用于设置方块的碰撞盒

**注意事项：**

1. 无碰撞箱的方块请将collision的每个项都设置为0

1. 有碰撞箱的方块，clip的范围需要小于或等于collision的范围，否则弹射物命中时会异常

1. aabb的min不要小于[-1, -1, -1]，max不要大于[2, 2, 2]

可参考[CustomBlocksMod](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/13-mozu-sdk-biancheng/60-demo-shili.html#CustomBlocksMod)的customblocks_model_flower及customblocks_model_wire方块。

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| collision | object或array |  | 计算与物体碰撞时用的碰撞盒 |
| clip | object或array |  | 计算射线检测时用的碰撞盒。如准心选取及弹射物碰撞。（那么当该AABB没有体积时，准心与弹射物都会无视这个方块） |

当collision或clip为object时，用于表示恒定大小的单一碰撞盒，结构为：

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| min | array(float) | [0, 0, 0] | min的三个值必须小于等于max的三个值 |
| max | array(float) | [1, 1, 1] |  |

当collision或clip为array时，用于可变化的多个碰撞盒的组合，通常用于可变化的自定义方块模型。元素的结构为：

|  | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| enable | molang | true | 控制是否开启该碰撞箱目前仅支持is_connect查询，详见netease:connection |
| min | array(float) | [0, 0, 0] | min的三个值必须小于等于max的三个值 |
| max | array(float) | [1, 1, 1] |  |

### netease:face_directional

用于设置方块的多面向

主要用于[多面向](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/2-gongneng.html#duomianxiang)的功能

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| type | string |  | direction：四面向方块facing_direction：六面向方块 |

### netease:fuel

可燃类物品组件。允许该方块物品作为燃料在熔炉中燃烧

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| duration | float | 0 | 可填， 该物品可提供的熔炉燃烧时长（秒）。 |

### netease:render_layer

用于设置方块渲染时使用的材质

可参考[CustomBlocksMod](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/13-mozu-sdk-biancheng/60-demo-shili.html#CustomBlocksMod)的customblocks:customblocks_model_flower方块。

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| value | string |  | 目前支持的材质有： opaque：不透明，即“terrain_opaque”材质。默认为此项 alpha：全透明，即“terrain_alpha”材质，如火焰，该材质用于异形方块，用在方块类上但与其他方块重合时会出现闪烁，可以使用no_crop_face_block组件避免闪烁。 blend：半透明，即“terrain_blend”材质，如彩色玻璃。 optionalAlpha：局部透明，与alpha不同，alpha超过一定距离将不渲染，而optionalAlpha不会，能配合no_crop_face_block组件实现原版叶子效果。 |

### netease:solid

用于设置方块是否为实心方块主要与生物在方块内时是否受到窒息伤害有关。

使用了这个组件，自定义方块将不会产生阴影。

可参考[CustomBlocksMod](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/13-mozu-sdk-biancheng/60-demo-shili.html#CustomBlocksMod)的customblocks:customblocks_model_flower方块。

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| value | bool | true | 为true时，生物在方块内会受到窒息伤害为false时，生物在方块内不会受到窒息伤害 |

### netease:pathable

用于设置游戏内AI在进行寻路时，方块是否被当作障碍物。

可参考[CustomBlocksMod](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/13-mozu-sdk-biancheng/60-demo-shili.html#CustomBlocksMod)的customblocks:customblocks_model_flower方块。

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| value | bool | false | 为true时，寻路时被当作空气为false时，寻路时被当作障碍物，并且可在其上方行走 |

### netease:block_entity

用于给自定义方块添加[自定义方块实体](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/4-zidingyifangkuaishiti.html)。

可参考[CustomBlocksMod](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/13-mozu-sdk-biancheng/60-demo-shili.html#CustomBlocksMod)的customblocks:customblocks_test_block_entity方块。

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| tick | bool | false | 为true时，当玩家进入方块tick范围时，该方块每秒会发送20次ServerBlockEntityTickEvent事件 为false时，该方块不会发送ServerBlockEntityTickEvent事件 |
| client_tick | bool | false | 为true时，当玩家进入方块tick范围时，该方块每秒会发送20次ModBlockEntityTickClientEvent事件 为false时，该方块不会发送ModBlockEntityTickClientEvent事件 |
| movable | bool | true | 为true时，该方块可被粘性活塞拉回为false时，该方块不可被粘性活塞拉回 |

### netease:random_tick

用于给自定义方块定义是否可以随机tick，并且设置该tick事件是否发送到脚本层。

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| enable | bool | false | 方块是否随机tick |
| tick_to_script | bool | false | 是否发送事件 BlockRandomTickServerEvent 到python脚本 |

### netease:block_animate_random_tick

频率更高的方块tick，用于实现类似樱花树叶的方块特效。给自定义方块配置该组件后，开发者可以在**客户端**监听[ BlockAnimateRandomTickEvent ](https://mc.163.com/newdev/docs/mcdocs/1-ModAPI/事件/方块.html#blockanimaterandomtickevent)事件给方块附加逻辑。

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| trigger_rate | float | 0.1 | 触发率 |
| send_event | bool | true | 触发BlockAnimateRandomTickEvent事件 |

该组件采用了和原版樱花树叶/末地烛相同的逻辑，支持无需方块实体即可tick，且性能开销低。不建议在事件里将数据传给服务端，因为每个玩家客户端tick到的方块都是随机的，可能相同也可能不同。

**方块离玩家越近，触发频率越大**，当方块距离玩家16个方块以内时，如果设置trigger_rate为1，几乎每秒都能触发，原版樱花树叶的触发率为0.1，约等于总是10%的概率触发落叶。随着方块离玩家越远，触发几率也会递减。最大触发距离为32-40格，32是玩家静止不动时的值，玩家移动时，最多可能有8个方块距离的偏移。

**设备性能越好，触发频率越大**，游戏引擎会记录帧耗时，超时的tick不会触发Python事件，避免大量方块同时tick导致卡顿。

### netease:redstone_property

用于给自定义方块设置红石属性

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| value | str | None | 目前只支持break_on_push，设置之后，方块可以被活塞破坏变成掉落物，否则，方块会被活塞推动而不破坏 |

### netease:neighborchanged_sendto_script

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| value | bool | false | 方块周围环境变化是否发送事件 BlockNeighborChangedServerEvent 到脚本层 |

### netease:connection

用于给自定义方块定义“连接”属性

使用枚举的方式配置该方块与哪些方块具有“连接”属性，并且此属性是单向的。不支持附加值。

由于方块更新的特性，“床”和“旗帜”方块在区块边缘放置时，与其他方块会出现连接失败。

可参考[CustomBlocksMod](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/13-mozu-sdk-biancheng/60-demo-shili.html#CustomBlocksMod)的customblocks_model_wire方块。

| 键 | 类型 | 解释 |
| --- | --- | --- |
| blocks | array(string) | 数组元素为方块的identifier |

目前该属性只用于[netease:aabb](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/1-json-zujian.html#netease_aabb)及[自定义方块模型](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/5-zidingyifangkuaimoxing.html)的is_connect查询：

| 名称 | 解释 |
| --- | --- |
| query.is_connect | 传入一个参数，返回该方块与对应临面上的方块是否有connection属性参数取值与对应的面： 0-down面， 1-up面， 2-north面， 3-south面， 4-west面， 5-east面。 |

### netease:redstone

用于配置自定义红石源与自定义红石机械元件；

可以配置自定义红石的类型，如红石源或者红石机械元件；

可以配置初始信号强度，默认为15。

| 键 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| type | str |  | 红石类型： producer：红石源 consumer：红石机械元件 |
| strength | int | 15 | 红石信号值，范围[0,15] |

### netease:listen_block_remove

用于配置自定义方块是否监听方块的[ BlockRemoveServerEvent ](https://mc.163.com/newdev/docs/mcdocs/1-ModAPI/事件/方块.html#blockremoveserverevent)事件

| 键 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| value | bool | false | 是否监听事件 |

### netease:may_place_on

用于配置自定义方块可存在于哪些方块的上面。

会生效于玩家右键放置方块时；以及已存在的方块下方的方块发生改变时。

可参考CustomBlocksMod示例中的customblocks_model_flower

| 键 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| block | list(str) |  | 方块identifier的列表。这些方块的所有方块状态都可放置 |
| block_state | list(object) |  | 方块状态的列表。每个元素只对应一个特定的方块状态，如果方块有多个种类的状态，需要考虑排列组合的所有情况最终可在上面放置的方块是block字段与block_state字段的并集 |
| spawn_resources | bool | true | 已存在的方块因下方的方块发生改变而被破坏时，是否生成掉落物 |

### netease:fire_resistant

用于配置自定义方块是否防火。

设置为防火时，方块的掉落物会与下界合金一样，不会被火烧毁，掉进岩浆时会弹走。

可参考CustomBlocksMod示例中的customblocks_test_ore

| 键 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| value | bool |  | 是否防火 |

### netease:block_properties

用于配置自定义方块的方块属性

这些方块属性可以叠加，主要用于引擎对一些方块特性逻辑的判断

可参考CustomBlocksMod示例中的customblocks_slime、customblocks_flower_extend

| 键 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| properties | array |  | 所有属性字符串 |

其中properties数组目前支持以下字符串填充

| 键 | 说明 |
| --- | --- |
| piston_block_grabber | 被活塞推动时是否带动旁边方块 |
| slime | 主要用于变为移动方块（例如被活塞推）时修改对实体力的计算 |
| breaks_when_fallen_on_by_heavy | 当重力方块结束下落在该方块位置后，自身是否被毁坏 |

如果方块碰撞盒体积使用netease:aabb或minecraft:entity_collision改小可能会导致无法触发（目前可参考范围是边长0.4以下不会触发）。

### netease:on_stand_on

用于触发实体站在方块上的事件

可参考CustomBlocksMod示例中的customblocks_slime，利用了该事件组合做出了个模拟原版粘液块的效果。

| 键 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| send_python_event | bool |  | 是否发送事件至python |

当send_python_event为true时，该方块会触发OnStandOnBlockClientEvent、OnStandOnBlockServerEvent事件。

如果方块碰撞盒体积使用netease:aabb或minecraft:entity_collision改小可能会导致无法触发（目前可参考范围是边长0.4以下不会触发）。

### netease:on_before_fall_on

用于触发实体刚下落至方块的事件，主要用于伤害计算

可参考CustomBlocksMod示例中的customblocks_slime，利用了该事件组合做出了个模拟原版粘液块的效果。

如果方块碰撞盒体积使用netease:aabb或minecraft:entity_collision改小可能会导致无法触发（目前可参考范围是边长0.4以下不会触发）。

### netease:on_after_fall_on

用于触发实体下落至方块后的事件，主要用于力的计算

可参考CustomBlocksMod示例中的customblocks_slime，利用了该事件组合做出了个模拟原版粘液块的效果。

如果方块碰撞盒体积使用netease:aabb或minecraft:entity_collision改小可能会导致无法触发（目前可参考范围是边长0.4以下不会触发）。

### netease:on_entity_inside

用于触发实体碰撞盒所在位置有方块时的事件（判断位置逻辑有无方块，与方块碰撞盒大小无关）。

当send_python_event为true时，该方块会触发OnEntityInsideBlockClientEvent、OnEntityInsideBlockServerEvent事件。

### netease:on_step_on

用于触发实体刚移动至一个实心方块上的事件

可参考CustomBlocksMod示例中的customblocks_slime，在触发该事件时进行了日志打印

### netease:on_step_off

用于触发实体刚离开一个实心方块上的事件

可参考CustomBlocksMod示例中的customblocks_slime，在触发该事件时进行了日志打印

### netease:block_random_offset

用于设置方块的偏移，能实现原版花朵的偏移效果。

注意：制作可偏移方块时，请尽量配套使用方块模型，当使用贴图方块随机偏移时，若相邻方块是不透明方块，则该方块对应的面会被裁切渲染！！普通贴图方块的物品栏渲染也可能会有异常！！

该组件会把方块的材质设置为透明，且不可与netease:render_layer的不透明材质一起共用，否则会出现渲染错误

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| x_scope | [float,float] | [0,0] | x轴方向的偏移范围，size为2的array，取值范围为0.0~1.0，如果两个值相同则为指定点 |
| z_scope | [float,float] | [0,0] | z轴方向的偏移范围，size为2的array，取值范围为0.0~1.0，如果两个值相同则为指定点 |

### netease:block_chest

用于给方块添加箱子功能，使用了该组件会创建一个block_entity方块，会与其他block_entity逻辑有冲突，请谨慎使用。

该组件会覆盖带有base_block及其相关组件的功能。

使用了这个组件后请勿再配置netease:face_directional。

使用SetBlockNew接口创建自定义箱子的时候，需要先调用一次SetBlockNew将目标位置方块设置为Air，再使用AddTimer延后调用SetBlockNew创建自定义箱子

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| custom_description | str |  | 箱子UI上面显示的箱子名称，不填为空 |
| chest_capacity | int |  | 必填，箱子的容量行数，取值范围1-8，如果can_pair取值为true且该值大于4，将自动变为4 |
| can_pair | bool | false | 是否可以与隔壁箱子组合，合成一个大箱子 |
| is_shulker_box | bool | false | 是否为潜影盒箱子，如果开启摧毁方块将不会掉落，与原版潜影盒功能相同，无法与隔壁箱子进行组合 |
| mute | bool | true | 是否关闭箱子开启与关闭时的音效 |
| can_be_blocked | bool | false | 是否能被阻挡，即箱子上面有阻挡的方块时能否打开箱子 |
|  |  |  |  |

### netease:block_container

[自定义容器](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/3-teshufangkuai/11-zidingyirongqi.html)组件，使用时需要将base_block设为netease_container。相比[netease:block_chest](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/1-json-zujian.html#netease-block-chest)，该组件支持使用资源包UI Json配置方块打开后的UI界面，方便开发者制作自定义熔炉等界面，而无需考虑复杂的交互逻辑，数据同步逻辑等。

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| custom_description | str |  | 容器ui打开时的title（复用原版ui时生效） |
| screen_name | str |  | 交互方块时打开的ui，形如namespace.screenName |
| container_size | int |  | 方块容器能够存放的物品槽位数量，取值范围1-108，需与ui槽位匹配。若ui槽位大于配置容量，超过配置的部分无法放入物品；若ui槽位小于配置容量，按shift可放入，但无法在ui中显示 |

### netease:no_crop_face_block

该组件能实现当两个方块相邻时，相邻面渲染其中一个方块的一面，与原版2个叶子方块相邻效果一致，不会把相邻面都裁剪掉

为了避免相邻面变黑需要在配置中新增minecraft:block_light_absorption组件并将值设置为0。

需要配合netease:render_layer使用，使用 optionalAlpha 能实现原版的叶子方块效果，使用 alpha 超过一定距离后方块将不渲染。

该组件无参数，直接在JSON按下面格式写即可调用：

```json
"components": {
   "netease:no_crop_face_block":{}
 }
```

### netease:custom_tips

该组件用于自定义方块Item的物品信息描述，与自定义物品中的 netease:customtips 作用相同

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| value | str | 物品名称 | 物品的描述信息 |

### netease:connected_texture

用于给自定义方块配置连接纹理，可根据方块各面周围的邻接方块自动切换对应的贴图格位，实现无缝玻璃、立柱封口、墙面或地面连续拼接等效果。

**注意事项：**

1. 需要方块行为包的`format_version`大于等于1.21.130，且方块必须同时配置minecraft:geometry（如`"minecraft:geometry.full_block"`或自定义方块模型）和minecraft:material_instances组件；仅通过blocks.json配置贴图或仅使用minecraft:unit_cube的方块不会生效。

1. 注意与[netease:connection](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/1-json-zujian.html#netease_connection)区分：netease:connection用于自定义方块模型骨骼和[netease:aabb](https://mc.163.com/newdev/docs/mcguide/20-wanfakaifa/15-zidingyiyouxineirong/2-zidingyifangkuai/1-json-zujian.html#netease_aabb)的is_connect查询；netease:connected_texture用于渲染时按邻接方块自动切换贴图。

1. 手持、物品栏图标、掉落物等物品形态不会触发连接纹理，而是显示minecraft:material_instances中的基础贴图，建议为基础材质配置独立的单格贴图。

1. 连接纹理贴图不支持PBR材质（含法线、MER等层的`.texture_set.json`）；启用连接纹理的面会自动忽略randomize_uv_rotation及基础材质自带变体。

该组件支持按材质实例简写（填写material_instances）和按规则列表（填写rules）两种配置方式，二选一使用，不可混用：

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| material_instances | object |  | 简写方式必填（最多32项），不可与rules同用。键为材质实例名（对应minecraft:material_instances中的键名、六朝向名down/up/north/south/west/east，或*表示其余未指定的面）；值为terrain_texture.json中声明了netease:ct_layout的贴图资源名（字符串或{"sheet": "资源名"}） |
| connects_to | array |  | 简写方式可选（最多16项），不可与rules同用。定义所有面共用的连接目标条件，详见下方connects_to说明 |
| rules | array(object) |  | 规则列表方式必填（最多32条），不可与material_instances或顶层connects_to同用。按数组顺序匹配，第一条命中该面的规则生效 |
| connection_states | object |  | 可选，两种方式均可使用。通过方块自身的布尔状态控制6个方向的连接，需同时填写down、up、north、south、west、east六个键（值均为对应的布尔方块状态名），仅当当前方块出向状态与相邻方块反向状态均为true时才允许连接 |

其中rules数组中每条规则的结构为：

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| on | object |  | 可选，筛选该规则生效的面，省略时匹配所有面；同时填写多个筛选字段时需全部满足 |
| sheet | string |  | 必须设置，对应terrain_texture.json中声明了netease:ct_layout的贴图资源名 |
| connects_to | array |  | 可选（最多16项），该规则的连接目标条件，详见下方connects_to说明 |
| connection_layer | string |  | 可选，向邻居宣告的连接层名称。并排相邻方块上朝向相同世界方向的面若选中了相同connection_layer的规则，无需在connects_to中互相指定即可相连 |
| occlusion | bool | true | 可选，当紧邻方块沿当前绘制面法线前方一格的方块也满足当前规则连通条件时，是否断开与该紧邻方块的连接（用于避免立体拐角处错连） |

on的结构为：

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| instances | array(string) |  | 可选（最多16项），匹配的材质实例名列表（可填minecraft:material_instances键名、六朝向名或*） |
| faces | array(string) |  | 可选，方块旋转或变换前的模型局部朝向，可选值：down、up、north、south、west、east |
| world_faces | array(string) |  | 可选，方块旋转或变换后的世界朝向，可选值：down、up、north、south、west、east |

connects_to用于定义面与哪些邻居方块相连，多项之间为或（OR）关系。省略时默认仅连接相同identifier的方块；一旦填写，将仅按列表（及同connection_layer）匹配，若仍需与自身相连需将自身identifier一并写入。数组元素可直接填目标方块的identifier字符串（如`"minecraft:glass"`），也可填object（以下条件至少填一项，多项需同时满足）：

| 键 | 类型 | 默认值 | 解释 |
| --- | --- | --- | --- |
| name | string |  | 可选，目标方块的identifier |
| tag | string |  | 可选，目标方块携带的方块标签（tag） |
| states | object |  | 可选（最多16项），目标方块需满足的方块状态键值对，值支持string、bool或int |
| agree_on | array(string) |  | 可选（最多16项），目标方块与当前方块需取相同值的方块状态名列表 |
| at | string | neighbour | 可选，检测位置： neighbour：紧邻一格的方块 in_front：紧邻方块沿当前绘制面法线方向前方一格的方块 |

行为包中引用的贴图资源名需要在资源包的`textures/terrain_texture.json`中通过netease:ct_layout指定切格布局（各布局格位顺序与Java版机械动力Create模组一致）：

| 布局值 | 切格尺寸 | 解释 |
| --- | --- | --- |
| horizontal | 2×2（4格） | 仅检测左右邻接：第1行=[孤立, 仅连右]；第2行=[仅连左, 左右全连]。适合横梁、水平条带 |
| vertical | 2×2（4格） | 仅检测上下邻接：第1行=[孤立, 仅连上]；第2行=[仅连下, 上下全连]。适合立柱、垂直管道 |
| cross | 4×4（16格） | 检测上下左右4邻接：第1行=[无, 上, 下, 上下]；第2行=[左, 上左, 下左, 上下左]；第3行=[右, 上右, 下右, 上下右]；第4行=[左右, 上左右, 下左右, 四向全连] |
| rectangle | 4×4（16格） | 检测上下左右4邻接，适合九宫格边框与连片方块：第1~3行第2~4列为完整3×3外框与中心；第1列第1~3行为单格宽竖条（顶、中、底）；第4行第2~4列为单格高横条（左、中、右）；第4行第1列为孤立单格 |
| omnidirectional | 8×8（47有效格） | 检测上下左右及四个斜向共8邻接（斜角仅在相邻两侧正交均连通时生效），支持内拐角拼接：1~4行1~4列同cross（无斜角）；2~3行5~6列为双邻加夹角（第2行=[上左+左上, 下左+左下]，第3行=[上右+右上, 下右+右下]）；5~8行1~3列依次为缺右、缺左、缺下、缺上四组三邻加内角（5~6行按[下内角, 上内角, 双内角]，7~8行按[左内角, 右内角, 双内角]）；4~7行4~7列为四向全连加内角，4~7列对应顶角[无, 右上, 左上, 双上角]，4~7行对应底角[无, 左下, 右下, 双下角]；其余17格无需绘制 |

- 源贴图须为未压缩格式，且宽高均须为布局边长（2、4或8）的整数倍。

- 支持通过`"textures": {"variations": [{"path": "...", "weight": 1}]}`配置随机变体贴图，需满足变体数 × 布局总格位数 ≤ 256（即2×2最多64个、4×4最多16个、8×8最多4个，超出部分会被忽略）。

- 声明了netease:ct_layout的贴图即使未被方块引用也会切格占用图集空间，不使用的声明请及时移除；8×8布局占用图集较大，过多使用可能导致低端设备贴图降质。

配置示例（简写形态）：

行为包`netease_blocks/ct_glass.json`：

```json
{
  "format_version": "1.21.130",
  "minecraft:block": {
    "description": {
      "identifier": "my_mod:ct_glass",
      "menu_category": {
        "category": "construction"
      }
    },
    "components": {
      "minecraft:geometry": "minecraft:geometry.full_block",
      "minecraft:material_instances": {
        "*": {
          "texture": "my_mod_ct_glass_base",
          "render_method": "blend"
        }
      },
      "netease:connected_texture": {
        "material_instances": {
          "*": "my_mod_ct_glass_sheet"
        },
        "connects_to": [
          "my_mod:ct_glass",
          "minecraft:glass"
        ]
      }
    }
  }
}
```

资源包`textures/terrain_texture.json`：

```json
{
  "resource_pack_name": "my_mod_rp",
  "texture_name": "atlas.terrain",
  "texture_data": {
    "my_mod_ct_glass_base": {
      "textures": "textures/blocks/ct_glass_base"
    },
    "my_mod_ct_glass_sheet": {
      "netease:ct_layout": "rectangle",
      "textures": "textures/blocks/ct_glass_sheet"
    }
  }
}
```
