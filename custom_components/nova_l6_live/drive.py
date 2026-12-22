"""Short taps or renewable, time-limited holds. L6 Pro model 000003h5i8, writable remote_ctrl."""

import asyncio
import logging
import threading
import time
from homeassistant.exceptions import HomeAssistantError
from .history import CHARGING
from .model import find, contract, host_for

MOVES = {
    "forward": "Vorwärts",
    "left": "Links",
    "right": "Rechts",
    "backward": "Rückwärts",
    "stop": "Stopp",
}
REST = CHARGING | {"standby", "idle", "remotectl"}
CODES = {"remote_ctrl"}


class Drive:
    def __init__(self, ctl):
        self.ctl = ctl
        self.interrupt = threading.Event()
        self.active = False
        self.until = 0
        self.last_move = None
        self.failed = False
        self.session = None
        self.expires = 0
        self.renewed = threading.Event()
        self.last_renew = 0.0
        self.last_command = {}

    def record(self, **fields):
        self.last_command = {**self.last_command, **fields}

    async def hold(self, owner, token, action):
        identity = (owner, token)
        if action in ("renew", "release"):
            if self.session != identity:
                return
            now = time.monotonic()
            if action == "release" or now >= self.expires:
                self.interrupt.set()
                self.renewed.set()
            elif not self.interrupt.is_set():
                self.last_renew = now
                self.expires = min(self.limit, now + 0.55)
                self.renewed.set()
            return
        if not owner or action not in MOVES or action == "stop" or self.active or self.session:
            raise HomeAssistantError("Fahrt gesperrt.")
        self.session = identity
        self.renewed.clear()
        self.last_renew = 0.0
        now = time.monotonic()
        self.limit = now + 6
        self.expires = now + 0.55
        try:
            await self.press(action)
        finally:
            self.session = None

    def available(self, key):
        ctl = self.ctl
        if key == "stop" and self.active:
            return True
        if not ctl.ready or ctl.busy:
            return False
        state = ctl.c.data.get("state_code")
        if key == "stop":
            return (
                state == "remotectl"
                or self.failed
                or (
                    self.last_move is not None
                    and time.monotonic() - self.last_move < 5
                    and state in REST
                )
            )
        return state in REST and not self.failed and ctl.c.data.get("fault") == 0

    def _pulse(self, dev, key, deadline):
        ctl = self.ctl
        s = ctl.c.stream
        if not s.lock.acquire(timeout=0.18):
            raise OSError
        try:
            client = s.client
            now = time.monotonic()
            if (
                s.closed
                or not client
                or not client.socket
                or not ctl.ready
                or client.id != ctl.target
                or client.address != ctl.entry.data["host"]
                or client.local_key != dev.local_key.encode()
                or now > deadline
                or logging.getLogger("tinytuya").isEnabledFor(logging.DEBUG)
            ):
                raise OSError

            def write(value):
                reply = client.set_value(111, value, nowait=True)
                if isinstance(reply, dict) and "Err" in reply:
                    raise OSError
                if value == "stop":
                    self.record(stopp_gesendet=True)
                else:
                    self.record(richtungsbefehle=self.last_command.get("richtungsbefehle", 0) + 1)

            if key != "stop" and not self.interrupt.is_set():
                ts, _, st = s.records.get(105, (0, None, {}))
                tf, _, fault = s.records.get(122, (0, None, {}))
                if (
                    now - min(ts, tf) > 3
                    or st.get("state_code") not in REST
                    or fault.get("fault") != 0
                    or self.failed
                ):
                    raise OSError
                try:
                    if self.session:
                        self.renewed.wait(max(0, self.expires - time.monotonic()))
                        if not self.renewed.is_set() or time.monotonic() >= self.expires:
                            return
                    sent = 0.0
                    while ctl.ready and not s.closed and not self.interrupt.is_set():
                        tick = time.monotonic()
                        if self.session:
                            if tick >= self.expires or tick >= self.limit:
                                break
                            # One write only for a newer, recent heartbeat. Never catch up.
                            if (tick - sent < 0.24 or self.last_renew <= sent
                                    or tick - self.last_renew > 0.19):
                                self.interrupt.wait(min(0.02, self.expires - tick))
                                continue
                        if self.interrupt.is_set() or not client.socket:
                            break
                        self.last_move = sent = tick
                        write(key)
                        if not self.session:
                            self.interrupt.wait(max(0, now + 0.22 - time.monotonic()))
                            break
                finally:
                    self.record(dauer_ms=round(1000 * (time.monotonic() - now)))
                    self.failed = True
                    write("stop")
                    self.failed = False
            else:
                write("stop")
                self.failed = False
        finally:
            s.lock.release()

    async def press(self, key):
        ctl = self.ctl
        if key == "stop" and self.active:
            self.interrupt.set()
            self.renewed.set()
            return
        if (
            key not in MOVES
            or not self.available(key)
            or (key != "stop" and time.monotonic() < self.until)
        ):
            raise HomeAssistantError(
                "Fahrbefehl gesperrt. LAN, Freigabe und Zustand prüfen."
            )
        self.last_command = dict(art="halten" if self.session else "taste",
                                 richtung=key, richtungsbefehle=0, stopp_gesendet=False)
        ctl.busy = True
        self.active = True
        self.interrupt.clear()
        ctl.c.async_update_listeners()
        deadline = time.monotonic() + 1.5
        try:
            if key != "stop":
                ctl.c.stream.poll = 0
                await ctl.c.async_refresh()
            dev = find(ctl.hass)
            if (
                not dev
                or dev.id != ctl.target
                or not contract(dev)
                or host_for(dev) != ctl.entry.data["host"]
                or dev.local_strategy.get(111, {}).get("status_code")
                not in CODES | {None}
            ):
                raise OSError
            job = ctl.hass.async_add_executor_job(self._pulse, dev, key, deadline)
            try:
                await asyncio.shield(job)
            except asyncio.CancelledError:
                self.interrupt.set()
                await asyncio.shield(job)
                raise
            ctl.c.stream.poll = 0
        except Exception:
            raise HomeAssistantError(
                "Fahrbefehl oder Stopp unsicher. Roboter direkt prüfen und bei Bewegung am Gerät stoppen."
            ) from None
        finally:
            self.active = False
            ctl.busy = False
            self.until = time.monotonic() + 0.35
            ctl.c.async_update_listeners()
