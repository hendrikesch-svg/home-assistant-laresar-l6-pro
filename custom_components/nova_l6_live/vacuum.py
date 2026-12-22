from homeassistant.components.vacuum import (
    StateVacuumEntity,
    VacuumActivity,
    VacuumEntityFeature,
)

from .l6 import ACTIVITY
from .model import DOMAIN, MODES
from .presentation import caption, summary
from .sensor import Base, problem
from .settings import SETTINGS

FAN_OPTIONS = SETTINGS["fan"][3]


class Vacuum(Base, StateVacuumEntity):
    _attr_unique_id = DOMAIN + "_mode_vacuum"
    _attr_name = "★ Robotersteuerung"
    _attr_supported_features = VacuumEntityFeature.STATE

    @property
    def supported_features(self):
        f = VacuumEntityFeature
        spot = f.CLEAN_SPOT if self.coordinator.control.can_spot() else f(0)
        if self.coordinator.data.get("state_code") == "remotectl":
            if self.coordinator.control.ready:
                return f.STATE | f.RETURN_HOME | spot
            return f.STATE
        if self.coordinator.control.ready:
            features = spot | f.STATE | f.START | f.PAUSE | f.RETURN_HOME
            if self.fan_speed is not None and self.coordinator.control.can_set("fan"):
                features |= f.FAN_SPEED
            if self.coordinator.control.pulse_ready("Suchen"):
                features |= f.LOCATE
            return features
        return f.STATE

    @property
    def fan_speed_list(self):
        return list(FAN_OPTIONS)

    @property
    def fan_speed(self):
        current = self.coordinator.data.get("fan")
        return next(
            (name for name, value in FAN_OPTIONS.items() if current == value), None
        )

    async def async_set_fan_speed(self, fan_speed, **kwargs):
        await self.coordinator.control.configure("fan", fan_speed)

    async def async_locate(self, **kwargs):
        await self.coordinator.control.execute("Suchen")

    async def async_clean_spot(self, **kwargs):
        from .control import SPOT
        await self.coordinator.control.execute(SPOT)

    async def async_start(self):
        await self.coordinator.control.execute("Start")

    async def async_pause(self):
        await self.coordinator.control.execute("Pause")

    async def async_return_to_base(self, **kwargs):
        await self.coordinator.control.execute("Station")

    @property
    def activity(self):
        state = self.coordinator.data.get("operating")
        if state is not None:
            # Charging alone cannot prove docking. No invented HA activity.
            if state in ("Lädt", "Voll geladen"):
                return VacuumActivity.IDLE
            return VacuumActivity(ACTIVITY[state]) if state in ACTIVITY else None
        raw = self.coordinator.data.get("mode")
        return VacuumActivity(MODES[raw]) if raw in MODES else None

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data
        log = self.coordinator.control.log
        return {
            "wartungsabruf": next((row.get("ergebnis") for row in reversed(log)
                                      if row.get("aktion") == "Verbrauch abfragen"), None),
            "fernsteuerung_version": "1.0.1rc2",
            "letzte_fernsteuerung": dict(self.coordinator.control.drive.last_command),
            "fleckenreinigung": data.get("state_code") == "curpointing" if data.get("state_code") else None,
            "fahrprofil": "Stopp unsicher"
            if self.coordinator.control.drive.failed
            else "L6 Pro · DP 111",
            "akku": data.get("battery"),
            "status": problem(data),
            "karte": caption(self.coordinator.stream.trace.reference_state()),
            "letzte_reinigung": summary(self.coordinator.history.last) or None,
            "teppichbooster": data.get("boost_signal"),
            "wassermenge": next(
                (k for k, v in SETTINGS["water"][3].items() if v == data.get("water")),
                None,
            ),
            "wischaufsatz_montiert": data.get("mop_signal"),
            "y_modus": data.get("y_signal"),
            "fernsteuerung": data["state_code"] == "remotectl"
            if data.get("state_code")
            else None,
            "tiefenreinigung": data.get("depth_signal"),
            "letzter_befehl": dict(log[-1]) if log else None,
            "herkunft": "LAN DP 105" if "operating" in data else "Modus (Schätzung)",
            "betriebszustand": data.get("operating"),
        }

    @property
    def available(self):
        # HA has no remote-driving activity. Keep attributes available with unknown activity.
        return super().available and (
            self.activity is not None
            or self.coordinator.data.get("state_code") == "remotectl"
        )


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Vacuum(entry.runtime_data)])
