# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Unlink the removed NCR + NCR Line multi-company rules.

``security/ncr_rules.xml`` no longer defines ``rule_ncr_company`` and
``rule_ncr_line_company`` so NCRs and their lines are visible across
companies (read side only; phase locks, manager guards, and
company-scoped stock moves are untouched). Because the rules lived in a
``noupdate="0"`` block, dropping them from XML does not delete the
database rows on upgrade, so this step removes the stale ``ir.rule``
rows, their group links, and their ``ir.model.data`` external ids.

``rule_qc_check_company`` is intentionally kept and is not touched.

Idempotent: reruns (and fresh installs, where the rows never existed)
match zero rows and change nothing.
"""

_RULE_NAMES = ("rule_ncr_company", "rule_ncr_line_company")


def migrate(cr, version):
    """Delete the stale company-rule rows and their external ids.

    :param cr: database cursor.
    :param version: module version being migrated to (unused).
    """
    cr.execute(
        """
        DELETE FROM rule_group_rel
        WHERE rule_group_id IN (  -- live column is rule_group_id, not rule_id
            SELECT res_id FROM ir_model_data
            WHERE module = 'matiamobility_qc'
              AND model = 'ir.rule'
              AND name IN ('rule_ncr_company', 'rule_ncr_line_company')
        )
        """
    )
    cr.execute(
        """
        DELETE FROM ir_rule
        WHERE id IN (
            SELECT res_id FROM ir_model_data
            WHERE module = 'matiamobility_qc'
              AND model = 'ir.rule'
              AND name IN ('rule_ncr_company', 'rule_ncr_line_company')
        )
        """
    )
    cr.execute(
        """
        DELETE FROM ir_model_data
        WHERE module = 'matiamobility_qc'
          AND model = 'ir.rule'
          AND name IN ('rule_ncr_company', 'rule_ncr_line_company')
        """
    )
