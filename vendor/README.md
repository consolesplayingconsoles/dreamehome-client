# Vendored: dreame-mower DreameHome cloud protocol

Copied from **[bhuebschen/dreame-mower](https://github.com/bhuebschen/dreame-mower)**
(MIT — see `LICENSE.dreame-mower`), from `custom_components/dreame_mower/dreame/`.

Only the pieces needed for DreameHome cloud login + device listing:

- `dreame/protocol.py` — contains `DreameMowerDreameHomeCloudProtocol`
- `dreame/const.py` — `DREAME_STRINGS` / `MOVA_STRINGS` (the endpoint/field tables)
- `dreame/types.py` — enums/dataclasses that `const.py` imports (stdlib only)
- `dreame/exceptions.py`
- `dreame/__init__.py` — **empty on purpose**; the upstream one imports heavy
  device/map modules (numpy, pillow, ...) we don't use.

Vendored unmodified for a self-contained, offline backup. To update, re-copy
from upstream.
