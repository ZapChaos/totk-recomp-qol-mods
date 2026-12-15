"""Build the private horse fast-travel events for TOTK 1.4.3."""

import argparse
import hashlib
import importlib.util
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep

from byml import Byml, Writer
from evfl import EventFlow
from evfl.common import StringHolder
from evfl.container import Container
from evfl.event import ActionEvent, Event, SwitchEvent
from evfl.util import make_index, make_rindex
import zstandard as zstd


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HERE = Path(__file__).resolve().parent
whistle = load_module("horse_whistle_build", HERE.parent / "horse-whistle" / "build.py")

EVENT_NAME = "TotkCustomizations_HorseTravelArrive"
ENTRY_NAME = "HorseTravel"
STOCK_NAME = "DmF_SY_WarpOut"
STOCK_FLOW = f"Event/EventFlow/{STOCK_NAME}.bfevfl.zs"
ARRIVAL_FLOW = f"Event/EventFlow/{EVENT_NAME}.bfevfl.zs"
SOLO_MOD = Path("payload/mods/Horse Travel 1.4.3/romfs")
MOUNT_DISTANCE = 12.0


def symbol(symbols, name):
    entry = next((item for item in symbols if item.v == name), None)
    if entry is None:
        entry = StringHolder(name)
        symbols.append(entry)
    return make_rindex(entry)


def append_action(chart, name, actor, command, parameters, following):
    event = Event()
    event.name = name
    event.data = ActionEvent()
    event.data.actor = make_rindex(actor)
    event.data.actor_action = symbol(actor.actions, command)
    event.data.params = Container()
    event.data.params.data = parameters
    event.data.nxt = make_index(following)
    chart.events.append(event)
    return event


def append_query(chart, name, actor, command, parameters, cases):
    event = Event()
    event.name = name
    event.data = SwitchEvent()
    event.data.actor = make_rindex(actor)
    event.data.actor_query = symbol(actor.queries, command)
    event.data.params = Container()
    event.data.params.data = parameters
    event.data.cases = {case: make_rindex(following) for case, following in cases.items()}
    chart.events.append(event)
    return event


def read_flow(raw):
    flow = EventFlow()
    flow.read(raw)
    return flow


def build_flow(rom):
    flow = read_flow(rom.read(STOCK_FLOW))
    chart = flow.flowchart
    events = {event.name: event for event in chart.events}
    actors = {actor.identifier.name: actor for actor in chart.actors}
    entry, = chart.entry_points
    whistle.require(
        (flow.name, chart.name, entry.name, entry.main_event.v.name)
        == (STOCK_NAME, STOCK_NAME, "EntryPoint0", "Event14")
        and [branch.v.name for branch in events["Event10"].data.forks] == ["Event2", "Event17"]
        and events["Event10"].data.join.v is events["Event11"]
        and events["Event11"].data.nxt.v is events["Event16"]
        and events["Event16"].data.nxt.v is events["Event15"]
        and events["Event15"].data.nxt.v is events["Event20"]
        and events["Event20"].data.nxt.v is events["Event12"]
        and events["Event4"].data.nxt.v is events["Event18"]
        and events["Event8"].data.nxt.v is events["Event1"]
        and events["Event1"].data.nxt.v is events["Event6"]
        and events["Event18"].data.actor_action.v.v == "EventTriggerPlayerSetModelWarpEffect",
        "Unexpected 1.4.3 WarpOut arrival flow",
    )
    flow.name = chart.name = EVENT_NAME
    entry.name = ENTRY_NAME

    template = read_flow(rom.read(whistle.HORSE_FLOW)).flowchart
    horse = next(actor for actor in template.actors if actor.identifier.name == "OwnedHorse_ForEvent")
    game_data = next(actor for actor in template.actors if actor.identifier.name == "GameDataActor")
    horse.actions, horse.queries = [], []
    game_data.actions, game_data.queries = [], []
    chart.actors.extend((horse, game_data))

    race = read_flow(rom.read("Event/EventFlow/Circuit_FaronWoods_MiniGame.bfevfl.zs")).flowchart
    ride_template = next(event for event in race.events if event.name == "Event299").data
    mount_wait = ride_template.nxt.v.data
    warp_in = read_flow(rom.read("Event/EventFlow/DmF_SY_WarpIn.110.bfevfl.zs")).flowchart
    pose_template = next(event for event in warp_in.events if event.name == "Event72").data
    whistle.require(
        ride_template.actor.v.identifier.name == "LastRiddenAnimal_ForEvent"
        and ride_template.actor_action.v.v == "EventTriggerRequestRideMe"
        and ride_template.params.data == {
            "TargetActorName": "Player", "TargetActorInstanceName": "", "RidingMode": 1, "SeatIndex": 0,
        }
        and mount_wait.actor_action.v.v == "EventWait"
        and mount_wait.params.data == {"IsWaitEnd": True, "Frames": 10},
        "Unexpected stock riding action in the Faron horse race",
    )
    whistle.require(
        pose_template.actor.v.identifier.name == "Player"
        and pose_template.actor_action.v.v == "EventPlayerPlayASForFlowchart"
        and pose_template.params.data.get("ASCommand") == "HorseWait"
        and pose_template.params.data.get("IsWaitEnd") is False,
        "Unexpected stock mounted pose in WarpIn",
    )

    player = actors["Player"]
    timer = actors["EventSystemActor"]
    begin_effect = events["Event20"]
    ground_idle = events["Event15"]
    riding_command = "EventQueryPlayerCheckRideHorse"
    riding_params = {"Type": 0, "IsRidingAny": True, "ActorFileName": ""}

    check_after_reveal = append_query(
        chart, "KeepMountedAnimation", player, riding_command, dict(riding_params),
        {0: events["Event6"], 1: events["Event1"]},
    )
    events["Event8"].data.nxt = make_index(check_after_reveal)

    initial_camera_reset = events["Event17"].data
    mounted_camera = append_action(
        chart, "ResetCameraForRider", actors["EventCamera"], initial_camera_reset.actor_action.v.v,
        dict(initial_camera_reset.params.data), begin_effect,
    )
    wait_for_pose = append_action(
        chart, "WaitForMountedPose", timer, "EventWait", {"IsWaitEnd": True, "Frames": 30}, mounted_camera,
    )
    mounted_pose = append_action(
        chart, "PlayMountedArrivalPose", player, pose_template.actor_action.v.v,
        dict(pose_template.params.data), wait_for_pose,
    )
    recheck_mount = append_query(
        chart, "RecheckRidingBeforeEffect", player, riding_command, dict(riding_params),
        {0: mounted_pose, 1: ground_idle},
    )
    give_mount_time = append_action(
        chart, "WaitForRiderLink", timer, "EventWait", {"IsWaitEnd": True, "Frames": 24}, recheck_mount,
    )
    check_mount = append_query(
        chart, "ConfirmRidingBeforeEffect", player, riding_command, dict(riding_params),
        {0: mounted_pose, 1: give_mount_time},
    )
    wait_for_mount = append_action(
        chart, "WaitForSaddle", timer, mount_wait.actor_action.v.v, dict(mount_wait.params.data), check_mount,
    )
    ride = append_action(
        chart, "MountOutsideOwnedHorse", horse, ride_template.actor_action.v.v,
        dict(ride_template.params.data), wait_for_mount,
    )
    nearby_command = "EventQueryIsOwnedHorseNear"
    nearby_params = {"Distance": MOUNT_DISTANCE}
    check_retry = append_query(
        chart, "RecheckHorseNearDestination", player, nearby_command, dict(nearby_params), {0: ride, 1: ground_idle},
    )
    wait_for_horse = append_action(
        chart, "WaitForNearbyHorse", timer, "EventWait", {"IsWaitEnd": True, "Frames": 15}, check_retry,
    )
    check_nearby = append_query(
        chart, "CheckHorseNearDestination", player, nearby_command, dict(nearby_params),
        {0: ride, 1: wait_for_horse},
    )
    check_outside = append_query(
        chart, "CheckHorseIsStillOutside", game_data, "EventQueryIsGameDataInt",
        {"GameDataName": "OutsideOwnedHorseIndex", "Value": 0, "Index": -1},
        {0: ground_idle, 1: check_nearby, 2: check_nearby},
    )
    # Event16 follows both branches of the stock hide/camera fork. Even the
    # blue XLink silhouette must wait for the seated pose, not just Event18.
    events["Event16"].data.nxt = make_index(check_outside)

    with io.BytesIO() as binary:
        whistle.require(flow.write(binary), "Horse arrival event did not serialize")
        raw = binary.getvalue()
    verify_flow(raw)
    return raw


def verify_flow(raw):
    flow = read_flow(raw)
    chart = flow.flowchart
    by_name = {event.name: event.data for event in chart.events}
    entry, = chart.entry_points
    whistle.require(
        (flow.name, chart.name, entry.name, entry.main_event.v.name)
        == (EVENT_NAME, EVENT_NAME, ENTRY_NAME, "Event14")
        and by_name["Event16"].nxt.v.name == "CheckHorseIsStillOutside"
        and by_name["Event4"].nxt.v.name == "Event18"
        and by_name["CheckHorseIsStillOutside"].cases[0].v.name == "Event15"
        and by_name["RecheckHorseNearDestination"].cases[1].v.name == "Event15"
        and by_name["MountOutsideOwnedHorse"].actor.v.identifier.name == "OwnedHorse_ForEvent"
        and by_name["MountOutsideOwnedHorse"].actor_action.v.v == "EventTriggerRequestRideMe"
        and by_name["MountOutsideOwnedHorse"].nxt.v.name == "WaitForSaddle"
        and by_name["ConfirmRidingBeforeEffect"].cases[0].v.name == "PlayMountedArrivalPose"
        and by_name["RecheckRidingBeforeEffect"].cases[1].v.name == "Event15"
        and by_name["PlayMountedArrivalPose"].params.data["ASCommand"] == "HorseWait"
        and by_name["PlayMountedArrivalPose"].nxt.v.name == "WaitForMountedPose"
        and by_name["WaitForMountedPose"].nxt.v.name == "ResetCameraForRider"
        and by_name["ResetCameraForRider"].nxt.v.name == "Event20"
        and by_name["KeepMountedAnimation"].cases[0].v.name == "Event6"
        and by_name["KeepMountedAnimation"].cases[1].v.name == "Event1",
        "Horse arrival event did not round-trip",
    )


def add_event_rows(raw, additions):
    rows = Byml(raw).parse()
    row_ids = [row["__RowId"] for row in rows]
    by_id = {row["__RowId"]: row for row in rows}
    new_ids = [changes["__RowId"] for _, changes in additions]
    whistle.require(row_ids == sorted(by_id) and len(set(new_ids)) == len(new_ids)
                    and not by_id.keys() & set(new_ids), "Unexpected event table rows")
    new_rows = [{**by_id[donor], **changes} for donor, changes in additions]
    merged = sorted([*rows, *new_rows], key=lambda row: row["__RowId"])
    encoded = Writer(merged, be=False, version=7).get_bytes()
    whistle.require(Byml(encoded).parse() == merged, "Horse fast-travel event table did not round-trip")
    return encoded




def publish_directory(stage, output):
    # Windows can briefly hold recently written package files open.
    retry_delays = iter((0.1, 0.2, 0.4, 0.8, 1.6))
    while True:
        try:
            stage.rename(output)
            return
        except PermissionError as error:
            delay = next(retry_delays, None)
            if delay is None or getattr(error, "winerror", None) not in (5, 32, 33):
                raise
            sleep(delay)
