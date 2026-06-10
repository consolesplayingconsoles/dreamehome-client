#!/usr/bin/env python3
"""
probe_plugin.py -- ask the DreameHome cloud for the per-device UI plugin bundle.

The base app (Dreamehome 2.5.6.4, Flutter) does NOT contain the vacuum's
cleaning-history / map code. It downloads a per-model "RN plugin" at runtime
from dreame-product. This script calls those plugin-discovery endpoints with
our cached session and dumps the JSON so we can find the bundle downloadUrl.
Then we can fetch + unpack that bundle and look for the real cleaning-record API.

READ-ONLY: only GET-style discovery calls, never a device command.

    ./.venv/bin/python probe_plugin.py
"""
import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client

# endpoints seen in libapp.so string table
ENDPOINTS = [
    "dreame-product/public/common-plugin/getCommonPlugins",
    "dreame-product/upgrades/appplugin",
    "dreame-product/public/common-plugin",
]


def redact(obj):
    secret = ("token", "secret", "password", "ssecurity", "sign", "secondary")
    if isinstance(obj, dict):
        return {k: ("***" if any(s in str(k).lower() for s in secret) else redact(v))
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(x) for x in obj]
    return obj


def _headers(cloud):
    """Rebuild the same auth headers protocol.request() uses, for manual GETs."""
    s = cloud._strings
    h = {
        "Accept": "*/*",
        "Accept-Language": "en-US;q=0.8",
        "Accept-Encoding": "gzip, deflate",
        s[47]: s[3],                       # User-Agent
        s[49]: s[5],                       # Authorization: Basic <app secret>
        s[50]: cloud._ti if cloud._ti else s[6],   # Tenant-Id
        s[51]: s[52],                      # Content-Type: application/json
        s[46]: cloud._key,                 # Dreame-Auth: <session key>
    }
    if cloud._country == "cn":
        h[s[48]] = s[4]
    return h


def try_get(cloud, path, params, label):
    """GET variant -- some dreame-product endpoints reject POST (10002)."""
    import requests
    url = "%s/%s" % (cloud.get_api_url(), path)
    print("\n" + "=" * 70)
    print("GET %s" % path)
    print("query: %s" % json.dumps(params))
    print("-" * 70)
    try:
        r = cloud._session.get(url, headers=_headers(cloud), params=params, timeout=20)
        print("  HTTP %d" % r.status_code)
        resp = json.loads(r.text)
    except Exception as e:
        print("  EXCEPTION: %s" % e)
        return None
    txt = json.dumps(redact(resp), indent=2, ensure_ascii=False, default=str)
    print(txt[:4000])
    if len(txt) > 4000:
        print("  ... [truncated, %d chars total]" % len(txt))
    return resp


def try_call(cloud, path, params, label):
    print("\n" + "=" * 70)
    print("POST %s" % path)
    print("params: %s" % json.dumps(params))
    print("-" * 70)
    try:
        resp = cloud._api_call(path, params)
    except Exception as e:
        print("  EXCEPTION: %s" % e)
        return None
    if resp is None:
        print("  (no response / non-200)")
        return None
    txt = json.dumps(redact(resp), indent=2, ensure_ascii=False, default=str)
    # keep it readable
    print(txt[:4000])
    if len(txt) > 4000:
        print("  ... [truncated, %d chars total]" % len(txt))
    return resp


def main():
    cloud = client.connect(show=False, prompt=sys.stdin.isatty())
    if cloud is None:
        print("NOT LOGGED IN -- run client.py once.")
        sys.exit(1)

    devs = cloud.get_devices()
    dev  = (devs or {}).get("page", {}).get("records", [{}])[0]
    model = dev.get("model")
    did   = str(dev.get("did"))
    cloud._did = did
    print("device: %s  model=%s  did=%s" % (dev.get("customName"), model, did))

    # Server feedback so far:
    #   appplugin (GET)        -> HTTP 200, "missing required parameter: os"
    #   getCommonPlugins(POST) -> "message cannot be read" (body/DTO mismatch)
    #   common-plugin (GET)    -> method not supported (so it's POST)
    APPVER = "2.5.6.4"

    # Refined: os must be NUMERIC (1=ios? 2=android?); appVer must be the
    # numeric versionCode, not the dotted marketing string.
    #   os=android -> "format error: os"      (needs a number)
    #   os=1, appVer=2.5.6.4 -> "format error: appVer" (needs numeric code)
    VCODE = "102050604"   # versionCode from info.json

    # 1) appplugin GET -- numeric os x numeric appVer
    for os_val in ("2", "1"):
        for ver in (VCODE, "2050604", "2560"):
            try_get(cloud, "dreame-product/upgrades/appplugin",
                    {"model": model, "appVer": ver, "did": did, "os": os_val},
                    "appplugin os=%s appVer=%s" % (os_val, ver))


if __name__ == "__main__":
    main()
