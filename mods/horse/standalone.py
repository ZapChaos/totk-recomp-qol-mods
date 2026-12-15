"""Build a direct-install Horse Companion from the maintainer's local files."""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from mods import build
from mods.horse import delta, sizes

ROOT = Path(__file__).resolve().parents[2]
PREFIX = "Horse-Companion-0.2.0-beta.1"
SOURCE = "Horse-Companion-Source"
MOD = "Horse Companion"
VARIANTS = {
    "Full": {"whistle", "travel"},
    "Whistle-Only": {"whistle"},
    "Travel-Only": {"travel"},
}
MODULES = """
mods/build.py mods/qol.h mods/requirements-win.txt mods/horse_assets.py
mods/runtime/guest.c mods/runtime/inline.S mods/runtime/plugin.ld
mods/horse/whistle.c mods/horse/travel/travel.c mods/horse/delta.py mods/horse/test_delta.py
mods/horse/resources.c mods/horse/virtual_fs.c mods/horse/sizes.py mods/horse/standalone.py
mods/horse/test_resources.py mods/horse/test_resources.c mods/horse/test_standalone.py
mods/horse/test_whistle.py mods/horse/travel/test_travel.py
exploration-map/app/LICENSE
""".split()
HELPERS = ["horse-whistle/build.py", "horse-travel/arrival.py", "horse-travel/destination.py",
           "exploration-map/app/gamefiles.py"]


def sources():
    result = {name: (ROOT / name).read_bytes() for name in MODULES}
    readme = ROOT / "mods/horse/README.md"
    result["README.md"] = (readme if readme.is_file() else ROOT / "README.md").read_bytes()
    if (ROOT / "mods/publish").is_dir():
        from mods.release import library
        result["LICENSE"] = (ROOT / "mods/publish/LICENSE").read_bytes()
        for name in HELPERS:
            result[name] = library(name).encode("utf-8")
    else:
        for name in [*HELPERS, "LICENSE"]:
            result[name] = (ROOT / name).read_bytes()
    return result


def package(path, root, files):
    with ZipFile(path, "x") as z:
        for name, content in sorted(files.items()):
            entry = ZipInfo(f"{root}/{name}")
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, content, compress_type=ZIP_DEFLATED)
    return sha256(path.read_bytes()).hexdigest() + "  " + path.name


def compile_mod(game, output, features):
    output.mkdir()
    with TemporaryDirectory(dir=output.parent) as scratch:
        folder = Path(scratch)
        print(delta.build(game, folder / "horse_delta.inc", features), flush=True)
        print(build.build(game, output / "exefs/subsdk9", features, folder), flush=True)
        sizes.build(game, output / "romfs", features)


def release(game, output):
    game = game.resolve(strict=True)
    if output.exists() or output.is_symlink() or output.resolve().is_relative_to(game):
        raise ValueError("Choose a fresh output directory outside the game")
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp)
        stage = folder / "release"
        stage.mkdir()
        src = sources()
        archive = stage / f"{PREFIX}-Source.zip"
        checks = [package(archive, SOURCE, src)]
        with ZipFile(archive) as z:
            z.extractall(folder)
        # Build only from the exported tree. No private maintenance scripts or cached mods.
        for variant in VARIANTS:
            mod = folder / variant
            print(variant, flush=True)
            subprocess.run([sys.executable, "-B", "-E", "-m", "mods.horse.standalone", "--game-root", game,
                            "--output", mod, "--compile-only", variant], cwd=folder / SOURCE, check=True)
            label = f"**{MOD} · {variant}**\n\n".encode("utf-8")
            player = {"LICENSE": src["LICENSE"], "README.md": label + src["README.md"].split(b"## Build")[0]}
            for name in ("exefs/subsdk9", "romfs/" + sizes.RESTBL.as_posix()):
                player[name] = (mod / name).read_bytes()
            checks.append(package(stage / f"{PREFIX}-{variant}.zip", MOD, player))
        (stage / "SHA256SUMS.txt").write_text("\n".join(checks) + "\n", encoding="utf-8", newline="\n")
        stage.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--compile-only", choices=VARIANTS, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.compile_only:
        if args.output.resolve().is_relative_to(args.game_root.resolve()):
            parser.error("Build outside the game directory")
        compile_mod(args.game_root.resolve(strict=True), args.output.resolve(), VARIANTS[args.compile_only])
    else:
        release(args.game_root, args.output)
