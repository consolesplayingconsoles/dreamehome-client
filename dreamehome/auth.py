"""Credential providers -- where the lib gets username / password / region
(or an existing refresh token) from, without caring about the UI on top.

Design: the lib never reads or writes a session file. Credentials come from
one of these providers:

  * EnvAuth      -- from environment variables (CLI / dev).
  * StaticAuth   -- passed directly in code / tests.
  * CallbackAuth -- a function supplies them on demand (Pluto's login form
                    injects here in step 3).

A `Credentials` carries a region plus EITHER a password (for a fresh,
rate-limited login) OR a secondary_key (a refresh token, reused for a FREE
refresh grant -- the lockout-safe path). Username is always useful for the
refresh path.

Python 3.6+; stdlib only.
"""
import os
from collections import namedtuple

from .errors import AuthError

# secondary_key = the DreameHome refresh token; when present we reuse it.
Credentials = namedtuple("Credentials", ["region", "username", "password", "secondary_key"])


def _clean(v):
    return v.strip() if isinstance(v, str) else v


def make_credentials(region, username=None, password=None, secondary_key=None):
    """Validate + normalize into a Credentials. Fail fast with a clear message."""
    region = _clean(region)
    username = _clean(username)
    password = _clean(password)
    secondary_key = _clean(secondary_key)
    if not region:
        raise AuthError("region is required (e.g. 'eu' or 'us')")
    if not secondary_key and not password:
        raise AuthError(
            "need either a password (fresh login) or a secondary_key (refresh "
            "token reuse) -- both are empty")
    return Credentials(region=region, username=username or "",
                       password=password or "", secondary_key=secondary_key or "")


class AuthProvider(object):
    """Interface: .get() -> Credentials."""

    def get(self):  # pragma: no cover - interface
        raise NotImplementedError


class StaticAuth(AuthProvider):
    """Credentials supplied directly (code / tests / a form that already has them)."""

    def __init__(self, region, username=None, password=None, secondary_key=None):
        self._creds = make_credentials(region, username, password, secondary_key)

    def get(self):
        return self._creds


class EnvAuth(AuthProvider):
    """Read credentials from the environment.

    Refresh-token reuse (lockout-safe, preferred for CLI):
        DREAME_REGION, DREAME_SECONDARY_KEY  (+ optional DREAME_USER)
    Fresh password login (rate-limited; use once to mint a key):
        DREAME_REGION, DREAME_USER, DREAME_PASS
    """

    REGION = "DREAME_REGION"
    USER = "DREAME_USER"
    PASS = "DREAME_PASS"
    KEY = "DREAME_SECONDARY_KEY"

    def __init__(self, environ=None):
        self._env = environ if environ is not None else os.environ

    def get(self):
        e = self._env
        region = e.get(self.REGION)
        if not (region and region.strip()):
            raise AuthError(
                "%s is not set. Export it (e.g. %s=eu) plus either %s or "
                "%s+%s." % (self.REGION, self.REGION, self.KEY, self.USER, self.PASS))
        return make_credentials(
            region=region,
            username=e.get(self.USER),
            password=e.get(self.PASS),
            secondary_key=e.get(self.KEY),
        )


class CallbackAuth(AuthProvider):
    """Defer credential retrieval to a callable -- used by Pluto's login form
    (step 3), which collects username/password/region from the password manager
    and returns them on demand. The callable may return a Credentials, or a dict
    with keys region/username/password/secondary_key."""

    def __init__(self, fn):
        if not callable(fn):
            raise AuthError("CallbackAuth needs a callable")
        self._fn = fn

    def get(self):
        result = self._fn()
        if isinstance(result, Credentials):
            return result
        if isinstance(result, dict):
            return make_credentials(
                region=result.get("region"),
                username=result.get("username"),
                password=result.get("password"),
                secondary_key=result.get("secondary_key"),
            )
        raise AuthError("CallbackAuth function must return Credentials or a dict")
