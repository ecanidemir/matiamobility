# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Backfill Source (source_ref) on instruction plans.

The import script used to park the source reference inside the
Instruction HTML field; the dedicated instruction form now shows
it as the editable Source field instead. Strip tags and the
"Source instruction:" prefix from the HTML text.
"""

import logging
import re

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    quota_pattern = re.compile(r"<[^>]+>")

    def clean(html_text):
        text = quota_pattern.sub(" ", html_text or "")
        text = " ".join(text.split()).strip()
        for prefix in ("Source instruction:", "Source:"):
            if text.startswith(prefix):
                text = text[len(prefix):].strip()
        return text

    cr.execute(
        "SELECT id, html_instruction FROM matiamobility_qc_plan "
        "WHERE plan_type = 'instruction' AND html_instruction IS NOT NULL "
        "AND html_instruction != ''"
    )
    updated = 0
    for plan_id, html_text in cr.fetchall():
        ref = clean(html_text)
        if ref:
            cr.execute(
                "UPDATE matiamobility_qc_plan SET source_ref = %s "
                "WHERE id = %s AND (source_ref IS NULL OR source_ref = '')",
                (ref[:255], plan_id),
            )
            updated += cr.rowcount or 0
    _logger.info("Source backfill: %s instruction plans updated", updated)
