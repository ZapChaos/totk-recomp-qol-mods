# 王国之泪 Recomp 体验优化模组

[English](README.md)

用[马匹伙伴](#马匹伙伴--horse-companion)吹哨叫回远处的马，用[装备增强](#装备增强--equipment-plus)按剩余耐久排序、查看耐久条。两款模组可单独安装，也可一起使用。

<p align="center">
  <img src="https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/horse-v0.2.0-beta.1/whistle.gif" alt="在开阔地吹哨召马" width="410">
  <img src="https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/equipment-v0.1.0-beta.4/pouch.gif" alt="在背包内切换排序" width="410">
</p>

Beta 目标环境为 **Windows x64**、游戏 **1.4.3**、Recomp **0.5.2** 或 **0.5.3**。

## 马匹伙伴 · Horse Companion

从驿站领出登记马，按游戏原有的吹哨键。近马照常跑来，马太远或卡住时会尝试从安全位置召回。也可以在地图上选中马匹，选择「传送」，直接抵达马背。

三个版本任选一个。[完整版（推荐）](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/horse-v0.2.0-beta.1/Horse-Companion-0.2.0-beta.1-Full.zip) · [仅召马](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/horse-v0.2.0-beta.1/Horse-Companion-0.2.0-beta.1-Whistle-Only.zip) · [仅传送](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/horse-v0.2.0-beta.1/Horse-Companion-0.2.0-beta.1-Travel-Only.zip)

[马匹伙伴发布说明](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/tag/horse-v0.2.0-beta.1)

<details>
<summary>二次吹哨主动召回</summary>

![二次吹哨主动召回](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/horse-v0.2.0-beta.1/rescue.gif)

</details>

<details>
<summary>从地图传送到马背</summary>

![从地图传送到马背](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/horse-v0.2.0-beta.1/travel.gif)

</details>

## 装备增强 · Equipment Plus

用原有的排序键切换到耐久排序，剩余点数最少的装备排在最前。耐久条显示剩余比例，降到 20% 或以下时变为琥珀色。武器、弓和盾分别记住排序方式。背包、快捷栏和满包时的宝箱取出界面共用同一套设置。

三个版本任选一个。[完整版（推荐）](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/equipment-v0.1.0-beta.4/Equipment-Plus-0.1.0-beta.4-Full.zip) · [仅排序](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/equipment-v0.1.0-beta.4/Equipment-Plus-0.1.0-beta.4-Sorting-Only.zip) · [仅耐久条](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/equipment-v0.1.0-beta.4/Equipment-Plus-0.1.0-beta.4-Bars-Only.zip)

[装备增强发布说明](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/tag/equipment-v0.1.0-beta.4)

<details>
<summary>快捷栏沿用背包的排序模式</summary>

![快捷栏沿用背包的排序模式](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/equipment-v0.1.0-beta.4/quick.gif)

</details>

<details>
<summary>装备卡上的剩余耐久条</summary>

![装备卡上的剩余耐久条](https://github.com/ZapChaos/totk-recomp-qol-mods/releases/download/equipment-v0.1.0-beta.4/bars.png)

</details>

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
