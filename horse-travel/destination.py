"""Route a confirmed horse icon through the native coordinate warp."""

from io import BytesIO
from textwrap import dedent


SOURCES = ("main_0285.c", "main_0296.c")
PREFIX = "TotkCustomizations_HorseTravel"
DEPART = PREFIX + "Depart"
ARRIVE = PREFIX + "Arrive"
PAD_END = PREFIX + "PadEnd"
BREAKAWAY = PREFIX + "Breakaway"
LEAVE_TYPES = ("Water", "Wind", "Fire", "Electric", "Soul")

STOCK_DEPART = "DmF_SY_WarpIn"
STOCK_PAD_END = "DmF_SY_PadEndAndWarp"
STOCK_BREAKAWAY = "BreakawayFromSage"

FLOW = "Event/EventFlow/{}.bfevfl.zs"
EVENT_SETTINGS = "RSDB/EventSetting.Product.143.rstbl.byml.zs"
EVENT_INFO = "RSDB/GameAnalyzedEventInfo.Product.143.rstbl.byml.zs"






def departure_payload(rom):
    from evfl import EventFlow

    def clone(donor, name, update):
        def load(content):
            result = EventFlow()
            result.read(content)
            return result

        path = FLOW.format(donor)
        flow = load(rom.read(path))
        flow.name = name
        flow.flowchart.name = name
        update({event.name: event.data for event in flow.flowchart.events})
        with BytesIO() as stream:
            if not flow.write(stream):
                raise ValueError(f"Could not write {name}")
            raw = stream.getvalue()
        decoded = load(raw)
        if decoded.flowchart.name != name:
            raise ValueError(f"Could not read back {name}")
        update({event.name: event.data for event in decoded.flowchart.events}, verify=True)
        return raw, path

    def depart(events, verify=False):
        params = events["Event1"].params.data
        expected = ARRIVE if verify else "DmF_SY_WarpOut"
        if type(params.get("BootEventName")) is not str or params["BootEventName"] != expected:
            raise ValueError("Unexpected reserve-Banc event for WarpIn")
        params["BootEventName"] = ARRIVE

    def pad_end(events, verify=False):
        event = events["Event9"]
        expected = DEPART if verify else STOCK_DEPART
        if event.res_flowchart_name != expected or event.entry_point_name != "EntryPoint0":
            raise ValueError("Unexpected WarpIn subflow for PadEnd")
        event.res_flowchart_name = DEPART

    def breakaway(events, verify=False):
        for i in range(len(LEAVE_TYPES)):
            event = events[f"Event{i}"]
            params = event.params.data
            expected = DEPART if verify else STOCK_DEPART
            if event.actor_action.v.v != "EventTransition" or params["EventName"] != expected:
                raise ValueError(f"Unexpected WarpIn transition for {LEAVE_TYPES[i]}")
            params["EventName"] = DEPART

    return {
        FLOW.format(DEPART): clone(STOCK_DEPART + ".110", DEPART, depart),
        FLOW.format(PAD_END): clone("DmF_SY_PadEnd.101", PAD_END, pad_end),
        FLOW.format(BREAKAWAY): clone(STOCK_BREAKAWAY, BREAKAWAY, breakaway),
    }


def departure_event_rows():
    def settings(stock, name, flow, entry):
        return stock, {
            "__RowId": name,
            "FlowchartFileName": f"Work/Event/EventFlow/{flow}.evfc",
            "EntryPointName": entry,
        }

    departures = (
        settings(STOCK_DEPART, DEPART, DEPART, "EntryPoint0"),
        settings(STOCK_PAD_END, PAD_END, PAD_END, "PadEndAndWarp"),
    )
    analysis = (
        (STOCK_DEPART, {"__RowId": DEPART}),
        (STOCK_PAD_END, {"__RowId": PAD_END, "SubFlowList": ["ChangePouch", DEPART]}),
    )
    for sage in LEAVE_TYPES:
        stock = "BreakawayWarpFromSage" + sage
        name = PREFIX + "Leave" + sage
        departures += (settings(stock, name, BREAKAWAY, stock),)
        analysis += ((stock, {"__RowId": name, "ChildEventList": [DEPART]}),)
    return {EVENT_SETTINGS: departures, EVENT_INFO: analysis}
