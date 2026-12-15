"""Build the Horse Whistle RomFS overlay from a local TOTK 1.4.3 installation."""

import argparse
from bisect import bisect_left
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from time import sleep
from uuid import NAMESPACE_URL, uuid5

from ainb import AINB
from byml import Byml, Writer
from evfl import EventFlow
from evfl.common import StringHolder
from evfl.container import Container
from evfl.entry_point import EntryPoint
from evfl.event import ActionEvent, Event, SwitchEvent
from evfl.flowchart import Flowchart
from evfl.util import make_index, make_rindex
import zstandard as zstd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "exploration-map" / "app"))
from gamefiles import Romfs, sarc


GAME_VERSION = "1.4.3"
RECOMP_RELEASE = "0.5.2+a08476d1"
MOD = Path("payload/mods/Horse Whistle 1.4.3/romfs")
EVENT_NAME = "TotkCustomizations_HorseWhistle"
FLOW = f"Event/EventFlow/{EVENT_NAME}.bfevfl.zs"
PLAYER_PACK = "Pack/Actor/Player.pack.zs"
WHISTLE_AINB = "AI/Player.sub.action.whistle.module.ainb"
HORSE_FLOW = "Event/EventFlow/HorseInnMaster.101.bfevfl.zs"
EVENT_SETTINGS = "RSDB/EventSetting.Product.143.rstbl.byml.zs"
EVENT_INFO = "RSDB/GameAnalyzedEventInfo.Product.143.rstbl.byml.zs"
NATIVE_WHISTLE_RANGE = 500.0
NATURAL_APPROACH_RANGE = 50.0
CAMERA_REAR_OFFSET = -6.0
CAMERA_SIDE_OFFSET = 8.0
# The stock horse LOD changes at 10 m. Leave room for the navigation projection.
HORSE_ACTIVE_RADIUS = 9.5
# Phive materials for HeavySand, water variants, lava, bog and contaminated water.
UNSAFE_LANDING_MATERIALS = (4, 38, 39, 40, 41, 42, 43)
HORSE_EVENT_AINB = "AI/GameRomHorse.event.root.ainb"
HORSE_NAV_QUERY = "TotkCustomizations_CanReturnHorse"
HORSE_WARP_ACTION = "TotkCustomizations_WarpHorseOffCamera"
HORSE_CALL_ACTION = "TotkCustomizations_RequestHorseApproach"
READY_CALL_KEY = "TotkCustomizations_CallReadyOwnedHorse"
RESCUE_KEY = "TotkCustomizations_RescueOwnedHorse"
DISTANT_KEY = "TotkCustomizations_RecallDistantHorse"
HORSE_BLOCKED_ACTION = "TotkCustomizations_HorseLandingBlocked"
ARRIVAL_RADIUS = 4.0


def require(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def encode_resource(rom, content, sample):
    dictionary_id = zstd.get_frame_parameters(rom.raw(sample)).dict_id
    options = {}
    if dictionary_id:
        options["dict_data"] = next(d for d in rom.dicts().values() if d.dict_id() == dictionary_id)
    result = zstd.ZstdCompressor(level=12, **options).compress(content)
    require(zstd.ZstdDecompressor(**options).decompress(result) == content, f"Compression failed for {sample}")
    return result


def replace_sarc_member(original, name, replacement):
    require(original[:8] == b"SARC\x14\x00\xff\xfe", "Unexpected little-endian actor SARC header")
    data_start, = struct.unpack_from("<I", original, 12)
    count, = struct.unpack_from("<H", original, 26)
    names_start = 0x20 + count * 16 + 8
    members = []
    for index in range(count):
        node_offset = 0x20 + index * 16
        attr, lo, hi = struct.unpack_from("<III", original, node_offset + 4)
        require(attr & 0x01000000, "Unexpected unnamed file in actor SARC")
        name_offset = names_start + (attr & 0xFFFF) * 4
        member_name = original[name_offset:original.index(0, name_offset)].decode("utf-8")
        members.append((lo, hi, node_offset, member_name))

    rebuilt = bytearray(original[:data_start])
    for lo, hi, node_offset, member_name in sorted(members):
        old_offset = data_start + lo
        alignment = old_offset & -old_offset
        rebuilt.extend(bytes(-len(rebuilt) % alignment))
        lo = len(rebuilt) - data_start
        member = replacement if member_name == name else original[old_offset:data_start + hi]
        struct.pack_into("<II", rebuilt, node_offset + 8, lo, lo + len(member))
        rebuilt.extend(member)
    struct.pack_into("<I", rebuilt, 8, len(rebuilt))
    require(sarc(rebuilt) == {**sarc(original), name: replacement}, "Actor SARC changed unrelated members")
    return bytes(rebuilt)


def ainb_member(rom, actor, name):
    pack = rom.read(f"Pack/Actor/{actor}.pack.zs")
    return AINB.from_binary(sarc(pack)[f"AI/{name}.ainb"]).as_dict()["Nodes"]


def set_input(node, kind, name, value=None, source=-1, output=0):
    param = next(p for p in node["Parameters"]["Inputs"][kind] if p["Name"] == name)
    param.pop("Blackboard Index", None)
    param["Node Index"], param["Output Index"] = source, output
    param["Flags"] = ["Uses Default"] if source == -1 else []
    if value is not None:
        param["Default Value"] = value


def add_node(nodes, donor, *, queries=(), plugs=None):
    index = len(nodes)
    node = deepcopy(donor)
    node.update({"Node Index": index, "GUID": str(uuid5(NAMESPACE_URL, f"{EVENT_NAME}/{index}")),
                 "Queries": list(queries), "Plugs": plugs or {}})
    nodes.append(node)
    return node


def named_node(source, name):
    return next(n for n in source if n["Name"] == name or n["Node Type"] == name)


def node_index(node):
    return node["Node Index"]


def guarded_node(nodes, selector, query, when_true, when_false, output=0):
    choice = add_node(nodes, selector, queries=(node_index(query),), plugs={
        "Generic": [{"Node Index": node_index(query), "Name": "Input", "Unknown 1": 0, "Unknown 2": 0}],
        "Child": [{"Node Index": node_index(when_true), "Name": "True"},
                  {"Node Index": node_index(when_false), "Name": "False"}],
    })
    set_input(choice, "Bool", "Input", source=node_index(query), output=output)
    return choice


def add_scene_guards(rom, nodes, request):
    horse_nodes = ainb_member(rom, "GameRomHorse", "GameRomHorse.event.root")
    sage_nodes = ainb_member(rom, "Sage_Soul_Rito", "NpcSageTulin.action.interruptfall.module")
    system_nodes = ainb_member(rom, "GameSystemActor", "GameSystemActor.event.root")
    global_ai = sarc(rom.read("Pack/AI.Global.Product.140.pack.zs"))

    def global_nodes(name):
        return AINB.from_binary(global_ai[f"AI/{name}.ainb"]).as_dict()["Nodes"]

    underground_nodes = global_nodes("Common.WorldInfo.IsUnderGround.module")
    sky_nodes = global_nodes("NearCreatableEnemy_SpringOutPrepare.module")
    sand_seal_nodes = ainb_member(rom, "Animal_Sunazarashi_A", "SunazarashiCommon.utility.module")
    dummy = add_node(nodes, named_node(horse_nodes, "ExecuteGenericDummyAction"))
    selector = named_node(horse_nodes, "Element_BoolSelector")

    def above_rate(source, name, threshold):
        rate = add_node(nodes, named_node(source, name))
        comparison = add_node(nodes, named_node(underground_nodes, "QueryMathLessF32"), queries=(node_index(rate),))
        set_input(comparison, "Float", "F32", threshold)
        set_input(comparison, "Float", "F32Base", source=node_index(rate))
        return comparison

    surface = add_node(nodes, named_node(sand_seal_nodes, "QueryPhysicsIsCctSupported"))
    compare_int = named_node(global_nodes("_LocalModule_47f6c22d85ae.module"), "QueryMathEqualS32")
    deep_sand = add_node(nodes, compare_int, queries=(node_index(surface),),
                         plugs={"Int": [{"Node Index": node_index(surface), "Name": "S32"}]})
    set_input(deep_sand, "Int", "S32", source=node_index(surface))
    set_input(deep_sand, "Int", "S32Base", 4)  # HeavySand in the original physics material enum.

    # Use world classifications from the game, including its sky-rate threshold.
    disallowed = (
        above_rate(underground_nodes, "QueryWorldInfoGetUndergroundRate", 0.0),
        above_rate(sky_nodes, "QueryGetSkyRate", 0.5),
        add_node(nodes, named_node(global_nodes("Enemy_CaveMaster_Escape.actionseq.root"), "QueryWorldInfoGetIsInCave")),
        add_node(nodes, named_node(global_nodes("NpcCommon.event.root"), "QueryWorldInfoGetIsIndoor")),
        add_node(nodes, named_node(global_nodes("Npc_Gerudo_Queen.brain.root"), "QueryIsLargeDungeonMapMode")),
        add_node(nodes, named_node(system_nodes, "QueryBancGetCurrentSmallDungeonName")),
        deep_sand,
    )
    step = request
    for condition in disallowed:
        step = guarded_node(nodes, selector, condition, dummy, step)
    grounded = add_node(nodes, named_node(sage_nodes, "QueryPhysicsCctIsOnGround"))
    return guarded_node(nodes, selector, grounded, step, dummy)


def build_player(rom, *, rescue=False):
    original = rom.read(PLAYER_PACK)
    script = AINB.from_binary(sarc(original)[WHISTLE_AINB]).as_dict()
    nodes = script["Nodes"]
    require(
        script["Commands"][0]["Root Node Index"] == 0
        and len(nodes) == 3
        and nodes[0]["Node Type"] == "Element_Simultaneous"
        and nodes[0]["Plugs"]["Child"] == [{"Node Index": 1, "Name": ""}, {"Node Index": 2, "Name": ""}]
        and nodes[1]["Name"] == "Player.sub.action.common.module"
        and nodes[2]["Name"] == "ExecutePlayerWhistle",
        "Unexpected vanilla whistle action graph",
    )

    sample = ainb_member(rom, "Animal_Kokko_A", "Kokko.brain.common.module")
    request = add_node(nodes, next(n for n in sample if n["Name"] == "OneShotEventMemberRequestEventByEventName"))
    request["Properties"]["Bool"][0]["Default Value"] = False  # ExecuteEveryFrame
    # Register Player as the starter so event teardown releases its pending
    # request. Ascend checks this same EventPerformer before starting a jump.
    set_input(request, "Bool", "NoStarter", False)
    set_input(request, "String", "EventName", EVENT_NAME)
    action = request
    if rescue:
        # Only the plugin consumes the private watch signal. Leave the legacy
        # host's player graph and near/far decision intact.
        player = ainb_member(rom, "Player", "Player.event.root")
        near = add_node(nodes, named_node(player, "QueryIsOwnedHorseNear"))
        set_input(near, "Float", "Distance", NATURAL_APPROACH_RANGE)
        near["Properties"]["Bool"][0]["Default Value"] = True
        audible = add_node(nodes, near)
        set_input(audible, "Float", "Distance", NATIVE_WHISTLE_RANGE)
        donor = ainb_member(rom, "GameSystemActor", "ReserveBancChange.module")
        watch = add_node(nodes, named_node(donor, "OneShotSetNonStructGameDataVector3"))
        set_input(watch, "String", "GameDataFullName", RESCUE_KEY)
        set_input(watch, "Vector3F", "Value", (0.0, 0.0, 0.0))
        selector = named_node(ainb_member(rom, "GameRomHorse", "GameRomHorse.event.root"), "Element_BoolSelector")
        distant = add_node(nodes, watch)
        set_input(distant, "String", "GameDataFullName", DISTANT_KEY)
        # Inside the stock whistle range a live horse can already be on
        # screen. Let the plugin check the camera before requesting a warp.
        middle = guarded_node(nodes, selector, audible, distant, request)
        action = guarded_node(nodes, selector, near, watch, middle)
    guard = add_scene_guards(rom, nodes, action)
    nodes[0]["Plugs"]["Child"].append({"Node Index": guard["Node Index"], "Name": ""})
    binary = AINB.from_dict(script).to_binary()
    require(AINB.from_binary(binary).as_dict() == script, "Whistle action graph did not round-trip")
    return replace_sarc_member(original, WHISTLE_AINB, binary)


def build_horse_nav(rom, original, *, rescue=False):
    graph = AINB.from_binary(original).as_dict()
    nodes = graph["Nodes"]
    selector = named_node(nodes, "Element_BoolSelector")
    system = ainb_member(rom, "GameSystemActor", "GameSystemActor.event.root")
    result_source = named_node(system, "ExecuteEventSetQueryValue")
    root = add_node(nodes, named_node(system, "EventQueryIsExistRegisteredHorseAny"))
    bear = ainb_member(rom, "Animal_Bear_A", "Bear_Hunt.actionseq.root")
    nav_donor = named_node(bear, "QueryPathfindingIsTargetPosOnValidNavMesh")
    global_ai = sarc(rom.read("Pack/AI.Global.Product.140.pack.zs"))

    def stock_global(name):
        return AINB.from_binary(global_ai[f"AI/{name}.ainb"]).as_dict()["Nodes"]

    lynel = stock_global("Lynel_ThrustBattleStart.actionseq.root")
    golem = stock_global("Zonau_Golem.action.specialattack02.module")
    ganondorf = stock_global("Ganondorf.action.interrupthugehit.module")
    comparison = stock_global("Common.WorldInfo.IsUnderGround.module")
    vector_length = stock_global("_LocalModule_b179460621f4.module")

    def result(value, label):
        node = add_node(nodes, result_source)
        set_input(node, "Int", "Value", value)
        set_input(node, "String", "Label", label)
        return node

    def query(source, name, inputs):
        dependencies = tuple(dict.fromkeys(node_index(node) for _, _, node, _ in inputs))
        node = add_node(nodes, named_node(source, name), queries=dependencies)
        for kind, field, value, output in inputs:
            set_input(node, kind, field, source=node_index(value), output=output)
        return node

    def vector(source, name, *inputs):
        return query(source, name, [("Vector3F", *value) for value in inputs])

    allowed = result(0, "HorseLandingAvailable")
    blocked = result(1, "HorseLandingUnavailable")
    position = add_node(nodes, named_node(nodes, "QueryFindActorPositionByName"))
    set_input(position, "String", "ActorName", "Player")
    set_input(position, "String", "InstanceName", "")
    set_input(position, "Int", "WarpTargetKind", 1)

    # Search at Link's floor height, behind and to the side of the current camera.
    camera = add_node(nodes, named_node(nodes, "QueryCameraGetCameraWorldPosition"))
    view = add_node(nodes, named_node(nodes, "QueryCameraGetCameraWorldDirectionVector"))
    view["Parameters"]["Outputs"]["Vector3F"][1]["Is Output"] = True
    back = vector(nodes, "QueryMathMulF32AndVector3f", ("Vector", view, 0))
    set_input(back, "Float", "F32", CAMERA_REAR_OFFSET)
    height = vector(golem, "QueryMathVector3fGetElements", ("Vector", position, 0))
    height["Parameters"]["Outputs"]["Float"][1]["Is Output"] = True
    coupler = add_node(nodes, named_node(nodes, "QueryHorseIsExistActorConnectedToCoupler"))

    local_nav = vector([nav_donor], nav_donor["Name"], ("Vector", position, 0))
    set_input(local_nav, "Float", "SearchRadius", 1.5)
    local_nav["Parameters"]["Outputs"]["Vector3F"][0]["Is Output"] = True
    route_source = stock_global("Lizalfos.common.EscapeBackStep.module")
    player_event = ainb_member(rom, "Player", "Player.event.root")
    material = stock_global("_LocalModule_47f6c22d85ae.module")

    def ground_conditions(nav, margin):
        ground = vector(player_event, "QueryPhysicsRayCastDistanceToGroundFromPosition", ("Position", nav, 0))
        set_input(ground, "Bool", "IsIncludeWater", True)
        set_input(ground, "Bool", "IsOnlyGroundAndObjectAndWater", True)
        set_input(ground, "Float", "YOffset", margin)
        set_input(ground, "Float", "RayLength", margin * 2)
        ground["Parameters"]["Outputs"]["Int"][0]["Is Output"] = True
        ground["Parameters"]["Outputs"]["Bool"][1]["Is Output"] = True
        rules = []
        for blocked_material in UNSAFE_LANDING_MATERIALS:
            unsafe_ground = query(material, "QueryMathEqualS32", [("Int", "S32", ground, 0)])
            set_input(unsafe_ground, "Int", "S32Base", blocked_material)
            rules.append((unsafe_ground, 0, False))
        return [*rules, (ground, 1, True)]

    def route_conditions(nav):
        route = vector(route_source, "QueryPathfindingCheckLineOfSighWithCharacterType", ("StartPos", nav, 0),
                       ("GoalPos", local_nav, 0))
        set_input(route, "Int", "CharacterType", 2)
        set_input(route, "Bool", "IsStartPos", True)
        rules = []
        if rescue:
            # Sample the approach and the footprint. The short vertical
            # window also rejects ledges and steep drops beside the center.
            total = vector(nodes, "QueryMathAddVector3f", ("InputA", nav, 0), ("InputB", local_nav, 0))
            mid = vector(nodes, "QueryMathMulF32AndVector3f", ("Vector", total, 0))
            set_input(mid, "Float", "F32", 0.5)
            rules.extend(ground_conditions(mid, 1.25))
            for dx, dz in ((1.5, 0.0), (-1.5, 0.0), (0.0, 1.5), (0.0, -1.5)):
                edge = vector(nodes, "QueryMathAddVector3f", ("InputA", nav, 0))
                set_input(edge, "Vector3F", "InputB", (dx, 0.0, dz))
                rules.extend(ground_conditions(edge, 0.875))
        return [*rules, *ground_conditions(nav, 1.5), (route, 0, True), (local_nav, 0, True)]

    def landing_point(side_distance):
        side = vector(nodes, "QueryMathMulF32AndVector3f", ("Vector", view, 1))
        set_input(side, "Float", "F32", side_distance)
        lateral = vector(nodes, "QueryMathAddVector3f", ("InputA", back, 0), ("InputB", side, 0))
        behind = vector(nodes, "QueryMathAddVector3f", ("InputA", camera, 0), ("InputB", lateral, 0))
        horizontal = vector(golem, "QueryMathVector3fGetElements", ("Vector", behind, 0))
        for i in (0, 2):
            horizontal["Parameters"]["Outputs"]["Float"][i]["Is Output"] = True
        point = query(golem, "QueryMathMakeVector3fFromXYZ", [
            ("Float", "X", horizontal, 0), ("Float", "Y", height, 1), ("Float", "Z", horizontal, 2),
        ])
        point["Parameters"]["Outputs"]["Vector3F"][0]["Is Output"] = True
        nav = vector([nav_donor], nav_donor["Name"], ("Vector", point, 0))
        set_input(nav, "Float", "SearchRadius", 2.0)
        nav["Parameters"]["Outputs"]["Vector3F"][0]["Is Output"] = True
        relative = vector(lynel, "QueryMathSubVector3f", ("InputA", nav, 0), ("InputB", camera, 0))
        dot = vector(ganondorf, "QueryMathDotVector", ("FromVector", relative, 0), ("ToVector", view, 0))
        off_camera = query(comparison, "QueryMathLessF32", [("Float", "F32", dot, 0)])
        set_input(off_camera, "Float", "F32Base", -1.0)
        offset = vector(lynel, "QueryMathSubVector3f", ("InputA", nav, 0), ("InputB", position, 0))
        distance = vector(vector_length, "QueryMathGetVectorLengthXZ", ("Vector", offset, 0))
        in_range = query(comparison, "QueryMathLessF32", [("Float", "F32", distance, 0)])
        set_input(in_range, "Float", "F32Base", HORSE_ACTIVE_RADIUS)
        return nav, [(off_camera, 0, True), (in_range, 0, True), *route_conditions(nav), (nav, 0, True)]

    candidates = [landing_point(side) for side in (CAMERA_SIDE_OFFSET, -CAMERA_SIDE_OFFSET)]

    def checked(rules, success, failure):
        for condition, output, expected in rules:
            yes, no = (success, failure) if expected else (failure, success)
            success = guarded_node(nodes, selector, condition, yes, no, output=output)
        return success

    def add_command(command, action_root, success_for, failure):
        step = failure
        for nav, rules in reversed(candidates):
            step = checked(rules, success_for(nav), step)
        step = checked([(view, 0, True), (camera, 0, True), (position, 0, True)], step, failure)
        step = guarded_node(nodes, selector, coupler, failure, step)
        action_root["Plugs"] = {"Child": [{"Node Index": node_index(step), "Name": "Execute"}]}
        graph["Commands"].append({"Name": command, "GUID": str(uuid5(NAMESPACE_URL, command)),
                                  "Root Node Index": node_index(action_root)})

    add_command(HORSE_NAV_QUERY, root, lambda nav: allowed, blocked)
    action_root = add_node(nodes, named_node(nodes, "EventDoNothing"))

    def relocate(nav):
        warp = query(nodes, "OneshotWarpToTargetPosAndRot", [
            ("Vector3F", "Position", nav, 0), ("Pointer", "Rotation", position, 0),
        ])
        set_input(warp, "Vector3F", "OffsetPos", (0.0, 0.0, 0.0))
        set_input(warp, "Float", "OffsetAngleXZ", 0.0)
        return warp

    dummy = add_node(nodes, named_node(nodes, "ExecuteGenericDummyAction"))
    add_command(HORSE_WARP_ACTION, action_root, relocate, dummy)
    if rescue:
        # 1.4.3 SimpleInfo_00 indexes from RicketyWeapon (None is -1).
        # CannotCallNow has no horse-name argument and also works off-screen.
        report = add_node(nodes, named_node(stock_global("Npc_Gerudo_Queen.utility.root"),
                                            "OneShotRequestOpenSimpleInfoUI"))
        set_input(report, "Int", "SimpleInfoType", 47)
        action = add_node(nodes, named_node(nodes, "EventDoNothing"),
                          plugs={"Child": [{"Node Index": node_index(report), "Name": "Execute"}]})
        graph["Commands"].append({"Name": HORSE_BLOCKED_ACTION,
                                  "GUID": str(uuid5(NAMESPACE_URL, HORSE_BLOCKED_ACTION)),
                                  "Root Node Index": node_index(action)})

    # This private name is consumed by the combined build before a GameData write.
    marker_source = ainb_member(rom, "GameSystemActor", "ReserveBancChange.module")
    marker = add_node(nodes, named_node(marker_source, "OneShotSetNonStructGameDataVector3"))
    set_input(marker, "String", "GameDataFullName", READY_CALL_KEY)
    set_input(marker, "Vector3F", "Value", (0.0, 0.0, 0.0))
    call = add_node(nodes, named_node(nodes, "EventDoNothing"),
                    plugs={"Child": [{"Node Index": node_index(marker), "Name": "Execute"}]})
    graph["Commands"].append({"Name": HORSE_CALL_ACTION, "GUID": str(uuid5(NAMESPACE_URL, HORSE_CALL_ACTION)),
                              "Root Node Index": node_index(call)})
    compiled = AINB.from_dict(graph).to_binary()
    require(AINB.from_binary(compiled).as_dict() == graph, "Horse navigation AINB did not round-trip")
    return compiled


def build_horse_packs(rom, *, rescue=False):
    stock = sarc(rom.read("Pack/Actor/GameRomHorse.pack.zs"))[HORSE_EVENT_AINB]
    replacement = build_horse_nav(rom, stock, rescue=rescue)
    files = {}
    for path in rom.find("Pack/Actor/GameRomHorse", ".pack.zs"):
        archive = rom.read(path)
        member = sarc(archive).get(HORSE_EVENT_AINB)
        if member is not None:
            require(member == stock, f"Unexpected version of the shared horse event AI in {path}")
            files[path] = (replace_sarc_member(archive, HORSE_EVENT_AINB, replacement), path)
    return files


def build_flow(rom, *, rescue=False):
    stock = EventFlow()
    stock.read(rom.read(HORSE_FLOW))
    data, player, horse, system = (next(a for a in stock.flowchart.actors if a.identifier.name == name)
                                   for name in ("GameDataActor", "Player", "OwnedHorse_ForEvent", "GameSystemActor"))
    data.actions, data.queries = [], [data.find_query("EventQueryIsGameDataInt")]
    player.actions, player.queries = [], [player.find_query("EventQueryPlayerCheckRideHorse"),
                                         StringHolder("EventQueryIsOwnedHorseNear")]
    horse.actions = [StringHolder(command) for command in (HORSE_WARP_ACTION, HORSE_CALL_ACTION)]
    if rescue:
        horse.actions.append(StringHolder(HORSE_BLOCKED_ACTION))
    horse.queries = [StringHolder(HORSE_NAV_QUERY)]
    system.actions = [StringHolder(command) for command in (
        "EventTriggerOneShotRequestInvokeTraverse", "EventTraverseAroundAndWaitCreateActor",
    )]
    system.queries = []

    def switch(name, actor, parameters, cases, command=None):
        event = Event()
        event.name = name
        event.data = SwitchEvent()
        event.data.actor = make_rindex(actor)
        event.data.actor_query = make_rindex(actor.find_query(command) if command else actor.queries[0])
        event.data.params = Container()
        event.data.params.data = parameters
        event.data.cases = {number: make_rindex(target) for number, target in cases.items()}
        return event

    def action(name, actor, command, parameters, next_event=None):
        event = Event()
        event.name = name
        event.data = ActionEvent()
        event.data.actor = make_rindex(actor)
        event.data.actor_action = make_rindex(actor.find_action(command))
        event.data.params = Container()
        event.data.params.data = parameters
        event.data.nxt = make_index(next_event)
        return event

    call = action("RequestNaturalHorseApproach", horse, HORSE_CALL_ACTION, {"IsWaitEnd": False})
    traverse = {"IsFastLoad": False, "IsWaitEnd": True}
    finish = action("WaitAfterHorseRelocation", system, "EventTraverseAroundAndWaitCreateActor", traverse, call)
    refresh_after = action("RefreshAfterHorseRelocation", system, "EventTriggerOneShotRequestInvokeTraverse",
                           {}, call if rescue else finish)
    warp = action("RelocateOwnedHorse", horse, HORSE_WARP_ACTION, {"IsWaitEnd": True}, refresh_after)
    outcomes = {0: warp}
    if rescue:
        outcomes[1] = action("ReportUnsafeLanding", horse, HORSE_BLOCKED_ACTION, {"IsWaitEnd": False})
    landing = switch("CheckHorseLanding", horse, {}, outcomes)
    near = switch("KeepNearbyHorseInPlace", player,
                  {"Distance": ARRIVAL_RADIUS if rescue else NATIVE_WHISTLE_RANGE}, {1: landing},
                  "EventQueryIsOwnedHorseNear")
    # Stock horse events use result 0 for riding.
    mounted = switch("CheckRider", player, {"Type": 0, "IsRidingAny": True, "ActorFileName": ""}, {1: near})
    # The stock stable treats result 0 as below zero and 1/2 as a valid outside index.
    outside = switch("CheckOutsideOwnedHorse", data, {"GameDataName": "OutsideOwnedHorseIndex", "Value": 0, "Index": -1},
                     {1: mounted, 2: mounted})

    flow = EventFlow()
    flow.name = EVENT_NAME
    flow.flowchart = Flowchart()
    flow.flowchart.name = EVENT_NAME
    flow.flowchart.actors = [data, player, horse, system]
    flow.flowchart.events = [outside, mounted, near, landing, warp, refresh_after]
    if not rescue:
        flow.flowchart.events.append(finish)
    flow.flowchart.events.append(call)
    if rescue:
        flow.flowchart.events.append(outcomes[1])
    entry = EntryPoint(EVENT_NAME)
    entry.main_event = make_index(outside)
    flow.flowchart.entry_points = [entry]
    with io.BytesIO() as buffer:
        require(flow.write(buffer), "Whistle event did not serialize")
        result = buffer.getvalue()
    check = EventFlow()
    check.read(result)
    verified = check.flowchart
    def signature(events):
        result = []
        for event in events:
            node = event.data
            if isinstance(node, SwitchEvent):
                link = node.actor_query.v.v, {i: target.v.name for i, target in node.cases.items()}
            else:
                link = node.actor_action.v.v, node.nxt.v.name if node.nxt.v else None
            result.append((event.name, str(node.actor.v.identifier), node.params.data if node.params else {}, link))
        return result

    require(verified.name == EVENT_NAME and len(verified.entry_points) == 1
            and verified.entry_points[0].name == EVENT_NAME and verified.entry_points[0].main_event.v is verified.events[0]
            and signature(verified.events) == signature(flow.flowchart.events),
            "Whistle event graph did not round-trip")
    return result


def add_event_row(rom, path, template, changes):
    rows = Byml(rom.read(path)).parse()
    identifiers = [r["__RowId"] for r in rows]
    require(identifiers == sorted(set(identifiers)) and EVENT_NAME not in identifiers,
            f"Unexpected event database contents in {path}")
    donor = rows[identifiers.index(template)]
    index = bisect_left(identifiers, EVENT_NAME)
    new_row = {**donor, **changes, "__RowId": EVENT_NAME}
    merged = [*rows[:index], new_row, *rows[index:]]
    result = Writer(merged, be=False, version=7).get_bytes()
    verified = Byml(result).parse()
    require(verified[index] == new_row and verified[:index] + verified[index + 1:] == rows,
            f"Whistle event database changed unrelated rows in {path}")
    return result
