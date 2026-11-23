# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Fold the retired concession record into the decision note.

``matiamobility.ncr.concession_justification`` is removed: the single
concession rationale is ``decision_note``. Rows still holding a
concession keep it: an empty decision note takes the concession text
as-is, otherwise the concession is appended after a separator (never
overwriting, never duplicating when already contained).

Idempotent: reruns (and fresh installs, where the retired column never
existed) match zero rows and change nothing.
"""

_SEPARATOR = "\n\n--- Concession record ---\n"


def migrate(cr, version):
    """Merge the concession text into the decision note (if any).

    :param cr: database cursor.
    :param version: module version being migrated to (unused).
    """
    cr.execute(
        """
        SELECT column_name FROM information_schema.columns
        WHERE table_name = 'matiamobility_ncr'
        AND column_name IN ('concession_justification', 'decision_note')
        """
    )
    present = {row[0] for row in cr.fetchall()}
    if "concession_justification" not in present:
        return
    if "decision_note" not in present:
        return
    cr.execute(
        """
        UPDATE matiamobility_ncr
        SET decision_note = concession_justification
        WHERE concession_justification IS NOT NULL
        AND btrim(concession_justification) <> ''
        AND (decision_note IS NULL OR btrim(decision_note) = '')
        """
    )
    cr.execute(
        """
        UPDATE matiamobility_ncr
        SET decision_note = decision_note || %s || concession_justification
        WHERE concession_justification IS NOT NULL
        AND btrim(concession_justification) <> ''
        AND decision_note IS NOT NULL
        AND btrim(decision_note) <> ''
        AND position(concession_justification in decision_note) = 0
        """,
        (_SEPARATOR,),
    )
