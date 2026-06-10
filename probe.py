#!/usr/bin/env python3
"""
probe.py -- read live state of the L40 Ultra from the DreameHome cloud. READ-ONLY.

Reuses the cached session (client.connect). Source of truth is get_device_info()
which returns latestStatus (int), battery (int), and online (bool) directly --
no MIOT property polling needed.

    ./.venv/bin/python probe.py
    ./.venv/bin/python probe.py --out PATH      # also write the dump to a file
"""
import sys
import os
import json
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client

_LINES = []


def say(s=""):
    print(s)
    _LINES.append(s)


def _arg(name, default):
    if name in sys.argv:
        try:
            return type(default)(sys.argv[sys.argv.index(name) + 1])
        except Exception:
            pass
    return default


# latestStatus int -> (activity string, label)
# Derived from DreameVacuumState in dreame-vacuum/types.py (confirmed against real data)
_STATE_MAP = {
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
    """Extract CloudSource-compatible state dict from get_device_info() response."""
    status_int = info.get("latestStatus")
    battery    = info.get("battery")
    online     = info.get("online", False)

    activity, label = _STATE_MAP.get(status_int, ("unknown", "UNKNOWN"))
    if not online and activity in ("cleaning", "returning"):
        # If cloud says offline, trust the cached status but flag it
        pass

    return {
        "activity": activity,
        "battery":  battery,
        "heading":  None,   # not available from REST (needs MQTT or map decode)
        "note":     "" if online else "(offline -- cached state)",
        "_raw_status": status_int,
        "_status_label": label,
        "_online": online,
    }


def _main_json():
    """Structured JSON output for Pluto API.
    Exactly one JSON object is written to stdout; everything else is suppressed.
    The client library may print incidental lines (token refresh, etc.) so we
    redirect stdout during the cloud operations and restore it only for the
    final json.dumps print."""
    import io
    _saved_stdout = sys.stdout
    sys.stdout = io.StringIO()
    try:
        cloud = client.connect(show=False, prompt=False)
        if cloud is not None:
            devs    = cloud.get_devices()
            records = (devs or {}).get("page", {}).get("records", [])
            dev     = records[0] if records else {}
            if dev:
                cloud._did = str(dev.get("did"))
                info = cloud.get_device_info()
            else:
                info = None
        else:
            dev = {}; info = None
    except Exception as exc:
        dev = {}; info = None; cloud = None
        _exc_str = str(exc)
    else:
        _exc_str = None
    finally:
        sys.stdout = _saved_stdout

    updated = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    if _exc_str:
        print(json.dumps({"device": None, "updated": updated, "error": _exc_str}))
        return
    if cloud is None:
        print(json.dumps({"device": None, "updated": updated, "error": "not logged in"}))
        return
    if not dev:
        print(json.dumps({"device": None, "updated": updated, "error": "no devices"}))
        return
    if not info:
        print(json.dumps({"device": None, "updated": updated, "error": "get_device_info failed"}))
        return

    state = parse_state(info)
    print(json.dumps({
        "device": {
            "name":         dev.get("customName"),
            "model":        dev.get("model"),
            "firmware":     info.get("ver"),
            "activity":     state["activity"],
            "status_label": state["_status_label"],
            "status_int":   state["_raw_status"],
            "battery":      state["battery"],
            "online":       state["_online"],
        },
        "updated": updated,
        "error": None,
    }))


def main():
    if "--json" in sys.argv:
        _main_json()
        return

    out = _arg("--out", "")
    if "--pluto" in sys.argv:
        out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "..", "cpc", "pluto", "dreame_status.txt")

    cloud = client.connect(show="--show" in sys.argv, prompt=sys.stdin.isatty())

    if cloud is None:
        say("NOT LOGGED IN -- no cached session.")
        say("")
        say("Run this once to log in:")
        say("    ./.venv/bin/python client.py")
        say("")
        say("After that the session is reused automatically.")
    else:
        say("Robutek -- DreameHome cloud probe")
        say("updated: %s" % time.strftime("%Y-%m-%d %H:%M:%S"))

        devs = cloud.get_devices()
        records = (devs or {}).get("page", {}).get("records", [])
        if not records:
            say("no devices returned")
            _write(out)
            return

        dev = records[0]
        cloud._did = str(dev.get("did"))
        info = cloud.get_device_info()

        if not info:
            say("could not fetch device info")
            _write(out)
            return

        state = parse_state(info)

        say("")
        say("  name:     %s" % dev.get("customName"))
        say("  model:    %s" % dev.get("model"))
        say("  firmware: %s" % info.get("ver"))
        say("")
        say("  status:   %s  (%s)" % (state["_status_label"], state["_raw_status"]))
        say("  activity: %s" % state["activity"])
        say("  battery:  %s%%" % state["battery"])
        say("  online:   %s" % state["_online"])
        if state.get("note"):
            say("  note:     %s" % state["note"])

    _write(out)


def _write(out):
    if not out:
        return
    if not os.path.isabs(out):
        out = os.path.join(os.path.dirname(os.path.abspath(__file__)), out)
    out = os.path.normpath(out)
    try:
        with open(out, "w", encoding="utf-8") as f:
            f.write("\n".join(_LINES) + "\n")
        print("\n[written -> %s]" % out)
    except Exception as exc:
        print("\n[could not write %s: %s]" % (out, exc))


if __name__ == "__main__":
    main()
