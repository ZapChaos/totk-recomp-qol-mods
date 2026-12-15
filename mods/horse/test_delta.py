"""Run with python -B -m unittest mods.horse.test_delta from the project root."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from mods import horse_assets
from mods.horse import delta


GAME_ROOT = os.environ.get("TOTK_TEST_GAME_ROOT")
SCRATCH = horse_assets.REPO / ".work/horse-delta"


class DeltaTests(unittest.TestCase):
    def test_moved_and_repeated_ranges_are_copies(self):
        donor = bytes(range(256)) * 8
        block = donor[57:205]
        target = b"!" + block + b"?" + block
        patch = delta.encode(donor, target)
        self.assertLess(len(patch), 20)
        self.assertEqual(delta.decode(donor, patch, len(target)), target)
        self.assertEqual(delta.fnv1a(b"hello"), 0x4f9f2cab)

    def test_shared_graph_uses_relative_offsets(self):
        graph = bytes(range(216))
        changed = graph[50:] + b"new" + graph[:50]
        shared = delta.Shared(graph, changed, delta.encode(graph, changed))
        for position in (1, 380):
            source = b"x" * position + graph
            target = b"before" + changed + b"after"
            data = delta.encode(source, target, shared)
            self.assertLess(len(data), 20)
            self.assertEqual(delta.decode(source, data, len(target), shared), target)
            with self.assertRaises(ValueError):
                delta.decode(source[:-1], data, len(target), shared)
            with self.assertRaises(ValueError):
                delta.decode(source, data, len(target))

    def test_malformed_patch_fails_closed(self):
        for patch in (b"", b"\x00", b"\x01", b"\x02", b"\x03", b"\x03\x02",
                      b"\x04ab", b"\x80" * 5, b"\x80" * 4 + b"\x10"):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                delta.decode(b"a", patch, 1)

    def test_output_must_be_new_and_outside_game(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=SCRATCH) as tmp:
            game = Path(tmp) / "game"
            game.mkdir()
            for output in (game / "delta.inc", Path(tmp)):
                with self.assertRaisesRegex(ValueError, "outside"):
                    delta.build(game, output, ["travel"])


@unittest.skipUnless(GAME_ROOT, "Set TOTK_TEST_GAME_ROOT to a private 1.4.3 installation")
class PrivateDeltaTests(unittest.TestCase):
    def test_all_modes_match_the_original_overlay_generator(self):
        import zstandard

        game = Path(GAME_ROOT).resolve(strict=True)
        SCRATCH.mkdir(parents=True, exist_ok=True)
        for name, count in (("travel", 6), ("whistle", 41), ("whistle-travel", 45)):
            with self.subTest(name=name), TemporaryDirectory(dir=SCRATCH) as tmp:
                features = name.split("-")
                overlay = horse_assets.build(game, Path(tmp) / "romfs", features)
                arrival, rom, files = horse_assets.raw_payload(game, features)
                entries, data, common = delta.generate(rom, files, arrival.whistle)
                self.assertEqual(len(entries), count)
                self.assertEqual(bool(common.patch), "whistle" in features)
                self.assertEqual(data[:len(common.patch)], common.patch)
                dictionaries = {d.dict_id(): d for d in rom.dicts().values()}
                for e in entries:
                    packed = (overlay / e.path).read_bytes()
                    dictionary_id = zstandard.get_frame_parameters(packed).dict_id
                    expected = zstandard.ZstdDecompressor(dict_data=dictionaries.get(dictionary_id)).decompress(packed)
                    donor = e.donor.removeprefix("content:/")
                    self.assertEqual(e.donor.startswith("content:/"), donor != e.path)
                    source = rom.read(donor)
                    donor_packed = rom.raw(donor)
                    self.assertEqual((e.src_size, e.src_hash), (len(source), delta.fnv1a(source)))
                    self.assertEqual((e.packed_size, e.packed_hash, e.packed_head),
                                     (len(donor_packed), delta.fnv1a(donor_packed),
                                      int.from_bytes(donor_packed[:8], "little")))
                    self.assertEqual((e.dst_size, e.dst_hash), (len(expected), delta.fnv1a(expected)))
                    patch = data[e.offset:e.offset + e.length]
                    actual = delta.decode(source, patch, e.dst_size, common if common.patch else None)
                    self.assertEqual(actual, expected, e.path)


if __name__ == "__main__":
    unittest.main()
