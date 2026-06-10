#!/usr/bin/env python3
"""
probe_region.py -- READ-ONLY, cloud only (no device contact, no login attempt).

Theory: the old phone broke first week of Jan 2026; our cached refresh token
pins us to the pre-migration backend, which froze ~Jan 8. The account may have
been migrated to an EU-hosted backend (2026 data-residency). This dumps every
region / binding / domain clue our existing session can see, to detect it.
"""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client


def redact(o):
    sec = ("token", "secret", "password", "ssecurity", "sign", "secondary", "key")
    if isinstance(o, dict):
        return {k: ("***" if any(s in str(k).lower() for s in sec) else redact(v)) for k, v in o.items()}
    if isinstance(o, list):
        return [redact(x) for x in o]
    return o


def ms(v):
    try:
        v = int(v)
        if v > 1e11: v //= 1000
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(v))
    except Exception:
        return v


def main():
    cloud = client.connect(show=False, prompt=sys.stdin.isatty())
    if cloud is None:
        print("NOT LOGGED IN."); sys.exit(1)

    print("=== session identity ===")
    print("  uid:     %s" % cloud._uid)
    print("  region:  %s" % cloud._country)
    print("  api host:%s" % cloud.get_api_url())
    print("  host(_host): %s   model: %s" % (getattr(cloud, "_host", None), getattr(cloud, "_model", None)))

    devs = cloud.get_devices()
    rec = (devs or {}).get("page", {}).get("records", [{}])
    dev = rec[0] if rec else {}
    cloud._did = str(dev.get("did"))

    print("\n=== FULL device record (redacted) ===")
    print(json.dumps(redact(dev), indent=2, ensure_ascii=False, default=str))
    for tf in ("devBindTime", "bindTime", "createTime", "updateTime", "lastOnlineTime", "activeTime"):
        if dev.get(tf):
            print("  %s -> %s" % (tf, ms(dev.get(tf))))

    print("\n=== get_device_info (redacted) ===")
    info = cloud.get_device_info() or {}
    print(json.dumps(redact(info), indent=2, ensure_ascii=False, default=str))

    # MQTT domain the device is *currently* assigned to -- a migration would
    # change this host.
    print("\n=== iotmqttdomain/v2/list ===")
    for params in ({"dids": [cloud._did]}, {"did": cloud._did}, {}):
        try:
            r = cloud._api_call("dreame-user-iot/iotmqttdomain/v2/list", params)
            print("  params=%s -> %s" % (json.dumps(params), json.dumps(redact(r), ensure_ascii=False, default=str)[:600]))
        except Exception as e:
            print("  params=%s EXCEPTION %s" % (json.dumps(params), e))

    # Where does the auth server think this account lives NOW? (account-level)
    print("\n=== dreame-auth/countryCode (account region routing) ===")
    sess_user = None
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".session.json")) as f:
            sess_user = json.load(f).get("username")
    except Exception:
        pass
    for params in ({"account": sess_user}, {"email": sess_user}, {}):
        try:
            r = cloud._api_call("dreame-auth/countryCode", params)
            print("  params=%s -> %s" % (json.dumps(redact(params)), json.dumps(redact(r), ensure_ascii=False, default=str)[:400]))
        except Exception as e:
            print("  params=%s EXCEPTION %s" % (json.dumps(redact(params)), e))


if __name__ == "__main__":
    main()
