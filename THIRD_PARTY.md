# Licensing and external inputs · 许可与外部输入

Original project code is licensed under [GPL-2.0-only](LICENSE). The local file reader
in `exploration-map/app/gamefiles.py` retains its [MIT notice](exploration-map/app/LICENSE).
The source tree includes the build scripts, linker script, plugin runtime and tests.
The file reader and layout helpers retain their source paths for compatibility with the build scripts.

Game files, the [Recomp build kit](https://github.com/valentderah/totk-pc-recomp),
Python and LLVM are supplied separately. Python build dependencies are listed in
[requirements-win.txt](mods/requirements-win.txt) and [BUILD.md](BUILD.md).
Unicorn and lz4 are optional test tools. These tools and dependencies retain their respective licenses.

Horse Companion reconstructs modified resources from the player's local files using a plugin with
change instructions, identifiers and changed fields. It also supplies a small resource size table.
Equipment Plus uses runtime hooks. The project license covers the project code only.
Game content, marks and gameplay captures remain subject to their respective rights.
This is an unofficial project, unaffiliated with Nintendo and the Recomp maintainers.

自有代码采用 GPL-2.0-only，保留文件读取器的 MIT 声明。玩家包不附游戏、Recomp 主程序、
完整角色包、事件文件、用户存档或开发工具。马匹插件包含差量指令、标识符和改动字段，
运行时使用本地原文件重建所需资源。游戏内容、商标和实机画面的权利归各自权利人所有。
