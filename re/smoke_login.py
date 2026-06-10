#!/usr/bin/env python3
"""
smoke_login.py -- prove DreameHome cloud access for a cloud-locked Dreame vacuum.

Logs into the Dreamehome cloud (eu.iot.dreame.tech) with your Dreame account and
lists your devices. The minimal "does the door open?" test -- READ-ONLY, never
sends a command to the robot. Credentials are typed interactively and never
stored; token/key fields in the output are masked.

Setup:
    python3 -m venv .venv
    ./.venv/bin/pip install -r requirements.txt
Run:
    ./.venv/bin/python smoke_login.py          # hidden password
    ./.venv/bin/python smoke_login.py --show    # visible (if you keep mistyping)
"""
import sys
import os
import json
import getpass

# Vendored dreame-mower protocol (see vendor/README.md). Its __init__ is empty
# here, so importing dreame.protocol skips the heavy upstream package init.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
from dreame.protocol import DreameMowerDreameHomeCloudProtocol as DreameHomeCloud


def _redact(obj):
    """Mask token/key/secret-like fields so the output is safe to share."""
    SECRET = ("token", "key", "secret", "password", "ssecurity", "auth", "sign")
    if isinstance(obj, dict):
        return {k: ("***" if any(s in str(k).lower() for s in SECRET) else _redact(v))
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [_redact(x) for x in obj]
    return obj


def main():
    show = "--show" in sys.argv
    print("=== Dreamehome cloud smoke test ===")
    user = input("Dreame email/username: ").strip()
    pw = input("Dreame password (VISIBLE): ") if show else getpass.getpass("Dreame password: ")
    country = input("Region [eu]: ").strip() or "eu"

    # The account locks after 5 failed attempts -- confirm before spending one.
    print("\n  user:   [%s]" % user)
    if show:
        print("  pass:   [%s]" % pw)
    print("  region: [%s]" % country)
    try:
        input("\nEnter to log in  (Ctrl+C to abort) ... ")
    except KeyboardInterrupt:
        print("\naborted.")
        return

    print("\nLogging in (region=%s) ..." % country)
    cloud = DreameHomeCloud(username=user, password=pw, country=country, account_type="dreame")
    if not cloud.login():
        print("LOGIN: FAILED  (wrong creds, or try a region: cn us ru sg i2)")
        sys.exit(1)
    print("LOGIN: OK\n")

    devices = cloud.get_devices()
    if not devices:
        print("logged in, but no devices returned.")
        sys.exit(1)
    print("Devices (secrets masked -- safe to paste):\n")
    print(json.dumps(_redact(devices), indent=2, default=str))


if __name__ == "__main__":
    main()
