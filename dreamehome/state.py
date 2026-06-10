"""Interpret get_device_info() into a friendly, UI-ready state dict.

`latestStatus` (int) maps to an activity bucket + a label. The map is derived
from DreameVacuumState and confirmed against real L40 data. READ-ONLY: this is
pure interpretation of already-fetched cloud data; it never commands the robot.
"""

# latestStatus int -> (activity bucket, label)
STATE_MAP = {
    1:  ("cleaning",  "SWEEPING"),
    2:  ("idle",      "IDLE"),
    3:  ("paused",    "PAUSED"),
    4:  ("error",     "ERROR"),
    5:  ("returning", "RETURNING"),
    6:  ("docked",    "CHARGING"),
    7:  ("cleaning",  "MOPPING"),
    8:  ("docked",    "DRYING"),
    9:  ("docked",    "WASHING"),
    10: ("returning", "RETURNING_WASHING"),
    11: ("idle",      "BUILDING_MAP"),
    12: ("cleaning",  "SWEEPING_AND_MOPPING"),
    13: ("docked",    "CHARGING_COMPLETED"),
    14: ("idle",      "UPGRADING"),
}


def parse_state(info):
    """info is a get_device_info() response dict. Returns a normalized state."""
    info = info or {}
    status_int = info.get("latestStatus")
    online = bool(info.get("online", False))
    activity, label = STATE_MAP.get(status_int, ("unknown", "UNKNOWN"))
    return {
        "activity": activity,
        "status_label": label,
        "status_int": status_int,
        "battery": info.get("battery"),
        "online": online,
        "firmware": info.get("ver"),
        "note": "" if online else "(offline -- last known cloud state)",
    }
