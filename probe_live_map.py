#!/usr/bin/env python3
"""
probe_live_map.py -- READ-ONLY. Read the CURRENT map/route via the cloud's
cached property store (dreame-user-iot/iotstatus/props). This does NOT contact
the robot directly -- it reads the last values the device reported to the cloud.

Discovered from the RN bundle:
    Service.smarthome.post('/dreame-user-iot/iotstatus/props', { keys: '6.3' })
    CleanMap service = SIID 6:  6.1 mapdata  6.2 frameInfo  6.3 objectName
                                6.4 mapExtendData  6.5 robotTime  6.6 resultCode
    6.3 value is JSON {object_name, md5} -> the OSS .bin holding the route track.

If the device is actively cleaning, the cache holds a recent objectName; we
download that .bin and decode the track, giving the route of the current /
most-recent session -- the one being filmed.
"""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from urllib.request import urlopen
except ImportError:
    from urllib2 import urlopen
import client
import routes  # reuse decode_bin + parse_track


def read_props(cloud, keys):
    """Cloud-cache property read. keys: 'siid.piid' or comma-separated."""
    try:
        return cloud.get_properties(keys)
    except Exception as e:
        print("  get_properties(%r) EXCEPTION: %s" % (keys, e))
        return None


def main():
    cloud = client.connect(show=False, prompt=sys.stdin.isatty())
    if cloud is None:
        print("NOT LOGGED IN."); sys.exit(1)
    devs = cloud.get_devices()
    dev  = (devs or {}).get("page", {}).get("records", [{}])[0]
    cloud._did = str(dev.get("did"))
    info = cloud.get_device_info()
    print("device: %s  did=%s  online=%s  status=%s  battery=%s" % (
        dev.get("customName"), cloud._did,
        info.get("online"), info.get("latestStatus"), info.get("battery")))

    # 1) Read the whole CleanMap service (SIID 6) + a couple of sanity keys
    print("\n--- cloud-cache props read (iotstatus/props) ---")
    for keys in ("6.3", "6.1,6.2,6.3,6.4,6.5,6.6", "3.1,3.2"):
        print("\nkeys=%s" % keys)
        data = read_props(cloud, keys)
        if data is None:
            continue
        txt = json.dumps(data, ensure_ascii=False, default=str)
        print("  raw: %s" % (txt[:500] + ("...(%d)" % len(txt) if len(txt) > 500 else "")))

    # 2) Pull objectName specifically and decode the route .bin if present
    print("\n--- decode current objectName (6.3) ---")
    data = read_props(cloud, "6.3")
    obj = None
    # data shape unknown -> search it for an object_name/md5 JSON value
    def find_value(d):
        if isinstance(d, dict):
            for k, v in d.items():
                if k in ("value", "val") and isinstance(v, str):
                    yield v
                yield from find_value(v)
        elif isinstance(d, list):
            for x in d:
                yield from find_value(x)
    candidates = list(find_value(data)) if data else []
    for val in candidates:
        try:
            j = json.loads(val)
        except Exception:
            continue
        if isinstance(j, dict) and j.get("object_name"):
            obj = j
            break
    if not obj:
        print("  no object_name in cache. raw 6.3: %s" % json.dumps(data, ensure_ascii=False, default=str)[:400])
        print("  (if empty, the cache may not hold 6.3; next step would be a direct")
        print("   read-only get_properties RPC -- needs your explicit OK to ping the robot.)")
        return

    print("  object_name = %s" % obj.get("object_name"))
    print("  md5         = %s" % obj.get("md5"))

    # 3) Resolve OSS download URL + fetch + decode (same path routes.py uses)
    try:
        url = cloud.get_interim_file_url(obj["object_name"])
    except Exception as e:
        print("  get_interim_file_url failed: %s" % e); return
    if not url:
        print("  no download URL returned (file may have expired off OSS)"); return
    url = url if isinstance(url, str) else str(url)
    try:
        raw = urlopen(url, timeout=20).read()
    except Exception as e:
        print("  download failed: %s" % e); return
    result = routes.decode_bin(raw)
    if not result:
        print("  decode failed"); return
    header, data_json, _ = result
    pts = routes.parse_track(data_json.get("tr", ""))
    print("  DECODED: %d track points  charger=(%s,%s)  origin=(%s,%s)" % (
        len(pts), header["charger_x"], header["charger_y"], header["left"], header["top"]))
    print("  -> this is the live/most-recent session's route.")


if __name__ == "__main__":
    main()
