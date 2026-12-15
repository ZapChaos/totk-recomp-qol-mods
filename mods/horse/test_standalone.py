"""Check both public ZIPs and exercise both features of the same packaged NSO."""

import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from zlib import crc32

import zstandard

from mods import horse_assets
from mods.horse import sizes, standalone, test_resources, test_whistle
from mods.horse.travel import test_travel


def verify(game, release, scratch):
    game, release, scratch = game.resolve(strict=True), release.resolve(strict=True), scratch.resolve()
    if scratch.is_relative_to(game) or scratch.is_relative_to(release):
        raise ValueError("Choose scratch outside the installation and release")
    scratch.mkdir(parents=True, exist_ok=True)
    player = release / f"{standalone.PREFIX}.zip"
    source = release / f"{standalone.PREFIX}-Source.zip"
    assert {path.name for path in release.glob("*.zip")} == {player.name, source.name}
    sums = (release / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
    assert sorted(sums) == sorted(sha256(p.read_bytes()).hexdigest() + "  " + p.name for p in (player, source))
    with ZipFile(source) as archive:
        expected = standalone.sources()
        assert sorted(archive.namelist()) == sorted(f"{standalone.SOURCE}/{name}" for name in expected)
        for name, data in expected.items():
            assert archive.read(f"{standalone.SOURCE}/{name}") == data, name

    root = "Horse Companion/"
    table = root + "romfs/" + sizes.RESTBL.as_posix()
    with ZipFile(player) as archive:
        assert sorted(archive.namelist()) == [root + "LICENSE", root + "README.md", root + "exefs/subsdk9", table]
        readme = archive.read(root + "README.md")
        assert readme == expected["README.md"].split(b"## Build")[0]
        assert source.name.encode() in readme
        assert archive.read(root + "LICENSE") == expected["LICENSE"]
        plugin = archive.read(root + "exefs/subsdk9")
        assert plugin.startswith(b"NSO0")
        hashes, names = sizes.unpack_table(zstandard.ZstdDecompressor().decompress(archive.read(table)))
    selected = {"whistle", "travel"}
    assert not names and len(hashes) == 45
    arrival, rom, files = horse_assets.raw_payload(game, selected)
    assert (hashes, names) == sizes.budgets(arrival.whistle, rom, files)
    for path in test_resources.PRIVATE:
        assert path.encode() + b"\0" in plugin, path
        assert crc32(path.removesuffix(".zs").encode()) in hashes, path
    with TemporaryDirectory(dir=scratch) as tmp:
        path = Path(tmp) / "subsdk9"
        path.write_bytes(plugin)
        test_whistle.exercise(game, path, standalone=selected)
        test_travel.exercise(game, path, standalone=selected)
    print("Both archives, checksums, resource budgets and guest features passed.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O to enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-root", type=Path, required=True)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--scratch", type=Path, default=standalone.ROOT / ".work/horse-guest-tests")
    args = parser.parse_args()
    verify(args.game_root, args.release, args.scratch)
