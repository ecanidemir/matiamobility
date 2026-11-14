# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Rename the legacy free-text column so the new M2M keeps its name.

``matiamobility.ncr.containment_actions`` changes type (Text -> Many2many
tags). The old text column is renamed to ``containment_actions_note``
BEFORE the registry update, so every existing value lands verbatim in
the note field and nothing is lost. Fresh installs have no old column
and skip silently.
"""


def migrate(cr, version):
    """Rename containment_actions to containment_actions_note (if present).

    :param cr: database cursor.
    :param version: module version being installed (unused).
    """
    cr.execute(
        """
        SELECT column_name FROM information_schema.columns
        WHERE table_name = 'matiamobility_ncr'
        AND column_name IN ('containment_actions', 'containment_actions_note')
        """
    )
    cols = {row[0] for row in cr.fetchall()}
    if "containment_actions" in cols and "containment_actions_note" not in cols:
        cr.execute(
            "ALTER TABLE matiamobility_ncr "
            "RENAME COLUMN containment_actions TO containment_actions_note"
        )
