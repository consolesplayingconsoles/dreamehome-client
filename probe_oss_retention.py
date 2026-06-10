#!/usr/bin/env python3
"""
probe_oss_retention.py -- READ-ONLY forensic check of how long Dreame's OSS
actually keeps the route/map .bin files (the ones that map the home interior).

For a spread of sessions (newest -> oldest) it resolves the signed download URL
and issues an HTTP HEAD, reading:
  - HTTP status (200 = still stored, 403/404 = gone/expired)
  - Last-Modified  (when the object was actually written server-side)
  - Content-Length
  - x-oss-expiration  (OSS returns this ONLY if a lifecycle/retention rule
                       matches -- it states the exact delete date + rule id)
If x-oss-expiration is absent on a 200, no lifecycle rule is deleting it.
"""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from urllib.request import Request, urlopen
except ImportError:
    from urllib2 import Request, urlopen
import client


def head(url):
    # OSS signs the URL for GET specifically, so HEAD -> 403. Use a 1-byte
    # ranged GET instead: same method (valid signature), returns object
    # headers + total size via Content-Range, without pulling the whole file.
    req = Request(url)
    req.add_header("Range", "bytes=0-0")
    try:
        r = urlopen(req, timeout=20)
        h = {k.lower(): v for k, v in r.headers.items()}
        return r.status, h
    except Exception as e:
        code = getattr(e, "code", None)
        hdrs = {}
        try:
            hdrs = {k.lower(): v for k, v in e.headers.items()}
        except Exception:
            pass
        return code or ("ERR:%s" % e), hdrs


def main():
    cloud = client.connect(show=False, prompt=sys.stdin.isatty())
    if cloud is None:
        print("NOT LOGGED IN."); sys.exit(1)
    devs = cloud.get_devices()
    dev  = (devs or {}).get("page", {}).get("records", [{}])[0]
    cloud._did = str(dev.get("did"))
    cloud.get_device_info()   # sets cloud._model, required by get_interim_file_url

    here = os.path.dirname(os.path.abspath(__file__))
    data = json.load(open(os.path.join(here, "routes.json"), encoding="utf-8"))
    sessions = [s for s in data["sessions"] if s.get("file_name")]
    sessions.sort(key=lambda s: s.get("date") or "")  # oldest -> newest

    # sample: oldest, ~quartiles, newest
    n = len(sessions)
    idxs = sorted(set([0, n//4, n//2, (3*n)//4, n-1]))
    sample = [sessions[i] for i in idxs]

    print("%-18s | %-6s | %-29s | %-9s | %s" % (
        "clean date", "HTTP", "server Last-Modified", "bytes", "x-oss-expiration (lifecycle)"))
    print("-" * 110)
    for s in sample:
        try:
            url = cloud.get_interim_file_url(s["file_name"])
        except Exception as e:
            print("%-18s | URL-ERR %s" % (s.get("date"), e)); continue
        if not url:
            print("%-18s | (no signed URL returned)" % s.get("date")); continue
        url = url if isinstance(url, str) else str(url)
        status, h = head(url)
        # total size: Content-Range "bytes 0-0/<total>" on a 206
        total = h.get("content-range", "")
        total = total.split("/")[-1] if "/" in total else h.get("content-length", "-")
        print("%-18s | %-6s | %-29s | %-9s | %s" % (
            s.get("date"), str(status),
            h.get("last-modified", "-"),
            total,
            h.get("x-oss-expiration", "(none)")))
        time.sleep(0.1)

    print("\nIf 200 with NO x-oss-expiration -> no deletion rule; the map persists indefinitely.")
    print("Note: signed-URL Expires (in the query string) is just the LINK's 1h validity,")
    print("      NOT the object's retention -- don't confuse the two.")


if __name__ == "__main__":
    main()
