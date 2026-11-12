# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Note RES over-supply as allowance instead of growing PO + MO.

A RES (internal Stock -> Subcontracting) move may carry a larger done
quantity than its demand (e.g. the vendor is deliberately sent extra
for cutting share or waste). The extra stays at the subcontractor as
allowance: PO and MO quantities are never touched, so short receipts
can no longer create phantom stock and cross-UoM conversions cannot
overshoot.

The purchase order is resolved per move through the record chain
(move production group -> subcontract MO -> its IN receipt picking ->
the PO), so transfers that merge several sources validate line by
line. A move without a production group falls back to the picking
origin only when it names a single PO. Moves whose PO cannot be
resolved are blocked with a manual-handling note.
"""

from odoo import _, fields, models
from odoo.exceptions import UserError


def _resolve_order(env, move, picking):
    """Follow the record chain from a RES move to its purchase order.

    Primary path is per move: production group -> subcontract MO ->
    its origin (the IN receipt picking name) -> that picking's origin
    (the PO name) -> the purchase order. No origin-string parsing, so
    merged (comma-joined) picking origins resolve line by line.
    Group-less moves fall back to the picking origin only when it
    names a single PO (e.g. RES sent for a draft order with no MO yet).

    @param env: Odoo environment.
    @param move: ``stock.move`` record (single).
    @param picking: ``stock.picking`` record (single).
    @return: ``purchase.order`` record (maybe empty).
    """
    Order = env["purchase.order"]
    company = picking.company_id
    group = move.production_group_id
    if group:
        mos = env["mrp.production"].search(
            [
                ("production_group_id", "=", group.id),
                ("company_id", "=", company.id),
            ]
        )
        for mo in mos:
            if not mo.origin:
                continue
            in_pick = env["stock.picking"].search(
                [
                    ("name", "=", mo.origin),
                    ("picking_type_id.code", "=", "incoming"),
                    ("company_id", "=", company.id),
                ],
                limit=1,
            )
            if not in_pick or not in_pick.origin:
                continue
            order = Order.search(
                [
                    ("name", "=", in_pick.origin),
                    ("company_id", "=", company.id),
                ],
                limit=1,
            )
            if order:
                return order
    if picking.origin and "," not in picking.origin:
        return Order.search(
            [
                ("name", "=", picking.origin),
                ("company_id", "=", company.id),
            ],
            limit=1,
        )
    return Order


def _collect_oversupply(env, picking):
    """Find over-supplied components on a RES picking.

    Only internal -> internal pickings with an origin are considered;
    plain internal transfers without origin pass through untouched.
    Each move whose validated (done) quantity exceeds its demand is an
    allowance candidate, attributed per move through the record chain,
    so multi-source (merged-origin) transfers work line by line. Moves
    whose purchase order cannot be resolved are reported as blocks.

    @param picking: ``stock.picking`` record (single).
    @return: tuple (candidates, blocks) where candidates describe the
        allowance per component and blocks hold manual-handling notes.
    """
    candidates = []
    blocks = []
    if picking.picking_type_id.code != "internal":
        return candidates, blocks
    if picking.location_id.usage != "internal":
        return candidates, blocks
    if picking.location_dest_id.usage != "internal":
        return candidates, blocks
    if not picking.origin:
        return candidates, blocks
    for move in picking.move_ids.filtered(
        lambda m: m.state not in ("done", "cancel") and m.product_id
    ):
        done = move.quantity or 0.0
        if move.product_uom.compare(done, 0.0) <= 0:
            continue
        demand_c = move.product_uom._compute_quantity(
            move.product_uom_qty, move.product_id.uom_id, rounding_method="HALF-UP"
        )
        done_c = move.product_uom._compute_quantity(
            done, move.product_id.uom_id, rounding_method="HALF-UP"
        )
        if move.product_id.uom_id.compare(done_c, demand_c) <= 0:
            continue
        comp = move.product_id
        order = _resolve_order(env, move, picking)
        if not order:
            blocks.append(
                _(
                    "%s: purchase order not found; "
                    "resolve over-supply manually."
                )
                % comp.display_name
            )
            continue
        candidates.append(
            {
                "component": comp,
                "move": move,
                "order": order,
                "demand_c": demand_c,
                "done_c": done_c,
                "extra_c": done_c - demand_c,
            }
        )
    return candidates, blocks


class ResOversupplyWizardLine(models.TransientModel):
    """One over-supplied component noted as allowance."""

    _name = "matiamobility.res.oversupply.wizard.line"
    _description = "RES Over-Supply Allowance Line"

    wizard_id = fields.Many2one(
        "matiamobility.res.oversupply.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    component_id = fields.Many2one(
        "product.product", string="Component", required=True, readonly=True
    )
    order_id = fields.Many2one(
        "purchase.order", string="Purchase Order", required=True, readonly=True
    )
    demand_qty = fields.Float(string="Demanded", readonly=True)
    demand_uom = fields.Char(string="Demand UoM", readonly=True)
    sending_qty = fields.Float(string="Sending", readonly=True)
    extra_qty = fields.Float(string="Extra", readonly=True)


class ResOversupplyWizard(models.TransientModel):
    """Confirm RES over-supply as allowance (PO/MO stay unchanged)."""

    _name = "matiamobility.res.oversupply.wizard"
    _description = "RES Over-Supply Confirmation"

    picking_id = fields.Many2one(
        "stock.picking", string="Transfer", required=True, ondelete="cascade"
    )
    line_ids = fields.One2many(
        "matiamobility.res.oversupply.wizard.line",
        "wizard_id",
        string="Over-Supplied Components",
    )

    def action_confirm(self):
        """Note the allowance in chatter and resume validation.

        Nothing is grown: PO and MO quantities stay untouched, the
        extra stays at the subcontractor as cutting-share/waste
        allowance.

        @return: the picking validation result.
        """
        self.ensure_one()
        picking = self.picking_id
        if picking.state in ("done", "cancel"):
            raise UserError(_("Transfer %s is already closed.") % picking.name)
        user = self.env.user.display_name
        details = []
        for wiz_line in self.line_ids:
            details.append(
                _(
                    "%(comp)s demand %(dem)g, sent %(sent)g (+%(extra)g) "
                    "for %(po)s."
                )
                % {
                    "comp": wiz_line.component_id.display_name,
                    "dem": wiz_line.demand_qty,
                    "sent": wiz_line.sending_qty,
                    "extra": wiz_line.extra_qty,
                    "po": wiz_line.order_id.display_name,
                }
            )
        picking.message_post(
            body=_(
                "Over-supply sent as allowance, no PO/MO change "
                "(approved by %(user)s): %(details)s"
            )
            % {"user": user, "details": " ".join(details)}
        )
        return picking.with_context(skip_oversupply_check=True).button_validate()
