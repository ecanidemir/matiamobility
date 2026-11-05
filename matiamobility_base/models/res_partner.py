# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Extend partners with TR-specific fiscal fields."""

from odoo import fields, models


class ResPartner(models.Model):
    """Link partners to the TR tax office registry.

    Odoo 19 CE has no tax-office field and OCA/l10n-turkey 19.0 is
    empty, so the registry lives in this module. Selection (not free
    text) prevents typos and gives Nilvera phase-2 a stable code key.
    """

    _inherit = "res.partner"

    x_vergi_dairesi_id = fields.Many2one(
        comodel_name="l10n.tr.tax.office",
        string="Tax Office (TR)",
        help="Turkish tax office (vergi dairesi), migrated from Odoo 15.",
        ondelete="restrict",
    )
