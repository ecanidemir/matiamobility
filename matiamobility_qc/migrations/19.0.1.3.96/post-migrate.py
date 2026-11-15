# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Chatter-note the NCRs merged from ``conditional_accept``.

Reads the ids staged by the pre-migrate step and posts one bilingual
note per record ("previous decision" marker). Original ``return_stock``
rows are never touched: only staged ids are noted. Runs with the
``ncr_migration`` trusted context (superuser), so closed/locked
records accept the chatter without state, stock, or history changes.

Idempotent: records already carrying the marker are skipped; the
staging table is dropped afterwards, so reruns are clean no-ops.
Fresh installs (no staging table, no legacy rows) skip silently.
"""

import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

MERGE_BODY = (
    "<p>Önceki karar: Şartlı Kabul (Taviz) → Stoğa İade (Tavizli) "
    "birleşmesi.</p>"
    "<p>Previous decision: Conditional Acceptance (Concession) "
    "merged into Return to Stock (Concession).</p>"
)
MERGE_NEEDLE = "Stoğa İade (Tavizli) birleşmesi"


def migrate(cr, version):
    """Post the merge note on every moved NCR, then drop staging.

    :param cr: database cursor.
    :param version: module version being migrated to (unused).
    """
    cr.execute(
        """
        SELECT EXISTS (
            SELECT 1 FROM information_schema.tables
            WHERE table_name = 'ncr_conditional_merge_ids'
        )
        """
    )
    if not cr.fetchone()[0]:
        # Fresh install or pre-migrate never staged anything: nothing to do.
        # Still catch any leftover holding the retired value (e.g. a DB
        # restored between the two steps) via the trusted path.
        _heal_leftovers(cr)
        return
    cr.execute("SELECT ncr_id FROM ncr_conditional_merge_ids")
    staged_ids = [row[0] for row in cr.fetchall()]
    noted = 0
    if staged_ids:
        env = api.Environment(cr, SUPERUSER_ID, {})
        ncr_model = env["matiamobility.ncr"].with_context(
            ncr_migration=True
        )
        records = ncr_model.browse(staged_ids)
        for record in records:
            if not record.exists():
                continue
            if _has_marker(env, record):
                continue
            record.message_post(body=MERGE_BODY)
            noted += 1
    cr.execute("DROP TABLE IF EXISTS ncr_conditional_merge_ids")
    _logger.info(
        "NCR conditional-accept merge: %d record(s) noted.", noted
    )
    _heal_leftovers(cr)


def _has_marker(env, record):
    """Check whether the merge note is already on the record.

    :param env: trusted Odoo environment.
    :param record: NCR record.
    :return: True when a previous run already noted the merge.
    """
    messages = env["mail.message"].search(
        [
            ("model", "=", record._name),
            ("res_id", "=", record.id),
            ("body", "ilike", "%" + MERGE_NEEDLE + "%"),
        ],
        limit=1,
    )
    return bool(messages)


def _heal_leftovers(cr):
    """Move any record still holding the retired value (safety net).

    Runs only when the staging table is absent, i.e. an unexpected
    path left unmoved rows behind. Uses the trusted migration context
    (bypasses phase locks); posts the same merge note.

    :param cr: database cursor.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    ncr_model = env["matiamobility.ncr"].with_context(
        ncr_migration=True
    )
    leftovers = ncr_model.search([("decision", "=", "conditional_accept")])
    for record in leftovers:
        record.write({"decision": "return_stock"})
        if not _has_marker(env, record):
            record.message_post(body=MERGE_BODY)
    if leftovers:
        _logger.info(
            "NCR conditional-accept merge: %d leftover(s) healed.",
            len(leftovers),
        )
