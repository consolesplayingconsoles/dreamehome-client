# Research notes

How we got to a working DreameHome cloud read, for future reference.

## The device

- Dreame L40, miio model `dreame.vacuum.r2492j` (a 2024 model).
- Lives in the **Dreame Home** app only (not Mi Home).

## Why the usual paths fail

- The maintained HA integration `Tasshack/dreame-vacuum` only does **Mi cloud**
  (`DreameVacuumCloudProtocol` → `account.xiaomi.com`, UA `xiaomi.smarthome`) or a
  **local token**. Its config flow exposes only `mi` and `local` account types.
- Newer Dreames moved off the Xiaomi/miio ecosystem onto Dreame's own cloud
  (Alibaba-hosted, `*.iot.dreame.tech`). Dreamehome **disables the local API**, so
  there's no 32-char local token to extract.
- `r2492` is also newer than the integration's supported-model ceiling (`~r2355`),
  so even being in Mi Home wouldn't have helped.

## The working path: DreameHome cloud

- Base: `https://<region>.iot.dreame.tech:13267` (region `eu` for Europe).
- Login: `POST /dreame-auth/oauth/token`, oauth-style; password sent as
  `md5(password + salt)`.
- The request carries the **app's** OAuth client secret as HTTP Basic auth
  (`dreame_appv1:...`). This is baked into the app, identical for everyone —
  **not** a personal credential.
- Device list: `GET /dreame-user-iot/iotuserbind/device/listV2` → `data.page.records`.
- Real-time push: MQTT at the per-device `bindDomain` (`*.mt.eu.iot.dreame.tech`).
- All implemented in `bhuebschen/dreame-mower`'s `DreameMowerDreameHomeCloudProtocol`.
  Its endpoint/field names are an obfuscated zlib+base64 table (`DREAME_STRINGS`
  in `const.py`) decoded at login.

## Importing the vendored protocol

`protocol.py` needs only `.exceptions` and `.const` from its package, but the
upstream `__init__.py` imports heavy `device`/`map` modules (numpy, pillow, ...).
We vendor an **empty** `__init__.py` so `from dreame.protocol import ...` stays
light. Runtime deps: `requests`, `pycryptodome`, `paho-mqtt`, `python-miio`.

## Next

- `get_properties` for live status (activity, battery, fan, error).
- Map decode for pose (x, y, angle) — the harder, still-open piece.
- Feed the bridge's `CloudSource` in the CPC project (vacuum motion → chat events).
