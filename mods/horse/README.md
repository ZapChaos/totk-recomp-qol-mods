# Horse Companion · TotK Recomp

**0.2.0-beta.1** · Windows x64 · TotK 1.4.3 · Recomp 0.5.2 / 0.5.3

**只装一个版本。Install exactly one edition.** 版本名见 ZIP 文件名末尾和解压后的说明首行。Check the ZIP suffix or the first line of the installed README.

| ZIP | 吹哨召马 / Whistle | 马背传送 / Travel |
| --- | --- | --- |
| `Horse-Companion-0.2.0-beta.1-Full.zip` | ✓ | ✓ |
| `Horse-Companion-0.2.0-beta.1-Whistle-Only.zip` | ✓ | — |
| `Horse-Companion-0.2.0-beta.1-Travel-Only.zip` | — | ✓ |

## 安装与使用

测试版。请备份存档并退出游戏，使用保留 build-kit 的独立标准安装。首次加载会由 Recomp 自动重建主程序。**请勿覆盖已有的定制版。**

1. 如果装过旧版，先将 `Horse Companion`、独立召马和传送模组完整移出 `mods`。不要把新文件叠加到旧目录。
2. 把玩家 ZIP 中的 `Horse Companion` 直接放进 `mods`。检查 `mods/Horse Companion/exefs/subsdk9` 和 `mods/Horse Companion/romfs/System/Resource/` 下的一份容量表。无需另装工具。
3. 启动游戏并等待重建完成，在模组菜单确认代码已启用。不要选择「不使用代码」的模式。停用后重启游戏。

切换版本或卸载时，退出游戏，把整个 `Horse Companion` 移出 `mods`，再按需安装另一版并重启。三个版本共用目录、资源加载代码和事件表，同时安装会冲突。

**吹哨召马（Full、Whistle-Only）**　先在驿站领出登记马。在适宜骑乘的地表站稳，按一次原版吹哨键（默认手柄十字键下或主键区 4）。

- **自然跑来**　约 4 米内的马留在身边。约 4 至 50 米的马从原处跑来。
- **快速召回**　超过 50 米时，优先在镜头外约 8 米处找安全落点，再让马跑完最后一段。若马仍在镜头中且能听见口哨，先让它自然跑来。想更快见到它，可以把镜头转开。
- **自动脱困**　吹哨后留在附近等候。近马持续没有靠近时，插件会尝试一次安全召回。判断依据是马与吹哨点的距离变化，适用于落水、隔岸、卡在地形里等情况。
- **主动召回**　第一次吹哨后松开按键，等吹哨动作结束，间隔约 3 秒再吹一次。即使马已经开始跑，也能提前请求安全召回。距离约 4 米以内的马留在身边。
- **没有安全落点**　转动镜头，或离开岸边和陡坡，到开阔地站稳后重新吹哨。拖着物体、正在骑乘或没有领出马时不会强行搬移。

**马背传送（Full、Travel-Only）**　在允许传送的场景打开游戏地图，选中已从驿站领出的马，确认并选择「传送」，到达时已在马背上。

本模组不依赖 Equipment Plus。请避免同时启用修改玩家或马匹角色包、相关事件、事件表和相同资源加载函数的模组。原始文件变化会导致部分改动无法应用。此版本仅面向以上游戏和 Recomp 版本。

## Direct install

Back up saves and exit the game. Use a separate standard installation with its build kit. Recomp rebuilds the executable on first launch, so keep custom builds separate. Move all earlier horse mods outside `mods` first. Extract the player archive directly into `mods`. Expect `Horse Companion/exefs/subsdk9` and one resource size table under `Horse Companion/romfs/System/Resource/`. No separate installer is required. Check the mod's code is active after the rebuild. Restart after disabling it.

To switch editions or uninstall, exit the game and move the entire `Horse Companion` folder outside `mods`. Install your preferred edition if needed and restart. Editions share event tables and load hooks. Never stack or merge them. Equipment Plus is optional. Avoid other mods changing the same actors, events, tables or load functions.

**Whistle (Full, Whistle-Only)**. Take out a registered horse at a stable. Whistle once on suitable open ground and stay nearby. Horses within about 4 m stay close. Up to 50 m, the horse approaches naturally. Beyond 50 m, the plugin looks for a safe spot off camera for a short run to you. A visible horse within earshot can keep approaching naturally until you look away. If the horse stops approaching, the plugin tries one safe recall. To request it sooner, release the button and whistle again after the first animation ends, about three seconds apart. If neither landing is safe, turn the camera or move onto open ground.

**Travel (Full, Travel-Only)**. Take out a registered horse at a stable. Where fast travel is allowed, select its icon on the in-game map and choose Travel to arrive on horseback.

## Source and license

非官方项目，自有代码采用 GPL-2.0-only。三个版本共用 `Horse-Companion-0.2.0-beta.1-Source.zip`。插件通过本地游戏文件在内存中重建资源，附带的小型容量表仅记录资源键和分配大小。玩家无需构建。

Unofficial project. Project code is licensed under GPL-2.0-only. See LICENSE and the matching Source ZIP. The source archive retains the MIT notice for the file reader in `exploration-map/app/LICENSE`. Game assets and names belong to their respective owners. The plugin contains change instructions, identifiers and modified fields. It reconstructs resources in memory using locally installed copies. The small accompanying size table contains only resource keys and allocation budgets.

## Build / 构建

维护者可用 Python 3.12 x64 和本地标准安装的 LLVM build-kit 从源码根目录构建。请指定游戏目录外尚不存在的输出目录，保留四份 ZIP 和 `SHA256SUMS.txt`。本地生成的参考资源、缓存和游戏文件仅供测试。

Build from the source root using Python 3.12 x64 and a local standard installation with its original files and LLVM build kit. Choose a new output folder outside the installation. Build dependencies are for maintainers only.

```powershell
python -m pip install --only-binary=:all: --require-hashes -r mods/requirements-win.txt
python -m pip install pyelftools==0.33
python -B -m mods.horse.standalone --game-root 'D:\TotK-Standard' --output 'D:\Horse-Release'
```

Keep the matching source archive and SHA256SUMS.txt alongside the three player archives. Do not redistribute locally generated overlays, game files, caches, or the development directory.

## 验证 / Verification

在源码根目录运行。第一组检查三版 ZIP、容量表、差分及插件指令。第二组用原始游戏资源逐项对比 C 代码输出。客体测试模拟系统服务，不包含实际游戏操作。请勿把参考资源放入游戏目录。

The first group checks all ZIPs, resource keys, deltas and ARM64 guest code with simulated services. The second compares every reconstructed resource against a private reference. These checks do not run the game. Keep all reference files outside the game.

```powershell
$env:TOTK_TEST_GAME_ROOT = 'D:\TotK-Standard'
python -m pip install unicorn==2.1.4 lz4
python -B -m unittest mods.horse.test_delta
python -B -m mods.horse.test_standalone --game-root $env:TOTK_TEST_GAME_ROOT --release 'D:\Horse-Release'

foreach ($mode in 'whistle', 'travel', 'whistle-travel') {
  $features = $mode.Split('-')
  $check = ".work/check/$mode"
  python -B -m mods.horse.delta --game-root $env:TOTK_TEST_GAME_ROOT --output "$check/horse_delta.inc" --features @features
  if ($LASTEXITCODE) { throw "Delta failed for $mode" }
  python -B -m mods.horse_assets --game-root $env:TOTK_TEST_GAME_ROOT --output "$check/reference" --features @features
  if ($LASTEXITCODE) { throw "Reference failed for $mode" }
  python -B mods/horse/test_resources.py --game-root $env:TOTK_TEST_GAME_ROOT --delta-dir $check --reference-romfs "$check/reference"
  if ($LASTEXITCODE) { throw "Guest resource check failed for $mode" }
}
```
