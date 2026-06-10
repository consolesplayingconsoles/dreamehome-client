#!/usr/bin/env python3
"""
probe_country.py -- READ-ONLY, no login attempt. Ask the pre-login resolver
/dreame-auth/countryCode (a GET) which region the account currently routes to.
If the account was migrated (EU data-residency, ~Jan 2026), this should report
a region != the 'eu' our cached session is pinned to.
"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client


def headers(cloud):
    s = cloud._strings
    h = {"Accept": "*/*", "Accept-Language": "en-US;q=0.8",
         s[47]: s[3], s[49]: s[5], s[50]: cloud._ti if cloud._ti else s[6],
         s[51]: s[52], s[46]: cloud._key}
    if cloud._country == "cn":
        h[s[48]] = s[4]
    return h


def get(cloud, path, params):
    url = "%s/%s" % (cloud.get_api_url(), path)
    try:
        r = cloud._session.get(url, headers=headers(cloud), params=params, timeout=20)
        try:
            return r.status_code, r.json()
        except Exception:
            return r.status_code, r.text[:300]
    except Exception as e:
        return None, "EXC %s" % e


def main():
    cloud = client.connect(show=False, prompt=sys.stdin.isatty())
    if cloud is None:
        print("NOT LOGGED IN."); sys.exit(1)

    email = None
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".session.json")) as f:
            email = json.load(f).get("username")
    except Exception:
        pass

    print("resolving region for account via /dreame-auth/countryCode (GET)\n")
    # try a spread of likely param names; the resolver wants the account id
    for pname in ("account", "userName", "username", "email", "mobile", "phone", "loginName"):
        code, body = get(cloud, "dreame-auth/countryCode", {pname: email})
        print("  ?%s=<email>  HTTP %s  ->  %s" % (pname, code, json.dumps(body, ensure_ascii=False, default=str)[:300]))
    # also no-arg (some variants infer from auth header)
    code, body = get(cloud, "dreame-auth/countryCode", {})
    print("  (no param)   HTTP %s  ->  %s" % (code, json.dumps(body, ensure_ascii=False, default=str)[:300]))

    # And the supported region list, if public
    print("\nsupported region list:")
    for path in ("dreame-auth/regionList", "dreame-auth/region/list", "dreame-product/public/region/list"):
        code, body = get(cloud, path, {})
        print("  %s  HTTP %s  ->  %s" % (path, code, json.dumps(body, ensure_ascii=False, default=str)[:300]))


if __name__ == "__main__":
    main()
