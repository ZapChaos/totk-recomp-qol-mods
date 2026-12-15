# Equipment Plus • TotK Recomp

0.1.0-beta.4 · 游戏 1.4.3 · Recomp 0.5.2 / 0.5.3 · Windows x64

本版将武器、弓和盾的「按剩余耐久排序」改为**剩余点数少的排在前面**。例如 15/15 的装备排在 20/40 前面，即使前者的耐久条更长。升级后沿用已保存的排序模式。

## 直装版

三个版本只选一个。Full 同时开启排序和耐久条，Sorting-Only 只开启排序，Bars-Only 只显示耐久条。所有版本共用相同目录名，无需安装 Python、运行生成器或另装 Mod 管理器。

1. 备份存档，退出游戏。使用带 build-kit 的标准安装，勿直接覆盖定制版。Recomp 自动重建会替换主程序。
2. 把 ZIP 内的 `Equipment Plus` 整个目录放进游戏的 `mods` 目录。检查文件层级为 `mods/Equipment Plus/exefs/subsdk9`。不要额外套一层同名目录。
3. 启动游戏，等待 Recomp 自动重建。在模组菜单确认代码已启用。要停用时在菜单关闭并重启。更换版本前将原目录完整移出，再放入新版。

在背包、快捷栏或开宝箱时的满包取出界面按原排序键切换。近战武器依次按种类、强度、剩余耐久排序，弓和盾在强度与剩余耐久之间切换。三类装备分别记忆偏好，三个界面共用。排序后光标跟随原选中的装备，素材沿用游戏原生排序。

装备卡片上方的耐久条显示剩余比例，剩余 20% 及以下时变为琥珀色。

此包仅包含装备功能。避免与改动相同排序逻辑或卡片布局的模组叠加。停用不会撤销已保存的物品顺序。

## Direct install

Version 0.1.0-beta.4 sorts weapons, bows and shields by **fewest remaining durability points first** when you select durability sorting. An item at 15/15 comes before one at 20/40 even though its bar is longer. Your saved sorting modes carry over.

Choose **one** archive. Full includes sorting and durability bars. Sorting-Only and Bars-Only each enable just one feature. No separate launcher, Python or mod manager is needed.

Back up your saves and close the game. Use a standard installation with its build kit. Rebuilding can overwrite a custom executable. Put the single `Equipment Plus` folder from the ZIP into the game's `mods` folder. Verify `mods/Equipment Plus/exefs/subsdk9` and start Recomp. Let it rebuild and check the mod's code is active. To disable, switch it off and restart. Move the old folder outside `mods` before replacing it.

Use the normal sort button in the pouch, quick menu or equipment picker shown when you open a chest with a full pouch. Melee weapons cycle through type, strength and remaining durability. Bows and shields switch between strength and remaining durability. Each category remembers its mode across all three menus. The cursor follows the selected item. Materials keep the game's original sorting.

Bars show the fraction of durability left and turn amber at 20% or less. Avoid overlapping card or sorting mods. Disabling the plugin does not undo saved inventory changes.

Unofficial project. GPL-2.0-only. See LICENSE. Source is available in the matching Source archive on the same release page.

## Build / 仅供维护者

源码构建使用 Python 3.12 和 Recomp 0.5.2+a08476d1 或 0.5.3+63570a36 的 LLVM 工具链。请在源码包根目录运行以下命令，输出到新目录。

Run from the source root on Windows using Python 3.12 and a local Recomp 0.5.2+a08476d1 or 0.5.3+63570a36 build kit. The following command builds all three player ZIPs and the corresponding source archive in a fresh directory.

```powershell
python -m pip install pyelftools==0.33
python -B mods/equipment/standalone.py --game-root 'D:\TotK-Standard' --output 'D:\Equipment-Release'
```

Keep the source archive and SHA256SUMS.txt alongside the three player downloads. The Source archive is for developers. Do not install it under `mods`.
