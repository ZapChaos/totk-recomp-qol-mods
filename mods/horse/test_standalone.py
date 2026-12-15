"""Check the four public ZIPs and execute each packaged NSO with simulated guest services."""

import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from zlib import crc32

import zstandard

from mods.horse import sizes, standalone, test_resources, test_whistle
from mods.horse.travel import test_travel


def verify(game, release, scratch):
    game, release, scratch = game.resolve(strict=True), release.resolve(strict=True), scratch.resolve()
    if scratch.is_relative_to(game) or scratch.is_relative_to(release):
        raise ValueError("Choose scratch outside the installation and release")
    scratch.mkdir(parents=True, exist_ok=True)
    editions = {"Full": {"whistle", "travel"}, "Whistle-Only": {"whistle"}, "Travel-Only": {"travel"}}
    files = {name: release / f"{standalone.PREFIX}-{name}.zip" for name in ["Source", *editions]}
    sums = (release / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
    assert sorted(sums) == sorted(sha256(p.read_bytes()).hexdigest() + "  " + p.name for p in files.values())
    with ZipFile(files["Source"]) as archive:
        expected = standalone.sources()
        assert sorted(archive.namelist()) == sorted(f"{standalone.SOURCE}/{name}" for name in expected)
        for name, data in expected.items():
            assert archive.read(f"{standalone.SOURCE}/{name}") == data, name

    root = "Horse Companion/"
    table = root + "romfs/" + sizes.RESTBL.as_posix()
    keys = {}
    for edition, selected in editions.items():
        print(edition, flush=True)
        with ZipFile(files[edition]) as archive:
            assert sorted(archive.namelist()) == [root + "LICENSE", root + "README.md", root + "exefs/subsdk9", table]
            assert edition in archive.read(root + "README.md").decode().splitlines()[0]
            assert archive.read(root + "LICENSE") == expected["LICENSE"]
            plugin = archive.read(root + "exefs/subsdk9")
            assert plugin.startswith(b"NSO0")
            hashes, names = sizes.unpack_table(zstandard.ZstdDecompressor().decompress(archive.read(table)))
        keys[edition] = set(hashes)
        assert not names and len(hashes) == 41 * ("whistle" in selected) + 4 * ("travel" in selected)
        for path in test_resources.PRIVATE:
            active = ("whistle" if "Whistle" in path else "travel") in selected
            assert (path.encode() + b"\0" in plugin) == active, path
            assert (crc32(path.removesuffix(".zs").encode()) in hashes) == active, path
        with TemporaryDirectory(dir=scratch) as tmp:
            path = Path(tmp) / "subsdk9"
            path.write_bytes(plugin)
            if "whistle" in selected:
                test_whistle.exercise(game, path, standalone=selected)
            if "travel" in selected:
                test_travel.exercise(game, path, standalone=selected)
    assert keys["Full"] == keys["Whistle-Only"] | keys["Travel-Only"]
    print("All archives, checksums, resource keys and guest variants passed.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O to enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-root", type=Path, required=True)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--scratch", type=Path, default=standalone.ROOT / ".work/horse-guest-tests")
    args = parser.parse_args()
    verify(args.game_root, args.release, args.scratch)
