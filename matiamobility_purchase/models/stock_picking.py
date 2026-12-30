# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Warn on over-supply (RES) and on component-free receipts (IN).

When a resupply transfer (internal Stock -> Subcontracting) carries more
than demanded, the transfer opens the over-supply wizard. Units extras
grow the PO + subcontract MO after confirmation; non-unit extras (e.g.
mm cutting allowance) are only noted and validation continues unchanged.

When an incoming subcontract receipt arrives with fewer components sent
than its bill of materials needs, validation is blocked until the
missing components are sent (RES): finished goods cannot be received
before their raw materials reached the subcontractor.
"""

import logging

from odoo import _, models
from odoo.exceptions import UserError
from odoo.tools import float_compare

from .res_oversupply_wizard import (
    _collect_oversupply,
    _collect_receipt_shortfalls,
    _open_subcontract_mo,
)
from .in_overreceipt_wizard import _collect_in_overreceipt

_logger = logging.getLogger(__name__)


class StockPicking(models.Model):
    """Intercept RES validation when components exceed demand."""

    _inherit = "stock.picking"

    def button_validate(self):
        """Grow over-receipts, block component-free receipts, handle over-supply.

        Incoming subcontract receipts validated beyond demand open the
        over-receipt wizard first (PO + subcontract MO grow together, the
        receipt stays open until the scaled RES is sent). Remaining
        incoming receipts are checked next: receiving finished goods
        without sending their components (RES) is refused with the
        missing quantities. Batch validation with growth or over-supply
        involved is refused so no picking is silently skipped: validate
        such transfers one by one.

        @return: wizard window action on growth/over-supply, else standard result.
        """
        if self.env.context.get("skip_oversupply_check"):
            return super().button_validate()
        if len(self) > 1:
            for picking in self:
                over = _collect_in_overreceipt(self.env, picking)
                if over:
                    raise UserError(
                        self.env._(
                            "Validate transfers one by one when over-receipt "
                            "is involved (%s)."
                        )
                        % picking.name
                    )
            for picking in self:
                shortfalls = _collect_receipt_shortfalls(self.env, picking)
                if shortfalls:
                    raise UserError("\n".join(shortfalls))
            for picking in self:
                candidates, blocks = _collect_oversupply(self.env, picking)
                if candidates or blocks:
                    raise UserError(
                        self.env._(
                            "Validate transfers one by one when over-supply "
                            "is involved (%s)."
                        )
                        % picking.name
                    )
            return super().button_validate()
        for picking in self:
            over = _collect_in_overreceipt(self.env, picking)
            if over:
                if not (
                    self.env.user.has_group("purchase.group_purchase_user")
                    or self.env.user.has_group("mrp.group_mrp_user")
                ):
                    raise UserError(
                        self.env._(
                            "Over-receipt growth needs Purchase or Manufacturing "
                            "rights; ask a responsible user."
                        )
                    )
                wizard = self.env["matiamobility.in.overreceipt.wizard"].create(
                    {"picking_id": picking.id}
                )
                for cand in over:
                    line = cand["po_line"]
                    order = cand["order"]
                    mo = cand["mo"]
                    self.env["matiamobility.in.overreceipt.wizard.line"].create(
                        {
                            "wizard_id": wizard.id,
                            "finished_id": line.product_id.id,
                            "po_line_id": line.id,
                            "order_id": order.id,
                            "mo_id": mo.id,
                            "move_id": cand["move"].id,
                            "demand_qty": cand["demand_f"],
                            "demand_uom": line.product_id.uom_id.display_name,
                            "sending_qty": cand["done_f"],
                            "extra_qty": cand["excess_f"],
                            "delta_qty": cand["excess_line"],
                            "new_po_qty": cand["new_po_qty"],
                            "new_mo_qty": cand["new_mo_qty"],
                            "amount_delta": cand["excess_line"] * line.price_unit,
                        }
                    )
                return {
                    "type": "ir.actions.act_window",
                    "name": self.env._("Confirm Over-Receipt"),
                    "res_model": "matiamobility.in.overreceipt.wizard",
                    "res_id": wizard.id,
                    "view_mode": "form",
                    "target": "new",
                }
        for picking in self:
            shortfalls = _collect_receipt_shortfalls(self.env, picking)
            if shortfalls:
                raise UserError("\n".join(shortfalls))
        for picking in self:
            candidates, blocks = _collect_oversupply(self.env, picking)
            if blocks:
                raise UserError("\n".join(blocks))
            if not candidates:
                continue
            if not (
                self.env.user.has_group("purchase.group_purchase_user")
                or self.env.user.has_group("mrp.group_mrp_user")
            ):
                raise UserError(
                    self.env._(
                        "Over-supply growth needs Purchase or Manufacturing "
                        "rights; ask a responsible user."
                    )
                )
            wizard = self.env["matiamobility.res.oversupply.wizard"].create(
                {"picking_id": picking.id}
            )
            for cand in candidates:
                comp = cand["component"]
                if cand.get("allowance"):
                    self.env["matiamobility.res.oversupply.wizard.line"].create(
                        {
                            "wizard_id": wizard.id,
                            "is_allowance": True,
                            "component_id": comp.id,
                            "order_id": cand["order"].id,
                            "demand_qty": cand["demand_c"],
                            "demand_uom": comp.uom_id.display_name,
                            "sending_qty": cand["done_c"],
                            "extra_qty": cand["extra_c"],
                        }
                    )
                    continue
                line = cand["po_line"]
                order = cand["order"]
                delta = cand["delta_finished"]
                new_po = line.product_qty + delta
                mo = False
                new_mo = 0.0
                if order.state == "purchase":
                    mo, reason = _open_subcontract_mo(line)
                    if reason:
                        raise UserError(reason)
                    if mo.state not in ("confirmed", "progress"):
                        raise UserError(
                            self.env._("Subcontract MO %s is no longer open (state: %s).")
                            % (mo.name, mo.state)
                        )
                    if (
                        float_compare(
                            mo.qty_produced,
                            0.0,
                            precision_rounding=mo.product_uom_id.rounding,
                        )
                        > 0
                    ):
                        raise UserError(
                            self.env._("Subcontract MO %s already produced; handle it manually.")
                            % mo.name
                        )
                    new_mo = mo.product_qty + line.product_uom_id._compute_quantity(
                        delta,
                        mo.product_uom_id,
                        rounding_method="HALF-UP",
                    )
                self.env["matiamobility.res.oversupply.wizard.line"].create(
                    {
                        "wizard_id": wizard.id,
                        "component_id": comp.id,
                        "finished_id": line.product_id.id,
                        "po_line_id": line.id,
                        "mo_id": mo.id if mo else False,
                        "demand_qty": cand["demand_c"],
                        "demand_uom": comp.uom_id.display_name,
                        "sending_qty": cand["done_c"],
                        "extra_qty": cand["extra_c"],
                        "delta_qty": line.product_uom_id._compute_quantity(
                            delta,
                            line.product_id.uom_id,
                            rounding_method="HALF-UP",
                        ),
                        "new_po_qty": new_po,
                        "new_mo_qty": new_mo,
                        "amount_delta": delta * line.price_unit,
                    }
                )
            return {
                "type": "ir.actions.act_window",
                "name": self.env._("Confirm Over-Supply"),
                "res_model": "matiamobility.res.oversupply.wizard",
                "res_id": wizard.id,
                "view_mode": "form",
                "target": "new",
            }
        return super().button_validate()

    def _action_done(self):
        """Run the subcontract component gate at the final choke point.

        Controlled by ``ir.config_parameter``
        ``matiamobility_purchase.subcontract_gate_mode``:

        * ``shadow`` (default): log shortfalls without blocking so existing
          chains can be audited before enforcement.
        * ``enforce``: block non-managers with ``UserError``; purchase
          managers bypass with an audit note in the chatter.
        """
        if not self.env.context.get("skip_oversupply_check"):
            mode = (
                self.env["ir.config_parameter"]
                .sudo()
                .get_param(
                    "matiamobility_purchase.subcontract_gate_mode", "shadow"
                )
            )
            if mode in ("shadow", "enforce"):
                is_manager = self.env.user.has_group(
                    "purchase.group_purchase_manager"
                )
                for picking in self:
                    shortfalls = _collect_receipt_shortfalls(self.env, picking)
                    if not shortfalls:
                        continue
                    details = "\n".join(shortfalls)
                    if mode == "shadow":
                        _logger.warning(
                            "Subcontract gate (shadow) flagged %s:\n%s",
                            picking.name,
                            details,
                        )
                        continue
                    if is_manager:
                        picking.message_post(
                            body=self.env._(
                                "Subcontract component gate bypassed by "
                                "%(user)s (Purchase Manager):\n%(details)s",
                                user=self.env.user.display_name,
                                details=details,
                            ),
                            subtype_xmlid="mail.mt_note",
                        )
                        continue
                    raise UserError(details)
        return super()._action_done()
