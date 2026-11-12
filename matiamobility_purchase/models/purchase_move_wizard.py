# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Choose the destination when moving a PO line.

Single entry point for the line-level move button: the user picks
in-house manufacturing (draft MO, existing flow) or another confirmed
purchase order (full-quantity subcontract transfer). The wizard only
collects the choice; the work stays in ``purchase.order.line`` so the
existing guards and chain handling are reused.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .common import find_supplierinfo


class PurchaseMoveWizard(models.TransientModel):
    """Ask where a subcontract PO line should move."""

    _name = "matiamobility.purchase.move.wizard"
    _description = "PO Line Move Destination"

    po_line_id = fields.Many2one(
        "purchase.order.line", string="Source Line", required=True,
        readonly=True, ondelete="cascade",
    )
    target_kind = fields.Selection(
        [("mo", "In-House Manufacturing"), ("po", "Another Purchase Order")],
        string="Destination",
        required=True,
        default="mo",
    )
    target_po_id = fields.Many2one(
        "purchase.order",
        string="Target PO",
        ondelete="cascade",
        domain="[('state', '=', 'purchase')]",
    )
    price_unit = fields.Float(string="Unit Price", digits="Product Price")
    date_planned = fields.Datetime(
        string="Planned Date", default=lambda self: fields.Datetime.now()
    )

    @api.onchange("target_kind", "target_po_id")
    def _onchange_target_po_id(self):
        """Default the price from the target vendor's supplierinfo.

        @return: None (sets price_unit).
        """
        if self.target_kind != "po":
            return
        line = self.po_line_id
        target = self.target_po_id
        if not line or not line.product_id or not target or not target.partner_id:
            return
        info = find_supplierinfo(self.env, target.partner_id, line.product_id)
        if info:
            self.price_unit = info.price

    def action_confirm(self):
        """Dispatch to the chosen destination.

        @return: window action opening the new MO or the target PO.
        """
        self.ensure_one()
        line = self.po_line_id
        if not line or not line.exists():
            raise UserError(_("Source line is no longer available."))
        if self.target_kind == "mo":
            return line.action_convert_to_mo()
        target = self.target_po_id
        if not target:
            raise UserError(_("Select the target purchase order."))
        return line.action_move_to_other_po(
            target, price_unit=self.price_unit, date_planned=self.date_planned
        )
