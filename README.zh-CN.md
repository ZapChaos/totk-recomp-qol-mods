# 王国之泪 Recomp 体验优化模组

[English](README.md)

吹哨叫回马匹，从地图直达马背，或一眼看清装备还剩多少耐久。马匹伙伴和装备增强是两款独立的 TotK PC Recomp 社区模组，可任选其一，也可一起使用。

Beta 目标环境为 **Windows x64**、游戏 **1.4.3**、Recomp **0.5.2** 或 **0.5.3**。

## 马匹伙伴 · Horse Companion

从驿站领出登记马，按游戏原有的吹哨键。近马照常跑来，马太远或卡住时会尝试从安全位置召回。也可以在地图上选中马匹，选择「传送」，直接抵达马背。

三个版本任选一个。[完整版（推荐）](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/horse-v0.2.0-beta.1/Horse-Companion-0.2.0-beta.1-Full.zip) · [仅召马](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/horse-v0.2.0-beta.1/Horse-Companion-0.2.0-beta.1-Whistle-Only.zip) · [仅传送](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/horse-v0.2.0-beta.1/Horse-Companion-0.2.0-beta.1-Travel-Only.zip)

[马匹伙伴发布说明](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/tag/horse-v0.2.0-beta.1)

[在开阔地吹哨召马](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/horse-v0.2.0-beta.1/whistle.gif)

[二次吹哨主动召回](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/horse-v0.2.0-beta.1/rescue.gif)

[从地图传送到马背](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/horse-v0.2.0-beta.1/travel.gif)

## 装备增强 · Equipment Plus

用原有的排序键整理武器、弓和盾，排序偏好在背包、快捷栏和宝箱的满包取出界面之间共用。可把剩余耐久点数最低的装备排在最前，也可以从装备卡上的耐久条查看剩余比例。

三个版本任选一个。[完整版（推荐）](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/equipment-v0.1.0-beta.4/Equipment-Plus-0.1.0-beta.4-Full.zip) · [仅排序](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/equipment-v0.1.0-beta.4/Equipment-Plus-0.1.0-beta.4-Sorting-Only.zip) · [仅耐久条](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/equipment-v0.1.0-beta.4/Equipment-Plus-0.1.0-beta.4-Bars-Only.zip)

[装备增强发布说明](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/tag/equipment-v0.1.0-beta.4)

[在背包内切换排序](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/equipment-v0.1.0-beta.4/pouch.gif)

[快捷栏沿用背包的排序模式](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/equipment-v0.1.0-beta.4/quick.gif)

[装备卡上的剩余耐久条](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/equipment-v0.1.0-beta.4/bars.png)

## 安装

1. 备份存档并退出游戏。使用保留 build-kit 的标准 Recomp 安装。重建会替换主程序，已有的定制版请放在独立安装中。
2. 每个模组只下载一个玩家 ZIP。升级或换版本前，将旧模组目录整个移出 `mods`。安装马匹伙伴前，也要移出旧的独立召马或传送模组。
3. 把 `Horse Companion` 或 `Equipment Plus` 文件夹直接解压到 `mods`。检查对应的 `mods/Horse Companion/exefs/subsdk9` 或 `mods/Equipment Plus/exefs/subsdk9`。一起安装时，两者各用自己的文件夹。
4. 启动 Recomp，等待自动重建，在模组菜单确认已连同代码启用。停用后重启，或在退出 Recomp 后把模组文件夹移出 `mods`。

请避免与改动相同马匹角色、事件、排序逻辑或装备卡布局的模组混用。各发布页说明了功能限制，并提供对应源码包和 SHA-256 校验清单。

## 反馈

请附上游戏与 Recomp 版本、模组版本、其他已启用的模组和复现步骤。反馈马匹功能时请说明地形，以及登记马是否已经领出。反馈装备功能时请注明界面和装备类别。

[提交问题](https://github.com/ZapChaos/totk-recomp-qol-mods/issues/new)

项目代码采用 [GPL-2.0-only](https://github.com/ZapChaos/totk-recomp-qol-mods/blob/main/LICENSE) 许可。这是非官方项目，请使用自己的游戏文件和 Recomp 安装。
