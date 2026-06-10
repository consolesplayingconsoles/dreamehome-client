# `re/` — forensic scratch (archive)

One-off scripts from the DreameHome cloud reverse-engineering investigation.
Kept for the record; **not maintained**. Most call the old top-level
`client.connect(...)`, which no longer exists — update the auth line before
re-running:

```python
# old:  import client; cloud = client.connect(...)
# new:  import dreamehome; cloud = dreamehome.client_from_cli().cloud
```

What each one established:

| script | finding |
|---|---|
| `probe_events.py`, `probe_events46.py` | which `siid.eiid` holds clean logs (`4.1`; `4.5`/`4.6` also exist) |
| `probe_prop6.py` | route/map data is **CleanMap SIID 6** properties (`6.3` objectName) |
| `probe_plugin.py` | the RN device-plugin bundle download endpoint (`dreame-product/upgrades/appplugin`) |
| `probe_region.py`, `probe_country.py` | region/migration detection (account moved EU → US) |
| `probe_live_map.py` | reading the live map via cloud-cached props (no robot contact) |
| `probe_oss_retention.py` | the real OSS lifecycle: **~180 days**, via `x-oss-expiration` |
| `smoke_login.py` | original login smoke test |
