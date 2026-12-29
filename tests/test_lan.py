"""Offline checks for independent LAN setup. Synthetic data only."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch, call

from homeassistant.exceptions import ConfigEntryAuthFailed

from custom_components.nova_l6_live import async_setup_entry
from custom_components.nova_l6_live.config_flow import Flow, probe
from custom_components.nova_l6_live.model import configured, matches
from custom_components.nova_l6_live.stream import Stream, InvalidReply


CREDENTIALS = dict(device_id="example", host="192.168.10.30", local_key="X"*16)
ROBOT = configured(CREDENTIALS)
STATUS = {"101": True, "102": False, "105": "fullcharge", "106": 97,
          "122": 0, "139": False}
CLIENT = "custom_components.nova_l6_live.stream.tinytuya.Device"


class LAN(unittest.TestCase):
    def test_credentials(self):
        self.assertNotIn(CREDENTIALS["local_key"], repr(ROBOT))
        for bad in ({"local_key": "x"}, {"device_id": ""}, {"host": "127.0.0.1"},
                    {"host": "example.invalid"}, {"host": "8.8.8.8"}, {"host": "::1"}):
            self.assertIsNone(configured({**CREDENTIALS, **bad}))

    def test_invalid_profiles(self):
        for bad in ({"106": 101}, {"122": False}, {"105": "unknown"}, {"139": 0}):
            self.assertFalse(matches({"dps": {**STATUS, **bad}}, ROBOT.id))
        self.assertFalse(matches({"devId": "other", "dps": STATUS}, ROBOT.id))

    def test_probe_only_reads(self):
        with patch(CLIENT) as cls:
            client = cls.return_value
            client.status.return_value = {"dps": STATUS}
            self.assertTrue(probe(ROBOT))
            self.assertEqual(client.method_calls, [call.status(), call.close()])

    def test_bad_reply_disconnects(self):
        with patch(CLIENT) as cls:
            cls.return_value.status.return_value = {"dps": {"105": "idle"}}
            cls.return_value.socket = None
            stream = Stream()
            with self.assertRaises(InvalidReply):
                stream.read(ROBOT, ROBOT.host, True)
            self.assertIsNone(stream.client)
            self.assertEqual(stream.records, {})

    def test_no_cloud_mode(self):
        with patch(CLIENT) as cls:
            cls.return_value.status.return_value = {"dps": STATUS}
            data, _, _ = Stream().read(ROBOT, ROBOT.host, False)
            self.assertEqual(data["battery"], 97)
            self.assertEqual(data["operating"], "Voll geladen")
            self.assertEqual(data["fault"], 0)
            self.assertNotIn("mode", data)


class Setup(unittest.IsolatedAsyncioTestCase):
    async def test_old_entry_requests_credentials(self):
        with self.assertRaises(ConfigEntryAuthFailed):
            await async_setup_entry(None, SimpleNamespace(data={"lan": True}))

    async def test_reauth_preserves_entry(self):
        flow = Flow()
        flow.hass = SimpleNamespace(config=SimpleNamespace(components=set()))
        entry = SimpleNamespace(data={"lan": True, "cloud_maps": {"target": "example"}},
                                options={"listen": True, "restore_control": True})
        with patch.object(Flow, "_verify", AsyncMock(return_value=True)), patch.object(
            Flow, "async_update_reload_and_abort"
        ) as update:
            await flow._lan("reauth_confirm", {**CREDENTIALS, "confirm_profile": True}, entry)
            update.assert_called_once_with(
                entry, data={**entry.data, **CREDENTIALS},
                options={"listen": True, "restore_control": False}
            )

    async def test_reject_other_device_before_probe(self):
        flow = Flow()
        entry = SimpleNamespace(data={"device_id": "previous"})
        with patch.object(Flow, "async_show_form", Mock()) as show:
            await flow._lan("lan", {**CREDENTIALS, "confirm_profile": True}, entry)
            self.assertEqual(show.call_args.kwargs["errors"]["base"], "different_device")

    async def test_new_entry_checks_lan_only(self):
        flow = Flow()
        flow.hass = SimpleNamespace(
            config=SimpleNamespace(components=set()),
            async_add_executor_job=AsyncMock(return_value=True),
        )
        with patch.object(Flow, "_async_current_entries", return_value=[]), patch.object(
            Flow, "async_create_entry"
        ) as create:
            await flow.async_step_user({**CREDENTIALS, "confirm_profile": True})
            flow.hass.async_add_executor_job.assert_awaited_once_with(probe, ROBOT)
            create.assert_called_once_with(title="NOVA L6 Pro Live", data={**CREDENTIALS, "lan": True})

    async def test_no_secret_default(self):
        flow = Flow()
        with patch.object(Flow, "async_show_form", Mock()) as show:
            await flow._lan("lan", None, SimpleNamespace(data=CREDENTIALS))
            schema = show.call_args.kwargs["data_schema"].schema
            self.assertEqual(schema["local_key"].config["type"], "password")
            self.assertNotIn(ROBOT.local_key, str(schema))


class StatusFrames(unittest.TestCase):
    def test_interleaved_status_and_path(self):
        stream = Stream()
        client = Mock()
        client.status.return_value = {"dps": {"123": "synthetic"}}
        client.receive.side_effect = [
            None, {"dps": {"105": "totaling"}},
            {"dps": {**STATUS, "105": "pause", "102": True}}
        ]
        with patch("custom_components.nova_l6_live.stream.select.select",
                   return_value=([1], [], [])), patch.object(stream, "merge") as merge:
            stream._status(client, ROBOT.id, True)
            self.assertEqual([x.args[0].get("105") for x in merge.call_args_list],
                             [None, "totaling", "pause"])
        client.status.assert_called_once()
        client.set_value.assert_not_called()
        self.assertEqual(list(stream.partial_fields), [[123], [105]])

    def test_partial_alone_cannot_unlock_control(self):
        stream = Stream()
        client = Mock()
        client.status.return_value = {"dps": {"105": "totaling", "122": 0}}
        with patch("custom_components.nova_l6_live.stream.select.select",
                   return_value=([], [], [])), self.assertRaises(InvalidReply):
            stream._status(client, ROBOT.id, True)
        self.assertFalse(stream.records)
        client.set_value.assert_not_called()

    def test_reject_wrong_sender_and_invalid_full_status(self):
        for bad in ({"devId": "another", "dps": {"123": "test"}},
                    {"dps": {**STATUS, "106": -1}}):
            client = Mock()
            client.status.return_value = bad
            with self.assertRaises(InvalidReply):
                Stream()._status(client, ROBOT.id, True)
            client.receive.assert_not_called()

    def test_partial_before_full_preserves_telemetry(self):
        stream = Stream()
        client = Mock()
        client.status.return_value = {"dps": {"107": 120}}
        client.receive.return_value = {"dps": {**STATUS, "105": "totaling"}}
        with patch("custom_components.nova_l6_live.stream.select.select",
                   return_value=([1], [], [])):
            stream._status(client, ROBOT.id, True)
        self.assertEqual(stream.records[107][2]["run_time"], 120)
        self.assertEqual(stream.records[105][2]["state_code"], "totaling")
