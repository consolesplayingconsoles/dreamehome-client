#!/usr/bin/env python3
"""
client.py -- DreameHome cloud client with token reuse.

Logs in ONCE with your password, caches the refresh token (.session.json in this
repo, gitignored), and reuses it on every later run. A refresh is an oauth refresh-token grant, NOT a password attempt -- so
repeated testing never spends one of your 5 login attempts. READ-ONLY: never
sends a command to the robot.

  ./.venv/bin/python client.py          # 1st run: asks password + caches token
                                         # later runs: silent refresh, no prompt
  ./.venv/bin/python client.py --show    # show the password while typing
  ./.venv/bin/python client.py --fresh   # ignore the cache, force a password login
"""
import sys
import os
import json
import getpass

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
from dreame.protocol import DreameMowerDreameHomeCloudProtocol as DreameHomeCloud

# Refresh-token cache: .session.json in this repo, but GITIGNORED. Kept with the
# project (vs a stray dotfile in $HOME) so it isn't forgotten or deleted by
# accident. chmod 600. Move to Keychain / in-memory when this goes to production.
SESSION = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".session.json")


def _save(username, country, secondary_key):
    with open(SESSION, "w") as f:
        json.dump({"username": username, "country": country, "secondary_key": secondary_key}, f)
    os.chmod(SESSION, 0o600)


def redact(obj):
    """Mask token/key/secret-like fields so output is safe to share."""
    secret = ("token", "key", "secret", "password", "ssecurity", "auth", "sign")
    if isinstance(obj, dict):
        return {k: ("***" if any(s in str(k).lower() for s in secret) else redact(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(x) for x in obj]
    return obj


def connect(show=False, fresh=False, prompt=True):
    """Return a logged-in cloud client. Reuses the cached refresh token when
    possible; prompts for a password only when there's no valid cached session.
    prompt=False (e.g. run headless by Pluto) returns None instead of prompting."""
    sess = None
    if not fresh and os.path.exists(SESSION):
        try:
            with open(SESSION) as f:
                sess = json.load(f)
        except Exception:
            sess = None

    # Reuse path: refresh-token grant -- not a password attempt, can't trip lockout.
    if sess and sess.get("secondary_key"):
        country = sess.get("country", "eu")
        cloud = DreameHomeCloud(username=sess["username"], password="", country=country, account_type="dreame")
        cloud._secondary_key = sess["secondary_key"]   # private attr -- the only session handle the lib exposes
        if cloud.login():
            _save(sess["username"], country, cloud._secondary_key or sess["secondary_key"])  # token may rotate
            print("[session reused -- no password, no login attempt]")
            return cloud
        print("[cached session expired -- one password login needed]")

    if not prompt:
        return None  # headless caller (Pluto): no session -> don't hang on input()

    # Fresh password login (the one attempt we try to spend only once).
    user = input("Dreame email/username: ").strip()
    pw = input("Dreame password (VISIBLE): ") if show else getpass.getpass("Dreame password: ")
    country = input("Region [eu]: ").strip() or "eu"
    cloud = DreameHomeCloud(username=user, password=pw, country=country, account_type="dreame")
    if not cloud.login():
        print("LOGIN FAILED (wrong creds, or try region: cn us ru sg i2)")
        sys.exit(1)
    _save(user, country, cloud._secondary_key)
    print("[logged in -- refresh token cached; future runs won't ask for your password]")
    return cloud


if __name__ == "__main__":
    cloud = connect(show="--show" in sys.argv, fresh="--fresh" in sys.argv)
    devices = cloud.get_devices()
    print(json.dumps(redact(devices), indent=2, default=str) if devices else "no devices returned")
