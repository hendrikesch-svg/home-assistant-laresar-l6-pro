"""Serialize optional scheduled starts across automations and HA restarts."""

from datetime import date, datetime

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .model import DOMAIN


def guard_store(hass, entry):
    return Store(
        hass, 1, f"{DOMAIN}.{entry.entry_id}.dock", private=True, atomic_writes=True
    )


def blocked(previous, now):
    if previous is None:
        return False
    day = date.fromisoformat(previous["day"])
    attempt = datetime.fromisoformat(previous["utc"])
    return (
        now.date() <= day
        or (now.astimezone(attempt.tzinfo) - attempt).total_seconds() < 60
    )


async def reserve(hass, entry):
    """Called under Control.busy. Never retry an uncertain transmission."""
    now = dt_util.now()
    marker = {"day": now.date().isoformat(), "utc": dt_util.as_utc(now).isoformat()}
    try:
        previous = await guard_store(hass, entry).async_load()
        duplicate = blocked(previous, now)
        if not duplicate:
            await guard_store(hass, entry).async_save(marker)
            # Store can log an I/O failure without raising it to the caller.
            if await guard_store(hass, entry).async_load() != marker:
                raise OSError
    except Exception as err:
        raise HomeAssistantError(
            "Zeitstart gesperrt. Lokaler Speicher nicht überprüfbar."
        ) from err
    if duplicate:
        raise HomeAssistantError(
            "Zeitstart bereits reserviert. Höchstens ein Versuch pro lokalem Kalendertag."
        )
