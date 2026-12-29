"""Only the filtered profile and bounded change list. HA adds system metadata."""

from .map_reports import public_report


async def async_get_config_entry_diagnostics(hass, config_entry):
    c = config_entry.runtime_data
    return {
        "letzte_fernsteuerung": dict(c.control.drive.last_command),
        "version": "1.1.0rc2",
        "letzte_lan_karte_utc": c.stream.lan_map[1].isoformat()
        if c.stream.lan_map
        else None,
        "cloud_map_status": c.cloud_maps.status,
        "lokale_kartenansicht": c.stream.trace.reference_state(),
        "zonenmeldungen_utc": list(c.stream.extras.reports.zone_reports.events),
        "kartenstatus": c.stream.extras.reports.maps.summary(),
        "kartenmeldungen_utc": [
            public_report(r) for r in list(c.stream.extras.reports.map_reports)
        ],
        "laufabschluesse": list(c.history.recent),
        "testfunktionen": c.control.experimental,
        "zusatzsignale_utc": list(c.stream.extras.events),
        "kartenwechsel_seit_start": c.stream.extras.reports.map_changes,
        "segmentbericht_empfangen": c.stream.extras.reports.segments is not None,
        "fehlerwechsel_utc": list(c.stream.extras.reports.errors),
        "bereichsmeldungen_21004_utc": list(c.stream.extras.area_reports),
        "zeitmeldungen_21002_utc": list(c.stream.extras.time_reports),
        "wartung_rohwerte": dict(c.stream.extras.counters),
        "empfang_utc": {
            key: c.data[key].isoformat()
            for key in ("received",)
            if c.data.get(key)
        },
        "quelle": c.data.get("source"),
        "teilmeldungen_beim_abruf": c.stream.partial_frames,
        "teilmeldungen_dp": list(c.stream.partial_fields),
        "abfragen": c.stream.polls,
        "empfangszyklen": c.stream.ticks,
        "zusatzmeldungen": c.stream.frames,
        "dauerempfang": c.listen,
        "profil": dict(c.profile),
        "lan_fehler": list(c.errors),
        "spur_bloecke": c.stream.trace.blocks,
        "spur_verworfen": c.stream.trace.rejected,
        "spur_punkte": len(c.stream.trace.points),
        "spur_erwartet": c.stream.trace.size,
        "spur_pruefung": c.stream.trace.checks(),
        "feldhinweise_utc": list(c.stream.hints),
        "spur_status": dict(c.stream.trace.summary),
        "spur_ids_anzahl": c.stream.trace.paths,
        "spur_neustarts": c.stream.trace.resets,
        "spur_erster_index": c.stream.trace.first,
        "spur_wiederholungen": c.stream.trace.overlaps,
        "ereignisse_utc": list(c.stream.events),
        "letzte_reinigung": dict(c.history.last),
        "bild_speichern": c.history.save_image,
        "bild_vorhanden": bool(c.history.png),
        "speicherfehler": c.history.error,
        "steuerung_aktiv": c.control.enabled,
        "befehle": list(c.control.log),
        "wechsel": list(c.changes),
    }


async def async_get_device_diagnostics(hass, config_entry, device):
    return await async_get_config_entry_diagnostics(hass, config_entry)
