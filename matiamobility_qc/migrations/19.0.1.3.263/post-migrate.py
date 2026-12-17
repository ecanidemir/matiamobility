# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Criterion library cleanup: merge spelling variants into canonical entries.

The library was seeded from imported GKK plan lines, so the same criterion
exists under several spellings (e.g. the "Numene" typo on 98 lines). This
migration:

* renames each canonical (keeper) entry and sets its default target in
  both languages — English is the source value, Turkish is written via
  the ``tr_TR`` context (the fields are translatable);
* repoints plan lines of variant entries to the keeper and normalizes
  their snapshot ``name`` to the Turkish canonical wording (pure SQL, so
  inactive/frozen plan revisions cannot block it);
* deactivates the variant entries (never deletes: reversible);
* deactivates one-off product-specific entries (their plan lines keep
  the link and snapshot text untouched);
* clears the product-specific default target of "Coating Check".

Idempotent: entries are located by their pre-migration Turkish name (or
the new English name on a rerun), missing names are logged and skipped.
"""

import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

# (keeper Turkish name now, keeper English name after the migration,
#  canonical Turkish name, canonical English name,
#  canonical Turkish default target, canonical English default target,
#  [variant Turkish names merged into the keeper])
GROUPS = [
    (
        "Resim / Şahit Numene ile Uyum",
        "Drawing / Golden Sample Compliance",
        "Resim / Şahit Numune ile Uyum",
        "Drawing / Golden Sample Compliance",
        "Uyumlu olmalı",
        "Must comply",
        [
            "Resim / Şahit Numune ile Uyum",
            "Resim/Şahit Numune ile uyum",
            "Resim / Şahit Numune İle Uyum",
            "Resim / Şahit Numuneye Uyum",
            "Resim/Şahit Numene ile Uyum",
            "Şahit Numune ile Uyum",
            "Şahit Numune ve Resim Uyum Kontrolü",
        ],
    ),
    (
        "Görsel Kontrol: ezik, hasar, eksiklik",
        "Visual Inspection: dent, damage, missing parts",
        "Görsel Kontrol: ezik, hasar, eksiklik",
        "Visual Inspection: dent, damage, missing parts",
        "Olmayacak",
        "Must not be present",
        [
            "Görsel Kontrol: Ezik, Eksiklik, Hasar Kontrol",
            "Görsel Kontrol: ezik, hasar, soluk, eksiklik",
            "Görsel Kontrol: ezik, hasar",
            "Görsel Kontrol: Yırtık, çizik, soluk",
            "Görsel Kontrol: çizik, hasar, soluk renk",
            "Görsel Kontrol: ezik, hasar, çizik",
            "Görsel Kontrol: Ezik, Hasar, Eksiklik Kontrolü",
            "Görsel Kontrol: Ezik, Hasar, Eksiklik Kontrolu",
            "Görsel Kontrol: ezik, hasar, eksiklik kontrolü",
            "Görsel Kontrol: Hasarlı",
            "Görsel Kontrol: Eksiklik , hasar kontrolü",
            "Görsel Kontrol: Yırtık, Hasar",
            "Görsel Kontrol: Kirli, soluk, hasarlı",
        ],
    ),
    (
        "Çatlak / Kırık /Eksiklik",
        "Crack / Breakage / Missing Parts",
        "Çatlak / Kırık / Eksiklik",
        "Crack / Breakage / Missing Parts",
        "Olmayacak",
        "Must not be present",
        [
            "Çatlak / Kırık /Eksiklik Kontrolü",
            "Görsel Kontrol: Çatlak, Kırık, vb.",
        ],
    ),
    (
        "Parça Numarası Kontrol",
        "Part Number Check",
        "Parça Numarası Kontrolü",
        "Part Number Check",
        False,
        False,
        [
            "Parça numarası kontrolü",
            "Parça No Kontrol",
            "Parça numarası Kontrol",
            "Ürün Numarası Kontrol",
        ],
    ),
    (
        "Renk Kontrol",
        "Color Check",
        "Renk Kontrolü",
        "Color Check",
        False,
        False,
        [
            "Renk Kontrolü",
            "Kasa Rengi",
        ],
    ),
    (
        "Ölçü / Nitelik Kontrol",
        "Dimension / Attribute Check",
        "Ölçü / Nitelik Kontrolü",
        "Dimension / Attribute Check",
        False,
        False,
        [
            "Ölçü, Nitelik Kontrol",
            "Renk ve Ölçü Kontrol",
        ],
    ),
    (
        "Ölçü Kontrol",
        "Dimension Check",
        "Ölçü Kontrolü",
        "Dimension Check",
        False,
        False,
        [
            "Ölçü Kontrol (Dıştan dışa)",
        ],
    ),
    (
        "Dış Ölçü Kontrolü",
        "External Dimension Check",
        "Dış Ölçü Kontrolü",
        "External Dimension Check",
        False,
        False,
        [],
    ),
    (
        "Renk / Nitelik Kontrol",
        "Color / Attribute Check",
        "Renk / Nitelik Kontrolü",
        "Color / Attribute Check",
        False,
        False,
        [
            "Renk  / Nitelik Kontrol",
        ],
    ),
    (
        "Yüzey Kalitesi / Çökme Kontrolü",
        "Surface Quality / Sink Mark Check",
        "Yüzey Kalitesi / Çökme Kontrolü",
        "Surface Quality / Sink Mark Check",
        "Şahit Numuneye Uyumlu olmalı",
        "Must comply with the golden sample",
        [
            "Yüzey Kalitesi Kontrolü",
            "Ön Yüzey Kalitesi / Çökme Kontrolü",
            "Yüzey Kalitesi Kontol",
        ],
    ),
    (
        "Conta Kontrolü",
        "Gasket / O-Ring Check",
        "Conta / O-Ring Kontrolü",
        "Gasket / O-Ring Check",
        False,
        False,
        [
            "O-Ring Kontrol (Siyah Conta Takılı Olmalı)",
            "Conta ve Yağ Kontrolü",
        ],
    ),
    (
        "Insert Kontrolü",
        "Insert Check",
        "Insert Kontrolü",
        "Insert Check",
        False,
        False,
        [
            "Insert Kontrolü (Vida yerlerinin tamamında M4 insert)",
        ],
    ),
    (
        "Kutu içi vida Kontrolü",
        "Screw Check",
        "Vida Kontrolü",
        "Screw Check",
        False,
        False,
        [
            "Vida Kontrol",
        ],
    ),
    (
        "Yapışkan kısım kontrolü / 3M kontrolü",
        "Adhesive / 3M Check",
        "Yapışkan / 3M Kontrolü",
        "Adhesive / 3M Check",
        "3M olmalı",
        "Must be 3M",
        [
            "3m Yapışkan Kontrolü",
        ],
    ),
    (
        "Kaplama",
        "Coating Check",
        "Kaplama Kontrolü",
        "Coating Check",
        False,
        False,
        [],
    ),
    (
        "Tuşlarda tutukluk",
        "Button / Switch Movement Check",
        "Tuş / Düğme Hareket Kontrolü",
        "Button / Switch Movement Check",
        False,
        False,
        [
            "Düğme Hareketi",
        ],
    ),
]

# Distinct entries kept as-is (bilingual rename only, defaults untouched):
# (current Turkish name, canonical Turkish name, English name)
KEEPS = [
    ("Kablo damar sayısı kontrolü", "Kablo Damar Sayısı Kontrolü", "Cable Conductor Count Check"),
    (
        "Kırmızı ok yön kontrolü (Kilitler düz konumda iken)",
        "Kırmızı Ok Yön Kontrolü (Kilitler düz konumda iken)",
        "Red Arrow Direction Check (with locks in straight position)",
    ),
    ("Paslanmazlık Kontrolü", "Paslanmazlık Kontrolü", "Stainless Steel Check"),
    ("Yoğunluk Sertlik Kontrolü", "Yoğunluk / Sertlik Kontrolü", "Density / Hardness Check"),
    ("Çekme Kontrolü (Elastiklik)", "Çekme Kontrolü (Elastiklik)", "Pull Check (Elasticity)"),
    ("Pin Kontrol", "Pin Kontrolü", "Pin Check"),
    ("Elektrik Girişi Kontrolü", "Elektrik Girişi Kontrolü", "Electrical Entry Check"),
]

# One-off product-specific entries: deactivate, keep plan-line links as-is.
DEACTIVATE_SINGLES = [
    "Görsel Kontrol: Sarı Tuş ve Pozisyonu",
    "Ölçü / Nitelik Kontrol (Sarı zemine siyah artı işareti)",
    "Ölçü / Nitelik Kontrol (Sarı zemine siyah eksi işareti)",
    "Ölçü, Nitelik Kontrol (Uç :1,15mm – Arka:2,60mm – Boy:12,60mm)",
    "Ölçü ve Nitelik Kontrol (M12 Diş, Alüminyum Kutuda Denenecek)",
    "Ölçü ve Nitelik Kontrol (M16 Diş, Alüminyum Kutuda Denenecek)",
    "Ölçü ve Nitelik Kontrol (M20 Diş, Alüminyum Kutuda Denenecek)",
    "Şapkalı tip (Uzun olmalı)",
    "Şarj Soketi Şapkası Yüzük Kontrol",
    "Kablo ve montaj halkası",
]


def _find(env, *names):
    """Return the first criterion matching any of the given current names."""
    crit = env["matiamobility.qc.criterion"]
    for nm in names:
        rec = crit.search([("name", "=", nm)], limit=1)
        if rec:
            return rec
    return crit.browse()


def _set_bilingual(rec, tr_name, en_name, tr_target=None, en_target=None):
    """Write English source values, then Turkish via the tr_TR context."""
    vals = {"name": en_name}
    if en_target is not None:
        vals["target_value"] = en_target or False
    rec.write(vals)
    tr_vals = {"name": tr_name}
    if tr_target is not None:
        tr_vals["target_value"] = tr_target or False
    rec.with_context(lang="tr_TR").write(tr_vals)


def migrate(cr, version):
    """Merge criterion variants and localize the library (see module docstring).

    :param cr: database cursor.
    :param version: module version being installed (unused).
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    crit = env["matiamobility.qc.criterion"]
    moved = deactivated = 0

    for keep_tr, keep_en, tr_name, en_name, tr_tg, en_tg, variants in GROUPS:
        keeper = _find(env, keep_tr, en_name)
        if not keeper:
            _logger.warning("criterion keeper not found: %s", keep_tr)
            continue
        for var_name in variants:
            variant = _find(env, var_name)
            if not variant or variant == keeper:
                continue
            cr.execute(
                "UPDATE matiamobility_qc_plan_line "
                "SET criterion_id = %s, name = %s WHERE criterion_id = %s",
                (keeper.id, tr_name, variant.id),
            )
            moved += cr.rowcount
            variant.write({"active": False})
            deactivated += 1
        # Normalize snapshot names of lines already pointing at the keeper.
        cr.execute(
            "UPDATE matiamobility_qc_plan_line SET name = %s "
            "WHERE criterion_id = %s AND name <> %s",
            (tr_name, keeper.id, tr_name),
        )
        moved += cr.rowcount
        _set_bilingual(keeper, tr_name, en_name, tr_tg, en_tg)
        keeper.write({"active": True})

    for cur_tr, tr_name, en_name in KEEPS:
        rec = _find(env, cur_tr, en_name)
        if not rec:
            _logger.warning("criterion keep-entry not found: %s", cur_tr)
            continue
        _set_bilingual(rec, tr_name, en_name)
        rec.write({"active": True})

    for nm in DEACTIVATE_SINGLES:
        rec = _find(env, nm)
        if rec:
            rec.write({"active": False})
            deactivated += 1
        else:
            _logger.warning("criterion single not found: %s", nm)

    _logger.info(
        "criterion cleanup: %d lines repointed/normalized, %d entries deactivated",
        moved,
        deactivated,
    )
    crit.invalidate_recordset()
