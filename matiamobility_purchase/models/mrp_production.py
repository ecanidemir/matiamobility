# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Move a normal manufacturing order to subcontract purchase.

The MO must be untouched (nothing produced, no done raw moves). The new
purchase order is always a draft; confirming it rebuilds the standard
subcontract chain (RES + subcontract MO). The previous PO is reused as
the vendor/price source when the MO came from one (MO origin points at
the receipt picking whose origin is the PO); otherwise a wizard asks.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare

from .common import conversion_block_reason, copy_bom_for_type, find_bom, find_supplierinfo


class MrpProduction(models.Model):
    """Add subcontract conversion to manufacturing orders."""

    _inherit = "mrp.production"

    x_convertible_to_sub = fields.Boolean(
        string="Convertible to Subcontract",
        compute="_compute_x_convertible_to_sub",
        store=False,
    )

    @api.depends("subcontractor_id", "product_id", "company_id", "state", "bom_id")
    def _compute_x_convertible_to_sub(self):
        """Flag MOs that can move to subcontract purchase.

        Convertible means an open normal MO whose company and product
        category allow conversion and which has (or can copy) a
        subcontract BOM.

        @return: None (sets computed field).
        """
        for mo in self:
            if (
                mo.subcontractor_id
                or mo.state in ("done", "cancel")
                or not mo.product_id
                or conversion_block_reason(mo.company_id, mo.product_id)
            ):
                mo.x_convertible_to_sub = False
                continue
            mo.x_convertible_to_sub = bool(
                find_bom(mo.env, mo.product_id, "subcontract", mo.company_id)
                or (
                    mo.bom_id
                    and mo.bom_id.type in ("normal", "subcontract")
                )
            )

    def action_convert_to_subcontract(self):
        """Move this MO to subcontract purchase (old PO or wizard).

        A missing subcontract BOM is auto-copied from the MO's normal BOM
        on first use (never converted in place).

        @return: window action opening the draft PO, or the wizard.
        """
        self.ensure_one()
        self._check_convertible()
        finished = self.product_id
        sub_bom = find_bom(self.env, finished, "subcontract", self.company_id)
        if not sub_bom:
            if self.bom_id and self.bom_id.type == "subcontract":
                sub_bom = self.bom_id
            elif not (self.bom_id and self.bom_id.type == "normal"):
                raise UserError(
                    self.env._("Product %s has no BOM; component list not found for subcontracting.")
                    % finished.display_name
                )
        partner, price = self._find_previous_vendor(finished)
        if not partner:
            return {
                "type": "ir.actions.act_window",
                "res_model": "matiamobility.purchase.convert.wizard",
                "view_mode": "form",
                "target": "new",
                "context": {"default_mo_id": self.id},
            }
        po = self._convert_to_subcontract_po(partner, price, False)
        return {
            "type": "ir.actions.act_window",
            "res_model": "purchase.order",
            "res_id": po.id,
            "view_mode": "form",
            "target": "current",
        }

    def _check_convertible(self):
        """Guard: only convertible, untouched, open MOs can move.

        Covers state, prior production, consumed raws and the
        company/category blocklist (so future callers inherit it).

        @return: None (raises on violation).
        """
        self.ensure_one()
        if self.subcontractor_id:
            raise UserError(self.env._("This MO is already a subcontract manufacturing order."))
        if self.state in ("done", "cancel"):
            raise UserError(
                self.env._("This MO can no longer be converted (state: %s).") % self.state
            )
        blocked = conversion_block_reason(self.company_id, self.product_id)
        if blocked:
            raise UserError(blocked)
        if (
            float_compare(
                self.qty_produced,
                0.0,
                precision_rounding=self.product_uom_id.rounding,
            )
            > 0
        ):
            raise UserError(self.env._("This MO already has produced quantities; please close it manually first."))
        if any(m.state == "done" for m in self.move_raw_ids):
            raise UserError(
                self.env._("This MO has consumed raw materials; please return them manually first.")
            )

    def _find_previous_vendor(self, finished):
        """Find the vendor/price of the PO this MO came from, if any.

        Two origin shapes are resolved: a direct PO name (set by the
        PO-to-MO conversion) and the standard chain where the MO's origin
        is the receipt picking whose own origin is the PO (verified on
        staging 2026-11-09).

        @param finished: ``product.product`` being moved (single).
        @return: tuple (partner record or False, price float).
        """
        self.ensure_one()
        if not self.origin:
            return False, 0.0
        prev = self.env["purchase.order"].search(
            [
                ("name", "=", self.origin),
                ("company_id", "=", self.company_id.id),
            ],
            limit=1,
        )
        if not prev:
            picking = self.env["stock.picking"].search(
                [
                    ("name", "=", self.origin),
                    ("company_id", "=", self.company_id.id),
                ],
                limit=1,
            )
            if picking and picking.origin:
                prev = self.env["purchase.order"].search(
                    [
                        ("name", "=", picking.origin),
                        ("company_id", "=", self.company_id.id),
                    ],
                    limit=1,
                )
        if not prev or not prev.partner_id:
            return False, 0.0
        info = find_supplierinfo(
            self.env, prev.partner_id, finished, self.company_id
        )
        return prev.partner_id, info.price if info else 0.0

    def _convert_to_subcontract_po(self, partner, price_unit, date_planned):
        """Create the draft PO, cancel the MO, link both chatters.

        The PO is created first so a failure never leaves a cancelled MO
        without its replacement. A missing subcontract BOM is auto-copied
        from the MO's normal BOM (the vendor is registered on the copy,
        which the standard PO-confirm flow requires).

        @param partner: ``res.partner`` vendor (single).
        @param price_unit: unit price for the PO line.
        @param date_planned: planned date for the PO line (False = now).
        @return: created ``purchase.order`` record.
        """
        self.ensure_one()
        self._check_convertible()
        finished = self.product_id
        sub_bom = find_bom(self.env, finished, "subcontract", self.company_id)
        if not sub_bom and self.bom_id and self.bom_id.type == "subcontract":
            sub_bom = self.bom_id
        if not sub_bom:
            if not (self.bom_id and self.bom_id.type == "normal"):
                raise UserError(
                    self.env._("Product %s has no BOM; component list not found for subcontracting.")
                    % finished.display_name
                )
            sub_bom = copy_bom_for_type(
                self.env, self.bom_id, "subcontract", subcontractor=partner
            )
            self.message_post(
                body=self.env._("Subcontract BOM automatically created: %s (%s components, no operations).")
                % (sub_bom.display_name, len(sub_bom.bom_line_ids)),
            )
        buy_qty = self.product_qty - self.qty_produced
        if self.product_uom_id.compare(buy_qty, 0.0) <= 0:
            raise UserError(self.env._("Quantity to convert is zero; no action taken."))
        po = self.env["purchase.order"].create(
            {
                "partner_id": partner.id,
                "company_id": self.company_id.id,
                "origin": self.name,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": finished.id,
                            "product_qty": buy_qty,
                            "product_uom_id": self.product_uom_id.id,
                            "price_unit": price_unit,
                            "date_planned": date_planned or fields.Datetime.now(),
                        },
                    )
                ],
            }
        )
        po.message_post(
            body=self.env._("Moved to subcontract purchase from MO %s.") % self.name,
        )
        self.action_cancel()
        self.message_post(
            body=self.env._("Moved to subcontract purchase: %s") % po.name,
        )
        return po
