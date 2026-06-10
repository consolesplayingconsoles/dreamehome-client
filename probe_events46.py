#!/usr/bin/env python3
"""
probe_events46.py -- the app's cleanLog screen reads THREE event streams
(found in the RN bundle):
    key '4.1' type 'event'  -> clean logs      (time_start: startUseTime)
    key '4.5' type 'event'  -> cruise records  (time_start: cruiseRecordTime)
    key '4.6' type 'event'  -> ??? log         (limit '50', sends from/end too)

Our routes.py only walks 4.1, which for this device ends Dec 30 2025. The app
shows 2026 sessions, so they must be in 4.5 or 4.6. Test all three.
READ-ONLY.
"""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client


def show(cloud, key, since):
    print("\n" + "=" * 64)
    print("EVENT key=%s  since %s" % (key, time.strftime("%Y-%m-%d", time.localtime(since))))
    try:
        rows = cloud.get_device_event(key, limit=50, time_start=since)
    except Exception as e:
        print("  EXCEPTION: %s" % e); return
    if not rows:
        print("  (empty)"); return
    cts = []
    for r in rows:
        ct = r.get("createTime") or r.get("time") or 0
        cts.append(ct // 1000 if ct > 1e10 else ct)
    lo, hi = min(cts), max(cts)
    print("  %d rows  %s .. %s" % (
        len(rows),
        time.strftime("%Y-%m-%d", time.localtime(lo)),
        time.strftime("%Y-%m-%d", time.localtime(hi))))
    # peek at the newest row's structure
    newest = rows[cts.index(hi)]
    print("  newest row keys: %s" % list(newest.keys()))
    hist = newest.get("history")
    if isinstance(hist, str):
        try:
            parsed = json.loads(hist)
            print("  newest history piids: %s" % [it.get("piid") for it in parsed if isinstance(it, dict)])
        except Exception:
            print("  newest history (raw): %s" % hist[:160])


def main():
    cloud = client.connect(show=False, prompt=sys.stdin.isatty())
    if cloud is None:
        print("NOT LOGGED IN."); sys.exit(1)
    devs = cloud.get_devices()
    dev  = (devs or {}).get("page", {}).get("records", [{}])[0]
    cloud._did = str(dev.get("did"))
    cloud.get_device_info()

    my_uid     = cloud._uid
    master_uid = dev.get("masterUid") or dev.get("masterUserId") or dev.get("ownerUid")
    print("device: %s  did=%s" % (dev.get("customName"), cloud._did))
    print("my uid:     %s" % my_uid)
    print("masterUid:  %s  (device owner)" % master_uid)
    print("shared?     %s" % ("YES -- we are not the owner" if str(master_uid) != str(my_uid) else "no, we are owner"))
    # surface any uid-ish / share fields on the device record
    share_fields = {k: v for k, v in dev.items()
                    if any(t in k.lower() for t in ("uid", "owner", "master", "share", "role", "bind"))}
    print("device share/uid fields: %s" % json.dumps(share_fields, ensure_ascii=False, default=str))

    since = int(time.time()) - 200 * 86400

    print("\n########## events under MY uid (%s) ##########" % my_uid)
    for key in ("4.1", "4.5", "4.6"):
        show(cloud, key, since)

    if master_uid and str(master_uid) != str(my_uid):
        print("\n########## events under masterUid (%s) ##########" % master_uid)
        cloud._uid = master_uid   # query history scoped to the device owner
        for key in ("4.1", "4.5", "4.6"):
            show(cloud, key, since)
        cloud._uid = my_uid       # restore


if __name__ == "__main__":
    main()
