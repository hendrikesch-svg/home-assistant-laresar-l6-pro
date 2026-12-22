"""One completed run. Keep coordinates out of diagnostics and stored metadata."""

import asyncio
import base64
import logging
from collections import deque
from datetime import datetime, timezone

from homeassistant.helpers.storage import Store

from .l6 import ACTIVITY, STATES
from .model import DOMAIN

LOG = logging.getLogger(__name__)
ACTIVE = {code for code, label in STATES.items() if ACTIVITY.get(label) == "cleaning"}
CHARGING = {"chargring", "charging", "fullcharge", "charge_done"}


def store_for(hass, entry):
    return Store(hass, 1, DOMAIN + "." + entry.entry_id, private=True)


class History:
    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.store = store_for(hass, entry)
        self.lock = asyncio.Lock()
        self.last = {}
        self.png = None
        self.finished_trace = None
        self.start = None
        self.count = None
        self.recent = deque(maxlen=8)
        self.baseline = {}
        self.mode = None
        self.pending = False
        self.at_base = False
        self.before = None
        self.error = False

    @property
    def save_image(self):
        return self.entry.options.get("save_image", False)

    async def load(self):
        try:
            saved = await self.store.async_load() or {}
            if saved.get("run"):
                datetime.fromisoformat(saved["run"]["ende"])
                self.last = saved["run"]
            if saved.get("image"):
                if self.save_image:
                    self.png = base64.b64decode(saved["image"], validate=True)
                else:
                    await self.write()
        except Exception:
            self.error = True
            LOG.warning("Letzten Lauf nicht vollständig geladen")

    async def write(self):
        try:
            await self.store.async_save(
                {
                    "run": self.last,
                    "image": base64.b64encode(self.png).decode()
                    if self.png and self.save_image
                    else None,
                }
            )
            self.error = False
        except Exception:
            self.error = True
            LOG.warning("Letzten Lauf nicht gespeichert")

    async def observe(self, data, trace, previous):
        state = data.get("state_code")
        count = data.get("clean_count")
        now = datetime.now(timezone.utc)
        if state in CHARGING and self.start:
            self.at_base = True
        if state in ACTIVE and (self.start is None or self.at_base):
            self.at_base = False
            self.start = now
            self.mode = state
            self.baseline = {
                k: data.get(k) for k in ("total_clean_time", "total_clean_area")
            }
            self.before = previous
            self.pending = False
        if count is not None:
            if self.start and self.count is not None and count == self.count + 1:
                self.pending = True
            elif self.count is not None and count != self.count:
                self.pending = False
                self.start = None
            self.count = count
        if (
            not self.start
            or not self.pending
            or state not in CHARGING | {"idle", "standby"}
        ):
            return
        async with self.lock:
            self.last = dict(
                ende=now.isoformat(),
                erstmals_aktiv=self.start.isoformat(),
                lauf=self.count,
                modus=self.mode,
                abschluss=state,
                sekunden=data.get("run_time"),
                flaeche_m2=data.get("area"),
                akku_prozent=data.get("battery"),
            )
            for key, limit, label in (
                ("total_clean_time", 86400, "zaehler_sekunden"),
                ("total_clean_area", 10000, "zaehler_m2"),
            ):
                old, new = self.baseline.get(key), data.get(key)
                if type(old) is int and type(new) is int and 0 < new - old <= limit:
                    self.last[label] = new - old
            self.png = None
            self.finished_trace = None
            if trace.updated and trace.updated != self.before and trace.points:
                self.finished_trace = trace.updated
                self.last.update(trace.summary)
                self.last["ansicht"] = trace.reference_state()
                if self.save_image:
                    self.png = await self.hass.async_add_executor_job(trace.render)
            self.recent.append(dict(self.last))
            self.pending = False
            self.start = None
            await self.write()
