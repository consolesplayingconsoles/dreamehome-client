# dreamehome

A small, UI-agnostic Python client for the **DreameHome cloud** — for Dreame
vacuums that live only in the Dreame Home app (not Mi Home), expose no local
miio token, and are too new for the existing Home Assistant integration.

Proven against a **Dreame L40** (`dreame.vacuum.r2492j`): logs in, lists the
device, reads live state, and pulls full cleaning-route history. **Read-only —
it never sends commands to the robot.**

## Why this exists

| Path | Result for the L40 |
|------|--------------------|
| `Tasshack/dreame-vacuum` (HA), *with map* | **Mi cloud only** (`account.xiaomi.com`). The L40 isn't in Mi Home. |
| `Tasshack/dreame-vacuum`, *without map* | Needs a 32-char **local token** — DreameHome disables the local API. |
| Add to Mi Home | One app at a time; re-pairing wipes the DreameHome map, and `r2492` > the integration's `~r2355` ceiling. |
| **DreameHome cloud** | ✅ Works — account login, no token. |

The protocol is implemented natively in `dreamehome/protocol.py`, recovered by
reverse-engineering the Dreame Home Android app. The trail was first blazed by
[`bhuebschen/dreame-mower`](https://github.com/bhuebschen/dreame-mower) (MIT) —
we no longer ship its code, but we owe it the head start (see `NOTICE`).

## Install

```sh
python3 -m venv .venv
./.venv/bin/pip install -e .          # or: pip install -r requirements.txt
```

## Auth

Credentials live in the environment, **never written to disk.** The lockout-safe
path is refresh-token reuse:

```sh
# 1) mint a refresh token once (rate-limited password path)
export DREAME_REGION=us DREAME_USER=you@example.com DREAME_PASS=...
dreame-probe                          # prints an `export DREAME_SECONDARY_KEY=...` line

# 2) thereafter, reuse it — free refresh grant, no password attempt
export DREAME_REGION=us DREAME_SECONDARY_KEY=<token>
```

## Use

As a library:

```python
import dreamehome

client = dreamehome.login()                 # EnvAuth by default
print(client.live_state())                  # activity / battery / online
sessions = client.cleaning_sessions(limit=5) # recent cleans + decoded routes
```

CLI (installed console scripts, or `python routes.py` / `python probe.py`):

```sh
dreame-probe                 # human-readable live state   (READ-ONLY)
dreame-probe --json          # one JSON object
dreame-routes                # export all cleaning routes -> routes.json
dreame-routes --limit 10     # most recent N
dreame-routes --no-download  # metadata only, skip the map .bin downloads
```

## Layout

```
dreamehome/            the library
  client.py            Client: login(), devices, live_state, events, cleaning_sessions
  auth.py              EnvAuth / StaticAuth / CallbackAuth (pluggable credentials)
  session.py           in-memory session + keep-alive (no disk)
  cleaning.py          event pagination + .bin download/decode -> session dicts
  decode.py            decode_bin + parse_track (route geometry)
  state.py             latestStatus -> activity/label
  commands.py          dreame-routes / dreame-probe entry points
  protocol.py          native DreameHome cloud protocol (login + REST reads)
routes.py, probe.py    thin launchers over dreamehome.commands
tests/                 pure unit tests (auth, decode) -- no network
re/                    archived forensic scripts from the cloud RE (see re/README.md)
NOTES.md               research trail
```

## Credits

- [`bhuebschen/dreame-mower`](https://github.com/bhuebschen/dreame-mower) — the reference that first mapped the DreameHome cloud (MIT). We reimplemented our own lean read-only protocol, but the head start was real and gladly credited — see `NOTICE`.
- [`Tasshack/dreame-vacuum`](https://github.com/Tasshack/dreame-vacuum) — the Mi-cloud HA integration (what doesn't work here, and why).

## Disclaimer

This is an independent, unofficial project. It is not affiliated with, authorized by, endorsed by, or officially connected to Dreame Technology or any of its subsidiaries. "Dreame" and related names and marks belong to their respective owners, used here only to describe what this client talks to.

The client implements the DreameHome cloud protocol recovered by reverse-engineering the Android app, for interoperability and personal use with a device you own. It talks to an undocumented API that can change or stop working at any time, and using it may be contrary to the service's terms. Use it at your own risk.

Provided "as is", without warranty of any kind. The authors accept no liability for any loss, damage, account lockout, data loss, or other consequence arising from its use. You are responsible for complying with the applicable terms of service and the laws in your jurisdiction.
