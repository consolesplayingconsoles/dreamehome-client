"""In-memory DreameHome session with keep-alive. Nothing is written to disk.

A Session wraps one logged-in instance of the vendored protocol. It logs in
once -- via a refresh token (free) when one is supplied, otherwise via password
(rate-limited) -- and then holds the live `secondary_key` in memory. The
underlying protocol lazily re-authenticates on token expiry / HTTP 401 using
that in-memory key, so a long-lived process stays authenticated without ever
touching the filesystem.

`on_token(secondary_key)` (optional) fires whenever a fresh/rotated refresh
token is minted, so a caller can capture it (e.g. to re-export into the env, or
hand to the password-manager-backed store in step 3). The library itself never
persists it.
"""
import threading

from .protocol import DreameHomeCloud
from .errors import AuthError, SessionExpired


class Session(object):
    def __init__(self, credentials, on_token=None):
        self._creds = credentials
        self._on_token = on_token
        self._cloud = None
        self._lock = threading.RLock()

    # -- lifecycle ---------------------------------------------------------
    def login(self):
        """Authenticate and capture the live protocol object. Returns self."""
        c = self._creds
        cloud = DreameHomeCloud(
            username=c.username or "",
            password=c.password or "",
            country=c.region,
            account_type="dreame",
        )
        if c.secondary_key:
            # Reuse path: setting the key before login() makes it a refresh
            # grant, NOT a password attempt -- cannot trip the lockout.
            cloud._secondary_key = c.secondary_key

        try:
            ok = cloud.login()
        except Exception as exc:  # network/protocol failure
            raise AuthError("login failed: %s" % exc)

        if not ok:
            if c.secondary_key and not c.password:
                raise SessionExpired(
                    "cached refresh token rejected -- a password login is "
                    "needed to mint a new one")
            raise AuthError(
                "login failed -- check credentials and region "
                "(tried region=%r)" % c.region)

        with self._lock:
            self._cloud = cloud
        self._emit_token(getattr(cloud, "_secondary_key", None))
        return self

    def _emit_token(self, key):
        if key and self._on_token:
            try:
                self._on_token(key)
            except Exception:
                pass  # a token-sink failure must never break auth

    @property
    def authenticated(self):
        return self._cloud is not None

    @property
    def cloud(self):
        """The live protocol object. Logs in on first access if needed."""
        if self._cloud is None:
            self.login()
        return self._cloud

    @property
    def secondary_key(self):
        """The current in-memory refresh token (None until logged in)."""
        if self._cloud is None:
            return None
        return getattr(self._cloud, "_secondary_key", None)

    @property
    def region(self):
        return self._creds.region
