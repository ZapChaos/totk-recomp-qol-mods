"""Run the 1.4.3 whistle hooks from a staged NSO under Unicorn 2.

The game's build kit supplies the NSO reader (which requires lz4). Scene
objects, GameData, the stock whistle receiver, player events, and guest services
are simulated.
The test does not launch the game or write to the supplied installation.
"""

import argparse
from math import sqrt
from pathlib import Path
from struct import pack, unpack
import sys


MAIN, PLUGIN, ALIAS, HEAP = 0x7000000000, 0x7005000000, 0x100000000, 0x7100000000
MARKER, TICK = MAIN + 0x25880A8, MAIN + 0x16E394
READ_SLOT, STOCK_WHISTLE = MAIN + 0x61FDD0, MAIN + 0x1FC04C0
READ_POSITION, REQUEST_EVENT = MAIN + 0x8ABFD0, MAIN + 0x2B231CC
SCENE_MODULE, GAME_DATA_STORAGE, EVENT_MANAGER = MAIN + 0x3ADD238, MAIN + 0x395DFF0, MAIN + 0x3ADA558
SIGNAL_KEY, RESCUE_KEY, OUTSIDE_KEY, POSITION_KEY = 0x08CD7779, 0x20D950F7, 0x8843D8D7, 0x3E8BF898
SIGNAL = b"TotkCustomizations_CallReadyOwnedHorse"
RESCUE = b"TotkCustomizations_RescueOwnedHorse"
DISTANT = b"TotkCustomizations_RecallDistantHorse"
DISTANT_KEY, CAMERA_STORAGE = 0x51F634C2, MAIN + 0x395E090
WHISTLE_EVENT = b"TotkCustomizations_HorseWhistle"
SLOT = 5


def exercise(game_root, path, *, standalone=None):
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_INTR
    from unicorn.arm64_const import (
        UC_ARM64_REG_PC as PC, UC_ARM64_REG_SP as SP, UC_ARM64_REG_X30 as LR,
        UC_ARM64_REG_X0 as X0, UC_ARM64_REG_X1 as X1, UC_ARM64_REG_X2 as X2,
        UC_ARM64_REG_X8 as X8, UC_ARM64_REG_S0 as S0,
    )

    sys.path.insert(0, str(game_root / "build-kit/recomp"))
    from nso import Nso

    main, plugin = Nso(game_root / "exefs/main"), Nso(path)
    assert main.build_id.startswith("277178b7dba1b6d4949a84778d4abc58b31b34f5")
    cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    for base, module in ((MAIN, main), (PLUGIN, plugin)):
        cpu.mem_map(base, module.size)
        cpu.mem_write(base, bytes(module.image))
    cpu.mem_map(ALIAS, 4096)
    cpu.mem_map(HEAP, 0x10000)

    stack, ret, node, name_ref, name = (HEAP + n for n in (0x8000, 0x9000, 0x1000, 0x1100, 0x1200))
    module, scene, other_scene, components = (HEAP + n for n in (0x2000, 0x2300, 0x2400, 0x2500))
    resident, slots, entry, player = (HEAP + n for n in (0x2600, 0x2700, 0x2800, 0x2900))
    player_name, other_player = HEAP + 0x2C00, HEAP + 0x2D00
    storage, game_data, event, manager = (HEAP + n for n in (0x3000, 0x3100, 0x3200, 0x3400))
    player_components, performer = HEAP + 0x3900, HEAP + 0x3A00

    def put(addr, value, size=8):
        cpu.mem_write(addr, value.to_bytes(size, "little", signed=value < 0))

    def read(addr, size=8):
        return int.from_bytes(cpu.mem_read(addr, size), "little")

    def copy(dst, src, size):
        cpu.mem_write(dst, bytes(cpu.mem_read(src, size)))

    def put_position(addr, coordinates):
        cpu.mem_write(addr, pack("<3f", *coordinates))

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
        command = (read(cpu.reg_read(PC) - 4, 4) >> 5) & 0xFFFF
        page = cpu.reg_read(X2)
        if command == 6:
            assert page == ALIAS
            put(cpu.reg_read(X0) + 8, 128 << 30)
        elif command == 0x74:
            copy(ALIAS, page, 4096)
        elif command == 0x75:
            copy(page, ALIAS, 4096)
        elif command == 0x27:
            cpu.mem_read(cpu.reg_read(X0), cpu.reg_read(X1))
        else:
            raise ValueError(f"Unexpected service {command:#x}")
        cpu.reg_write(X0, 0)

    outside_slot, reject_whistle = SLOT, False
    stalled_position = (24.0, 100.0, 0.0)
    horse_position, reject_event = stalled_position, False
    slot_reads, whistles, events = [], [], []

    def intercept(_, pc, *_args):
        if pc == MARKER + 4:
            # The replacement took the displaced instruction/trampoline back
            # into the original vector writer. Stop before the stock write.
            cpu.emu_stop()
            return
        func = imports.get(pc)
        if not func and pc not in (READ_SLOT, READ_POSITION, STOCK_WHISTLE, REQUEST_EVENT):
            return
        a, b, c = (cpu.reg_read(reg) for reg in (X0, X1, X2))
        result = 0
        if func and "GetDisplayVersion" in func:
            cpu.mem_write(a, b"1.4.3\0")
        elif func == "memcmp":
            result = int(cpu.mem_read(a, c) != cpu.mem_read(b, c))
        elif func == "strlen":
            while read(a + result, 1):
                result += 1
        elif func == "sqrtf":
            value, = unpack("<f", cpu.reg_read(S0).to_bytes(4, "little"))
            cpu.reg_write(S0, int.from_bytes(pack("<f", sqrt(value)), "little"))
        elif pc == READ_SLOT:
            assert a == game_data and c == OUTSIDE_KEY
            slot_reads.append(outside_slot)
            put(b, outside_slot, 4)
            result = 1
        elif pc == STOCK_WHISTLE:
            assert (a, b, cpu.reg_read(S0)) == (manager, player, 0x43FA0000)  # 500.0f
            whistles.append(outside_slot)
            result = int(not reject_whistle)
        elif pc == READ_POSITION:
            assert a == game_data and c == POSITION_KEY
            if horse_position is not None:
                put_position(b, horse_position)
                result = 1
        elif pc == REQUEST_EVENT:
            assert a == performer and read(a + 0x10) == player
            event_name = read(b)
            assert cpu.mem_read(event_name, len(WHISTLE_EVENT) + 1) == WHISTLE_EVENT + b"\0"
            events.append(outside_slot)
            result = int(not reject_event)
        else:
            raise ValueError(f"Unexpected import {func}")
        cpu.reg_write(X0, result)
        cpu.reg_write(PC, cpu.reg_read(LR))

    def run(start, end, a=0, b=0):
        for reg, value in ((SP, stack), (LR, ret), (X0, a), (X1, b), (X8, 0xDEADBEEF)):
            cpu.reg_write(reg, value)
        cpu.emu_start(start, end, count=50000)
        stopped = cpu.reg_read(PC)
        assert stopped == end, f"Started at {start:#x}, expected {end:#x}, stopped at {stopped:#x}"
        assert cpu.reg_read(SP) == stack and cpu.reg_read(LR) == ret

    def signal(text=SIGNAL, key=SIGNAL_KEY, tag=3, ref=True, valid=True):
        cpu.mem_write(name, text + b"\0")
        put(name_ref, name if text else 0)
        put(node + 0x30, (name_ref | tag) if ref else 0)
        run(MARKER, ret if valid else MARKER + 4, node, key)
        assert cpu.reg_read(X0) == node
        if not valid:
            assert cpu.reg_read(X1) == key

    def rescue(tag=3):
        signal(text=RESCUE, key=RESCUE_KEY, tag=tag)

    def advance(frames, expected=0, rescue_events=0):
        whistles.clear()
        events.clear()
        for frame in range(1, frames + 1):
            run(TICK, TICK + 4, manager)
            assert cpu.reg_read(X8) == read(manager + 0x58, 1)  # Displaced LDRB.
            assert len(whistles) == (expected if frame == frames else 0), ("whistles", frame, frames, whistles)
            assert len(events) == (rescue_events if frame == frames else 0), ("rescue", frame, frames, events)
        assert whistles == [SLOT] * expected
        assert events == [SLOT] * rescue_events

    cpu.hook_add(UC_HOOK_INTR, svc)
    cpu.hook_add(UC_HOOK_CODE, intercept)
    run(PLUGIN + plugin.dyn[12], ret)
    if standalone is not None:
        for offset in (0x2BB7F60, 0x2BB7F80, 0x16B140, 0x5F5244, 0x5F5368):
            assert read(MAIN + offset, 4) != main.u32(offset), f"Missing resource hook {offset:#x}"
        assert (read(MAIN + 0x2154C68, 4) != main.u32(0x2154C68)) == ("travel" in standalone)
    for site in (MARKER, TICK):
        assert read(site, 4) != main.u32(site - MAIN), f"Missing hook {site:#x}"
    assert main.u32(0xCC4230) == 0x1E212800
    assert read(MAIN + 0xCC4230, 4) == 0xD503201F
    for offset in (0xCC4228, 0xCC422C, 0xCC4234):
        assert read(MAIN + offset, 4) == main.u32(offset)

    # Both scenes expose the same Player, and both actors are named Player.
    # A scene or actor identity change alone must cancel the pending request.
    for addr, value, size in (
        (SCENE_MODULE, module, 8), (module + 0x1E8, scene, 8),
        (scene + 0x50, 14, 4), (scene + 0x58, components, 8),
        (other_scene + 0x50, 14, 4), (other_scene + 0x58, components, 8),
        (components + 13 * 8, resident, 8), (resident + 0x20, 1, 4),
        (resident + 0x28, slots, 8), (slots + 8, entry, 8),
        (entry + 0x40, player, 8), (player + 0x218, player_name, 8),
        (player + 0x228, player_components, 8), (player_components + 0x88, performer, 8),
        (performer + 0x10, player, 8),
        (other_player + 0x218, player_name, 8), (EVENT_MANAGER, event, 8),
        (GAME_DATA_STORAGE, storage, 8), (storage, game_data, 8),
        (manager + 0x410, OUTSIDE_KEY, 4), (manager + 0x58, 1, 1),
        (manager + 0x108, SLOT, 4),
    ):
        put(addr, value, size)
    cpu.mem_write(player_name, b"Player\0")
    put_position(player + 0x2B4, (0.0, 100.0, 0.0))

    for options in ({"key": 0}, {"text": SIGNAL + b"Extra"}, {"text": b""}, {"ref": False}):
        signal(**options, valid=False)
        advance(60)
        assert not slot_reads, options

    # A duplicate signal must not restart the countdown, and successful calls
    # must consume the request. Updates for a different manager count for neither.
    signal()
    put(manager + 0x410, 0, 4)
    advance(121)
    put(manager + 0x410, OUTSIDE_KEY, 4)
    advance(1)
    signal(tag=1)
    advance(1)
    advance(1, expected=1)
    advance(60)

    for addr, blocked, ready, size in (
        (EVENT_MANAGER, 0, event, 8),
        (event + 0x58, module, 0, 8),
        (event + 0xA8, 1 << 14, 0, 4),
    ):
        signal(tag=2)
        advance(2)
        put(addr, blocked, size)
        advance(1)
        put(addr, ready, size)
        advance(2)
        advance(1, expected=1)

    for addr, changed, original, size in (
        (module + 0x1E8, other_scene, scene, 8),
        (entry + 0x40, other_player, player, 8),
        (manager + 0x58, 0, 1, 1),
    ):
        signal()
        advance(1)
        put(addr, changed, size)
        advance(1)
        put(addr, original, size)
        advance(60)

    signal()
    advance(1)
    outside_slot = SLOT + 1
    advance(1)
    outside_slot = SLOT
    advance(60)

    for outside_slot in (-1, 16):
        put(manager + 0x108, outside_slot, 4)
        signal()
        advance(60)
    outside_slot = SLOT
    put(manager + 0x108, SLOT, 4)
    advance(60)

    signal()
    put(manager + 0x108, SLOT + 1, 4)
    advance(60)
    put(manager + 0x108, SLOT, 4)
    reject_whistle = True
    advance(1, expected=1)
    reject_whistle = False
    advance(1, expected=1)
    advance(60)

    signal()
    put(manager + 0x108, SLOT + 1, 4)
    advance(120)
    put(manager + 0x108, SLOT, 4)
    advance(60)
    print("Passed whistle hook checks for tagged references, stock fallback, delay, retries, and cancellation.")

    stall = 210
    for text, key in ((RESCUE + b"Extra", RESCUE_KEY), (RESCUE, SIGNAL_KEY), (SIGNAL, RESCUE_KEY)):
        signal(text=text, key=key, valid=False)
        advance(stall)

    # A stationary horse falls back to the player event exactly once. A
    # duplicate marker in the same whistle must not count as a second whistle.
    rescue()
    advance(1)
    rescue(tag=1)
    advance(stall - 2)
    advance(1, rescue_events=1)
    advance(stall)

    # When the rescue event has placed the horse, its ready signal still uses
    # the original delayed stock whistle to let the horse approach the player.
    signal()
    advance(2)
    advance(1, expected=1)

    # The second completed whistle also works on an approaching horse.
    # Outside the window it starts a fresh watch.
    for gap in (8, 96, 180):
        rescue(tag=2)
        horse_position = (16.0, 100.0, 0.0)
        advance(gap)
        rescue()
        advance(1, rescue_events=1)
        advance(stall)
        horse_position = stalled_position
    rescue()
    advance(181)
    rescue()
    advance(stall - 1)
    advance(1, rescue_events=1)

    reject_event = True
    rescue()
    advance(stall - 1)
    advance(1, rescue_events=1)
    reject_event = False
    advance(stall)

    # Natural progress extends the wait. Reaching the player consumes it.
    rescue()
    advance(165)
    horse_position = (12.0, 100.0, 0.0)
    advance(70)
    horse_position = (3.0, 100.0, 0.0)
    advance(5)
    horse_position = stalled_position
    advance(stall)

    horse_position = (3.0, 100.0, 0.0)
    rescue()
    advance(1)
    horse_position = stalled_position
    advance(stall)

    for horse_position in (None, (0.0, 0.0, 0.0), (float("nan"), 100.0, 0.0)):
        rescue()
        advance(stall)
    horse_position = stalled_position
    advance(stall)

    # Do not move a horse when the player has left the original ground or
    # their native event performer is no longer able to accept this request.
    for moved in ((0.0, 98.5, 0.0), (4.5, 100.0, 0.0)):
        rescue()
        advance(30)
        put_position(player + 0x2B4, moved)
        advance(5)
        put_position(player + 0x2B4, (0.0, 100.0, 0.0))
        advance(stall)

    for addr, blocked, unblocked, size in (
        (performer + 0x10, other_player, player, 8),
        (performer + 0x24, 1, 0, 4),
    ):
        rescue()
        advance(stall - 1)
        put(addr, blocked, size)
        advance(1)
        put(addr, unblocked, size)
        advance(stall)

    for addr, changed, original, size in (
        (module + 0x1E8, other_scene, scene, 8),
        (entry + 0x40, other_player, player, 8),
        (event + 0x58, module, 0, 8),
    ):
        rescue()
        advance(30)
        put(addr, changed, size)
        advance(1)
        put(addr, original, size)
        advance(stall)

    rescue()
    advance(30)
    outside_slot = SLOT + 1
    put(manager + 0x108, outside_slot, 4)
    advance(1)
    outside_slot = SLOT
    put(manager + 0x108, SLOT, 4)
    advance(stall)

    # Continued progress can defer rescue beyond a single stall interval. The
    # watch still expires, even if the same horse subsequently stops moving.
    rescue()
    for distance in range(24, 6, -2):
        horse_position = (float(distance), 100.0, 0.0)
        advance(100)
    advance(stall)
    print("Passed near-horse rescue checks for stalled approach, second whistle, arrival, identity changes, and timeout.")

    # Synthetic camera looking down -Z. Offscreen/unloaded horses are recalled
    # immediately, while visible horses may cross into natural range or turn away.
    holder, camera = HEAP + 0x3B00, HEAP + 0xA000
    put(CAMERA_STORAGE, holder)
    put(holder, camera)
    cpu.mem_write(camera + 0x43E0, pack("<16f", 1,0,0,0, 0,1,0,0, 0,0,1,0, 0,-100,0,1))
    cpu.mem_write(camera + 0x42E0, pack("<16f", 1,0,1,0, -1,0,1,0, 0,1,1,0, 0,-1,1,0))
    cpu.mem_write(camera + 0x44A0, pack("<2f", 0.1, 1000))

    def distant():
        signal(text=DISTANT, key=DISTANT_KEY)

    # Reuse the same player and slot. A failed landing emits no ready signal.
    # Preserve the game's terminal status across subsequent whistles, including
    # after the successful branch. Never clear the performer's state ourselves.
    status = performer + 0x24
    horse_position = (0., 100., 460.)
    for previous in (0, 4, 4):
        assert read(status, 4) == previous
        distant()
        advance(1, rescue_events=1)
        assert read(status, 4) == previous
        for transition in (1, 3, 4):
            put(status, transition, 4)
            advance(2)
    signal()
    advance(3, expected=1)
    assert read(status, 4) == 4
    horse_position = stalled_position
    rescue()
    advance(stall, rescue_events=1)
    rescue()
    advance(96)
    rescue()
    advance(1, rescue_events=1)
    horse_position = (0., 100., 460.)
    for blocked in (1, 2, 3, 5, 0xFFFFFFFF):
        put(status, blocked, 4)
        distant()
        advance(1)
        assert read(status, 4) == blocked
        put(status, 4, 4)
        advance(stall)
    for addr, value, size in ((event + 0x58, module, 8), (event + 0xA8, 0x4000, 4)):
        put(addr, value, size)
        distant()
        advance(1)
        put(addr, 0, size)
        advance(stall)
    put(status, 0, 4)
    print("Passed consecutive recalls, finished event, busy player and active event checks.")

    signal(text=DISTANT + b"Extra", key=DISTANT_KEY, valid=False)
    for horse_position in ((51.,100.,0.), (0.,100.,97.)):
        distant()
        advance(1, rescue_events=1)
        advance(stall)
    horse_position = (0.,100.,-97.)
    put(manager + 0x108, -1, 4)
    distant()
    advance(1, rescue_events=1)
    put(manager + 0x108, SLOT, 4)
    distant()
    advance(10)
    horse_position = (80.,100.,0.)
    advance(5, rescue_events=1)
    horse_position = (0.,100.,-52.)
    distant()
    advance(5)
    horse_position = (0.,100.,-49.)
    advance(5)
    horse_position = (40.,100.,0.)
    advance(100)
    horse_position = (2.,100.,0.)
    advance(5)
    horse_position = (0.,100.,-97.)
    distant()
    advance(96)
    distant()
    advance(1, rescue_events=1)
    print("Passed distant horse checks for camera, active slot, natural approach and manual recall.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O to enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-root", type=Path, required=True)
    parser.add_argument("--plugin", type=Path, required=True)
    args = parser.parse_args()
    exercise(args.game_root, args.plugin)
