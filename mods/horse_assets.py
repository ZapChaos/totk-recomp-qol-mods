"""Build TOTK Recomp horse mod resources from an unmodified 1.4.3 RomFS."""

import argparse
from collections.abc import Collection
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from .build import SUPPORTED_KITS
else:
    from build import SUPPORTED_KITS


REPO = Path(__file__).resolve().parents[1]
FEATURES = ("whistle", "travel")


def check_conflicts(game: Path, romfs: Path, mod_name: str) -> list[Path]:
    """Return game-relative paths of other mods that override a staged file."""
    if not romfs.is_dir():
        raise ValueError(f"Staged mod RomFS is missing: {romfs}")
    mods = game / "mods"
    if not mods.exists():
        return []

    resources = {file.relative_to(romfs).as_posix().casefold() for file in romfs.rglob("*") if file.is_file()}
    conflicts = []
    for mod in mods.iterdir():
        if not mod.is_dir() or mod.name.casefold() == mod_name.casefold():
            continue
        for overlay in mod.iterdir():
            if overlay.name.casefold() != "romfs" or not overlay.is_dir():
                continue
            conflicts.extend(
                file.relative_to(game) for file in overlay.rglob("*")
                if file.is_file() and file.relative_to(overlay).as_posix().casefold() in resources
            )
    return sorted(conflicts, key=lambda path: (path.as_posix().casefold(), path.as_posix()))


def build(game_root: Path, output: Path, features: Collection[str]) -> Path:
    """Write the selected assets into a new RomFS directory outside the source installation."""
    if not features or set(features).difference(FEATURES):
        raise ValueError("Select whistle, travel, or both")
    if output.exists() or output.is_symlink():
        raise ValueError(f"Output already exists: {output}")
    game = game_root.resolve(strict=True)
    output = output.resolve()
    if output.is_relative_to(game):
        raise ValueError("Output must be outside the source installation")

    arrival, rom, files = raw_payload(game, features)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".horse-assets-") as temp:
        stage = Path(temp) / "romfs"
        for relative, (raw, donor) in files.items():
            packed = arrival.whistle.encode_resource(rom, raw, donor)
            target = stage / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(packed)
        arrival.publish_directory(stage, output)
    return output


def raw_payload(game: Path, features: Collection[str]):
    """Return the resource helpers, RomFS and uncompressed replacements with donor paths."""
    if not features or set(features).difference(FEATURES):
        raise ValueError("Select whistle, travel, or both")
    arrival_spec = importlib.util.spec_from_file_location("horse_travel_arrival", REPO / "horse-travel/arrival.py")
    arrival = importlib.util.module_from_spec(arrival_spec)
    arrival_spec.loader.exec_module(arrival)
    whistle = arrival.whistle
    installation = json.loads((game / "totk-install.json").read_text(encoding="utf-8"))
    whistle.require(installation.get("version") == whistle.GAME_VERSION and
                    installation.get("release") in SUPPORTED_KITS,
                    f"Expected TOTK {whistle.GAME_VERSION} and Recomp {' or '.join(SUPPORTED_KITS)}")
    rom = whistle.Romfs(game / "romfs")

    files = {}
    tables = (whistle.EVENT_SETTINGS, whistle.EVENT_INFO)
    if "whistle" in features:
        files = {
            whistle.PLAYER_PACK: (whistle.build_player(rom, rescue=True), whistle.PLAYER_PACK),
            whistle.FLOW: (whistle.build_flow(rom, rescue=True), whistle.HORSE_FLOW),
            **whistle.build_horse_packs(rom, rescue=True),
            whistle.EVENT_SETTINGS: (whistle.add_event_row(rom, whistle.EVENT_SETTINGS, "DmF_SY_SmallDungeon3Arrive", {
                "FlowchartFileName": f"Work/Event/EventFlow/{whistle.EVENT_NAME}.evfc",
                "EntryPointName": whistle.EVENT_NAME,
            }), whistle.EVENT_SETTINGS),
            whistle.EVENT_INFO: (whistle.add_event_row(rom, whistle.EVENT_INFO, "DmF_SY_CoccoAtack", {}),
                                 whistle.EVENT_INFO),
        }
    if "travel" in features:
        destination = arrival.load_module("horse_travel_destination", arrival.HERE / "destination.py")
        departures = destination.departure_payload(rom)
        arrivals = {arrival.ARRIVAL_FLOW: (arrival.build_flow(rom), arrival.STOCK_FLOW)}
        private_paths = departures.keys() | arrivals.keys()
        whistle.require(not (departures.keys() & arrivals.keys() or private_paths & (rom.files.keys() | files.keys())),
                        "Horse travel assets must use private event paths")
        files.update(departures)
        files.update(arrivals)
        departure_rows = destination.departure_event_rows()
        whistle.require(departure_rows.keys() == set(tables), "Unexpected horse travel event tables")
        for path in tables:
            base = files[path][0] if path in files else rom.read(path)
            arrival_row = {"__RowId": arrival.EVENT_NAME}
            if path == whistle.EVENT_SETTINGS:
                arrival_row.update(FlowchartFileName=f"Work/Event/EventFlow/{arrival.EVENT_NAME}.evfc",
                                   EntryPointName=arrival.ENTRY_NAME)
            rows = ((arrival.STOCK_NAME, arrival_row), *departure_rows[path])
            files[path] = (arrival.add_event_rows(base, rows), path)

    return arrival, rom, files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-root", type=Path, required=True, help="source installation, read-only")
    parser.add_argument("--output", type=Path, required=True, help="new mod RomFS directory")
    parser.add_argument("--features", nargs="+", choices=FEATURES, required=True)
    args = parser.parse_args()
    try:
        print(build(args.game_root, args.output, args.features))
    except (OSError, ValueError, ImportError, KeyError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
