"""High-level DreameHome client -- the public entry point.

    import dreamehome
    c = dreamehome.login()              # EnvAuth by default
    dev = c.use_primary_device()
    info = c.device_info()
    events = c.events("4.1", limit=50, time_start=1)

Auth is pluggable (see auth.py); nothing is persisted to disk. For one-shot CLI
use, export DREAME_REGION + DREAME_SECONDARY_KEY (refresh-token reuse, no
password attempt). Pluto injects credentials via CallbackAuth in step 3.
"""
from .auth import EnvAuth
from .session import Session
from .errors import DreameError


class Client(object):
    def __init__(self, session):
        self._session = session
        self._device = None

    @classmethod
    def login(cls, auth=None, on_token=None):
        """Authenticate and return a ready Client.

        auth     -- an AuthProvider (defaults to EnvAuth()).
        on_token -- optional callback(secondary_key) fired when a refresh token
                    is minted/rotated, so the caller can capture it (the lib
                    never writes it anywhere)."""
        creds = (auth or EnvAuth()).get()
        session = Session(creds, on_token=on_token).login()
        return cls(session)

    # -- session passthrough ----------------------------------------------
    @property
    def cloud(self):
        """Live protocol object (advanced use / parity with old scripts)."""
        return self._session.cloud

    @property
    def secondary_key(self):
        """Current in-memory refresh token (capture to reuse without a file)."""
        return self._session.secondary_key

    @property
    def region(self):
        return self._session.region

    # -- device selection --------------------------------------------------
    def devices(self):
        """All device records bound to the account."""
        devs = self.cloud.get_devices() or {}
        return devs.get("page", {}).get("records", []) or []

    def use_primary_device(self):
        """Select the first device, set _did, and load its info (sets _model).
        Returns the device record."""
        recs = self.devices()
        if not recs:
            raise DreameError("no devices on this account")
        dev = recs[0]
        self.cloud._did = str(dev.get("did"))
        self.cloud.get_device_info()   # populates protocol _model
        self._device = dev
        return dev

    @property
    def device(self):
        if self._device is None:
            self.use_primary_device()
        return self._device

    @property
    def did(self):
        return self.device.get("did")

    def _ensure(self):
        """Select the primary device (sets _did/_model) if not done yet."""
        if self._device is None:
            self.use_primary_device()

    # -- reads (auto-select the primary device) ----------------------------
    def device_info(self):
        """Live-ish device state (latestStatus, battery, online, ver, ...)."""
        self._ensure()
        return self.cloud.get_device_info()

    def live_state(self):
        """Normalized state dict (activity/label/battery/online) -- pure
        interpretation of cloud data, never commands the robot.

        device_info()'s `battery` is null while docked/charge-complete, so when
        it's missing we fall back to the canonical battery property (3.1)."""
        from .state import parse_state
        st = parse_state(self.device_info())
        if st.get("battery") is None:
            bat = self._battery_from_props()
            if bat is not None:
                st["battery"] = bat
        return st

    def _battery_from_props(self):
        """Battery level from the cloud-cached property 3.1 (siid 3 / piid 1),
        or None. Used when device_info reports a null battery."""
        try:
            rows = self.properties("3.1")
        except Exception:
            return None
        if not isinstance(rows, list):
            return None
        for r in rows:
            if r.get("key") == "3.1":
                try:
                    return int(r.get("value"))
                except (TypeError, ValueError):
                    return None
        return None

    def events(self, key, limit=50, time_start=1):
        """Event history for `key` ('siid.eiid', e.g. '4.1' clean logs)."""
        self._ensure()
        return self.cloud.get_device_event(key, limit=limit, time_start=time_start) or []

    def property_history(self, key, limit=50, time_start=1):
        """Property history for `key` ('siid.piid', e.g. '6.3' objectName)."""
        self._ensure()
        return self.cloud.get_device_property(key, limit=limit, time_start=time_start) or []

    def properties(self, keys):
        """Cloud-cached current property values (iotstatus/props). `keys` is a
        'siid.piid' string or comma-separated list. Does NOT ping the robot."""
        self._ensure()
        return self.cloud.get_properties(keys)

    def file_url(self, object_name):
        """Signed OSS download URL for a map/route object (getDownloadUrl)."""
        self._ensure()
        return self.cloud.get_interim_file_url(object_name)

    # -- cleaning history --------------------------------------------------
    def cleaning_events(self, page_size=100):
        """All raw `4.1` clean-log events (paginated, oldest-first)."""
        self._ensure()
        from .cleaning import fetch_all_events
        return fetch_all_events(self, page_size=page_size)

    def cleaning_sessions(self, limit=0, known_ids=None, download=True, log=None):
        """Cleaning sessions as dicts (date/area/duration + decoded route).

        limit     -- 0 = all; else most recent N.
        known_ids -- session_ids to skip (incremental sync).
        download  -- fetch+decode each route .bin.
        log       -- optional callable(str) for progress."""
        self._ensure()
        from .cleaning import fetch_sessions
        return fetch_sessions(self, limit=limit, known_ids=known_ids,
                              download=download, log=log)

    def sync_cleaning(self, existing=None, limit=0, download=True, log=None):
        """Self-healing merge -> ({session_id: session}, new_count).

        New sessions download their route; cached ones keep theirs but refresh
        event metadata (kind, pet, ...) so model additions backfill on next run.
        `existing` is a {session_id: session} dict (e.g. from a prior routes.json)."""
        self._ensure()
        from .cleaning import sync_sessions
        return sync_sessions(self, existing=existing, limit=limit,
                             download=download, log=log)


def login(auth=None, on_token=None):
    """Module-level convenience: dreamehome.login() -> Client."""
    return Client.login(auth=auth, on_token=on_token)
