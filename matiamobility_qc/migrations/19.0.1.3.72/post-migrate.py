# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Html -> Text cleanup for defect_description (NCR 1.3.72).

The field changed from ``fields.Html`` to ``fields.Text``. Both map to
the same ``text`` column (odoo/odoo 19.0 ``odoo/orm/fields_textual.py``:
``Text._column_type == Html._column_type == ('text', 'text')``), so no
schema migration is expected; this script only rewrites values that
still carry HTML wrappers into plain text.

Scope (production read-only probe, 227 records):
- 205 records already plain text: untouched.
- 21 records wrapped in a lone ``<p>`` pair: tags stripped.
- 1 record (WHUS/NCR/26-00013) holding an empty legacy table: SKIPPED
  (the open record's definition is knowingly empty and will be filled
  by hand; a table cannot become plain text without losing structure).
- ``<br/>`` separators found in 0 records, but the ``<br>`` -> newline
  rule stays (idempotent, covers any missed variant).
- Scope covers active records only: ``search`` honors the default
  ``active_test``, so archived NCRs are excluded from the run (the probe
  count above was taken on the same default).

Idempotent: records without tags, or whose converted value equals the
stored value, are never written. Runs with the ``ncr_migration``
context flag, which the NCR/line write guards honor. No stock moves,
no other field changes.
"""

import logging
import re

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

BR_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)
CLOSE_P_RE = re.compile(r"</p\s*>", re.IGNORECASE)
OPEN_P_RE = re.compile(r"<p(?:\s[^>]*)?>", re.IGNORECASE)
TAG_RE = re.compile(r"<[^>]+>")


def to_plain(value):
    """Convert a legacy Html wrapper to plain text.

    :param value: stored field value.
    :return: plain-text value, or None when the record must be skipped.
    """
    text = str(value or "")
    if "<table" in text.lower():
        return None
    text = BR_RE.sub("\n", text)
    text = CLOSE_P_RE.sub("\n", text)
    text = OPEN_P_RE.sub("", text)
    text = TAG_RE.sub("", text)
    text = text.replace("\xa0", " ").replace("&nbsp;", " ")
    return text.strip()


def migrate(cr, version):
    """Rewrite HTML-wrapped descriptions to plain text.

    :param cr: database cursor.
    :param version: module version being migrated to (unused).
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    ncr_model = env["matiamobility.ncr"].with_context(ncr_migration=True)
    records = ncr_model.search(
        [("defect_description", "!=", False)], order="name"
    )
    fixed = []
    skipped = []
    for record in records:
        current = record.defect_description or ""
        if "<" not in current:
            continue
        plain = to_plain(current)
        if plain is None:
            skipped.append(record.name)
            continue
        if plain != current:
            record.write({"defect_description": plain})
            fixed.append(record.name)
    _logger.info(
        "NCR description Html->Text cleanup: %d fixed, %d skipped "
        "(table or unchanged: %s)",
        len(fixed),
        len(skipped),
        ", ".join(skipped),
    )
