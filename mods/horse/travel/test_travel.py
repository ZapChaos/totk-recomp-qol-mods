"""Optional ARM64 regression checks for a staged travel or travel+whistle NSO.

Requires Unicorn 2 and the build kit's lz4 Python dependency. Executes the
plugin's real init, hooks, and 1.4.3 map/warp instructions in memory. Guest
services, data reads, event selection and the final event send are simulated.
No game process, saves, or changes to the supplied installation are needed.
"""

import argparse
from pathlib import Path
import struct
import sys


MAIN, PLUGIN, ALIAS = 0x7000000000, 0x7005000000, 0x100000000
HEAP = 0x7100000000
STACK, MAP, SEQUENCE, DATA, START = (HEAP + n for n in (0x80000, 0x81000, 0x83000, 0x87000, 0x89000))
HOOKS = (0x2154C68, 0x215622C, 0x2158008, 0x215B6B8, 0x215BEBC,
         0x1FD14C0, 0x1FD1644, 0x1FD1648, 0x1FD1658, 0x1FD165C)
PREFIX = "TotkCustomizations_HorseTravel"
DONORS = {"DmF_SY_WarpOut": "Arrive", "DmF_SY_WarpIn.110": "Depart",
          "DmF_SY_PadEnd.101": "PadEnd", "BreakawayFromSage": "Breakaway"}


def exercise(game_root, path, *, standalone=None):
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_INTR
    from unicorn.arm64_const import UC_ARM64_REG_PC, UC_ARM64_REG_SP, UC_ARM64_REG_X0, UC_ARM64_REG_X30

    sys.path.insert(0, str(game_root / "build-kit/recomp"))
    from nso import Nso

    main, plugin = Nso(game_root / "exefs/main"), Nso(path)
    assert main.build_id.startswith("277178b7dba1b6d4949a84778d4abc58b31b34f5")
    cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    for base, module in ((MAIN, main), (PLUGIN, plugin)):
        cpu.mem_map(base, module.size)
        cpu.mem_write(base, bytes(module.image))
    cpu.mem_map(ALIAS, 4096)
    cpu.mem_map(HEAP, 0x100000)

    def put(p, value, size=8):
        cpu.mem_write(p, value.to_bytes(size, "little", signed=value < 0))

    def read(p, size=8):
        return int.from_bytes(cpu.mem_read(p, size), "little")

    def string(p):
        return bytes(cpu.mem_read(p, 200)).split(b"\0")[0].decode()

    def copy(dst, src, size):
        cpu.mem_write(dst, bytes(cpu.mem_read(src, size)))

    # Relocate the packaged NSO. Dispatch the few SDK calls to test doubles.
    imports = {}
    for offset, kind, index, addend in plugin.relocs:
        if kind == 1027:  # R_AARCH64_RELATIVE
            put(PLUGIN + offset, PLUGIN + addend)
        elif kind == 1026:  # R_AARCH64_JUMP_SLOT
            stub = HEAP + index * 4
            imports[stub] = plugin.syms[index][0]
            put(PLUGIN + offset, stub)
            put(stub, 0xD65F03C0, 4)
        else:
            raise ValueError(f"Unexpected plugin relocation {kind}")

    def svc(*_):
        command = read(cpu.reg_read(UC_ARM64_REG_PC) - 4, 4) >> 5 & 0xFFFF
        page = cpu.reg_read(UC_ARM64_REG_X0 + 2)
        if command == 6:
            assert page == ALIAS
            put(cpu.reg_read(UC_ARM64_REG_X0) + 8, 128 << 30)
        elif command == 0x74:
            copy(ALIAS, page, 4096)
        elif command == 0x75:
            copy(page, ALIAS, 4096)
        elif command == 0x27:
            trace["log"].append(string(cpu.reg_read(UC_ARM64_REG_X0)))
        else:
            raise ValueError(f"Unexpected service {command:#x}")
        cpu.reg_write(UC_ARM64_REG_X0, 0)

    # Minimal game objects touched by the native map and request constructor.
    for offset, addr in ((0x395DFF0, MAIN + 0x3AD66B0), (0x395EA40, DATA + 0x40),
                         (0x395DFF8, DATA + 0x50), (0x395DC70, DATA + 0x60), (0x395D8D0, DATA + 0x70)):
        put(MAIN + offset, addr)
    put(DATA + 0x40, DATA + 0x100)
    put(DATA + 0x50, DATA + 0x200)
    put(DATA + 0x60, DATA + 0x300)
    cpu.mem_write(DATA + 0x760, struct.pack("<fff", 11, 22, 33))
    put(DATA + 0x400, DATA + 0x500)
    for i in range(35):
        entry = 0x372B788 + i * 8
        put(MAIN + entry, MAIN + main.u64(entry))

    trace, stops = {}, set()

    def reset(**options):
        trace.clear()
        trace.update(options, paths=[], sent=[], constructors=0, destructors=0, notifications=0, slots=0)
        put(MAIN + 0x3AD66B0, DATA)
        cpu.reg_write(UC_ARM64_REG_SP, STACK)
        cpu.reg_write(UC_ARM64_REG_X30, STACK + 0x30)
        for index, value in ((0, options.get("icon_ptr", MAP + 0x100)), (19, MAP), (20, SEQUENCE), (28, 0xDEADBEEF)):
            cpu.reg_write(UC_ARM64_REG_X0 + index, value)
        cpu.mem_write(START, b"Original\0")
        cpu.mem_write(SEQUENCE + 0x18, bytes(range(36)))
        put(SEQUENCE + 0x40, options.get("start_ptr", START))
        for offset in (0x168, 0x208):
            put(SEQUENCE + offset, DATA + 0x500)
            put(SEQUENCE + offset + 8, 128, 4)
        put(MAP + 0x308, options.get("icon", 2), 4)
        put(STACK + 0x10, MAP + 0x308)

    def intercept(_, pc, *_args):
        if pc in stops:
            cpu.emu_stop()
            return
        a, b, c = (cpu.reg_read(UC_ARM64_REG_X0 + i) for i in range(3))
        func, offset = imports.get(pc, ""), pc - MAIN
        result = 0
        if "GetDisplayVersion" in func:
            cpu.mem_write(a, b"1.4.3\0")
        elif func == "memcpy" or offset == 0x2BB7BD0:
            copy(a, b, c)
            result = a
        elif func == "memcmp":
            result = int(cpu.mem_read(a, c) != cpu.mem_read(b, c))
        elif func == "strlen":
            result = len(string(a))
        elif "GetEntryType" in func:
            filename = string(b)
            assert filename.startswith("content:/Event/EventFlow/") and filename.endswith(".bfevfl.zs")
            name = filename.split("/")[-1].removesuffix(".bfevfl.zs")
            if virtual:
                name = DONORS[name]
            else:
                assert name.startswith(PREFIX)
                name = name.removeprefix(PREFIX)
            trace["paths"].append(filename)
            put(a, 1, 4)
            result = int(name == trace.get("missing"))
        elif offset == 0x3D01A0:
            assert a == 0x34326518
            result = trace.get("unlock", 1)
        elif offset == 0x61FDD0:
            assert a == DATA and c == 0x8843D8D7
            put(b, trace.get("current" if trace["slots"] else "slot", 5), 4)
            trace["slots"] += 1
            result = 1
        elif offset == 0x8ABFD0:
            assert a == DATA and c == 0x3E8BF898
            cpu.mem_write(b, struct.pack("<fff", *trace.get("position", (1.25, 2.5, -30))))
            if trace.get("manager_change"):
                put(MAIN + 0x3AD66B0, DATA + 1)
            result = 1
        elif offset == 0xCE1108:
            trace["constructors"] += 1
            assert read(START, 1) == 0
            put(a + 0x1A90, a + 0x1A9C)
            put(a + 0x1A98, trace.get("capacity", 128), 4)
            result = a
        elif offset == 0x3EE890:
            assert a == DATA and c == 0x77EF83CC
            put(b, trace.get("special", 0), 1)
            result = 1
        elif offset == 0xC8432C:
            assert a == SEQUENCE and b == SEQUENCE + (0x208 if trace.get("special") else 0x168)
            cpu.mem_write(DATA + 0x500, trace.get("event", "DmF_SY_WarpIn").encode() + b"\0")
            result = DATA + 0x400
        elif offset in (0x224D94, 0x1FD18D4, 0x1FD19D0):
            result = 1
        elif offset == 0xCAC4CC:
            assert a == DATA + 0x200
            trace["sent"].append(string(read(b + 0x1A90)))
            result = trace.get("accept", 1)
        elif offset == 0x89F9B0:
            assert a == DATA + 0x300 and b == 0x26
            trace["notifications"] += 1
        elif offset == 0x1AFF9C:
            trace["destructors"] += 1
        elif func:
            raise ValueError(f"Unexpected import {func}")
        else:
            return
        cpu.reg_write(UC_ARM64_REG_X0, result)
        cpu.reg_write(UC_ARM64_REG_PC, cpu.reg_read(UC_ARM64_REG_X30))

    def run(start, *ends):
        stops.clear()
        stops.update(MAIN + end for end in ends)
        cpu.emu_start(MAIN + start, 0, count=50000)
        pc = cpu.reg_read(UC_ARM64_REG_PC)
        assert pc in stops, (hex(pc), trace)
        assert cpu.reg_read(UC_ARM64_REG_SP) == STACK
        assert cpu.reg_read(UC_ARM64_REG_X0 + 28) == 0xDEADBEEF
        return pc - MAIN

    def load_event_table(rom, filename):
        # Exercise the plugin's own reserve and finish callbacks on real RomFS
        # bytes. No flag writes: both tables must pass the guest's hash checks.
        source = rom.read(filename)
        ctx, arg, name, buffer = HEAP + 0x90000, HEAP + 0x91000, HEAP + 0x92000, HEAP + 0x100000
        cpu.mem_write(name, filename.encode() + b"\0")
        cpu.mem_write(buffer, source)
        put(arg, name)
        for i, value in ((23, len(source)), (25, len(source)), (26, buffer), (28, arg), (29, STACK - 0x2000)):
            put(ctx + 8 * i, value)
        trace["log"] = []
        for offset in (0x5F5244, 0x5F5368):
            branch = read(MAIN + offset, 4)
            assert branch >> 26 == 5
            slot = MAIN + offset + 4 * (branch & 0x3FFFFFF)
            callback = read(slot + 16)
            assert PLUGIN <= callback < PLUGIN + plugin.size
            cpu.reg_write(UC_ARM64_REG_X0, ctx)
            cpu.reg_write(UC_ARM64_REG_X30, STACK + 0x30)
            cpu.emu_start(callback, STACK + 0x30, timeout=10_000_000)
            assert cpu.reg_read(UC_ARM64_REG_PC) == STACK + 0x30
        assert trace["log"] == [filename, " Horse Companion applied\n"], trace

    cpu.hook_add(UC_HOOK_INTR, svc)
    cpu.hook_add(UC_HOOK_CODE, intercept, begin=HEAP, end=HEAP + 0xFFFF)
    cpu.hook_add(UC_HOOK_CODE, intercept, begin=STACK + 0x30, end=STACK + 0x30)
    cpu.hook_add(UC_HOOK_CODE, intercept, begin=MAIN, end=MAIN + main.size - 1)
    reset()
    run(PLUGIN + plugin.dyn[12] - MAIN, STACK + 0x30 - MAIN)
    for offset in HOOKS:
        assert read(MAIN + offset, 4) != main.u32(offset), f"Missing hook {offset:#x}"

    virtual = read(MAIN + 0x5F5244, 4) != main.u32(0x5F5244)
    if standalone is not None:
        assert virtual
        for offset in (0x2BB7F60, 0x2BB7F80, 0x16B140, 0x5F5368):
            assert read(MAIN + offset, 4) != main.u32(offset), f"Missing resource hook {offset:#x}"
        for offset in (0xCC4230, 0x25880A8, 0x16E394):
            assert (read(MAIN + offset, 4) != main.u32(offset)) == ("whistle" in standalone)
    if virtual:
        sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "exploration-map/app"))
        from gamefiles import Romfs

        rom = Romfs(game_root / "romfs")
        cpu.mem_map(HEAP + 0x100000, 0x200000)
        for table in ("EventSetting", "GameAnalyzedEventInfo"):
            reset()
            assert run(0x2154C60, 0x2154C8C, 0x2156E18) == 0x2154C8C
            assert not trace["paths"]
            load_event_table(rom, f"RSDB/{table}.Product.143.rstbl.byml.zs")
        print("Guest applied both event tables. The travel action stayed hidden until both were ready.")

    for options, action, guide in (
        ({}, 0x2156E18, 0x2158424), ({"missing": "Arrive"}, 0x2154C8C, 0x215624C),
        ({"missing": "Depart"}, 0x2154C8C, 0x215624C), ({"unlock": 0}, 0x2154C8C, 0x21582FC),
        ({"icon": 15}, 0x2156E18, 0x2158424), ({"icon": 6}, 0x2156A9C, 0x215693C),
    ):
        reset(**options)
        assert run(0x2154C60, 0x2154C8C, 0x2156E18, 0x2156A9C) == action
        assert read(MAP + 0x308, 4) == options.get("icon", 2)
        reset(**options)
        assert run(0x2156220, 0x2158424, 0x215624C, 0x21582FC, 0x215693C) == guide
        if guide == 0x2158424:
            assert string(cpu.reg_read(UC_ARM64_REG_X0 + 2)) == "StartPoint"
        if options.get("icon") in (6, 15):
            assert not trace["paths"]

    pairs = [("DmF_SY_WarpIn", "Depart"), ("DmF_SY_PadEndAndWarp", "PadEnd")]
    pairs += [("BreakawayWarpFromSage" + s, "Leave" + s) for s in ("Water", "Wind", "Fire", "Soul", "Electric")]
    for fmt in ("{}", "Work/Event/EventSetting/{}.engine__event__EventSettingParam.gyml"):
        for stock, custom in pairs:
            reset(event=fmt.format(stock), special=stock != "DmF_SY_WarpIn")
            assert run(0x215B6B0, 0x215BE4C, 0x215B860) == 0x215BE4C, trace
            assert trace["sent"] == [fmt.format(PREFIX + custom)], trace
            assert trace["notifications"] == trace["constructors"] == 1 and trace["destructors"] == 2
            assert not read(START, 1) and read(MAP + 0x308, 4) == 2
            expected = struct.pack("<9f", 11, 22, 33, 1.25, 2.5, -30, 0, 0, 0)
            assert cpu.mem_read(SEQUENCE + 0x18, 36) == expected

    for options in (
        {"position": (0, 0, 0)}, {"position": (float("inf"), 3, 0)}, {"position": (1, 2, float("nan"))},
        {"current": 4}, {"slot": -1}, {"slot": 16}, {"manager_change": True}, {"event": "Unknown"},
        {"missing": "Depart"}, {"missing": "Arrive"}, {"event": pairs[-1][0], "missing": "Breakaway"},
        {"event": pairs[1][0], "missing": "PadEnd"}, {"capacity": 22}, {"accept": 0},
        {"icon_ptr": 0}, {"start_ptr": 0},
    ):
        reset(**options)
        assert run(0x215B6B0, 0x215BE4C, 0x215B860) == 0x215B860, trace
        assert trace["destructors"] == 2 * trace["constructors"]
        assert len(trace["sent"]) == int("accept" in options) and not trace["notifications"]
        assert string(START) == "Original" and cpu.mem_read(SEQUENCE + 0x18, 36) == bytes(range(36))

    # Stop other icons at their original branches. For the two stock coordinate
    # calls, also run the constructor to verify the selector and request stay stock.
    for icon, end in ((5, 0x215B6E0), (6, 0x215BDB4), (7, 0x215BE0C), (15, 0x215BE98),
                      (23, 0x215BB54), (16, 0x215BE4C)):
        reset(icon=icon)
        assert run(0x215B6B0, end, 0x215B860) == end
        assert not trace["paths"]
        assert trace["sent"] == (["DmF_SY_WarpIn"] if icon == 16 else [])
    reset()
    cpu.reg_write(UC_ARM64_REG_X0 + 1, DATA + 0x520)
    cpu.reg_write(UC_ARM64_REG_X0 + 2, DATA + 0x540)
    run(0x215BEB8, 0x215BE4C)
    assert trace["notifications"] == 1 and trace["sent"] == ["DmF_SY_WarpIn"] and not trace["paths"]
    print("Passed 10 travel hooks, 12 map/guide checks, 14 departures, 16 refusals and 7 stock paths.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O to enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-root", type=Path, required=True)
    parser.add_argument("--plugin", type=Path, required=True)
    args = parser.parse_args()
    exercise(args.game_root, args.plugin)
