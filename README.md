# dreamehome-client

A working Python path to read a **Dreamehome-cloud-locked Dreame vacuum** — the
case where the robot lives only in the Dreame Home app (not Mi Home), exposes no
local miio token, and is too new for the existing Home Assistant integration.

Proven against a **Dreame L40** (`dreame.vacuum.r2492j`): login succeeds and the
device lists. Read-only — this never sends commands to the robot.

## Why this exists

Getting data off a modern Dreame vacuum is harder than it should be:

| Path | Result for the L40 |
|------|--------------------|
| `Tasshack/dreame-vacuum` (HA), *with map* | **Mi cloud only** — logs into `account.xiaomi.com`. The L40 isn't in Mi Home. |
| `Tasshack/dreame-vacuum`, *without map* | Needs a 32-char **local token** — Dreamehome disables the local API. |
| Add to Mi Home | One app at a time; re-pairing wipes the Dreamehome map. And `r2492` is newer than the integration's `~r2355` model ceiling anyway. |
| **Dreamehome cloud** | ✅ Works. `eu.iot.dreame.tech`, account login, no token. |

So the only viable route is the **Dreamehome cloud API**. Its auth + device
protocol is implemented (cleanly, MIT) in
[`bhuebschen/dreame-mower`](https://github.com/bhuebschen/dreame-mower)'s
`DreameMowerDreameHomeCloudProtocol` — which we vendor (`vendor/`) and drive here.

## Setup

```sh
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
```

## Run

```sh
./.venv/bin/python smoke_login.py          # prompts for creds (hidden password)
./.venv/bin/python smoke_login.py --show    # visible password
```

Enter your Dreame Home account email + password, region `eu`. On success it
prints your device list with token/key fields masked. **Credentials are typed
interactively and never stored — never commit credentials.**

## Layout

```
smoke_login.py     the test (ours): login + list devices, read-only, output masked
requirements.txt   deps: requests, pycryptodome, paho-mqtt, python-miio
vendor/dreame/     dreame-mower protocol (MIT) — see vendor/README.md
NOTES.md           research trail: endpoints, auth, why DreameHome, next steps
```

## Status & next steps

- [x] DreameHome cloud login (account creds, region `eu`)
- [x] Device list
- [ ] Live properties (activity / battery) via `get_properties`
- [ ] Decode the map for pose / position (the hard, still-open piece)
- [ ] Wire into the CPC bridge `CloudSource` (vacuum motion → chat events)

## Credits

- [`bhuebschen/dreame-mower`](https://github.com/bhuebschen/dreame-mower) — the DreameHome cloud protocol (MIT). Vendored under `vendor/`.
- [`sandraschi/dreame-mcp`](https://github.com/sandraschi/dreame-mcp) — reference for driving the cloud protocol.
- [`Tasshack/dreame-vacuum`](https://github.com/Tasshack/dreame-vacuum) — the Mi-cloud HA integration (what doesn't work here, and why).
