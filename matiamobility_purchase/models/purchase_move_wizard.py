# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Choose the destination when moving a PO line.

Single entry point for the line-level move button: the user picks
in-house manufacturing (draft MO, existing flow, only offered when the
product has a bill of materials) or another confirmed purchase order
(full-quantity transfer, receipt-only for BOM-less normal products).
The wizard only collects the choice; the work stays in
``purchase.order.line`` so the existing guards and chain handling are
reused.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .common import conversion_block_reason, find_bom, find_supplierinfo


class PurchaseMoveWizard(models.TransientModel):
    """Ask where a PO line should move."""

    _name = "matiamobility.purchase.move.wizard"
    _description = "PO Line Move Destination"

    po_line_id = fields.Many2one(
        "purchase.order.line", string="Source Line", required=True,
        readonly=True, ondelete="cascade",
    )
    x_has_bom_option = fields.Boolean(
        string="Has Manufacturing Option",
        compute="_compute_x_has_bom_option",
        store=False,
    )
    target_po_id = fields.Many2one(
        "purchase.order",
        string="Target PO",
        ondelete="cascade",
        domain="[('state', 'in', ('draft', 'sent', 'purchase'))]",
    )
    price_unit = fields.Float(string="Unit Price", digits="Product Price")
    date_planned = fields.Datetime(
        string="Planned Date", default=lambda self: fields.Datetime.now()
    )

    @api.depends("po_line_id")
    def _compute_x_has_bom_option(self):
        """Show the in-house button only when manufacturing is possible.

        True when the line product has a subcontract or normal BOM and
        the conversion blocklist does not rule it out. BOM-less normal
        products move PO-to-PO only.

        @return: None (sets computed field).
        """
        for wiz in self:
            line = wiz.po_line_id
            if not line or not line.product_id:
                wiz.x_has_bom_option = False
                continue
            company = line.order_id.company_id or line.env.company
            if conversion_block_reason(company, line.product_id):
                wiz.x_has_bom_option = False
                continue
            wiz.x_has_bom_option = bool(
                find_bom(line.env, line.product_id, "subcontract", company)
                or find_bom(line.env, line.product_id, "normal", company)
            )

    @api.onchange("target_po_id")
    def _onchange_target_po_id(self):
        """Default the price from the target line or vendor supplierinfo.

        When the target already holds the product, its line price wins
        (growing must not silently reprice); otherwise the vendor's
        supplierinfo price is offered. The user can still override it,
        and the wizard price always applies to the target line.

        @return: None (sets price_unit).
        """
        target = self.target_po_id
        line = self.po_line_id
        if not target or not line or not line.product_id:
            return
        existing = target.order_line.filtered(
            lambda l: not l.display_type
            and l.product_id.id == line.product_id.id
            and l.product_uom_id.id == line.product_uom_id.id
        )[:1]
        if not existing:
            existing = target.order_line.filtered(
                lambda l: not l.display_type
                and l.product_id.id == line.product_id.id
            )[:1]
        if existing:
            self.price_unit = existing[:1].price_unit
            return
        if not target.partner_id:
            self.price_unit = 0.0
            return
        info = find_supplierinfo(
            self.env, target.partner_id, line.product_id, target.company_id
        )
        self.price_unit = info.price if info else 0.0

    def action_confirm_mo(self):
        """Move the line to in-house manufacturing.

        @return: window action opening the new manufacturing order.
        """
        self.ensure_one()
        line = self.po_line_id
        if not line or not line.exists():
            raise UserError(self.env._("Source line is no longer available."))
        if not self.x_has_bom_option:
            raise UserError(
                self.env._("This line has no bill of materials; in-house manufacturing is not available.")
            )
        return line.action_convert_to_mo()

    def action_confirm_po(self):
        """Move the line to the selected purchase order.

        @return: window action opening the target purchase order.
        """
        self.ensure_one()
        line = self.po_line_id
        if not line or not line.exists():
            raise UserError(self.env._("Source line is no longer available."))
        target = self.target_po_id
        if not target:
            raise UserError(self.env._("Select the target purchase order."))
        return line.action_move_to_other_po(
            target, price_unit=self.price_unit, date_planned=self.date_planned
        )
