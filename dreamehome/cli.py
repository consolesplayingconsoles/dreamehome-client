"""CLI auth helper -- bridges the UI-agnostic lib to terminal usage.

Tries env first (DREAME_REGION + DREAME_SECONDARY_KEY for free refresh-token
reuse, or + DREAME_USER/DREAME_PASS for a fresh login). Falls back to an
interactive prompt when attached to a TTY. Nothing is written to disk; after a
fresh password login it prints the one export line you need to reuse the
session WITHOUT another (rate-limited) password attempt.
"""
import sys

from .client import Client
from .auth import EnvAuth, StaticAuth
from .errors import AuthError


def client_from_cli(prompt=True, show=False):
    """Return a logged-in Client, or None if no creds and no TTY to ask."""
    # 1) environment (refresh-token reuse or user/pass)
    try:
        return Client.login(auth=EnvAuth())
    except AuthError:
        pass

    if not prompt or not sys.stdin.isatty():
        return None

    # 2) interactive
    region = input("Region [eu]: ").strip() or "eu"
    user = input("Dreame email/username: ").strip()
    if show:
        pw = input("Dreame password (VISIBLE): ")
    else:
        import getpass
        pw = getpass.getpass("Dreame password: ")

    try:
        client = Client.login(auth=StaticAuth(region=region, username=user, password=pw))
    except AuthError as exc:
        print("LOGIN FAILED: %s" % exc)
        return None

    key = client.secondary_key
    if key:
        print("[logged in] reuse this session without another password login:")
        print("  export DREAME_REGION=%s DREAME_SECONDARY_KEY=%s" % (region, key))
    return client
