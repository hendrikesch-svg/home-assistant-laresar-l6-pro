"""Read-only map tests. No account, captured data or outgoing traffic."""

import json
import struct
import unittest
from unittest.mock import patch

from custom_components.nova_l6_live import cloud_maps as cloud
from custom_components.nova_l6_live.coverage import segments


def sample(key=23):
    # A tiny bitmap with an LZ4 literal run and a two-point uncompressed route.
    layout = (
        struct.pack(">BHB7H", 152, key, 0, 4, 3, 10, 10, 50, 0, 0)
        + b"\xc0"
        + bytes([4, 4, 4, 8] * 3)
    )
    path = struct.pack(">BHBBIHHhhhh", 0, key, 0, 1, 2, 0, 0, 0, 0, 10, 0)
    return layout, path


class TestMaps(unittest.TestCase):
    def test_jumps_and_missing(self):
        points = [(0, (0, 0)), (1, (20, 0)), (3, (40, 0)), (4, (990, 0))]
        self.assertEqual(list(segments(points)), [((0, 0), (20, 0))])

    def test_combined(self):
        picture, status = cloud.render(*sample())
        self.assertEqual(status, "layout_and_path")
        self.assertTrue(picture.startswith(b"\x89PNG"))

    def test_mismatch(self):
        layout, _ = sample()
        _, path = sample(24)
        self.assertEqual(cloud.render(layout, path)[1], "layout_only")
        self.assertEqual(cloud.render(layout, path)[0], cloud.render(layout)[0])

    def test_bad_layout(self):
        for bad in (b"", b"error" * 40, b"\x98" * 48):
            with self.assertRaises(cloud.MapIssue):
                cloud.render(bad)

    def test_download_policy(self):
        with patch.object(cloud.http.client, "HTTPSConnection") as ctor:
            for url in (
                "http://test.tuya.com",
                "https://127.0.0.1/",
                "https://tuya.com.example.org",
                "https://x@file.tuya.com",
                "https://file.tuya.com:8080/",
            ):
                with self.assertRaises(cloud.MapIssue):
                    cloud.get_bytes(url)
            ctor.assert_not_called()

    def test_redirect(self):
        with patch.object(cloud.http.client, "HTTPSConnection") as ctor:
            conn = ctor.return_value
            conn.getresponse.return_value.status = 302
            with self.assertRaises(cloud.MapIssue):
                cloud.get_bytes("https://file.tuya.com/test")
            self.assertEqual(conn.request.call_count, 1)
            conn.close.assert_called_once()

    def test_live_and_record(self):
        layout, path = sample()
        config = dict(region="eu", client_id="example", client_secret="dummy")
        urls = []

        def get(url, api_host=None, headers=None):
            urls.append(url)
            if api_host is None:
                self.assertIsNone(headers)
                return path if url.endswith("/path") else layout
            self.assertEqual(api_host, "openapi.tuyaeu.com")
            self.assertIn("sign", headers)
            if "/token?" in url:
                data = {"access_token": "sample"}
            elif "/list?" in url:
                data = {"datas": [dict(id=11, time=1700000000, file_name="secret")]}
            elif url.endswith("/realtime-map"):
                data = [
                    dict(map_type=i, map_url="https://file.tuya.com/" + k)
                    for i, k in enumerate(["layout", "path"])
                ]
            elif url.endswith("/download?id=11"):
                data = {"app_map": "https://file.tuya.com/history"}
            else:
                self.fail("Unexpected request")
            return json.dumps(dict(success=True, result=data)).encode()

        with patch.object(cloud, "get_bytes", side_effect=get):
            listing, image, status = cloud.fetch(config, "fixture", None, True)
            self.assertEqual(status, "layout_and_path")
            self.assertEqual(list(listing.values()), [11])
            self.assertNotIn("secret", str(listing))
            self.assertEqual(cloud.fetch(config, "fixture", 11, False)[2], "layout")
        self.assertFalse(any("dummy" in url for url in urls))

    def test_expired_catalog_stops_immediately(self):
        for code in (1106, 28841002, 28841101):
            with patch.object(
                cloud,
                "get_bytes",
                return_value=json.dumps({"success": False, "code": code}).encode(),
            ) as net:
                config = dict(region="eu", client_id="test", client_secret="example")
                self.assertEqual(
                    cloud.fetch(config, "test", None, True),
                    (None, None, "api_" + str(code)),
                )
                self.assertEqual(net.call_count, 1)

    def test_api_error_redaction(self):
        with patch.object(
            cloud,
            "get_bytes",
            return_value=b'{"success":false,"code":1106,"msg":"private"}',
        ):
            result = cloud.fetch(
                dict(region="we", client_id="fake", client_secret="fake"),
                "fixture",
                None,
                False,
            )
            self.assertEqual(result, (None, None, "api_1106"))

    def test_unique_and_ambiguous_names(self):
        from unittest.mock import Mock

        from custom_components.nova_l6_live.mapping import file_tag

        api = Mock()
        key = "example_record_1234.txt"
        tag = file_tag("/tmp/" + key)
        one = dict(id=14, time=1730000000000, extend=key)
        api.request.return_value = {"result": {"datas": [one]}}
        result = cloud.records(api, "/example", (tag,))
        self.assertTrue(next(iter(result)).startswith("Dateitreffer"))
        self.assertNotIn(key, str(result))
        self.assertEqual(list(result.values()), [14])
        self.assertNotIn(
            "Dateitreffer", str(cloud.records(api, "/example", (tag, tag)))
        )
        api.request.return_value = {"result": {"datas": [one, dict(one, id=23)]}}
        self.assertNotIn("Dateitreffer", str(cloud.records(api, "/example", (tag,))))
        self.assertNotIn("Dateitreffer", str(cloud.records(api, "/example")))

    def test_history_path(self):
        config = dict(region="eu", client_id="test", client_secret="test")
        for same in (True, False):

            def get(url, api_host=None, headers=None):
                if api_host is None:
                    self.assertIsNone(headers)
                    return (
                        sample()[0]
                        if url.endswith("/map")
                        else sample(23 if same else 27)[1]
                    )
                data = (
                    {"access_token": "fake"}
                    if "/token?" in url
                    else {
                        "app_map": "https://file.tuya.com/map",
                        "robot_map": "https://file.tuya.com/path",
                    }
                )
                return json.dumps({"success": True, "result": data}).encode()

            with patch.object(cloud, "get_bytes", side_effect=get):
                self.assertEqual(
                    cloud.fetch(config, "test", 11, False)[2],
                    "layout_and_path" if same else "layout_only",
                )
