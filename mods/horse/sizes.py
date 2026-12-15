"""Write a merge-only resource size table for the selected 1.4.3 horse plugins."""

import argparse
from collections.abc import Collection
from pathlib import Path
from struct import Struct
from zlib import crc32

import zstandard

from mods import horse_assets


RESTBL = Path("System/Resource/ResourceSizeTable.Product.143.Nin_NX_NVN.rsizetable.zs")
HEADER = Struct("<6s4I")
HASH_ENTRY = Struct("<II")
NAME_LENGTH = 160
NAME_ENTRY = Struct(f"<{NAME_LENGTH}sI")


def unpack_table(raw: bytes) -> tuple[dict[int, int], dict[bytes, int]]:
    magic, version, length, hashes, names = HEADER.unpack_from(raw)
    split = HEADER.size + hashes * HASH_ENTRY.size
    if (magic, version, length) != (b"RESTBL", 1, NAME_LENGTH) or len(raw) != split + names * NAME_ENTRY.size:
        raise ValueError("Unexpected 1.4.3 resource size table format")
    hashed = dict(HASH_ENTRY.iter_unpack(memoryview(raw)[HEADER.size:split]))
    named = {name.rstrip(b"\0"): size for name, size in NAME_ENTRY.iter_unpack(memoryview(raw)[split:])}
    if len(hashed) != hashes or len(named) != names:
        raise ValueError("Duplicate resource size table key")
    return hashed, named


def round_up(size: int, alignment: int) -> int:
    return (size + alignment - 1) // alignment * alignment


def budgets(whistle, rom, files) -> tuple[dict[int, int], dict[bytes, int]]:
    base_hashes, base_names = unpack_table(rom.read(RESTBL.as_posix()))
    changes = {path.removesuffix(".zs"): (len(rom.read(donor)), len(raw), path != donor)
               for path, (raw, donor) in files.items()}
    for pack, key in ((whistle.PLAYER_PACK, whistle.WHISTLE_AINB),
                      ("Pack/Actor/GameRomHorse.pack.zs", whistle.HORSE_EVENT_AINB)):
        if pack in files:
            raw, donor = files[pack]
            changes[key] = (len(whistle.sarc(rom.read(donor))[key]), len(whistle.sarc(raw)[key]), False)

    hashes = {}
    names = {}
    used = set()
    for path, (original, modified, added) in sorted(changes.items()):
        if Path(path).suffix not in (".pack", ".byml", ".ainb", ".bfevfl"):
            raise ValueError(f"No resource budget rule for {path}")
        key = path.encode("ascii")
        hash_key = crc32(key)
        if hash_key in used:
            raise ValueError(f"Resource size key collision: {path}")
        used.add(hash_key)
        base_size = base_names.get(key, base_hashes.get(hash_key))
        largest = max(original, modified)
        if added:
            if base_size is not None:
                raise ValueError(f"New resource collides with a base resource: {path}")
            # A virtual event loads from a local donor, which can be larger than the edited event.
            size = round_up(largest + 8192, 4096)
        else:
            if base_size is None:
                raise ValueError(f"No base resource size entry: {path}")
            # Recomp's growth factor is 1.0 for all four resource types handled here.
            size = base_size
            if modified > original:
                size = round_up(base_size + modified - original, 32)
            if size < largest:
                size = round_up(largest + 8192, 4096)
            if size == base_size:
                continue
        if key in base_names:
            names[key] = size
        else:
            hashes[hash_key] = size
    return hashes, names


def build(game_root: Path, romfs_output: Path, features: Collection[str]) -> Path:
    game = game_root.resolve(strict=True)
    target = (romfs_output / RESTBL).resolve()
    if target.is_relative_to(game):
        raise ValueError("Output must be outside the source installation")

    arrival, rom, files = horse_assets.raw_payload(game, features)
    hashes, names = budgets(arrival.whistle, rom, files)
    raw = b"".join([
        HEADER.pack(b"RESTBL", 1, NAME_LENGTH, len(hashes), len(names)),
        *(HASH_ENTRY.pack(key, size) for key, size in sorted(hashes.items())),
        *(NAME_ENTRY.pack(key, size) for key, size in sorted(names.items())),
    ])
    packed = zstandard.ZstdCompressor().compress(raw)
    if unpack_table(zstandard.ZstdDecompressor().decompress(packed)) != (hashes, names):
        raise ValueError("Resource size table failed readback")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as stream:
        stream.write(packed)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-root", type=Path, required=True, help="source installation, read-only")
    parser.add_argument("--output", type=Path, required=True, help="mod RomFS directory")
    parser.add_argument("--features", nargs="+", choices=horse_assets.FEATURES, required=True)
    args = parser.parse_args()
    try:
        print(build(args.game_root, args.output, args.features))
    except (OSError, ValueError, ImportError, KeyError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
