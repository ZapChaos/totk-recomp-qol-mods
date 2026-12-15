"""Build one Recomp-compatible 1.4.3 guest plugin from project sources."""
import argparse
from hashlib import sha256
from pathlib import Path
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
BUILD_ID = bytes.fromhex("277178b7dba1b6d4949a84778d4abc58b31b34f5")
SUPPORTED_KITS = ("0.5.2+a08476d1", "0.5.3+63570a36")
FEATURES = {"whistle", "travel", "bars", "sort"}


def pack(elf_path):
    """Package an uncompressed NSO with three page-aligned guest segments."""
    from elftools.elf.elffile import ELFFile

    header = bytearray(0x100)
    header[:4] = b"NSO0"
    struct.pack_into("<I", header, 12, 0x38)
    payload = bytearray()
    with elf_path.open("rb") as stream:
        elf = ELFFile(stream)
        segments = [s for s in elf.iter_segments() if s["p_type"] == "PT_LOAD"]
        if [s["p_flags"] for s in segments] != [5, 4, 6] or segments[0]["p_vaddr"]:
            raise ValueError("Expected RX, R, RW guest segments starting at zero")
        for i, seg in enumerate(segments):
            data = seg.data()
            if seg["p_vaddr"] % 4096 or not data:
                raise ValueError("Invalid guest segment")
            struct.pack_into("<III", header, 16 + i * 16, len(payload) + 256, seg["p_vaddr"], len(data))
            struct.pack_into("<I", header, 96 + i * 4, len(data))
            header[160 + 32*i:192 + 32*i] = sha256(data).digest()
            payload += data
        struct.pack_into("<I", header, 60, seg["p_memsz"]-seg["p_filesz"])
        for name, offset in ((".dynstr", 144), (".dynsym", 152)):
            section = elf.get_section_by_name(name)
            struct.pack_into("<II", header, offset, section["sh_addr"] - segments[1]["p_vaddr"], section["sh_size"])
    header[64:96] = sha256(payload).digest()
    return header + payload


def build(game, output, features, delta_dir=None):
    game = game.resolve(strict=True)
    kit = game / "build-kit"
    output = output.resolve()
    if output.exists() or output.is_relative_to(game):
        raise ValueError("Choose a fresh staging file outside your game")
    if not features or not features <= FEATURES or (features & {"whistle","travel"} and features & {"sort","bars"}):
        raise ValueError("Select one module per build")
    if (kit / "VERSION").read_text().strip() not in SUPPORTED_KITS:
        raise ValueError("Unsupported Recomp version")
    with (game / "exefs/main").open("rb") as f:
        data = f.read(84)
    if data[:4] != b"NSO0" or data[64:84] != BUILD_ID:
        raise ValueError("Expected game 1.4.3")
    sources = [ROOT/"runtime/guest.c", ROOT/"runtime/inline.S"]
    options = []
    if delta_dir is not None:
        if not features <= {"whistle", "travel"}:
            raise ValueError("Only horse plugins use resource deltas")
        sources.extend([ROOT/"horse/resources.c", ROOT/"horse/virtual_fs.c"])
        options = ["-DHORSE_RESOURCES", "-I", delta_dir]
    if "whistle" in features:
        sources.append(ROOT/"horse/whistle.c")
    for feature, directory in (("travel","horse/travel"), ("bars","equipment/layout"), ("sort","equipment/sort")):
        if feature in features:
            sources.extend(sorted((ROOT/directory).glob("*.c")))
    if features & {"bars","sort"}:
        sources.append(ROOT/"equipment/card/values.c")
    if "bars" in features:
        sources.append(ROOT/"equipment/card/card.c")
    tools = kit / "llvm/bin"
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        objects = []
        for i, src in enumerate(sources):
            obj = Path(tmp) / f"{i}.o"
            subprocess.run([tools/"clang.exe", "--target=aarch64-none-elf", "-I", ROOT, "-O2",
                            "-ffreestanding", "-fPIC", "-mno-outline-atomics", "-fno-builtin",
                            "-fvisibility=hidden", "-fno-stack-protector", "-fno-unwind-tables",
                            "-Wall", "-Wextra", "-Werror", *options, *["-D"+s.upper() for s in sorted(features)],
                            "-c", src, "-o", obj], check=True)
            objects.append(obj)
        elf = Path(tmp)/"plugin.elf"
        subprocess.run([tools/"ld.lld.exe", "-flavor", "gnu", "-m", "aarch64elf", "-shared",
                        "-Bsymbolic", "--hash-style=sysv", "-z", "max-page-size=4096",
                        "-init", "qol_init", "-T", ROOT/"runtime/plugin.ld", *objects, "-o", elf], check=True)
        data = pack(elf)
        with output.open("xb") as f:
            f.write(data)
    return sha256(data).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--features", choices=sorted(FEATURES), nargs="+", required=True)
    args = parser.parse_args()
    print(build(args.game_root, args.output, set(args.features)), args.output)
