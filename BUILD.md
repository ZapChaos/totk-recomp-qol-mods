# Build and test · 构建与验证

Horse Companion has one player ZIP with whistle recall and map travel. For Equipment Plus, choose one of the three editions.
These commands are for developers using Windows x64, Python 3.12 x64, game 1.4.3 and
the original Recomp build kit, either `0.5.2+a08476d1` or `0.5.3+63570a36`.

玩家直接使用马匹伙伴的单个安装包，装备增强三选一。以下步骤面向开发者，使用独立的标准安装。安装中应有未修改的
`romfs`、`exefs`、`totk-install.json` 和 `build-kit`。在源码根目录用 PowerShell 7 运行，
把示例替换为自己的路径。输出目录必须是游戏安装以外的新目录。

## Build four player archives

Use your own standard installation. The scripts read local inputs and write to new folders outside the game.
The two commands below build each mod from its exported source, including a corresponding Source ZIP and SHA-256 list.

```powershell
$Game = 'D:\TotK-Standard'
python -m venv .venv
$Py = '.\.venv\Scripts\python.exe'
& $Py -m pip install --only-binary=:all: --require-hashes -r mods/requirements-win.txt
& $Py -m pip install pyelftools==0.33
& $Py -B -m mods.horse.standalone --game-root $Game --output dist/horse
& $Py -B -m mods.equipment.standalone --game-root $Game --output dist/equipment
```

## Tests

The horse tests use simulated guest services. The layout test requires all six standard prompt overlays.
The C tests exercise sorting, preferences, card values and selection. Run the commands above before these tests.

```powershell
$env:TOTK_TEST_GAME_ROOT = $Game
& $Py -B -m unittest mods.tests.test_horse_assets mods.horse.test_delta
& $Py -m pip install unicorn==2.1.4 lz4
& $Py -B -m mods.horse.test_standalone --game-root $Game --release dist/horse
& $Py -B mods/equipment/layout/test_layout.py --game-root $Game --overlay-root $Game
$LLVM = Join-Path $Game 'build-kit\llvm'
New-Item -ItemType Directory -Force -Path .work | Out-Null
& "$LLVM\bin\clang.exe" -std=c11 -O2 -Wall -Wextra -Werror "--sysroot=$LLVM" -resource-dir "$LLVM\lib\clang\23" -I mods mods/equipment/sort/tests/test_sort.c -o .work/test_sort.exe
if ($LASTEXITCODE -eq 0) { & .\.work\test_sort.exe }
```

Run actual play tests on a separate installation and a copy of your profile.
See [Horse Companion](mods/horse/README.md) for the combined resource test,
and [Equipment Plus](mods/equipment/README.md) for the sorting rules.

模拟测试无法替代游戏内回放。请用独立安装和存档副本验证首次重建、启停、升级、卸载、召马、
马背传送、背包、快捷栏和满包取出界面。保留本地游戏文件、生成的参考资源与缓存，勿随源码上传。
