#!/usr/bin/env python3
"""
probe_events.py -- scan MIOT siid/eiid combinations to find where 2026 cleaning data lives.

The main routes.py only fetches siid=4, eiid=1 (event key "4.1"). This stopped
producing results after Dec 30, 2025. This script tries a range of siid/eiid
and siid/piid (property) combinations and reports which ones have data,
especially any data dated 2026.

Usage:
    ./.venv/bin/python probe_events.py
    ./.venv/bin/python probe_events.py --verbose   # print raw first record for hits
"""
import sys
import os
import json
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client

VERBOSE = "--verbose" in sys.argv

# Candidates to probe: (siid, eid_or_pid, type)
# type "e" = event (eiid), type "p" = property (piid)
# Focus on siids that Dreame vacuums commonly use for cleaning logs.
CANDIDATES = (
    # Service 4 (main cleaning service on r2492j) - events
    (4, 1, "e"),  # 4.1 = current route upload event
    (4, 2, "e"),
    (4, 3, "e"),
    # Service 4 - properties (cleaning stats stored as property log)
    (4, 2, "p"),   # CLEANING_TIME
    (4, 3, "p"),   # CLEANED_AREA
    (4, 9, "p"),   # CLEAN_LOG_FILE_NAME
    (4, 13, "p"),  # CLEAN_LOG_STATUS
    # Service 2 (sub-brush / vacuum motor on some models)
    (2, 1, "e"),
    (2, 1, "p"),
    # Service 7 (cleaning service on older Dreame models)
    (7, 1, "e"),
    (7, 1, "p"),
    # Service 18 (cleaning log service on some dreame models)
    (18, 1, "e"),
    (18, 1, "p"),
    (18, 2, "e"),
    # Service 1 (device info / errors)
    (1, 1, "e"),
    # Service 5
    (5, 1, "e"),
    (5, 1, "p"),
)

JAN2026 = 1767225600  # Jan 1 2026 00:00 UTC (seconds)


def get_newest_ts(records):
    """Return the newest createTime found in a list of event/property records."""
    newest = 0
    for r in records:
        ct = r.get("createTime") or r.get("updateTime") or r.get("time") or 0
        ct_s = ct // 1000 if ct > 1e10 else ct
        if ct_s > newest:
            newest = ct_s
    return newest


def label(ts):
    if not ts:
        return "n/a"
    try:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
    except Exception:
        return str(ts)


def main():
    cloud = client.connect(show=False, prompt=sys.stdin.isatty())
    if cloud is None:
        print("NOT LOGGED IN -- run client.py once to log in.")
        sys.exit(1)

    devs = cloud.get_devices()
    dev  = (devs or {}).get("page", {}).get("records", [{}])[0]
    cloud._did = str(dev.get("did"))
    cloud.get_device_info()

    print("device: %s (%s)" % (dev.get("customName"), dev.get("model")))
    print("probing siid/eiid and siid/piid combinations...")
    print("")
    print("%-12s  %-6s  %-6s  %-10s  %-10s  %s" % (
        "key", "type", "count", "oldest", "newest", "has 2026?"))
    print("-" * 66)

    hits_2026 = []

    for siid, iid, typ in CANDIDATES:
        key = "%d.%d" % (siid, iid)
        try:
            if typ == "e":
                records = cloud.get_device_event(key, limit=100, time_start=1)
            else:
                records = cloud.get_device_property(key, limit=100, time_start=1)
        except Exception as exc:
            print("%-12s  %-6s  ERROR: %s" % (key, typ, exc))
            continue

        if not records:
            print("%-12s  %-6s  %-6s" % (key, typ, "0"))
            continue

        # Date range
        cts = []
        for r in records:
            ct = r.get("createTime") or r.get("updateTime") or r.get("time") or 0
            ct_s = ct // 1000 if ct > 1e10 else ct
            if ct_s:
                cts.append(ct_s)

        oldest = min(cts) if cts else 0
        newest = max(cts) if cts else 0
        has_2026 = newest >= JAN2026

        flag = " <<< 2026 DATA" if has_2026 else ""
        print("%-12s  %-6s  %-6d  %-10s  %-10s%s" % (
            key, typ, len(records), label(oldest), label(newest), flag))

        if has_2026:
            hits_2026.append((key, typ, records))

        if VERBOSE and records:
            print("    first record keys: %s" % list(records[0].keys()))
            print("    sample: %s" % json.dumps(records[0], ensure_ascii=False)[:200])

    print("")
    if hits_2026:
        print("Keys with 2026 data:")
        for key, typ, records in hits_2026:
            print("  %s (type=%s, %d records)" % (key, typ, len(records)))
    else:
        print("No 2026 data found in any of the probed siid/eiid combinations.")
        print("The vacuum may use a different API structure for recent sessions.")


if __name__ == "__main__":
    main()
