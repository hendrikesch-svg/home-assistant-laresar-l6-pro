"""Regression tests for the native device view."""

import unittest
from io import BytesIO

from custom_components.nova_l6_live.presentation import (
    caption,
    completed,
    duration,
    overview,
    summary,
)
from custom_components.nova_l6_live.schedule import time_details, time_label
from PIL import Image


class ViewTests(unittest.TestCase):
    def test_schedule(self):
        plan = dict(
            kind="cleaning",
            period_raw=list(range(7)),
            active_raw=True,
            start="06:20:28",
            fan="quiet",
        )
        report = dict(entries=[plan], utc="sample")
        self.assertEqual(time_label(report), "Täglich · 06:20")
        self.assertEqual(
            time_details(report)["reinigungszeiten"][0]["start"], "06:20:28"
        )
        plan["active_raw"] = False
        self.assertEqual(time_label(report), "Aus · 06:20")
        report["entries"] = [
            dict(
                kind="quiet_window_candidate",
                active_raw=False,
                start="22:00:00",
                end="08:00:00",
                overnight=True,
            )
        ]
        self.assertEqual(time_label(report), "Ruhezeit aus")
        self.assertFalse(time_details(report)["ruhefenster"][0]["aktiv"])

    def test_no_invented_values(self):
        self.assertEqual(duration(None), "–")
        self.assertEqual(duration(0), "0 s")
        self.assertEqual(duration(125), "2 min 5 s")
        self.assertEqual(summary(dict(modus="totaling"))["fahrpunkte"], "Keine Spur")
        self.assertIn("Andere", caption("different_rooms"))
        self.assertEqual(summary(dict(abschluss="chargring"))["beendet_mit"], "Lädt")

    def test_preserve_legacy(self):
        self.assertEqual(completed(b"old", {}), b"old")
        self.assertIsNone(completed(None, {"ansicht": "reference"}))

    def test_frame(self):
        for height, mode in ((560, "different_rooms"), (785, "estimated_overlay")):
            buf = BytesIO()
            Image.new("RGB", (800, height), "orange").save(buf, "PNG")
            result = overview(
                buf.getvalue(),
                dict(flaeche_m2=2, sekunden=88, akku_prozent=94),
                "Gesamtreinigung",
                "01.02.2026 · 14:30",
                mode,
            )
            with Image.open(BytesIO(result)) as pic:
                self.assertEqual(pic.size, (800, height + 234))
                self.assertEqual(pic.getpixel((450, 112)), (255, 165, 0))
                self.assertEqual(pic.getpixel((450, 111 + height)), (255, 165, 0))
