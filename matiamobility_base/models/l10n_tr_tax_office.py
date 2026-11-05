# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Turkish tax office registry (vergi dairesi listesi)."""

from odoo import _, fields, models


class L10nTrTaxOffice(models.Model):
    """Official tax office code + name pairs (GIB identifiers).

    Seeded from the Odoo 15 ``account.tax.office`` table (1053 coded
    records). The ``code`` is the stable key: a future e-invoice
    (Nilvera, faz-2) mapping will join on it, so codes must stay stable
    while names may be corrected.
    """

    _name = "l10n.tr.tax.office"
    _description = "TR Tax Office"
    _order = "code, name"

    code = fields.Char(string="Code", required=True)
    name = fields.Char(string="Name", required=True, translate=False)
    active = fields.Boolean(string="Active", default=True)

    _sql_constraints = [
        (
            "code_unique",
            "UNIQUE(code)",
            _("Tax office code must be unique."),
        ),
    ]
