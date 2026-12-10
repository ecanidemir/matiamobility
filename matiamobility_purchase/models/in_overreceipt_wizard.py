# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Grow PO + subcontract MO when a receipt arrives beyond demand.

A subcontract receipt (incoming) whose done quantity exceeds its demand
opens a confirmation wizard instead of validating silently: the extra
finished units need the PO line and the subcontract MO to grow together
(the MO growth scales the RES demand through the standard
quantity-change flow), and the extra components must still be sent
first — so this validation stops here. After confirming, validate the
RES transfer(s), then re-validate the receipt (the component gate
covers the grown quantities).

Scope: single-component and multi-component subcontract BOMs alike
(the need scales per component, no balance question arises here),
Units finished products only. Anything unattributable or already
touched is left to the component gate or to manual handling instead of
guessing.
"""

from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare

from .common import find_bom
from .res_oversupply_wizard import _resolve_receipt_line


def _collect_in_overreceipt(env, picking):
    """Find subcontract receipt moves validated beyond demand.

    Only incoming pickings are considered. Each open receipt move of a
    Units finished product with a subcontract BOM and exactly one open linked
    subcontract MO contributes its done-minus-demand excess. Moves that
    cannot be attributed (no purchase line, no subcontract BOM,
    ambiguous or missing subcontract MO, non-purchase order,
    non-storable/service) are skipped, never proposed, so unusual flows
    fall through to the component gate or to manual handling.

    @param env: Odoo environment.
    @param picking: ``stock.picking`` record (single).
    @return: list of growth plans per line (empty when receivable).
    """
    candidates = []
    if picking.picking_type_id.code != "incoming":
        return candidates
    if picking.state in ("done", "cancel"):
        return candidates
    unit_uom = env.ref("uom.product_uom_unit", raise_if_not_found=False)
    for move in picking.move_ids.filtered(
        lambda m: m.state not in ("done", "cancel") and m.product_id
    ):
        finished = move.product_id
        if finished.type in ("service", "combo"):
            continue
        if "is_storable" in move._fields and not move.is_storable:
            continue
        if (
            not unit_uom
            or finished.uom_id.id != unit_uom.id
            or move.product_uom.id != unit_uom.id
        ):
            continue
        order, line = _resolve_receipt_line(env, move, picking, finished)
        if not line or not order:
            continue
        if order.state != "purchase":
            continue
        bom = find_bom(env, line.product_id, "subcontract", order.company_id)
        if not bom:
            continue
        sub_mos = (
            line.move_ids.filtered(lambda m: m.is_subcontract)
            .move_orig_ids.production_id
        ).filtered(lambda m: m.state in ("confirmed", "progress"))
        if len(sub_mos) != 1:
            continue
        mo = sub_mos[0]
        try:
            done_f = move.product_uom._compute_quantity(
                move.quantity or 0.0, finished.uom_id, rounding_method="HALF-UP"
            )
            demand_f = move.product_uom._compute_quantity(
                move.product_uom_qty, finished.uom_id, rounding_method="HALF-UP"
            )
        except Exception:
            continue
        if finished.uom_id.compare(done_f - demand_f, 0.0) <= 0:
            continue
        excess_f = done_f - demand_f
        try:
            excess_line = finished.uom_id._compute_quantity(
                excess_f, line.product_uom_id, rounding_method="HALF-UP"
            )
            new_po = line.product_qty + excess_line
            excess_mo = finished.uom_id._compute_quantity(
                excess_f, mo.product_uom_id, rounding_method="HALF-UP"
            )
            new_mo = mo.product_qty + excess_mo
        except Exception:
            continue
        candidates.append(
            {
                "move": move,
                "order": order,
                "po_line": line,
                "mo": mo,
                "bom": bom,
                "demand_f": demand_f,
                "done_f": done_f,
                "excess_f": excess_f,
                "excess_line": excess_line,
                "new_po_qty": new_po,
                "new_mo_qty": new_mo,
            }
        )
    return candidates


class InOverreceiptWizardLine(models.TransientModel):
    """One over-received finished product and its PO/MO growth plan."""

    _name = "matiamobility.in.overreceipt.wizard.line"
    _description = "IN Over-Receipt Growth Line"

    wizard_id = fields.Many2one(
        "matiamobility.in.overreceipt.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    finished_id = fields.Many2one(
        "product.product", string="Finished Product", readonly=True
    )
    po_line_id = fields.Many2one(
        "purchase.order.line", string="PO Line", readonly=True
    )
    order_id = fields.Many2one(
        "purchase.order", string="Purchase Order", readonly=True
    )
    mo_id = fields.Many2one("mrp.production", string="Subcontract MO", readonly=True)
    move_id = fields.Many2one(
        "stock.move",
        string="Receipt Line",
        readonly=True,
        help="The over-received receipt move this plan grows; its demand "
        "is aligned with its done quantity before the PO line grows.",
    )
    demand_qty = fields.Float(string="Demanded", readonly=True)
    demand_uom = fields.Char(string="Demand UoM", readonly=True)
    sending_qty = fields.Float(string="Received Qty", readonly=True)
    extra_qty = fields.Float(string="Extra", readonly=True)
    delta_qty = fields.Float(string="Extra Finished", readonly=True)
    new_po_qty = fields.Float(string="New PO Qty", readonly=True)
    new_mo_qty = fields.Float(string="New MO Qty", readonly=True)
    amount_delta = fields.Float(string="Cost Impact", readonly=True)


class InOverreceiptWizard(models.TransientModel):
    """Confirm IN over-receipt (grow PO + subcontract MO, halt receipt)."""

    _name = "matiamobility.in.overreceipt.wizard"
    _description = "IN Over-Receipt Confirmation"

    picking_id = fields.Many2one(
        "stock.picking", string="Transfer", required=True, ondelete="cascade"
    )
    line_ids = fields.One2many(
        "matiamobility.in.overreceipt.wizard.line",
        "wizard_id",
        string="Over-Received Products",
    )

    def action_confirm(self):
        """Grow PO lines + subcontract MOs, point at RES, halt receipt.

        Guards are re-checked here so a stale wizard cannot apply a
        half-valid plan. Only confirmed POs reach this point: first the
        over-received moves of this picking grow their demand to their
        done quantity (so the standard PO write finds no missing
        receipt and opens no second move), then the line grows and the
        MO grows (standard quantity-change flow scales the RES
        demand). The receipt validation that opened this wizard never
        resumes in this call: the grown component need must be sent
        (RES) and the component gate re-evaluates the grown quantities
        on the next validation.

        @return: window action reopening the receipt transfer.
        """
        self.ensure_one()
        picking = self.picking_id
        if picking.state in ("done", "cancel"):
            raise UserError(_("Transfer %s is already closed.") % picking.name)
        user = self.env.user.display_name
        grown = {}
        for wiz_line in self.line_ids:
            line = wiz_line.po_line_id
            order = line.order_id
            if order.state != "purchase":
                raise UserError(
                    _("PO %s is no longer editable (state: %s).")
                    % (order.name, order.state)
                )
            mos = (
                line.move_ids.filtered(lambda m: m.is_subcontract)
                .move_orig_ids.production_id
            ).filtered(lambda m: m.state in ("confirmed", "progress"))
            if len(mos) != 1:
                raise UserError(
                    _("Subcontract MO for %s was not found; close it manually.")
                    % line.product_id.display_name
                )
            mo = mos[0]
            if (
                float_compare(
                    mo.qty_produced, 0.0, precision_rounding=mo.product_uom_id.rounding
                )
                > 0
            ):
                raise UserError(
                    _("Subcontract MO %s already produced; handle it manually.")
                    % mo.name
                )
            if any(m.state == "done" for m in mo.move_raw_ids):
                raise UserError(
                    _(
                        "Components for %s were already sent to the "
                        "subcontractor (done RES); handle it manually."
                    )
                    % line.product_id.display_name
                )
            new_po = wiz_line.new_po_qty
            if line.id in grown:
                if line.product_uom_id.compare(new_po, grown[line.id]) != 0:
                    raise UserError(
                        _("Conflicting growth plan for %s.")
                        % line.product_id.display_name
                    )
                continue
            if line.product_uom_id.compare(new_po, line.product_qty) <= 0:
                raise UserError(
                    _("Nothing to grow for %s.") % line.product_id.display_name
                )
            old_po = line.product_qty
            old_mo = mo.product_qty
            # Align the over-received move with its done quantity BEFORE
            # growing the PO line: the standard receipt sync counts open
            # moves by demand, so without this it would open a second
            # receipt move for the extra quantity. do_not_unreserve keeps
            # the picked reservation untouched. After the alignment the
            # grown need is already covered here.
            move = wiz_line.move_id
            if (
                move
                and move.picking_id.id == picking.id
                and move.state not in ("done", "cancel")
                and move.product_uom.compare(move.quantity, move.product_uom_qty)
                > 0
            ):
                move.with_context(do_not_unreserve=True).write(
                    {"product_uom_qty": move.quantity}
                )
            line.write({"product_qty": new_po})
            grown[line.id] = new_po
            order.message_post(
                body=_(
                    "Over-receipt on %(picking)s approved by %(user)s: "
                    "demand %(dem)g, received %(sent)g (+%(extra)g). "
                    "%(finished)s PO line %(old)g -> %(new)g "
                    "(+%(delta)g @ %(price)g %(curr)s)."
                )
                % {
                    "picking": picking.name,
                    "user": user,
                    "dem": wiz_line.demand_qty,
                    "sent": wiz_line.sending_qty,
                    "extra": wiz_line.extra_qty,
                    "finished": wiz_line.finished_id.display_name,
                    "old": old_po,
                    "new": new_po,
                    "delta": wiz_line.delta_qty,
                    "price": line.price_unit,
                    "curr": order.currency_id.display_name,
                },
            )
            if mo.product_uom_id.compare(wiz_line.new_mo_qty, mo.product_qty) > 0:
                self.env["change.production.qty"].create(
                    {"mo_id": mo.id, "product_qty": wiz_line.new_mo_qty}
                ).change_prod_qty()
            mo.message_post(
                body=_(
                    "Quantity grown %(old)g -> %(new)g (+%(delta)g) from "
                    "IN %(picking)s over-receipt "
                    "(demand %(dem)g, received %(sent)g). "
                    "PO %(po)s updated. Approved by %(user)s."
                )
                % {
                    "old": old_mo,
                    "new": mo.product_qty,
                    "delta": mo.product_qty - old_mo,
                    "picking": picking.name,
                    "dem": wiz_line.demand_qty,
                    "sent": wiz_line.sending_qty,
                    "po": order.name,
                    "user": user,
                },
            )
        picking.message_post(
            body=_(
                "Over-receipt approved by %(user)s: PO/MO grown for "
                "%(n)s product(s). Validate the RES transfer(s) first, "
                "then re-validate this receipt."
            )
            % {"user": user, "n": len(self.line_ids)},
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": "stock.picking",
            "res_id": picking.id,
            "view_mode": "form",
            "target": "current",
        }
