import os
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from mods import horse_assets


REPO = Path(__file__).resolve().parents[2]
SCRATCH = REPO / ".work/qol-assets"
GAME_ROOT = os.environ.get("TOTK_TEST_GAME_ROOT")


class HorseAssetTests(unittest.TestCase):
    def setUp(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        scratch = TemporaryDirectory(dir=SCRATCH)
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def test_build_refuses_existing_or_source_installation_outputs(self):
        game = self.root / "game"
        game.mkdir()
        with self.assertRaisesRegex(ValueError, "outside the source installation"):
            horse_assets.build(game, game / "mods/horse/romfs", ("travel",))
        self.assertFalse((game / "mods").exists())
        with self.assertRaisesRegex(ValueError, "already exists"):
            horse_assets.build(game, self.root, ("whistle",))

    def test_conflicts_are_case_insensitive_and_ignore_the_target_mod(self):
        game = self.root / "game"
        staged = self.root / "romfs"
        relative = Path("RSDB/EventSetting.Product.143.rstbl.byml.zs")
        other = Path("mods/Other/ROMFS") / relative.as_posix().lower()
        second = Path("mods/second/romfs") / relative
        for path in (
            staged / relative,
            game / "mods/Installed/romfs" / relative,
            game / other,
            game / second,
            game / "mods/Unrelated/romfs/RSDB/Other.zs",
            game / "mods/Unrelated/alternate" / relative,
        ):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"same bytes")
        self.assertEqual(horse_assets.check_conflicts(game, staged, "installed"), [other, second])

    def test_clean_installation_has_no_conflicts(self):
        staged = self.root / "romfs"
        staged.mkdir()
        game = self.root / "game"
        game.mkdir()
        self.assertEqual(horse_assets.check_conflicts(game, staged, "New mod"), [])


@unittest.skipUnless(GAME_ROOT, "Set TOTK_TEST_GAME_ROOT to the private 1.4.3 installation")
class HorseAssetCombinationTests(unittest.TestCase):
    def test_rescue_graph_retains_whistle_and_checks_the_whole_landing(self):
        from ainb import AINB
        from evfl import EventFlow

        arrival, _, files = horse_assets.raw_payload(Path(GAME_ROOT), {"whistle"})
        w = arrival.whistle

        def nodes(pack, name):
            return AINB.from_binary(w.sarc(files[pack][0])[name]).as_dict()["Nodes"]

        def value(node, kind, name):
            return next(p["Default Value"] for p in node["Parameters"]["Inputs"][kind] if p["Name"] == name)

        player = nodes(w.PLAYER_PACK, w.WHISTLE_AINB)
        self.assertIn("ExecutePlayerWhistle", [player[c["Node Index"]]["Name"] for c in player[0]["Plugs"]["Child"]])
        near = w.named_node(player, "QueryIsOwnedHorseNear")
        self.assertEqual(value(near, "Float", "Distance"), 50.0)
        branch, = [node for node in player if node["Queries"] == [near["Node Index"]]]
        choices = {c["Name"]: player[c["Node Index"]] for c in branch["Plugs"]["Child"]}
        self.assertEqual(value(choices["True"], "String", "GameDataFullName"), w.RESCUE_KEY)
        middle = choices["False"]
        audible = player[middle["Queries"][0]]
        self.assertEqual(audible["Name"], "QueryIsOwnedHorseNear")
        self.assertEqual(value(audible, "Float", "Distance"), 500.0)
        targets = {c["Name"]: player[c["Node Index"]] for c in middle["Plugs"]["Child"]}
        self.assertEqual(value(targets["True"], "String", "GameDataFullName"), w.DISTANT_KEY)
        self.assertEqual(value(targets["False"], "String", "EventName"), w.EVENT_NAME)
        self.assertFalse(value(targets["False"], "Bool", "NoStarter"))

        flow = EventFlow()
        flow.read(files[w.FLOW][0])
        events = {e.name: e.data for e in flow.flowchart.events}
        self.assertEqual(events["KeepNearbyHorseInPlace"].params.data["Distance"], 4.0)
        self.assertEqual(events["RefreshAfterHorseRelocation"].nxt.v.name, "RequestNaturalHorseApproach")
        self.assertEqual(events["CheckHorseLanding"].cases[1].v.name, "ReportUnsafeLanding")
        self.assertIsNone(events["ReportUnsafeLanding"].nxt.v)

        horse = nodes("Pack/Actor/GameRomHorse.pack.zs", w.HORSE_EVENT_AINB)
        warps = [node for node in horse if node["Name"] == "OneshotWarpToTargetPosAndRot"
                 and horse[node["Queries"][0]]["Name"] == "QueryPathfindingIsTargetPosOnValidNavMesh"]
        self.assertEqual(len(warps), 2)
        for warp in warps:
            nav, rotation = warp["Queries"]
            # Preserve the player's heading. Aiming straight at the player
            # caused the horse to push them several metres on arrival.
            self.assertEqual(horse[rotation]["Name"], "QueryFindActorPositionByName")
        report = w.named_node(horse, "OneShotRequestOpenSimpleInfoUI")
        self.assertEqual(value(report, "Int", "SimpleInfoType"), 47)  # CannotCallNow
        rays = [node for node in horse if node["Name"] == "QueryPhysicsRayCastDistanceToGroundFromPosition"
                and value(node, "Bool", "IsIncludeWater")]
        # Per side: center, four footprint edges and the midpoint of the approach.
        self.assertEqual(sorted(value(ray, "Float", "YOffset") for ray in rays),
                         [0.875] * 8 + [1.25] * 2 + [1.5] * 2)
        for ray in rays:
            checks = [n for n in horse if n["Name"] == "QueryMathEqualS32" and n["Queries"] == [ray["Node Index"]]]
            self.assertEqual({value(n, "Int", "S32Base") for n in checks}, {4, 38, 39, 40, 41, 42, 43})

    def test_modes_share_exactly_the_two_merged_event_tables(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=SCRATCH) as scratch:
            root = Path(scratch)
            game = Path(GAME_ROOT)
            assets = {}
            for name, features in (("whistle", ("whistle",)), ("travel", ("travel",)),
                                   ("combined", ("whistle", "travel"))):
                output = horse_assets.build(game, root / name / "romfs", features)
                assets[name] = {path.relative_to(output).as_posix(): path.read_bytes()
                                for path in output.rglob("*") if path.is_file()}

            whistle, travel, combined = (assets[name] for name in ("whistle", "travel", "combined"))
            self.assertEqual((len(whistle), len(travel), len(combined)), (41, 6, 45))
            self.assertEqual(whistle.keys() | travel.keys(), combined.keys())
            tables = {"RSDB/EventSetting.Product.143.rstbl.byml.zs",
                      "RSDB/GameAnalyzedEventInfo.Product.143.rstbl.byml.zs"}
            self.assertEqual(whistle.keys() & travel.keys(), tables)
            for solo in (whistle, travel):
                for path in solo.keys() - tables:
                    self.assertEqual(solo[path], combined[path], path)

            from byml import Byml
            from zstandard import ZstdDecompressor, get_frame_parameters

            spec = importlib.util.spec_from_file_location("gamefiles", REPO / "exploration-map/app/gamefiles.py")
            gamefiles = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(gamefiles)
            rom = gamefiles.Romfs(game / "romfs")
            dictionaries = {data.dict_id(): data for data in rom.dicts().values()}

            def read_rows(data):
                dictionary_id = get_frame_parameters(data).dict_id
                dictionary = dictionaries[dictionary_id] if dictionary_id else None
                raw = ZstdDecompressor(dict_data=dictionary).decompress(data, max_output_size=1 << 26)
                return {row["__RowId"]: row for row in Byml(raw).parse()}

            for table in tables:
                whistle_rows = read_rows(whistle[table])
                travel_rows = read_rows(travel[table])
                combined_rows = read_rows(combined[table])
                stock_rows = read_rows(rom.raw(table))
                self.assertEqual(whistle_rows | travel_rows, combined_rows)
                self.assertEqual({key: combined_rows[key] for key in stock_rows}, stock_rows)
                self.assertEqual(set(whistle_rows) - travel_rows.keys(), {"TotkCustomizations_HorseWhistle"})
                self.assertEqual(len(travel_rows.keys() - whistle_rows.keys()), 8)


if __name__ == "__main__":
    unittest.main()
