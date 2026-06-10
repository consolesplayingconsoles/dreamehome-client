#!/usr/bin/env python3
"""
routes.py -- extract historical cleaning routes from the DreameHome cloud.

Each cleaning session is stored as a compressed binary on Alibaba OSS. This
script:
  1. Pulls all cleaning session events (event key 4.1 = STATUS on siid 4).
  2. Downloads and decodes each .bin: urlsafe-b64 -> zlib -> binary.
  3. Parses the 27-byte header + JSON blob (the pixel grid is discarded).
  4. Decodes the `tr` (track) SVG path: M = absolute start, L = relative step,
     all coordinates in mm in the global map coordinate system.
  5. Saves the result as routes.json: one object per session with stats +
     a list of {x, y} points.

Usage:
    ./.venv/bin/python routes.py
    ./.venv/bin/python routes.py --limit 10     # most recent N sessions
    ./.venv/bin/python routes.py --out myfile.json
"""
import sys
import os
import json
import time
import base64
import zlib
from datetime import datetime

try:
    from urllib.request import urlopen
except ImportError:
    from urllib2 import urlopen  # py2 fallback (not used but noted)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client

HEADER_SIZE = 27


def _ri(data, off):
    return int.from_bytes(data[off:off+2], "little", signed=True)


def decode_bin(raw_bytes):
    """urlsafe-b64 + zlib decode -> (header_dict, data_json, pixel_bytes).
    Returns None on failure."""
    # 1. urlsafe base64 decode (file on OSS is base64-encoded)
    try:
        decoded = base64.urlsafe_b64decode(raw_bytes)
    except Exception:
        return None

    # 2. zlib decompress
    try:
        raw = zlib.decompress(decoded)
    except Exception:
        return None

    if len(raw) < HEADER_SIZE:
        return None

    # 3. Header
    width  = _ri(raw, 19)
    height = _ri(raw, 21)
    header = {
        "map_id":    int.from_bytes(raw[0:2], "little", signed=False),
        "frame_id":  int.from_bytes(raw[2:4], "little", signed=False),
        "frame_type": raw[4],
        "robot_x":   _ri(raw, 5),
        "robot_y":   _ri(raw, 7),
        "robot_angle": _ri(raw, 9),
        "charger_x":  _ri(raw, 11),
        "charger_y":  _ri(raw, 13),
        "charger_angle": _ri(raw, 15),
        "grid_size": _ri(raw, 17),  # mm per grid cell
        "width":     width,
        "height":    height,
        "left":      _ri(raw, 23),  # map origin x in mm
        "top":       _ri(raw, 25),  # map origin y in mm
    }

    image_end = HEADER_SIZE + width * height
    pixel_bytes = raw[HEADER_SIZE:image_end]

    data_json = {}
    try:
        data_json = json.loads(raw[image_end:].decode("utf-8"))
    except Exception:
        pass

    return header, data_json, pixel_bytes


def parse_track(tr_string):
    """Parse the `tr` SVG-like path string into a flat list of {x, y} dicts.

    Format: M<x>,<y>  -> absolute move (start of new segment)
            L<dx>,<dy> -> relative line (offset from previous point)

    All coordinates are in mm in the global map coordinate system.
    Returns a list of {x, y} dicts (millimetres, integer).
    """
    if not tr_string:
        return []

    points = []
    cx, cy = 0, 0

    # Each token is like 'M-2084,-8113' or 'L1,111'
    i = 0
    s = tr_string
    while i < len(s):
        cmd = s[i]
        i += 1
        # Find the next command character
        j = i
        while j < len(s) and s[j] not in "ML":
            j += 1
        token = s[i:j].strip()
        i = j

        if not token:
            continue
        parts = token.split(",")
        if len(parts) != 2:
            continue
        try:
            a, b = int(parts[0]), int(parts[1])
        except ValueError:
            continue

        if cmd == "M":
            cx, cy = a, b
        elif cmd == "L":
            cx += a
            cy += b
        points.append({"x": cx, "y": cy})

    return points


def _arg(name, default):
    if name in sys.argv:
        try:
            return type(default)(sys.argv[sys.argv.index(name) + 1])
        except Exception:
            pass
    return default


def _fetch_all_events(cloud, page_size=100):
    """Walk all 4.1 events via cursor-based pagination.

    The API returns events in newest-first order, capped at ~34 per call
    regardless of the requested limit.  We advance the cursor to
    (newest timestamp in batch) + 1 second after each batch.  Stops when
    the server returns an empty response or the cursor stops advancing.
    Do NOT stop on a short batch -- the server cap means every page is
    "short" compared to page_size=100.
    """
    from datetime import datetime as _dt
    all_events = []
    cursor = 1          # Unix seconds; 1 avoids the protocol's falsy-zero fallback
    page = 0
    while True:
        page += 1
        cursor_label = _dt.fromtimestamp(cursor).strftime("%Y-%m-%d") if cursor > 86400 else "epoch"
        print("  -> GET page %d  time_start=%d (%s)" % (page, cursor, cursor_label))
        batch = cloud.get_device_event("4.1", limit=page_size, time_start=cursor)
        if not batch:
            print("  -> empty response -- done.")
            break
        # Show the date range of this batch for diagnosis
        cts = [(ev.get("createTime") or 0) for ev in batch]
        cts_s = [(c // 1000 if c > 1e10 else c) for c in cts]
        oldest_s = min(cts_s) if cts_s else 0
        newest_ct_s = max(cts_s) if cts_s else 0
        oldest_label = _dt.fromtimestamp(oldest_s).strftime("%Y-%m-%d") if oldest_s else "?"
        newest_label = _dt.fromtimestamp(newest_ct_s).strftime("%Y-%m-%d") if newest_ct_s else "?"
        all_events.extend(batch)
        print("  page %d: %d events  createTime %s .. %s  (total %d)" % (
            page, len(batch), oldest_label, newest_label, len(all_events)))
        # Advance cursor past the newest event in this batch.
        # NOTE: do NOT stop on a short batch — the server caps at ~34 regardless
        # of the requested limit.  Stop only when the response comes back empty
        # or the cursor stops advancing.
        if not newest_ct_s or newest_ct_s <= cursor:
            print("  -> no cursor progress (newest=%d, cursor=%d) -- done." % (newest_ct_s, cursor))
            break
        cursor = newest_ct_s + 1
    return all_events


def main():
    limit = _arg("--limit", 0)   # 0 = all; applied after full fetch
    out   = _arg("--out", "routes.json")
    if not os.path.isabs(out):
        out = os.path.join(os.path.dirname(os.path.abspath(__file__)), out)

    cloud = client.connect(show="--show" in sys.argv, prompt=sys.stdin.isatty())
    if cloud is None:
        print("NOT LOGGED IN -- run client.py once to log in.")
        sys.exit(1)

    devs = cloud.get_devices()
    dev  = (devs or {}).get("page", {}).get("records", [{}])[0]
    cloud._did = str(dev.get("did"))
    cloud.get_device_info()
    device_name = dev.get("customName", cloud._did)

    print("device: %s (%s)" % (device_name, dev.get("model")))

    # ── Load existing routes.json for incremental merge ──────────────
    existing = {}   # session_id -> session dict
    existing_meta = {}
    if os.path.exists(out):
        try:
            with open(out, encoding="utf-8") as f:
                old_data = json.load(f)
            for s in old_data.get("sessions", []):
                sid = str(s.get("session_id", ""))
                if sid:
                    existing[sid] = s
            existing_meta = {k: v for k, v in old_data.items() if k != "sessions"}
            print("loaded %d existing sessions from %s" % (len(existing), out))
        except Exception as e:
            print("could not load existing routes.json (%s) -- starting fresh" % e)

    # ── Fetch all events from cloud (paginated) ────────────────────────
    print("fetching cleaning history events...")
    all_events = _fetch_all_events(cloud, page_size=100)
    if not all_events:
        print("no cleaning events found.")
        sys.exit(0)

    # Apply --limit (most recent N sessions) if requested
    if limit > 0:
        all_events = all_events[-limit:]   # events are oldest-first; take tail

    # Only process sessions not already in existing data
    new_events = [ev for ev in all_events if str(ev.get("id", "")) not in existing]
    print("found %d total events, %d already cached, %d new -- downloading .bin files..." % (
        len(all_events), len(all_events) - len(new_events), len(new_events)))

    new_sessions = []
    for i, ev in enumerate(new_events):
        history_raw = ev.get("history", "[]")
        ts_ms       = ev.get("createTime", 0)
        ts_s        = ts_ms // 1000 if ts_ms > 1e10 else ts_ms
        dt          = datetime.fromtimestamp(ts_s).strftime("%Y-%m-%d %H:%M")

        # Parse piid fields from the history JSON blob
        history_data = json.loads(history_raw) if isinstance(history_raw, str) else []
        piids = {item["piid"]: item["value"] for item in history_data if "piid" in item}

        file_name   = piids.get(9, "")     # CLEAN_LOG_FILE_NAME
        clean_min   = piids.get(2)          # CLEANING_TIME (minutes)
        clean_area  = piids.get(3)          # CLEANED_AREA
        completed   = bool(piids.get(13))   # CLEAN_LOG_STATUS
        start_ts    = piids.get(8)          # CLEANING_START_TIME

        session = {
            "session_id":   ev.get("id"),
            "date":         dt,
            "start_ts":     start_ts,
            "cleaning_min": clean_min,
            "area_m2":      clean_area,  # raw m² value from DreameHome event API
            "completed":    completed,
            "file_name":    file_name,
            "route":        [],
            "origin_mm":    None,
            "charger_mm":   None,
            "grid_size_mm": None,
        }

        if not file_name:
            print("  [%d/%d] %s -- no file name, skipping route" % (i+1, len(new_events), dt))
            new_sessions.append(session)
            continue

        # Get signed download URL (getDownloadUrl, not getOss1dDownloadUrl --
        # the Oss1d variant returns a path that 404s for .bin files)
        try:
            url_data = cloud.get_interim_file_url(file_name)
        except Exception as e:
            print("  [%d/%d] %s -- get_file_url failed: %s" % (i+1, len(new_events), dt, e))
            new_sessions.append(session)
            continue

        if not url_data:
            print("  [%d/%d] %s -- no URL returned" % (i+1, len(new_events), dt))
            new_sessions.append(session)
            continue

        url = url_data if isinstance(url_data, str) else str(url_data)

        # Download
        try:
            raw = urlopen(url, timeout=20).read()
        except Exception as e:
            print("  [%d/%d] %s -- download failed: %s" % (i+1, len(new_events), dt, e))
            new_sessions.append(session)
            continue

        # Decode
        result = decode_bin(raw)
        if result is None:
            print("  [%d/%d] %s -- decode failed" % (i+1, len(new_events), dt))
            new_sessions.append(session)
            continue

        header, data_json, _ = result
        track_str = data_json.get("tr", "")
        points = parse_track(track_str)

        session["route"]        = points
        session["origin_mm"]    = [header["left"], header["top"]]
        session["charger_mm"]   = [header["charger_x"], header["charger_y"]]
        session["grid_size_mm"] = header["grid_size"]
        session["map_id"]       = header["map_id"]

        print("  [%d/%d] %s -- %d pts  area=%.1f m2  %s" % (
            i+1, len(new_events), dt, len(points),
            session["area_m2"] or 0,
            file_name.split("/")[-1]))

        new_sessions.append(session)
        time.sleep(0.15)

    # ── Merge new sessions into existing cache and write ──────────────
    merged = dict(existing)   # copy
    for s in new_sessions:
        merged[str(s["session_id"])] = s

    # Sort newest-first by start_ts (fall back to date string)
    all_sessions = sorted(
        merged.values(),
        key=lambda s: s.get("start_ts") or s.get("date") or "",
        reverse=True,
    )

    from datetime import timezone
    exported = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    output = {
        "device":   existing_meta.get("device", device_name),
        "model":    existing_meta.get("model", dev.get("model")),
        "exported": exported,
        "sessions": all_sessions,
    }
    with open(out, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    total_pts = sum(len(s["route"]) for s in all_sessions)
    print("\n%d sessions total (%d new), %d route points -> %s" % (
        len(all_sessions), len(new_sessions), total_pts, out))


if __name__ == "__main__":
    main()
