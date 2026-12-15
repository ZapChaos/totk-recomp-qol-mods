"""Maintainer tool for extracting direct-install Equipment Plus archives from a clean source set."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[2]
PREFIX = "Equipment-Plus-0.1.0-beta.4"
SOURCE_DIR = "Equipment-Plus-Source"
VARIANTS = {"Full": ("sort", "bars"), "Sorting-Only": ("sort",), "Bars-Only": ("bars",)}
SOURCES = """
mods/build.py mods/qol.h mods/runtime/guest.c mods/runtime/inline.S mods/runtime/plugin.ld
mods/equipment/card/card.c mods/equipment/card/values.c mods/equipment/card/values.h
mods/equipment/layout/layout.c mods/equipment/sort/mode.c mods/equipment/sort/sort.c
mods/equipment/sort/sort.h mods/equipment/sort/tests/test_sort.c
mods/equipment/standalone.py mods/equipment/README.md
""".split()


def package(folder, variant, files):
    path = folder / f"{PREFIX}-{variant}.zip"
    root = SOURCE_DIR if variant == "Source" else "Equipment Plus"
    with ZipFile(path, "x") as archive:
        for name, data in sorted(files.items()):
            entry = ZipInfo(f"{root}/{name}")
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED)
    return hashlib.sha256(path.read_bytes()).hexdigest() + "  " + path.name


def build(game, output):
    game = game.resolve(strict=True)
    if output.is_symlink() or output.exists() or output.resolve().is_relative_to(game):
        raise ValueError("Select a new output folder outside the game.")
    output = output.resolve()
    license_path = ROOT / "mods/publish/LICENSE"
    if not license_path.exists():
        license_path = ROOT / "LICENSE"
    sources = {name: (ROOT / name).read_bytes() for name in SOURCES}
    sources["LICENSE"] = license_path.read_bytes()
    sources["README.md"] = sources["mods/equipment/README.md"]
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output.parent) as scratch:
        stage = Path(scratch) / "stage"
        stage.mkdir()
        records = [package(stage, "Source", sources)]
        # Never build against unrelated C files or include a local RomFS.
        with ZipFile(stage / f"{PREFIX}-Source.zip") as src:
            src.extractall(scratch)
        project = Path(scratch) / SOURCE_DIR
        for label, features in VARIANTS.items():
            plugin = Path(scratch) / label
            subprocess.run([sys.executable, "-B", project / "mods/build.py", "--game-root", game,
                            "--output", plugin, "--features", *features], check=True)
            data = plugin.read_bytes()
            if len(data) <= 256 or data[:4] != b"NSO0":
                raise ValueError(f"Not an NSO: {label}")
            note = f"Equipment Plus / {label}\nGPL-2.0-only\nSource: {PREFIX}-Source.zip\n\n"
            records.append(package(stage, label, {
                "exefs/subsdk9": data, "LICENSE": sources["LICENSE"],
                "README.txt": note.encode() + sources["README.md"].split(b"## Build")[0],
            }))
        (stage / "SHA256SUMS.txt").write_text("\n".join(records) + "\n", encoding="utf-8", newline="\n")
        stage.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.game_root, args.output)
