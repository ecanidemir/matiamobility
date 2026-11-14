# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""One-off cleanup: legacy NCR tables out of the definition field.

The Odoo 15 migration copied the whole legacy HTML note table verbatim into
``defect_description``, so the form shows the ``1) ...`` header and reporter
signature rows as table cells. This migration rewrites
``defect_description`` to the plain section-1 definition text and marks the
record ``legacy_note_parsed``. The full legacy note stays verbatim in
``legacy_html`` for audit.

Idempotent: only unparsed records whose value still matches the legacy
shape are touched; empty or unrecognized values are skipped and logged.
Runs with the ``ncr_migration`` context flag, which the NCR/line write
guards honor (superuser alone is not enough: the guards check group
membership, and the migration environment carries no groups).
No stock moves, no other field changes.
"""

import logging

from odoo import SUPERUSER_ID, api

from odoo.addons.matiamobility_qc.ncr_legacy_parse import extract_definition

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Replace the copied legacy table with the plain definition text.

    :param cr: database cursor.
    :param version: module version being migrated to (unused).
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    ncr_model = env["matiamobility.ncr"].with_context(ncr_migration=True)
    records = ncr_model.search(
        [("legacy_note_parsed", "=", False), ("defect_description", "!=", False)]
    )
    fixed = []
    skipped = []
    for record in records:
        cleaned = extract_definition(record.defect_description or "")
        if not cleaned:
            skipped.append(record.name)
            continue
        record.write(
            {"defect_description": cleaned, "legacy_note_parsed": True}
        )
        fixed.append(record.name)
    _logger.info(
        "NCR legacy description cleanup: %d fixed, %d skipped "
        "(no legacy table or empty definition: %s)",
        len(fixed),
        len(skipped),
        ", ".join(skipped),
    )
