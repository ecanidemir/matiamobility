# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Fold retired ``conditional`` suggestion into ``return_stock``.

``matiamobility.ncr.corrective_proposal_preset`` drops the ``conditional``
(Concession) option; the single ``return_stock`` option is relabelled to
``Conditional Acceptance``. Rows still holding ``conditional`` become
``return_stock`` (suggestion is non-binding, no gate depends on it).

Idempotent: zero matching rows is a clean no-op; reruns change nothing.
Fresh installs never had the retired value.
"""


def migrate(cr, version):
    """Move ``conditional`` suggestions to ``return_stock`` (if any).

    :param cr: database cursor.
    :param version: module version being migrated to (unused).
    """
    cr.execute(
        """
        SELECT column_name FROM information_schema.columns
        WHERE table_name = 'matiamobility_ncr'
        AND column_name = 'corrective_proposal_preset'
        """
    )
    if not cr.fetchall():
        return
    cr.execute(
        """
        UPDATE matiamobility_ncr
        SET corrective_proposal_preset = 'return_stock'
        WHERE corrective_proposal_preset = 'conditional'
        """
    )
