# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Remap the retired Severity values to the 2-option list.

``matiamobility.ncr.severity`` drops ``major``/``minor``: rows still
holding them become ``critical`` (major-grade faults stay
critical-grade) and ``non_critical`` respectively, so no record keeps
a value outside the new selection. Mirrors the split-wizard remap in
``wizards/ncr_split_wizard.py`` (same mapping, creation path).

Idempotent: reruns (and fresh installs, where the table never
existed) match zero rows and change nothing.
"""


def migrate(cr, version):
    """Move ``major``/``minor`` severities to the new keys (if any).

    :param cr: database cursor.
    :param version: module version being migrated to (unused).
    """
    cr.execute(
        """
        SELECT column_name FROM information_schema.columns
        WHERE table_name = 'matiamobility_ncr'
        AND column_name = 'severity'
        """
    )
    if not cr.fetchall():
        return
    cr.execute(
        """
        UPDATE matiamobility_ncr
        SET severity = 'critical'
        WHERE severity = 'major'
        """
    )
    cr.execute(
        """
        UPDATE matiamobility_ncr
        SET severity = 'non_critical'
        WHERE severity = 'minor'
        """
    )
