# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""One-off mapping for the 1.3.16 selection conversions.

* NCR containment: the pre-migrate renamed the legacy free-text column to
  ``containment_actions_note`` (values preserved verbatim). Here each
  note is keyword-matched (EN + TR labels) to the new containment tags;
  the note itself is NEVER cleared, so unmatched text stays readable.
* Plan lines: ``equipment`` / ``sample_size`` (Char -> Selection, same
  varchar column) are mapped to the new keys; anything unrecognized
  becomes ``other`` with the original text kept in ``*_other``.
  Empty values stay empty.

Idempotent: rows already holding a valid key are skipped; relation
inserts are guarded by NOT EXISTS. Pure SQL (no ORM writes), so closed
and archived records keep their state, names, and history untouched
(no chatter, no stock moves).
"""

import logging

_logger = logging.getLogger(__name__)

CONTAINMENT_KEYWORDS = (
    ("segregate", ("segregation", "ayirma")),
    ("label_quarantine", ("labeling", "quarantine", "etiketleme", "karantina")),
    ("stop_shipment", ("stop shipment", "sevkiyati durdurma")),
    ("inform_warehouse", ("inform warehouse", "depoyu bilgilendirme")),
    ("freeze_lot", ("freeze lot", "lotu dondurma")),
    ("sorting", ("sorting", "siralam", "ayiklama")),
    ("inform_supplier", ("inform supplier", "tedarikciyi bilgilendirme")),
    ("hold_customer", ("hold customer", "musteri sevkiyatini tutma")),
)

EQUIPMENT_KEYS = ("caliper", "micrometer", "cmm", "gauge", "other")
SAMPLE_KEYS = ("full_100", "per_lot_5", "per_lot_10", "aql", "fai", "other")

_TR_FOLD = str.maketrans(
    {
        "İ": "i",
        "I": "i",
        "ı": "i",
        "ş": "s",
        "Ş": "s",
        "ğ": "g",
        "Ğ": "g",
        "ü": "u",
        "Ü": "u",
        "ö": "o",
        "Ö": "o",
        "ç": "c",
        "Ç": "c",
    }
)


def _norm(text):
    """Fold Turkish characters to ASCII lowercase for lenient matching.

    Plain ``str.lower`` misses matches like ``AYIRMA`` vs ``ayirma``
    (dotted-I trap) and every diacritic variant (``sevkiyati`` vs
    ``sevkiyatı``). Folding first lets the plain-ASCII keyword lists
    match all variants; the original text is always kept verbatim in
    the note fields.

    :param text: raw legacy text (any case, any diacritics).
    :return: folded lowercase ASCII string.
    """
    return (text or "").translate(_TR_FOLD).lower()


def _map_equipment(value):
    """Map a legacy equipment string to (key, other_note)."""
    text = _norm(value).strip()
    if not text:
        return (None, None)
    if "kumpas" in text or "caliper" in text or "kaliper" in text:
        return ("caliper", None)
    if "mikrom" in text or "microm" in text:
        return ("micrometer", None)
    if "cmm" in text:
        return ("cmm", None)
    if "mastar" in text or "gauge" in text:
        return ("gauge", None)
    return ("other", value.strip())


def _map_sample_size(value):
    """Map a legacy sample-size string to (key, other_note)."""
    text = _norm(value).strip()
    if not text:
        return (None, None)
    if (
        "100" in text
        or "tamam" in text
        or "full" in text
        or "hepsi" in text
        or "tumu" in text
    ):
        return ("full_100", None)
    if "aql" in text:
        return ("aql", None)
    if "ilk" in text or "first" in text or "fai" in text:
        return ("fai", None)
    if "10" in text:
        return ("per_lot_10", None)
    if "5" in text:
        return ("per_lot_5", None)
    return ("other", value.strip())


def migrate(cr, version):
    """Map legacy texts to the new selection keys (lossless).

    :param cr: database cursor.
    :param version: module version being migrated to (unused).
    """
    # -- Containment tags -------------------------------------------------
    cr.execute("SELECT id, code FROM matiamobility_ncr_containment_action")
    code_to_id = {row[1]: row[0] for row in cr.fetchall()}
    cr.execute(
        "SELECT id, containment_actions_note FROM matiamobility_ncr "
        "WHERE containment_actions_note IS NOT NULL "
        "AND containment_actions_note <> ''"
    )
    tagged = 0
    for ncr_id, note in cr.fetchall():
        text = _norm(note)
        matched = [
            code_to_id[code]
            for code, keywords in CONTAINMENT_KEYWORDS
            if code in code_to_id and any(kw in text for kw in keywords)
        ]
        for action_id in matched:
            cr.execute(
                "INSERT INTO matiamobility_ncr_containment_rel "
                "(ncr_id, action_id) SELECT %s, %s "
                "WHERE NOT EXISTS (SELECT 1 FROM "
                "matiamobility_ncr_containment_rel "
                "WHERE ncr_id = %s AND action_id = %s)",
                (ncr_id, action_id, ncr_id, action_id),
            )
            tagged += cr.rowcount
    _logger.info("NCR containment mapping: %d tag links created.", tagged)

    # -- Plan line selections ----------------------------------------------
    cr.execute(
        "SELECT id, equipment, sample_size FROM matiamobility_qc_plan_line"
    )
    rows = cr.fetchall()
    equip_fixed = sample_fixed = 0
    for line_id, equipment, sample_size in rows:
        if equipment is not None and equipment not in EQUIPMENT_KEYS:
            key, other = _map_equipment(equipment)
            if key is None:
                continue
            if other is None:
                cr.execute(
                    "UPDATE matiamobility_qc_plan_line "
                    "SET equipment = %s WHERE id = %s",
                    (key, line_id),
                )
            else:
                cr.execute(
                    "UPDATE matiamobility_qc_plan_line "
                    "SET equipment = 'other', equipment_other = %s "
                    "WHERE id = %s",
                    (other, line_id),
                )
            equip_fixed += 1
        if sample_size is not None and sample_size not in SAMPLE_KEYS:
            key, other = _map_sample_size(sample_size)
            if key is None:
                continue
            if other is None:
                cr.execute(
                    "UPDATE matiamobility_qc_plan_line "
                    "SET sample_size = %s WHERE id = %s",
                    (key, line_id),
                )
            else:
                cr.execute(
                    "UPDATE matiamobility_qc_plan_line "
                    "SET sample_size = 'other', sample_size_other = %s "
                    "WHERE id = %s",
                    (other, line_id),
                )
            sample_fixed += 1
    _logger.info(
        "Plan line mapping: %d equipment, %d sample_size values mapped.",
        equip_fixed,
        sample_fixed,
    )
