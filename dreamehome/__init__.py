"""dreamehome -- a small, UI-agnostic client for the DreameHome cloud.

Reads device state, cleaning-event history, and cleaning-map route data for
Dreame vacuums (built for the L40 / dreame.vacuum.r2492j). Auth is pluggable
and in-memory only -- the library never reads or writes a session file.

Quickstart (refresh-token reuse, lockout-safe, no password attempt):
    export DREAME_REGION=us
    export DREAME_SECONDARY_KEY=<your refresh token>
    python -c "import dreamehome; c=dreamehome.login(); print(c.device_info())"

Mint a token once (rate-limited password path):
    export DREAME_REGION=us DREAME_USER=you@example.com DREAME_PASS=...
    python -c "import dreamehome; print(dreamehome.login().secondary_key)"

Depends only on `requests` (everything else is stdlib).
"""
from .errors import (
    DreameError,
    AuthError,
    RateLimitError,
    SessionExpired,
    NotAuthenticated,
)
from .auth import (
    AuthProvider,
    EnvAuth,
    StaticAuth,
    CallbackAuth,
    Credentials,
    make_credentials,
)
from .session import Session
from .client import Client, login
from .decode import decode_bin, parse_track
from .state import parse_state, STATE_MAP
from .cli import client_from_cli

__version__ = "0.1.0"

__all__ = [
    "Client", "login", "client_from_cli", "Session",
    "AuthProvider", "EnvAuth", "StaticAuth", "CallbackAuth",
    "Credentials", "make_credentials",
    "decode_bin", "parse_track", "parse_state", "STATE_MAP",
    "DreameError", "AuthError", "RateLimitError", "SessionExpired",
    "NotAuthenticated",
    "__version__",
]
