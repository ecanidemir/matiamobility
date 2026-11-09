# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Wizard: pick the vendor when an MO has no previous PO to reuse."""

from odoo import _, fields, models
from odoo.exceptions import UserError


class PurchaseConvertWizard(models.TransientModel):
    """Ask vendor/price/date, then move the MO to subcontract purchase."""

    _name = "matiamobility.purchase.convert.wizard"
    _description = "Fason Tedarik Seçimi"

    mo_id = fields.Many2one(
        "mrp.production", string="Üretim Emri", required=True, ondelete="cascade"
    )
    partner_id = fields.Many2one("res.partner", string="Tedarikçi", required=True)
    price_unit = fields.Float(string="Birim Fiyat", default=0.0)
    date_planned = fields.Datetime(
        string="Planlanan Tarih", default=lambda self: fields.Datetime.now()
    )

    def action_confirm(self):
        """Create the draft PO from the wizard values, cancel the MO.

        @return: window action opening the draft PO.
        """
        self.ensure_one()
        if not self.partner_id:
            raise UserError(_("Tedarikçi seçilmedi."))
        po = self.mo_id._convert_to_subcontract_po(
            self.partner_id, self.price_unit, self.date_planned
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": "purchase.order",
            "res_id": po.id,
            "view_mode": "form",
            "target": "current",
        }
