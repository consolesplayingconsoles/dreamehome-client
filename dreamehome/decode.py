"""Decode a DreameHome cleaning-map `.bin` into a route track.

A session's map file (the OSS object named by CleanMap property 6.3
`objectName`) is: urlsafe-base64 -> zlib -> a 27-byte binary header + a pixel
grid + a JSON blob. We keep the header (charger/origin/grid geometry) and the
JSON `tr` "track" string (the robot's path), and discard the pixel grid.

Coordinates are millimetres in the global map frame. Pure stdlib, 3.6+.
"""
import base64
import json
import zlib

HEADER_SIZE = 27


def _ri(data, off):
    """Read a signed little-endian int16 at offset `off`."""
    return int.from_bytes(data[off:off + 2], "little", signed=True)


def decode_bin(raw_bytes):
    """urlsafe-b64 + zlib decode -> (header_dict, data_json, pixel_bytes).

    Returns None on any decode failure (corrupt / not a map file)."""
    try:
        decoded = base64.urlsafe_b64decode(raw_bytes)
    except Exception:
        return None
    try:
        raw = zlib.decompress(decoded)
    except Exception:
        return None
    if len(raw) < HEADER_SIZE:
        return None

    width = _ri(raw, 19)
    height = _ri(raw, 21)
    header = {
        "map_id": int.from_bytes(raw[0:2], "little", signed=False),
        "frame_id": int.from_bytes(raw[2:4], "little", signed=False),
        "frame_type": raw[4],
        "robot_x": _ri(raw, 5),
        "robot_y": _ri(raw, 7),
        "robot_angle": _ri(raw, 9),
        "charger_x": _ri(raw, 11),
        "charger_y": _ri(raw, 13),
        "charger_angle": _ri(raw, 15),
        "grid_size": _ri(raw, 17),   # mm per grid cell
        "width": width,
        "height": height,
        "left": _ri(raw, 23),        # map origin x in mm
        "top": _ri(raw, 25),         # map origin y in mm
    }

    image_end = HEADER_SIZE + width * height
    pixel_bytes = raw[HEADER_SIZE:image_end]

    data_json = {}
    try:
        data_json = json.loads(raw[image_end:].decode("utf-8"))
    except Exception:
        pass

    return header, data_json, pixel_bytes


def parse_track(tr_string):
    """Parse the `tr` path string into a flat list of {x, y} dicts (mm).

    Format: M<x>,<y> = absolute move (segment start); L<dx>,<dy> = relative
    line (offset from the previous point)."""
    if not tr_string:
        return []

    points = []
    cx, cy = 0, 0
    i = 0
    s = tr_string
    while i < len(s):
        cmd = s[i]
        i += 1
        j = i
        while j < len(s) and s[j] not in "ML":
            j += 1
        token = s[i:j].strip()
        i = j
        if not token:
            continue
        parts = token.split(",")
        if len(parts) != 2:
            continue
        try:
            a, b = int(parts[0]), int(parts[1])
        except ValueError:
            continue
        if cmd == "M":
            cx, cy = a, b
        elif cmd == "L":
            cx += a
            cy += b
        points.append({"x": cx, "y": cy})

    return points
