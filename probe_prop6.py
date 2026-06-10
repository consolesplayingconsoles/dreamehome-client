#!/usr/bin/env python3
"""
probe_prop6.py -- verify the REAL cleaning-route source: property history of
SIID 6 (CleanMap service), discovered by decompiling the app's RN plugin
bundle (dreame.vacuum.common/index.android.bundle).

The app fetches routes via:
    Service.smarthome.getDeviceData({ key:'6.3', type:'prop', ... })   # objectName
where 6.3's value is JSON {object_name, md5} -> the OSS .bin for that session.

  6.1 = mapdata, 6.2 = frameInfo, 6.3 = objectName, 6.4 = mapExtendData

This tries property history on those keys over the last ~200 days.
READ-ONLY.
"""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client


def main():
    cloud = client.connect(show=False, prompt=sys.stdin.isatty())
    if cloud is None:
        print("NOT LOGGED IN -- run client.py once."); sys.exit(1)
    devs = cloud.get_devices()
    dev  = (devs or {}).get("page", {}).get("records", [{}])[0]
    cloud._did = str(dev.get("did"))
    cloud.get_device_info()
    print("device: %s  did=%s" % (dev.get("customName"), cloud._did))

    now = int(time.time())
    since = now - 200 * 86400   # ~200 days back

    for key in ("6.3", "6.1", "6.2", "6.4"):
        print("\n" + "=" * 64)
        print("PROP HISTORY key=%s  (since %s)" % (
            key, time.strftime("%Y-%m-%d", time.localtime(since))))
        try:
            rows = cloud.get_device_property(key, limit=50, time_start=since)
        except Exception as e:
            print("  EXCEPTION: %s" % e); continue
        if not rows:
            print("  (empty)"); continue
        print("  %d rows" % len(rows))
        # show first/last few createTimes + a peek at the value
        for r in rows[:3] + rows[-2:]:
            ct = r.get("createTime") or r.get("time") or 0
            ct_s = ct // 1000 if ct > 1e10 else ct
            when = time.strftime("%Y-%m-%d %H:%M", time.localtime(ct_s)) if ct_s else "?"
            val = r.get("value")
            peek = val if isinstance(val, str) else json.dumps(val, ensure_ascii=False)
            if peek and len(peek) > 120:
                peek = peek[:120] + "...(%d)" % len(peek)
            print("    %s  %s" % (when, peek))


if __name__ == "__main__":
    main()
