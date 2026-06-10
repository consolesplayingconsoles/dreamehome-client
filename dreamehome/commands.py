"""Terminal entry points (console scripts: dreame-routes, dreame-probe).

Thin orchestration over the library -- all cloud logic lives in Client. Auth
comes from the environment or an interactive prompt via client_from_cli.
"""
import sys
import os
import json
import time
from datetime import datetime, timezone

from .cli import client_from_cli

_NOT_LOGGED_IN = (
    "NOT LOGGED IN -- set DREAME_REGION + DREAME_SECONDARY_KEY (or "
    "DREAME_USER/DREAME_PASS), or run in a terminal to be prompted.")


def _arg(argv, name, default):
    if name in argv:
        try:
            return type(default)(argv[argv.index(name) + 1])
        except Exception:
            pass
    return default


# -- dreame-routes ---------------------------------------------------------
def routes_main(argv=None):
    """Export cleaning routes to a JSON file (incremental merge)."""
    argv = list(sys.argv[1:] if argv is None else argv)
    limit = _arg(argv, "--limit", 0)
    out = os.path.abspath(_arg(argv, "--out", "routes.json"))
    download = "--no-download" not in argv

    client = client_from_cli(show="--show" in argv)
    if client is None:
        print(_NOT_LOGGED_IN)
        return 1

    dev = client.use_primary_device()
    print("device: %s (%s)" % (dev.get("customName", client.did), dev.get("model")))

    existing, meta = _load_existing(out)
    if existing:
        print("loaded %d existing sessions from %s" % (len(existing), out))

    print("fetching cleaning history...")
    new_sessions = client.cleaning_sessions(
        limit=limit, known_ids=set(existing), download=download,
        log=lambda m: print("  " + m))

    merged = dict(existing)
    for s in new_sessions:
        merged[str(s["session_id"])] = s
    all_sessions = sorted(
        merged.values(),
        key=lambda s: s.get("start_ts") or s.get("date") or "", reverse=True)

    payload = {
        "device": meta.get("device", dev.get("customName")),
        "model": meta.get("model", dev.get("model")),
        "exported": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sessions": all_sessions,
    }
    with open(out, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    pts = sum(len(s.get("route") or []) for s in all_sessions)
    print("\n%d sessions total (%d new), %d route points -> %s" % (
        len(all_sessions), len(new_sessions), pts, out))
    return 0


def _load_existing(path):
    existing, meta = {}, {}
    if not os.path.exists(path):
        return existing, meta
    try:
        with open(path, encoding="utf-8") as f:
            old = json.load(f)
        for s in old.get("sessions", []):
            sid = str(s.get("session_id", ""))
            if sid:
                existing[sid] = s
        meta = {k: v for k, v in old.items() if k != "sessions"}
    except Exception as e:
        print("could not read %s (%s) -- starting fresh" % (path, e))
    return existing, meta


# -- dreame-probe ----------------------------------------------------------
def probe_main(argv=None):
    """Print live device state. READ-ONLY -- never commands the robot."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--json" in argv:
        return _probe_json()

    client = client_from_cli(show="--show" in argv)
    if client is None:
        print(_NOT_LOGGED_IN)
        return 1
    dev = client.use_primary_device()
    st = client.live_state()
    print("Robutek -- DreameHome cloud probe")
    print("updated: %s" % time.strftime("%Y-%m-%d %H:%M:%S"))
    print("")
    print("  name:     %s" % dev.get("customName"))
    print("  model:    %s" % dev.get("model"))
    print("  firmware: %s" % st.get("firmware"))
    print("  status:   %s  (%s)" % (st.get("status_label"), st.get("status_int")))
    print("  activity: %s" % st.get("activity"))
    print("  battery:  %s%%" % st.get("battery"))
    print("  online:   %s" % st.get("online"))
    if st.get("note"):
        print("  note:     %s" % st.get("note"))
    return 0


def _probe_json():
    """Exactly one JSON object on stdout; incidental lib prints are swallowed."""
    import io
    saved = sys.stdout
    sys.stdout = io.StringIO()
    dev = state = err = None
    try:
        client = client_from_cli(prompt=False)
        if client is not None:
            dev = client.use_primary_device()
            state = client.live_state()
        else:
            err = "not logged in"
    except Exception as exc:
        err = str(exc)
    finally:
        sys.stdout = saved

    updated = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if err or dev is None or state is None:
        print(json.dumps({"device": None, "updated": updated, "error": err or "no device"}))
        return 1
    print(json.dumps({
        "device": {
            "name": dev.get("customName"),
            "model": dev.get("model"),
            "firmware": state.get("firmware"),
            "activity": state.get("activity"),
            "status_label": state.get("status_label"),
            "status_int": state.get("status_int"),
            "battery": state.get("battery"),
            "online": state.get("online"),
        },
        "updated": updated,
        "error": None,
    }))
    return 0
