"""Small artificial L6 maps for repeatable offline verification."""

import base64
import io
import json
import struct
import tarfile
import unittest

from custom_components.nova_l6_live import native
from custom_components.nova_l6_live.cloud_maps import native_image


def literal(data):
    q, r = divmod(len(data) - 15, 255)
    return bytes([240]) + bytes([255]) * q + bytes([r]) + data


def make_files(key=77):
    w = 40
    grid = bytearray([255] * w * w)
    for y in range(12, 28):
        for x in range(12, 28):
            grid[y * w + x] = 1 if x < 20 else 2
    labels = [dict(id=1, name="Room1"), dict(id=2, name="Room2")]
    meta = dict(autoAreaValue=labels, value=[], mapId=key)
    frame = (
        bytes(20)
        + struct.pack("<II", 77, 0)
        + struct.pack("<IIfffI", w, w, 0.05, -1, -1, w * w)
        + grid
        + bytes(1)
    )
    compressed = literal(frame)
    parts = {
        "AreaSetting": json.dumps(meta).encode(),
        "segMapFram": struct.pack("<III", 0, len(compressed) + 4, len(frame))
        + compressed,
        "Charger": bytes(1) + struct.pack("<dd", -0.25, 0),
        "PathAndPos": bytes(24) + struct.pack("<Iiiii", 2, -100, 0, 50, 0) + bytes(33),
    }
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        for name, value in parts.items():
            entry = tarfile.TarInfo("./" + name)
            entry.size = len(value)
            tar.addfile(entry, io.BytesIO(value))
    packed = literal(grid)
    record = dict(
        width=w,
        height=w,
        x_min=-1,
        y_min=-1,
        resolution=0.05,
        mapID=77,
        map=base64.b64encode(packed).decode(),
        lz4_len=len(packed),
        chargeHandlePos=[-250, 0],
        autoAreaValue=labels,
        area=[],
    )
    return out.getvalue(), json.dumps(dict(infoType=20004, data=record)).encode()


class NativeTest(unittest.TestCase):
    def test_two_files(self):
        a, b = make_files()
        data, points = native.decode(a, b)
        self.assertEqual(native.decode(b, a), (data, points))
        self.assertEqual(data["grid"], native.decode(b)[0]["grid"])
        self.assertEqual(points, [(0, (-100, 0)), (1, (50, 0))])
        self.assertEqual(native_image(a, b, True)[1], "l6_path")
        self.assertEqual(native_image(b, None, False)[1], "l6_map")

    def test_bad_pair(self):
        a, b = make_files()
        obj = json.loads(b)
        obj["data"]["mapID"] = 89
        self.assertEqual(native.decode(a, json.dumps(obj).encode()), native.decode(a))
        obj["data"]["mapID"] = 77
        obj["data"]["x_min"] = -10
        self.assertEqual(native.decode(a, json.dumps(obj).encode()), native.decode(a))

    def test_internal_id(self):
        a, b = make_files(32)
        with self.assertRaises(ValueError):
            native.decode(a, b)

    def test_bounded_block(self):
        self.assertEqual(native.unpack(bytes([18, 65, 1, 0]), 7), b"A" * 7)
        for data, n in [
            (bytes([18, 65, 1, 0]), 6),
            (bytes([18, 65, 0, 0]), 7),
            (literal(bytes(34)), 33),
            (b"", 5000000),
        ]:
            with self.assertRaises(ValueError):
                native.unpack(data, n)
