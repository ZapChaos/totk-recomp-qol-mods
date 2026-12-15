"""Compare the compiled guest resource code to an independently generated overlay.

python -B mods/horse/test_resources.py --game-root GAME --delta-dir INCLUDE_DIR \
    --reference-romfs OVERLAY_ROMFS

The game, include and reference overlay are read-only. No game process is started.
"""

import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import zstandard


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "exploration-map/app"))
from gamefiles import Romfs


DONORS = {
    "Whistle": "HorseInnMaster.101",
    "TravelArrive": "DmF_SY_WarpOut",
    "TravelDepart": "DmF_SY_WarpIn.110",
    "TravelPadEnd": "DmF_SY_PadEnd.101",
    "TravelBreakaway": "BreakawayFromSage",
}
PRIVATE = {f"Event/EventFlow/TotkCustomizations_Horse{name}.bfevfl.zs":
           f"Event/EventFlow/{donor}.bfevfl.zs" for name, donor in DONORS.items()}


def exercise(game, delta, reference, scratch):
    llvm = game / "build-kit/llvm"
    rom = Romfs(game / "romfs")
    dictionaries = {d.dict_id(): d for d in rom.dicts().values()}
    paths = sorted(f.relative_to(reference).as_posix() for f in reference.rglob("*.zs"))
    expected = {6: 4, 41: 1, 45: 5}
    if len(paths) not in expected or len(PRIVATE.keys() & set(paths)) != expected[len(paths)]:
        raise ValueError("Expected a travel, whistle or combined 1.4.3 reference overlay")
    if any(scratch.is_relative_to(p) for p in (game, delta, reference)):
        raise ValueError("Use a scratch directory outside the input folders")
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=scratch) as tmp:
        exe = Path(tmp) / "test_resources.exe"
        subprocess.run([llvm / "bin/clang.exe", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                        f"--sysroot={llvm}", "-resource-dir", llvm / "lib/clang/23",
                        "-I", HERE.parent, "-I", delta, HERE / "test_resources.c", "-o", exe],
                       cwd=tmp, check=True)
        for path in paths:
            donor = PRIVATE.get(path, path)
            source = rom.read(donor)
            packed = (reference / path).read_bytes()
            dictionary = zstandard.get_frame_parameters(packed).dict_id
            decoder = zstandard.ZstdDecompressor(dict_data=dictionaries[dictionary] if dictionary else None)
            target = decoder.decompress(packed)
            subprocess.run([exe, path, donor, str(len(paths)), str(len(source)), str(len(target))],
                           input=source + target, cwd=tmp, check=True)
    event_count = expected[len(paths)]
    print(f"Host C matched {len(paths)} resources, including {event_count} private event{'s' if event_count != 1 else ''}. "
          "Path, capacity, corruption and malformed patch checks passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-root", type=Path, required=True)
    parser.add_argument("--delta-dir", type=Path, required=True)
    parser.add_argument("--reference-romfs", type=Path, required=True)
    parser.add_argument("--scratch", type=Path, default=ROOT / ".work/horse-resource-tests")
    args = parser.parse_args()
    exercise(args.game_root.resolve(strict=True), args.delta_dir.resolve(strict=True),
             args.reference_romfs.resolve(strict=True), args.scratch.resolve())
