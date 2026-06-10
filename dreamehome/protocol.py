"""Native DreameHome cloud protocol -- login + the handful of REST reads we use.

The DreameHome cloud (`https://<region>.iot.dreame.tech:13267`) is Alibaba-hosted.
Auth is OAuth-style: the app's baked-in client secret as HTTP Basic auth, and the
account password sent as md5(password + salt). The endpoint paths, header names,
and the app secret below are facts about the app's own API, recovered by
reverse-engineering the Android app (the RN plugin bundle + the cloud string
table the app ships).

With gratitude to `bhuebschen/dreame-mower` (MIT), whose DreameHome cloud protocol
was the reference that first mapped this out for us. We no longer ship its code --
this is our own lean reimplementation of just the pieces a read-only vacuum client
needs -- but the debt is real and gladly acknowledged. See NOTICE.

Pure stdlib (urllib), zero third-party deps -- so it embeds anywhere, including
Pluto's plain-python API process.

READ-ONLY: this module never sends a command to the robot.
"""
import json
import time
import hashlib
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

# -- constants (the app's API facts) --------------------------------------
API_HOST_SUFFIX = ".iot.dreame.tech"
API_PORT = "13267"
MD5_SALT = "RAylYC%fmSKp7%Tq"
USER_AGENT = "Dreame_Smarthome/1.5.59 (iPhone; iOS 16.0; Scale/3.00)"
APP_AUTHORIZATION = "Basic ZHJlYW1lX2FwcHYxOkFQXmR2QHpAU1FZVnhOODg="  # app client secret, identical for everyone
DEFAULT_TENANT = "000000"
RLC_CN = "1c80b3787b2266776bcdc481f37d8fa42ba10a30af81a6df-1"  # Dreame-Rlc header, China region only

# OAuth
OAUTH_PATH = "/dreame-auth/oauth/token"
_OAUTH_PREFIX = "platform=IOS&scope=all&grant_type="
_GRANT_REFRESH = "refresh_token&refresh_token="
_GRANT_PW_USER = "password&username="
_GRANT_PW_PASS = "&password="
_GRANT_PW_TYPE = "&type=account"

# service / path segments
_USER_IOT = "dreame-user-iot"
_USERBIND = "iotuserbind"
_IOTSTATUS = "iotstatus"
_IOTFILE = "iotfile"
_DEVICE = "device"
_LISTV2 = "listV2"
_INFO = "info"
_DEVOTC = "devOTCInfo"
_OTCINFO = "otcInfo"
_PARAMS = "params"
_HISTORY = "history"
_PROPS = "props"
_GET_DOWNLOAD_URL = "getDownloadUrl"

# headers
_H_AUTH = "Dreame-Auth"
_H_UA = "User-Agent"
_H_RLC = "Dreame-Rlc"
_H_AUTHORIZATION = "Authorization"
_H_TENANT = "Tenant-Id"
_H_CONTENT_TYPE = "Content-Type"
_CONTENT_JSON = "application/json"
_CONTENT_FORM = "application/x-www-form-urlencoded"

# fallback `from` if no time_start given (matches the app: ~June 2023)
_DEFAULT_FROM = 1687019188


def _post(url, headers, body, timeout):
    """POST `body` (str or None) to `url`. Returns (status_code, text).

    Raises URLError on a transport failure (caller decides whether to retry)."""
    data = body.encode("utf-8") if isinstance(body, str) else (body or b"")
    req = Request(url, data=data, headers=headers, method="POST")
    try:
        resp = urlopen(req, timeout=timeout)
        return resp.getcode(), resp.read().decode("utf-8", "replace")
    except HTTPError as exc:
        # non-2xx: still want the body (it carries error_description etc.)
        try:
            text = exc.read().decode("utf-8", "replace")
        except Exception:
            text = ""
        return exc.code, text


class DreameHomeCloud(object):
    """Minimal read-only DreameHome cloud client.

    Authenticate by either a password (rate-limited) or a cached refresh token
    (`_secondary_key`, set before calling login() -> free refresh grant)."""

    def __init__(self, username="", password="", country="eu", did=None, account_type="dreame"):
        if account_type != "dreame":
            raise ValueError("only the 'dreame' account type is supported")
        self._username = username
        self._password = password
        self._country = country
        self._did = did
        self._key = None             # access_token
        self._secondary_key = None   # refresh_token
        self._key_expire = None
        self._ti = None              # tenant_id
        self._uid = None             # masterUid of the bound device
        self._uuid = None            # account uid from the token response
        self._model = None
        self._host = None            # device MQTT bindDomain (unused for reads)
        self._logged_in = False

    # -- low level ---------------------------------------------------------
    def get_api_url(self):
        return "https://%s%s:%s" % (self._country, API_HOST_SUFFIX, API_PORT)

    def _headers(self, content_type=_CONTENT_JSON, with_key=True):
        h = {
            "Accept": "*/*",
            "Accept-Language": "en-US;q=0.8",
            "Accept-Encoding": "identity",
            _H_UA: USER_AGENT,
            _H_AUTHORIZATION: APP_AUTHORIZATION,
            _H_TENANT: self._ti or DEFAULT_TENANT,
            _H_CONTENT_TYPE: content_type,
        }
        if with_key and self._key:
            h[_H_AUTH] = self._key
        if self._country == "cn":
            h[_H_RLC] = RLC_CN
        return h

    def login(self):
        """Authenticate. Uses a refresh grant if `_secondary_key` is set
        (free, not a password attempt), otherwise a password grant
        (rate-limited). Returns True on success."""
        self._logged_in = False
        if self._secondary_key:
            body = _OAUTH_PREFIX + _GRANT_REFRESH + self._secondary_key
        else:
            pw = hashlib.md5((self._password + MD5_SALT).encode("utf-8")).hexdigest()
            body = (_OAUTH_PREFIX + _GRANT_PW_USER + self._username
                    + _GRANT_PW_PASS + pw + _GRANT_PW_TYPE)

        try:
            code, text = _post(
                self.get_api_url() + OAUTH_PATH,
                self._headers(content_type=_CONTENT_FORM, with_key=False),
                body, 10)
        except URLError:
            return False

        if code == 200:
            try:
                data = json.loads(text)
            except Exception:
                return False
            if "access_token" in data:
                self._key = data.get("access_token")
                self._secondary_key = data.get("refresh_token")
                self._key_expire = time.time() + (data.get("expires_in") or 0) - 120
                self._ti = data.get("tenant_id", self._ti)
                self._uuid = data.get("uid")
                self._logged_in = True
                return True
            return False

        # a stale refresh token -> fall back to a password login
        try:
            err = json.loads(text)
            if self._secondary_key and "refresh token" in err.get("error_description", ""):
                self._secondary_key = None
                return self.login()
        except Exception:
            pass
        return False

    def _api(self, path, params=None, retry=1):
        """POST JSON to an API path; returns the parsed response or None."""
        url = self.get_api_url() + "/" + path
        body = json.dumps(params, separators=(",", ":")) if params is not None else None
        attempt = 0
        while attempt <= retry:
            attempt += 1
            if self._key_expire and time.time() > self._key_expire:
                self.login()
            try:
                code, text = _post(url, self._headers(), body, 20)
            except URLError:
                continue
            if code == 200:
                try:
                    return json.loads(text)
                except Exception:
                    return None
            if code == 401 and self._secondary_key:
                self.login()
                continue
            return None
        return None

    # -- device selection --------------------------------------------------
    def get_devices(self):
        resp = self._api("/".join((_USER_IOT, _USERBIND, _DEVICE, _LISTV2)))
        if resp and resp.get("code") == 0 and "data" in resp:
            return resp["data"]
        return None

    def _handle_device_info(self, info):
        self._uid = info.get("masterUid")
        self._did = info.get("did")
        self._model = info.get("model")
        self._host = info.get("bindDomain")

    def get_device_info(self):
        """Device record (latestStatus, battery, online, ver, ...), with OTC
        info merged in. Sets _uid/_did/_model as a side effect."""
        resp = self._api("/".join((_USER_IOT, _USERBIND, _DEVICE, _INFO)), {"did": self._did})
        if not (resp and resp.get("code") == 0 and "data" in resp):
            return None
        data = resp["data"]
        self._handle_device_info(data)

        otc = self._api("/".join((_USER_IOT, _IOTSTATUS, _DEVOTC)), {"did": self._did})
        if otc and otc.get("code") == 0 and "data" in otc:
            if _OTCINFO in otc["data"]:
                data = dict(otc["data"][_OTCINFO][_PARAMS])
                data.update(resp["data"])
            else:
                devices = self.get_devices()
                if devices:
                    records = devices.get("page", {}).get("records", [])
                    found = [d for d in records if str(d.get("did")) == str(self._did)]
                    if found:
                        self._handle_device_info(found[0])
                        return found[0]
                return None
        return data

    # -- history reads -----------------------------------------------------
    def get_device_event(self, key, limit=1, time_start=0, time_end=9999999999):
        return self._device_data(key, "event", limit, time_start, time_end)

    def get_device_property(self, key, limit=1, time_start=0, time_end=9999999999):
        return self._device_data(key, "prop", limit, time_start, time_end)

    def _device_data(self, key, kind, limit, time_start, time_end):
        siid, iid = key.split(".")
        params = {
            "uid": str(self._uid),
            "did": str(self._did),
            "from": time_start if time_start else _DEFAULT_FROM,
            "limit": limit,
            "siid": siid,
            "region": self._country,
            "type": 3,
        }
        params["eiid" if kind == "event" else "piid"] = iid
        resp = self._api("/".join((_USER_IOT, _IOTSTATUS, _HISTORY)), params)
        if resp and "data" in resp and "list" in resp["data"]:
            return resp["data"]["list"]
        return None

    # -- current properties (cloud cache) ----------------------------------
    def get_properties(self, keys):
        """Cloud-cached current property values. `keys` is 'siid.piid' or a
        comma-separated list. Does NOT ping the robot."""
        resp = self._api("/".join((_USER_IOT, _IOTSTATUS, _PROPS)),
                         {"did": str(self._did), "keys": keys})
        if resp and "data" in resp:
            return resp["data"]
        return None

    # -- file (OSS map/route .bin) -----------------------------------------
    def get_interim_file_url(self, object_name=""):
        """Signed OSS download URL for a map/route object."""
        resp = self._api("/".join((_USER_IOT, _IOTFILE, _GET_DOWNLOAD_URL)), {
            "did": str(self._did),
            "model": self._model,
            "filename": object_name,
            "region": self._country,
        })
        if resp is None or "data" not in resp:
            return None
        return resp["data"]
