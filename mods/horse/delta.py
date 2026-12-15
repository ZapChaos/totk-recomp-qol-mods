"""Generate a read-only guest include from a local unmodified 1.4.3 installation."""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re

from mods import horse_assets


def fnv1a(data: bytes) -> int:
    value = 2166136261
    for byte in data:
        value = (value ^ byte) * 16777619 & 0xffffffff
    return value


def uleb(value: int) -> bytes:
    if not 0 <= value <= 0xffffffff:
        raise ValueError("Delta operand outside uint32")
    result = bytearray()
    while value >= 128:
        result.append((value & 127) | 128)
        value >>= 7
    result.append(value)
    return bytes(result)


def encode(source: bytes, target: bytes, shared=None) -> bytes:
    """ULEB128 (length << 1 | copy), followed by ULEB128 source offset or literal bytes."""
    # Index every position, including unaligned strings and shifted archive members.
    width = 8
    index = {source[i:i + width]: i for i in range(len(source) - width + 1)}
    # SARC aligns members with long runs of zeroes. Index their beginning, not their last 8 bytes.
    padding = max(re.finditer(b"\x00{8,}", source), key=lambda match: match.end() - match.start(), default=None)
    if padding:
        index[bytes(width)] = padding.start()
    if shared is not None:
        start = target.index(shared.target)
        # Opcode 0 applies the common horse graph patch relative to this archive's graph.
        return (_encode(source, target[:start], index, width) + b"\x00" + uleb(source.index(shared.source))
                + _encode(source, target[start + len(shared.target):], index, width))
    return _encode(source, target, index, width)


def _encode(source, target, index, width):
    result = bytearray()
    pos = first = shift = 0
    while pos + width <= len(target):
        key = target[pos:pos + width]
        start = pos + shift
        if start < 0 or not source.startswith(key, start):
            start = index.get(key)
            if start is None:
                pos += 1
                continue
        if pos > first:
            result.extend(uleb((pos - first) << 1))
            result.extend(target[first:pos])
        size = width
        limit = min(len(target) - pos, len(source) - start)
        while size + 256 <= limit and source.startswith(target[pos + size:pos + size + 256], start + size):
            size += 256
        while size < limit and source[start + size] == target[pos + size]:
            size += 1
        result.extend(uleb((size << 1) | 1))
        result.extend(uleb(start))
        shift = start - pos
        pos += size
        first = pos
    if first < len(target):
        result.extend(uleb((len(target) - first) << 1))
        result.extend(target[first:])
    return bytes(result)


def decode(source: bytes, data: bytes, size: int, shared=None) -> bytes:
    pos = 0

    def operand():
        nonlocal pos
        value = 0
        for shift in range(0, 35, 7):
            if pos >= len(data):
                raise ValueError("Truncated delta operand")
            part = data[pos]
            pos += 1
            value |= (part & 127) << shift
            if part < 128 and value <= 0xffffffff:
                return value
        raise ValueError("Delta operand overflow")

    result = bytearray()
    while pos < len(data):
        tag = operand()
        if tag == 0 and shared is not None:
            start = operand()
            if start + len(shared.source) > len(source) or len(shared.target) > size - len(result):
                raise ValueError("Invalid shared delta range")
            result.extend(decode(source[start:start + len(shared.source)], shared.patch, len(shared.target)))
            continue
        count = tag >> 1
        if not count or count > size - len(result):
            raise ValueError("Invalid delta length")
        if tag & 1:
            start = operand()
            if start + count > len(source):
                raise ValueError("Invalid donor range")
            result.extend(source[start:start + count])
        else:
            if pos + count > len(data):
                raise ValueError("Truncated literal")
            result.extend(data[pos:pos + count])
            pos += count
    if len(result) != size:
        raise ValueError("Incomplete delta")
    return bytes(result)


@dataclass(frozen=True)
class Entry:
    path: str
    donor: str
    src_size: int
    dst_size: int
    src_hash: int
    dst_hash: int
    offset: int
    length: int
    packed_size: int
    packed_hash: int
    packed_head: int


@dataclass(frozen=True)
class Shared:
    source: bytes
    target: bytes
    patch: bytes


def generate(rom, files, whistle) -> tuple[list[Entry], bytes, Shared]:
    entries = []
    stream = bytearray()
    base = "Pack/Actor/GameRomHorse.pack.zs"
    shared = Shared(b"", b"", b"")
    if base in files:
        stock = whistle.sarc(rom.read(base))[whistle.HORSE_EVENT_AINB]
        changed = whistle.sarc(files[base][0])[whistle.HORSE_EVENT_AINB]
        shared = Shared(stock, changed, encode(stock, changed))
        stream.extend(shared.patch)
    for path, (raw, donor) in sorted(files.items()):
        guest_donor = donor if donor == path else "content:/" + donor
        if max(len(path.encode("ascii")), len(guest_donor.encode("ascii"))) >= 96:
            raise ValueError("Guest path field exhausted")
        source, packed = rom.read(donor), rom.raw(donor)
        common = shared if path.startswith("Pack/Actor/GameRomHorse") and shared.patch else None
        patch = encode(source, raw, common)
        if decode(source, patch, len(raw), common) != raw:
            raise ValueError(f"Delta did not round-trip: {path}")
        entries.append(Entry(path, guest_donor, len(source), len(raw), fnv1a(source), fnv1a(raw),
                             len(stream), len(patch), len(packed), fnv1a(packed),
                             int.from_bytes(packed[:8], "little")))
        stream.extend(patch)
    return entries, bytes(stream), shared


def include(entries: list[Entry], stream: bytes, shared: Shared) -> str:
    lines = [
        "/* Generated locally from 1.4.3. Keep this include out of source exports. */",
        "typedef struct {",
        "    char path[96], donor[96];",
        "    unsigned src_size, dst_size, src_hash, dst_hash, offset, length;",
        "    unsigned packed_size, packed_hash;",
        "    unsigned long long packed_head;",
        "} HorseDelta;",
        f"#define HORSE_DELTA_COUNT {len(entries)}u",
        f"#define HORSE_DELTA_MAX_SRC {max(e.src_size for e in entries)}u",
        f"#define HORSE_DELTA_MAX_DST {max(e.dst_size for e in entries)}u",
        f"#define HORSE_DELTA_MAX_PACKED {max(e.packed_size for e in entries)}u",
        f"#define HORSE_DELTA_SHARED_SIZE {len(shared.patch)}u",
        f"#define HORSE_DELTA_SHARED_SRC {len(shared.source)}u",
        f"#define HORSE_DELTA_SHARED_DST {len(shared.target)}u",
        "static const HorseDelta horse_deltas[] = {",
    ]
    for e in entries:
        lines.append(f"    {{{json.dumps(e.path)}, {json.dumps(e.donor)}, {e.src_size}u, {e.dst_size}u, "
                     f"0x{e.src_hash:08x}u, 0x{e.dst_hash:08x}u, {e.offset}u, {e.length}u, "
                     f"{e.packed_size}u, 0x{e.packed_hash:08x}u, 0x{e.packed_head:016x}ull}},")
    lines.extend(["};", "static const unsigned char horse_delta_data[] = {"])
    lines.extend("    " + ",".join(map(str, stream[i:i + 32])) + "," for i in range(0, len(stream), 32))
    lines.append("};\n")
    return "\n".join(lines)


def build(game_root: Path, output: Path, features):
    game = game_root.resolve(strict=True)
    if output.is_symlink() or output.exists() or output.resolve().is_relative_to(game):
        raise ValueError("Choose a new include outside the source installation")
    arrival, rom, files = horse_assets.raw_payload(game, features)
    entries, stream, shared = generate(rom, files, arrival.whistle)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="ascii", newline="\n") as f:
        f.write(include(entries, stream, shared))
    return {"count": len(entries), "delta": len(stream), "raw": sum(e.dst_size for e in entries),
            "max_src": max(e.src_size for e in entries), "max_dst": max(e.dst_size for e in entries),
            "max_packed": max(e.packed_size for e in entries), "shared": len(shared.patch)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--features", nargs="+", choices=horse_assets.FEATURES, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.game_root, args.output, args.features)))
