# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""RES line shortcuts to the linked subcontract MO and purchase order.

A RES move carries ``production_group_id``; the same record chain used
by the over-supply wizard (group -> subcontract MO -> IN receipt ->
PO) resolves the two documents per line. Fields are non-stored and
computed only for internal -> Subcontracting moves with an origin;
all other moves stay empty so ordinary pickings pay no extra queries.
The picking form shows two icon-only buttons (Drawing precedent) that
open the linked records for manual fixes when auto-growth is blocked.
"""

from collections import defaultdict

from odoo import _, api, fields, models


class StockMove(models.Model):
    """Icon shortcuts from a RES line to its MO and PO."""

    _inherit = "stock.move"

    matia_subcontract_mo_id = fields.Many2one(
        "mrp.production",
        string="Subcontract MO",
        compute="_compute_matia_subcontract_docs",
        store=False,
        readonly=True,
        help="Subcontract MO resolved through the production group. "
        "Empty when the line is not a RES line or the MO is ambiguous.",
    )
    matia_purchase_order_id = fields.Many2one(
        "purchase.order",
        string="Purchase Order",
        compute="_compute_matia_subcontract_docs",
        store=False,
        readonly=True,
        help="Purchase order resolved through the subcontract MO chain. "
        "Empty when the line is not a RES line or the PO is ambiguous.",
    )
    matia_mo_is_subcontract = fields.Boolean(
        string="Is Subcontract MO",
        compute="_compute_matia_subcontract_docs",
        store=False,
        readonly=True,
        help="Whether the linked MO was created from a subcontract BOM. "
        "The MO shortcut stays hidden for subcontract orders.",
    )

    @api.depends("production_group_id", "picking_id.origin")
    def _compute_matia_subcontract_docs(self):
        """Batch-resolve the linked MO and PO for RES lines.

        One grouped search per level (MOs, IN pickings, POs) covers the
        whole batch; lines that are not internal -> Subcontracting with
        an origin, or whose group maps to zero/multiple MOs, stay empty.
        The subcontract flag follows the linked MO's BOM type.

        @return: None (values are set on the records).
        """
        for move in self:
            move.matia_subcontract_mo_id = False
            move.matia_purchase_order_id = False
            move.matia_mo_is_subcontract = False
        res_moves = self.filtered(
            lambda m: m.production_group_id
            and m.picking_id
            and m.picking_id.origin
            and m.picking_id.picking_type_id.code == "internal"
            and m.picking_id.location_id.usage == "internal"
            and m.picking_id.location_dest_id.usage == "internal"
        )
        if not res_moves:
            return
        groups = res_moves.mapped("production_group_id")
        companies = res_moves.mapped("picking_id.company_id")
        mos = self.env["mrp.production"].search(
            [
                ("production_group_id", "in", groups.ids),
                ("company_id", "in", companies.ids),
            ]
        )
        mos_by_group = defaultdict(lambda: self.env["mrp.production"].browse())
        for mo in mos:
            mos_by_group[mo.production_group_id.id] += mo
        in_names = list({mo.origin for mo in mos if mo.origin})
        in_pickings = (
            self.env["stock.picking"].search(
                [
                    ("name", "in", in_names),
                    ("picking_type_id.code", "=", "incoming"),
                ]
            )
            if in_names
            else self.env["stock.picking"].browse()
        )
        in_by_name = {p.name: p for p in in_pickings if p.origin}
        po_names = list({p.origin for p in in_pickings if p.origin})
        orders = (
            self.env["purchase.order"].search([("name", "in", po_names)])
            if po_names
            else self.env["purchase.order"].browse()
        )
        order_by_name = {o.name: o for o in orders}
        for move in res_moves:
            group_mos = mos_by_group.get(move.production_group_id.id)
            if not group_mos or len(group_mos) != 1:
                continue
            mo = group_mos[0]
            move.matia_subcontract_mo_id = mo.id
            move.matia_mo_is_subcontract = bool(
                mo.bom_id and mo.bom_id.type == "subcontract"
            )
            in_pick = in_by_name.get(mo.origin)
            if not in_pick:
                continue
            order = order_by_name.get(in_pick.origin)
            if order and order.company_id.id == move.picking_id.company_id.id:
                move.matia_purchase_order_id = order.id

    def action_open_matia_subcontract_mo(self):
        """Open the linked subcontract MO in a form view.

        @return: ``ir.actions.act_window`` dict.
        """
        self.ensure_one()
        if not self.matia_subcontract_mo_id:
            from odoo.exceptions import UserError

            raise UserError(
                _("No linked subcontract MO for this line.")
            )
        return {
            "type": "ir.actions.act_window",
            "name": self.matia_subcontract_mo_id.display_name,
            "res_model": "mrp.production",
            "res_id": self.matia_subcontract_mo_id.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }

    def action_open_matia_purchase_order(self):
        """Open the linked purchase order in a form view.

        @return: ``ir.actions.act_window`` dict.
        """
        self.ensure_one()
        if not self.matia_purchase_order_id:
            from odoo.exceptions import UserError

            raise UserError(
                _("No linked purchase order for this line.")
            )
        return {
            "type": "ir.actions.act_window",
            "name": self.matia_purchase_order_id.display_name,
            "res_model": "purchase.order",
            "res_id": self.matia_purchase_order_id.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }
