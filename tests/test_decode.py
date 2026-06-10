"""Map .bin decode + track parsing -- pure, no network."""
import base64
import json
import struct
import zlib

from dreamehome import decode_bin, parse_track


def _make_bin(tr):
    """Build a minimal valid map blob: 27-byte header (no pixel grid) + JSON."""
    h = bytearray(27)
    struct.pack_into("<h", h, 11, 100)     # charger_x
    struct.pack_into("<h", h, 13, -50)     # charger_y
    struct.pack_into("<h", h, 17, 50)      # grid_size
    # width @19 / height @21 left at 0 -> image_end == HEADER_SIZE (no pixels)
    struct.pack_into("<h", h, 23, -2000)   # left (origin x)
    struct.pack_into("<h", h, 25, -8000)   # top  (origin y)
    body = bytes(h) + json.dumps({"tr": tr}).encode("utf-8")
    return base64.urlsafe_b64encode(zlib.compress(body))


def test_decode_roundtrip():
    result = decode_bin(_make_bin("M10,20L1,1L-2,0"))
    assert result is not None
    header, data_json, pixels = result
    assert header["charger_x"] == 100
    assert header["charger_y"] == -50
    assert header["grid_size"] == 50
    assert header["left"] == -2000
    assert header["top"] == -8000
    assert pixels == b""
    assert data_json["tr"].startswith("M10,20")


def test_decode_garbage_returns_none():
    assert decode_bin(b"definitely not a map") is None


def test_parse_track_absolute_and_relative():
    assert parse_track("M10,20L1,1L-2,0") == [
        {"x": 10, "y": 20}, {"x": 11, "y": 21}, {"x": 9, "y": 21}]


def test_parse_track_empty():
    assert parse_track("") == []
    assert parse_track(None) == []
