"""One-time, reversible registry cleanup of legacy entities. Never delete history."""

from homeassistant.helpers import entity_registry as er

from .model import DOMAIN

OPTIONAL = frozenset(
    {
        "dp5",
        "dp6",
        "dp110",
        "profil",
        "power_go",
        "dust_collection",
        "mode",
        "program",
        "fan",
        "water",
        "volume",
        "pause_signal",
        "boost_signal",
        "depth_signal",
        "y_signal",
        "quiet_signal",
        "run_time",
        "total_clean_time",
        "fault",
    }
)


TIMESTAMPS = frozenset({"received", "push"})


DIALOG_ENTITIES = {
    "button_start",
    "button_pause",
    "button_home",
    "button_find",
    "set_fan",
}


def migrate(hass, entry):
    old_done = entry.options.get("compact_v50", False)
    times_done = entry.options.get("compact_v51", False)
    tests_done = entry.options.get("compact_v70", False)
    layout_done = entry.options.get("layout_v90", False)
    reg = er.async_get(hass)
    if not entry.options.get("y_control_v1"):
        # Retain the old entity and history for existing automations.
        eid = reg.async_get_entity_id("sensor", DOMAIN, DOMAIN + "_y_signal")
        if (
            eid
            and (row := reg.async_get(eid))
            and row.config_entry_id == entry.entry_id
            and not row.hidden_by
            and not row.name
        ):
            reg.async_update_entity(eid, hidden_by=er.RegistryEntryHider.INTEGRATION)
        hass.config_entries.async_update_entry(
            entry, options={**entry.options, "y_control_v1": True}
        )
    # Retire the obsolete DP113 control without deleting registry history.
    for row in er.async_entries_for_config_entry(reg, entry.entry_id):
        if row.unique_id == DOMAIN + "_set_quiet_signal" and row.domain == "switch" and row.disabled_by is None:
            reg.async_update_entity(row.entity_id, disabled_by=er.RegistryEntryDisabler.INTEGRATION)
    if old_done and times_done and tests_done and layout_done:
        return
    for row in er.async_entries_for_config_entry(reg, entry.entry_id):
        if row.platform != DOMAIN or row.disabled_by is not None or row.name:
            continue
        key = row.unique_id.removeprefix(DOMAIN + "_")
        legacy = (row.domain == "sensor" and key in OPTIONAL) or (
            row.domain == "select" and key == "set_volume"
        )
        timestamp = row.domain == "sensor" and key in TIMESTAMPS
        trial = (row.domain, key) in {
            ("switch", "experimental"),
            ("button", "button_maintenance"),
        }
        if (
            (not layout_done and key in DIALOG_ENTITIES)
            or (trial and not tests_done)
            or (legacy and not old_done)
            or (timestamp and not times_done)
        ):
            reg.async_update_entity(
                row.entity_id, disabled_by=er.RegistryEntryDisabler.INTEGRATION
            )
    hass.config_entries.async_update_entry(
        entry,
        options={
            **{
                key: value
                for key, value in entry.options.items()
                if key
                not in ("compact_controls", "compact_applied", "compact_disabled")
            },
            "layout_v90": True,
            "compact_v50": True,
            "compact_v51": True,
            "compact_v70": True,
        },
    )
