"""Model 000003h5i8. No credentials, real transports or household data."""

import unittest
from types import SimpleNamespace
from custom_components.nova_l6_live.l6 import parse
from custom_components.nova_l6_live.extras import Observations, PULSES
from custom_components.nova_l6_live.supplies import percent, accept_map


class ProfileTest(unittest.TestCase):
    def test_schedule_codes(self):
        for v in "0123":
            self.assertEqual(parse(136, v), {"empty_frequency": v})
        for v in [True, 1, None, "4", "-1", "00"]:
            self.assertEqual(parse(136,v), {})

    def test_flags_independent(self):
        for dp, key in [(139,"y_signal"),(141,"mop_only"),(142,"depth_signal"),(144,"custom_rooms")]:
            self.assertEqual(parse(dp,True),{key:"Ein"})
            self.assertEqual(parse(dp,False),{key:"Aus"})
            self.assertEqual(parse(dp,"true"),{})

    def test_remaining(self):
        for n, cap in [(119,540000),(120,1080000),(121,540000)]:
            self.assertEqual(percent(n,cap),100)
            self.assertEqual(percent(n,cap//4),25)
            self.assertEqual(percent(n,0),0)
            for bad in [None,True,cap+1,-1,0.5]:
                self.assertIsNone(percent(n,bad))

    def test_separate_resets(self):
        obs=Observations()
        obs.add(121,540000,"")
        seq=obs.sequence
        obs.add(119,540000,"")
        self.assertIsNone(obs.feedback("Reset Filter",seq))
        self.assertIsNotNone(obs.feedback("Reset Seitenbürste",seq))
        obs.add(120,1080001,"")
        self.assertNotIn("120",obs.counters)

    def test_request_allowlist(self):
        self.assertEqual({v[1] for v in PULSES.values() if v[0]==125},{"map","path","both"})
        self.assertEqual({v[1] for v in PULSES.values() if v[0]==115},{"gettime","resetfilter","resetmainbrush","resetsidebrush"})

    def test_corrupt_map_keeps_prior_result(self):
        stream=SimpleNamespace(lan_map="old")
        for raw in [None, False, '{}','{'*300,'{"infoType":20004,"data":{"lz4_len":42}}'+' '*128]:
            accept_map(stream,raw)
            self.assertEqual(stream.lan_map,"old")
