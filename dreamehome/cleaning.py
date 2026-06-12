"""Fetch and decode cleaning sessions from the DreameHome cloud.

Cleaning history is the event stream `4.1` (siid 4 / eiid 1). Each event's
`history` JSON carries piids: 2=cleaning_min, 3=area, 8=start_ts, 9=map file
name, 13=completed. The map file (piid 9) is an OSS object that decodes to the
route track (see decode.py).

Pagination note: the server returns events oldest-first capped at ~34/page
regardless of `limit`. We advance a cursor to (newest createTime in batch)+1s
and stop only when a batch is empty or the cursor can't advance -- NOT on a
short batch (every page is "short" vs page_size).
"""
import json
import time
from datetime import datetime

try:
    from urllib.request import urlopen
except ImportError:  # pragma: no cover - py2 fallback, unused
    from urllib2 import urlopen

from .decode import decode_bin, parse_track

CLEAN_LOG_EVENT = "4.1"

# piids inside an event's `history` blob
_PIID_CLEANING_MIN = 2
_PIID_AREA = 3
_PIID_PASS = 6        # 0 = sweep pass (first, drifts/shears), 1 = mop pass (clean)
_PIID_START_TS = 8
_PIID_FILE_NAME = 9
_PIID_DETAIL = 10     # JSON: {cleaningTime, mooClean(1=mop/2=sweep), pet, ...}
_PIID_COMPLETED = 13


def _clean_kind(piids):
    """'mop' (the clean, well-localized pass) or 'sweep' (first pass, often
    sheared), or None. Robots run both daily; mooClean==1 / piid6==1 = the mop
    pass. See the data quirk note in the project memory."""
    detail = piids.get(_PIID_DETAIL)
    if isinstance(detail, str):
        try:
            detail = json.loads(detail)
        except Exception:
            detail = {}
    moo = detail.get("mooClean") if isinstance(detail, dict) else None
    if moo == 1:
        return "mop", detail
    if moo == 2:
        return "sweep", detail
    p6 = piids.get(_PIID_PASS)
    if p6 == 1:
        return "mop", detail if isinstance(detail, dict) else {}
    if p6 == 0:
        return "sweep", detail if isinstance(detail, dict) else {}
    return None, detail if isinstance(detail, dict) else {}


def _secs(ts):
    return ts // 1000 if ts and ts > 1e10 else (ts or 0)


def fetch_all_events(client, page_size=100, event_key=CLEAN_LOG_EVENT, log=None):
    """Walk every `event_key` event via cursor pagination. Returns a flat list
    (oldest-first)."""
    cloud = client.cloud
    all_events = []
    cursor = 1   # epoch; 1 avoids the protocol's falsy-zero fallback
    page = 0
    while True:
        page += 1
        batch = cloud.get_device_event(event_key, limit=page_size, time_start=cursor)
        if not batch:
            break
        all_events.extend(batch)
        if log:
            log("page %d: %d events (running total %d)" % (page, len(batch), len(all_events)))
        newest = max((_secs(ev.get("createTime")) for ev in batch), default=0)
        if not newest or newest <= cursor:
            break
        cursor = newest + 1
    return all_events


def event_to_session(client, ev, download=True):
    """Turn one 4.1 event into a session dict; optionally download+decode the
    route .bin. Never raises for a single bad session -- returns what it has."""
    ts_s = _secs(ev.get("createTime", 0))
    history_raw = ev.get("history", "[]")
    try:
        history_data = json.loads(history_raw) if isinstance(history_raw, str) else (history_raw or [])
    except Exception:
        history_data = []
    piids = {item["piid"]: item["value"] for item in history_data if isinstance(item, dict) and "piid" in item}

    file_name = piids.get(_PIID_FILE_NAME, "")
    kind, detail = _clean_kind(piids)
    session = {
        "session_id": ev.get("id"),
        "date": datetime.fromtimestamp(ts_s).strftime("%Y-%m-%d %H:%M") if ts_s else "",
        "start_ts": piids.get(_PIID_START_TS),
        "cleaning_min": piids.get(_PIID_CLEANING_MIN),
        "area_m2": piids.get(_PIID_AREA),
        "completed": bool(piids.get(_PIID_COMPLETED)),
        "kind": kind,                          # 'mop' (clean) | 'sweep' (sheared) | None
        "pet": bool(detail.get("pet")),
        "file_name": file_name,
        "route": [],
        "origin_mm": None,
        "charger_mm": None,
        "grid_size_mm": None,
    }

    if not (download and file_name):
        return session

    try:
        url = client.file_url(file_name)
    except Exception:
        return session
    if not url:
        return session
    url = url if isinstance(url, str) else str(url)
    try:
        raw = urlopen(url, timeout=20).read()
    except Exception:
        return session
    result = decode_bin(raw)
    if not result:
        return session

    header, data_json, _ = result
    session["route"] = parse_track(data_json.get("tr", ""))
    session["origin_mm"] = [header["left"], header["top"]]
    session["charger_mm"] = [header["charger_x"], header["charger_y"]]
    session["grid_size_mm"] = header["grid_size"]
    session["map_id"] = header["map_id"]
    return session


def fetch_sessions(client, limit=0, known_ids=None, download=True, log=None, throttle=0.15):
    """Fetch sessions not already known.

    limit     -- 0 = all; else only the most recent N events (tail).
    known_ids -- iterable of session_ids to skip (incremental sync).
    Returns a list of new session dicts (oldest-first).
    """
    events = fetch_all_events(client, log=log)
    if not events:
        return []
    if limit > 0:
        # most recent N, regardless of the server's page ordering
        events = sorted(events, key=lambda e: _secs(e.get("createTime")), reverse=True)[:limit]
    known = set(str(x) for x in (known_ids or ()))
    new_events = [ev for ev in events if str(ev.get("id", "")) not in known]
    if log:
        log("found %d events, %d cached, %d new" % (
            len(events), len(events) - len(new_events), len(new_events)))

    out = []
    n = len(new_events)
    for i, ev in enumerate(new_events):
        s = event_to_session(client, ev, download=download)
        if log:
            log("[%d/%d] %s -- %d pts  area=%s  %s" % (
                i + 1, n, s["date"], len(s["route"]), s.get("area_m2"),
                (s["file_name"].split("/")[-1] if s.get("file_name") else "(no file)")))
        out.append(s)
        if download and throttle:
            time.sleep(throttle)
    return out


# event-derived fields that are safe to refresh on already-cached sessions
# (everything NOT decoded from the .bin route file)
_EVENT_FIELDS = ("date", "start_ts", "cleaning_min", "area_m2",
                 "completed", "kind", "pet", "file_name")


def sync_sessions(client, existing=None, limit=0, download=True, log=None, throttle=0.15):
    """Merge the cloud's cleaning history into `existing` and return
    ({session_id: session}, new_count).

    Self-healing: NEW sessions are fetched (with their .bin route when
    `download`); ALREADY-CACHED sessions keep their decoded route but get their
    event-derived metadata refreshed (kind, pet, area, ...) -- so fields added
    to the model later backfill themselves on the next run, no .bin re-download.
    """
    existing = {str(k): v for k, v in (existing or {}).items()}
    events = fetch_all_events(client, log=log)
    if limit > 0:
        events = sorted(events, key=lambda e: _secs(e.get("createTime")), reverse=True)[:limit]

    merged = dict(existing)
    new_count = refreshed = 0
    for ev in events:
        sid = str(ev.get("id", ""))
        if sid in existing:
            meta = event_to_session(client, ev, download=False)   # parse only, no network
            s = dict(existing[sid])
            for k in _EVENT_FIELDS:
                if meta.get(k) is not None:
                    s[k] = meta[k]
            merged[sid] = s
            refreshed += 1
        else:
            s = event_to_session(client, ev, download=download)
            merged[sid] = s
            new_count += 1
            if log:
                log("[new] %s -- %s, %d pts  area=%s" % (
                    s["date"], s.get("kind"), len(s["route"]), s.get("area_m2")))
            if download and throttle:
                time.sleep(throttle)
    if log:
        log("%d events: %d new, %d refreshed" % (len(events), new_count, refreshed))
    return merged, new_count
