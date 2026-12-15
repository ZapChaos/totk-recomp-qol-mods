# Horse Companion · TotK Recomp

**0.2.0-beta.2** · Windows x64 · TotK 1.4.3 · Recomp 0.5.2 / 0.5.3

`Horse-Companion-0.2.0-beta.2.zip` 同时包含吹哨召马与马背传送。今后只维护这一版。

Horse Companion now ships as a single player ZIP with both whistle recall and map travel.

## 安装与使用

测试版。请备份存档并退出游戏，使用保留 build-kit 的独立标准安装。首次加载会由 Recomp 自动重建主程序。**请勿覆盖已有的定制版。**

1. 从任一旧版升级时，先将整个 `Horse Companion` 文件夹和旧的独立召马、传送模组移出 `mods`。不要把新文件叠加到旧目录。
2. 把玩家 ZIP 中的 `Horse Companion` 直接放进 `mods`。检查 `mods/Horse Companion/exefs/subsdk9` 和 `mods/Horse Companion/romfs/System/Resource/` 下的一份容量表。无需另装工具。
3. 启动游戏并等待重建完成，在模组菜单确认代码已启用。不要选择「不使用代码」的模式。停用后重启游戏。

卸载时退出游戏，将整个 `Horse Companion` 文件夹移出 `mods`，再重启游戏。

**吹哨召马**　先在驿站领出登记马。在适宜骑乘的地表站稳，按一次原版吹哨键（默认手柄十字键下或主键区 4）。

- **自然跑来**　约 4 米内的马留在身边。约 4 至 50 米的马从原处跑来。
- **快速召回**　超过 50 米时，优先在镜头外约 8 米处找安全落点，再让马跑完最后一段。若马仍在镜头中且能听见口哨，先让它自然跑来。想更快见到它，可以把镜头转开。
- **自动脱困**　吹哨后留在附近等候。近马持续没有靠近时，插件会尝试一次安全召回。判断依据是马与吹哨点的距离变化，适用于落水、隔岸、卡在地形里等情况。
- **主动召回**　第一次吹哨后松开按键，等吹哨动作结束，间隔约 3 秒再吹一次。即使马已经开始跑，也能提前请求安全召回。距离约 4 米以内的马留在身边。
- **没有安全落点**　转动镜头，或离开岸边和陡坡，到开阔地站稳后重新吹哨。拖着物体、正在骑乘或没有领出马时不会强行搬移。

**本次修复**　一次召马结束后，尤其是提示无法在这里召唤后，再次吹哨有时只会闪一下图标。本版修复了这个问题。换到开阔地重新吹哨时，模组会重新尝试召马，仍需找到安全落点。

**马背传送**　在允许传送的场景打开游戏地图，选中已从驿站领出的马，确认并选择「传送」，到达时已在马背上。

本模组不依赖 Equipment Plus。请避免同时启用修改玩家或马匹角色包、相关事件、事件表和相同资源加载函数的模组。原始文件变化会导致部分改动无法应用。此版本仅面向以上游戏和 Recomp 版本。

## Direct install

Back up saves and exit the game. Use a separate standard installation with its build kit. Recomp rebuilds the executable on first launch, so keep custom builds separate. Move all earlier horse mods outside `mods` first. Extract the player archive directly into `mods`. Expect `Horse Companion/exefs/subsdk9` and one resource size table under `Horse Companion/romfs/System/Resource/`. No separate installer is required. Check the mod's code is active after the rebuild. Restart after disabling it.

To upgrade from any previous edition, remove the entire old `Horse Companion` folder from `mods` before extracting the new one. Never merge the folders. To uninstall, move the folder out of `mods` while the game is closed, then restart. Equipment Plus is optional. Avoid other mods changing the same actors, events, tables or load functions.

**Whistle.** Take out a registered horse at a stable. Whistle once on suitable open ground and stay nearby. Horses within about 4 m stay close. Up to 50 m, the horse approaches naturally. Beyond 50 m, the plugin looks for a safe spot off camera for a short run to you. A visible horse within earshot can keep approaching naturally until you look away. If the horse stops approaching, the plugin tries one safe recall. To request it sooner, release the button and whistle again after the first animation ends, about three seconds apart.

**Fixed in beta.2.** After a recall ended, especially if you saw a message saying you couldn't call your horse there, the next whistle could just flash the icon. The mod now tries again on your next whistle. It still needs a safe landing spot. Turn the camera or move to open ground if the terrain blocks recall.

**Travel.** Take out a registered horse at a stable. Where fast travel is allowed, select its icon on the in-game map and choose Travel to arrive on horseback.

## Source and license

非官方项目，自有代码采用 GPL-2.0-only。源码包为 `Horse-Companion-0.2.0-beta.2-Source.zip`。插件通过本地游戏文件在内存中重建资源，附带的小型容量表仅记录资源键和分配大小。玩家无需构建。

Unofficial project. Project code is licensed under GPL-2.0-only. See LICENSE and the matching Source ZIP. The source archive retains the MIT notice for the file reader in `exploration-map/app/LICENSE`. Game assets and names belong to their respective owners. The plugin contains change instructions, identifiers and modified fields. It reconstructs resources in memory using locally installed copies. The small accompanying size table contains only resource keys and allocation budgets.

## Build / 构建

维护者可用 Python 3.12 x64 和本地标准安装的 LLVM build-kit 从源码根目录构建。请指定游戏目录外尚不存在的输出目录，保留玩家 ZIP、源码 ZIP 和 `SHA256SUMS.txt`。本地生成的参考资源、缓存和游戏文件仅供测试。

Build from the source root using Python 3.12 x64 and a local standard installation with its original files and LLVM build kit. Choose a new output folder outside the installation. Build dependencies are for maintainers only.

```powershell
python -m pip install --only-binary=:all: --require-hashes -r mods/requirements-win.txt
python -m pip install pyelftools==0.33
python -B -m mods.horse.standalone --game-root 'D:\TotK-Standard' --output 'D:\Horse-Release'
```

Keep the matching source archive and SHA256SUMS.txt alongside the player archive. Do not redistribute locally generated overlays, game files, caches, or the development directory.

## 验证 / Verification

在源码根目录运行。第一组检查玩家包和源码包、容量表、差分及插件指令。第二组用原始游戏资源逐项对比 C 代码输出。客体测试模拟系统服务，不包含实际游戏操作。请勿把参考资源放入游戏目录。

The first group checks all ZIPs, resource keys, deltas and ARM64 guest code with simulated services. The second compares every reconstructed resource against a private reference. These checks do not run the game. Keep all reference files outside the game.

```powershell
$env:TOTK_TEST_GAME_ROOT = 'D:\TotK-Standard'
python -m pip install unicorn==2.1.4 lz4
python -B -m unittest mods.horse.test_delta
python -B -m mods.horse.test_standalone --game-root $env:TOTK_TEST_GAME_ROOT --release 'D:\Horse-Release'

$check = Join-Path $PWD ('.work/check/' + [guid]::NewGuid())
python -B -m mods.horse.delta --game-root $env:TOTK_TEST_GAME_ROOT --output "$check/horse_delta.inc" --features whistle travel
if ($LASTEXITCODE) { throw 'Delta failed' }
python -B -m mods.horse_assets --game-root $env:TOTK_TEST_GAME_ROOT --output "$check/reference" --features whistle travel
if ($LASTEXITCODE) { throw 'Reference failed' }
python -B mods/horse/test_resources.py --game-root $env:TOTK_TEST_GAME_ROOT --delta-dir $check --reference-romfs "$check/reference"
if ($LASTEXITCODE) { throw 'Guest resource check failed' }
```
