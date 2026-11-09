# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Track subcontract resupply gaps per purchase order and refill them.

Standard Odoo creates RES transfers (Stock -> Subcontracting) from the
subcontract BOM when a PO is confirmed, but a return of a RES does not
re-create the missing outbound. This extension computes
``required - net_done - pending`` per component and offers one button
to complete it: reuse a draft RES if one exists, otherwise open a new
draft. Assigned pickings are never amended (reservation safety).
"""

from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class PurchaseOrder(models.Model):
    """Add subcontract resupply gap tracking to purchase orders."""

    _inherit = "purchase.order"

    x_sub_missing_count = fields.Integer(
        string="Fason Eksik Kalem",
        compute="_compute_x_subcontract",
        store=False,
    )
    x_sub_missing_summary = fields.Text(
        string="Fason Eksik Ozet",
        compute="_compute_x_subcontract",
        store=False,
    )
    x_sub_picking_count = fields.Integer(
        string="Fason Transfer",
        compute="_compute_x_subcontract",
        store=False,
    )

    @api.depends(
        "order_line.product_qty", "order_line.product_id", "order_line.product_uom_id"
    )
    def _compute_x_subcontract(self):
        """Compute missing subcontract components for display.

        @return: None (sets computed fields).
        """
        for order in self:
            missing, _meta = order._get_x_subcontract_missing()
            order.x_sub_missing_count = len(missing)
            order.x_sub_picking_count = len(_meta.get("res_pickings", []))
            if not missing:
                order.x_sub_missing_summary = ""
                continue
            lines = []
            for product, qty in sorted(
                missing.items(), key=lambda kv: kv[0].display_name
            ):
                lines.append("%s: %g %s" % (product.display_name, qty, product.uom_id.name))
            order.x_sub_missing_summary = "\n".join(lines)

    def _get_x_subcontract_missing(self):
        """Return missing components as {product: qty} plus metadata.

        Required comes from subcontract BOMs (variant first, then template).
        Net done comes from RES pickings with this PO as origin (code
        ``internal``) minus their returns via ``origin_returned_move_id``.
        Pending covers draft/confirmed/assigned/partially_available moves.

        @return: tuple (missing dict, meta dict with res picking reference).
        """
        self.ensure_one()
        req = defaultdict(float)
        for line in self.order_line:
            if line.display_type:
                continue
            finished = line.product_id
            if not finished:
                continue
            Bom = self.env["mrp.bom"]
            bom = Bom.search(
                [("type", "=", "subcontract"), ("product_id", "=", finished.id)],
                limit=1,
            )
            if not bom:
                bom = Bom.search(
                    [
                        ("type", "=", "subcontract"),
                        ("product_tmpl_id", "=", finished.product_tmpl_id.id),
                        ("product_id", "=", False),
                    ],
                    limit=1,
                )
            if not bom:
                continue
            try:
                line_qty = line.product_uom_id._compute_quantity(
                    line.product_qty, finished.uom_id, rounding_method="HALF-UP"
                )
            except Exception:
                line_qty = line.product_qty
            for bline in bom.bom_line_ids:
                comp = bline.product_id
                if not comp:
                    continue
                need = bline.product_uom_id._compute_quantity(
                    bline.product_qty * line_qty,
                    comp.uom_id,
                    rounding_method="HALF-UP",
                )
                if comp.uom_id.compare(need, 0.0) > 0:
                    req[comp.id] += need

        if not req:
            return {}, {}

        Picking = self.env["stock.picking"]
        res_pickings = Picking.search(
            [("origin", "=", self.name), ("company_id", "=", self.company_id.id)]
        )
        res_pickings = res_pickings.filtered(
            lambda p: p.picking_type_id.code == "internal"
            and p.location_id.usage == "internal"
            and p.location_dest_id.usage == "internal"
        )
        res_moves = res_pickings.move_ids.filtered(
            lambda m: m.state not in ("cancel",)
        )
        if req:
            req_ids = set(req.keys())
            res_pickings = res_pickings.filtered(
                lambda p: any(m.product_id.id in req_ids for m in p.move_ids)
                or not p.move_ids
            )
            res_moves = res_pickings.move_ids.filtered(
                lambda m: m.state not in ("cancel",)
            )
        ret_moves = self.env["stock.move"].search(
            [("origin_returned_move_id", "in", res_moves.ids)]
        ) if res_moves else self.env["stock.move"]

        done_net = defaultdict(float)
        for move in res_moves.filtered(lambda m: m.state == "done"):
            qty = move.product_uom._compute_quantity(
                move.quantity, move.product_id.uom_id, rounding_method="HALF-UP"
            )
            done_net[move.product_id.id] += qty
        for move in ret_moves.filtered(lambda m: m.state == "done"):
            qty = move.product_uom._compute_quantity(
                move.quantity, move.product_id.uom_id, rounding_method="HALF-UP"
            )
            done_net[move.product_id.id] -= qty

        pending = defaultdict(float)
        for move in res_moves.filtered(
            lambda m: m.state
            in ("draft", "confirmed", "waiting", "partially_available", "assigned")
        ):
            qty = move.product_uom._compute_quantity(
                move.product_uom_qty, move.product_id.uom_id, rounding_method="HALF-UP"
            )
            pending[move.product_id.id] += qty

        Product = self.env["product.product"]
        missing = {}
        for comp_id, need in req.items():
            net = done_net.get(comp_id, 0.0) + pending.get(comp_id, 0.0)
            gap = need - net
            product = Product.browse(comp_id)
            if product.uom_id.compare(gap, 0.0) > 0:
                missing[product] = gap

        meta = {"res_pickings": res_pickings}
        return missing, meta

    def action_send_subcontract_missing(self):
        """Create or reuse a draft RES for the missing components.

        @return: window action opening the target picking.
        """
        self.ensure_one()
        missing, meta = self._get_x_subcontract_missing()
        if not missing:
            raise UserError(_("Fason eksik yok, gönderilecek ürün bulunamadı."))
        res_pickings = meta.get("res_pickings") or self.env["stock.picking"]
        target = res_pickings.filtered(lambda p: p.state == "draft")[:1]
        if not target:
            ref = res_pickings[:1]
            if ref:
                picking_type = ref.picking_type_id
                src = ref.location_id
                dest = ref.location_dest_id
            else:
                picking_type = self.env["stock.picking.type"].search(
                    [
                        ("code", "=", "internal"),
                        ("active", "=", True),
                        ("company_id", "=", self.company_id.id),
                    ],
                    limit=1,
                )
                if not picking_type:
                    raise UserError(_("Uygun Resupply operasyon tipi bulunamadı."))
                src = picking_type.default_location_src_id
                dest = picking_type.default_location_dest_id
                if not src or not dest:
                    raise UserError(
                        _("Resupply operasyon tipinde kaynak/hedef lokasyon eksik.")
                    )
            target = self.env["stock.picking"].create(
                {
                    "picking_type_id": picking_type.id,
                    "location_id": src.id,
                    "location_dest_id": dest.id,
                    "origin": self.name,
                    "company_id": self.company_id.id,
                }
            )
        Move = self.env["stock.move"]
        for product, qty in missing.items():
            existing = target.move_ids.filtered(
                lambda m, p=product: m.product_id.id == p.id
                and m.state not in ("done", "cancel")
            )[:1]
            if existing:
                existing.product_uom_qty += product.uom_id._compute_quantity(
                    qty, existing.product_uom, rounding_method="HALF-UP"
                )
            else:
                Move.create(
                    {
                        "product_id": product.id,
                        "product_uom_qty": qty,
                        "product_uom": product.uom_id.id,
                        "location_id": target.location_id.id,
                        "location_dest_id": target.location_dest_id.id,
                        "picking_id": target.id,
                        "company_id": target.company_id.id,
                    }
                )
        self.message_post(
            body=_("Fason eksik tamamlandı: %s") % target.name,
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": "stock.picking",
            "res_id": target.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_view_subcontract_pickings(self):
        """Open all internal pickings linked to this PO via origin.

        PO's own receipt button only shows purchase-line-linked moves,
        so RES transfers never appear there. This opens the origin-based
        list where drafts live.

        @return: window action on stock.picking.
        """
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Fason Transferler"),
            "res_model": "stock.picking",
            "view_mode": "list,form",
            "domain": [
                ("origin", "=", self.name),
                ("picking_type_id.code", "=", "internal"),
            ],
            "context": {"default_origin": self.name},
            "target": "current",
        }
