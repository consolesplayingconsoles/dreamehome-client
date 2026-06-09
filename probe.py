#!/usr/bin/env python3
"""
probe.py -- discover what the L40 Ultra exposes via the DreameHome cloud. READ-ONLY.

Reuses the cached session (client.connect), then dumps device + property/event
history. History is served by the *cloud*, not the robot, so it works while the
robot is idle/off. Run interactively, or headless by Pluto (which captures stdout).

    ./.venv/bin/python probe.py
    ./.venv/bin/python probe.py --days 60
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


def _dump(label, obj, cap=320):
    say("  %-9s %s" % (label, json.dumps(client.redact(obj), default=str)[:cap]))


def main():
    days = _arg("--days", 30)
    out = _arg("--out", "")
    if "--pluto" in sys.argv:
        out = "../cpc/pluto/dreame_status.txt"
    since = int(time.time()) - days * 86400

    # prompt only on a real terminal; when Pluto runs us headless we must not block.
    cloud = client.connect(show="--show" in sys.argv, prompt=sys.stdin.isatty())

    if cloud is None:
        say("NOT LOGGED IN -- no cached session.")
        say("")
        say("Run this once in dreamehome-client to log in:")
        say("    ./.venv/bin/python client.py")
        say("")
        say("After that the session is reused automatically (no password again),")
        say("and this panel fills itself whenever you open the tab.")
    else:
        say("L40 Ultra -- DreameHome cloud probe")
        say("updated: %s  (history window: %dd)" % (time.strftime("%Y-%m-%d %H:%M:%S"), days))

        say("\n== device ==")
        devs = cloud.get_devices()
        records = (devs or {}).get("page", {}).get("records", [])
        if not records:
            say("  no devices returned")
        else:
            dev = records[0]
            cloud._did = str(dev.get("did"))
            say("  model=%s  name=%s  prop=%s" % (dev.get("model"), dev.get("customName"), dev.get("property")))
            info = cloud.get_device_info()
            if info:
                _dump("info", info)

            prop_keys = ["3.1", "3.2", "4.1", "4.2", "4.4", "2.1", "2.2"]
            for s in range(2, 8):
                for p in range(1, 5):
                    k = "%d.%d" % (s, p)
                    if k not in prop_keys:
                        prop_keys.append(k)

            say("\n== property history (last %dd) -- activity timeline ==" % days)
            found = 0
            for key in prop_keys:
                try:
                    hist = cloud.get_device_property(key, limit=10, time_start=since)
                except Exception as exc:
                    hist = None
                    say("  [%s] ERR %s" % (key, str(exc)[:60]))
                if hist:
                    found += 1
                    _dump("[%s]" % key, hist)
                time.sleep(0.05)
            if not found:
                say("  (nothing -- robot may not log these, or different siids)")

            say("\n== event history (last %dd) -- the event log ==" % days)
            found = 0
            for s in range(2, 8):
                for e in range(1, 5):
                    key = "%d.%d" % (s, e)
                    try:
                        ev = cloud.get_device_event(key, limit=5, time_start=since)
                    except Exception:
                        ev = None
                    if ev:
                        found += 1
                        _dump("[evt %s]" % key, ev)
                    time.sleep(0.05)
            if not found:
                say("  (no events found in window)")

    if out:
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
