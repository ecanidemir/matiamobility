# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Hard block on outgoing moves that would drive stock negative.

Choke point is :meth:`stock.move._action_done`, which covers delivery
pickings, internal transfers, MO component consumption (raw moves) and
scrap (``stock.scrap.do_scrap`` all funnel through it). Finished-product
receipt moves (source ``production``) are naturally exempt since only
``internal`` sources are checked.
Sale-order confirmation itself never deducts stock, so it is intentionally
not blocked — the delivery validation is.
"""

from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class StockMove(models.Model):
    """Block outgoing stock moves that would make quantity negative.

    Only moves whose source location ``usage`` is ``internal`` are checked.
    Inventory adjustments (``is_inventory``), non-storable products and
    incoming moves are exempt by design. Subcontractor stock locations
    are also exempt: vendor stock is not counted, and receipt moves take
    from it in the same transaction that completes the linked MO
    (``mrp_subcontracting``), so pre-transaction on-hand cannot cover
    them. Field lookups are guarded so the module works without
    ``mrp_subcontracting`` installed.
    """

    _inherit = "stock.move"

    has_product_pdf = fields.Boolean(
        string="Has Product PDF",
        compute="_compute_has_product_pdf",
        store=False,
        help="Whether the <Internal Reference>.pdf document is attached "
        "to this line's product. The drawing icon opens that file.",
    )

    @api.depends("product_id")
    def _compute_has_product_pdf(self):
        """Flag lines whose product holds the convention-named PDF.

        Batched: one ``product.document`` search covers every template in
        the batch, then the existing template pick rule
        (``_pick_product_pdf``) decides per line. Non-stored, so no
        manifest bump for the column itself.

        @return: None (values are set on the records).
        """
        templates = self.mapped("product_id.product_tmpl_id")
        docs_by_template = defaultdict(
            lambda: self.env["product.document"].browse()
        )
        if templates:
            all_docs = self.env["product.document"].search(
                [
                    ("res_model", "=", "product.template"),
                    ("res_id", "in", templates.ids),
                    ("type", "=", "binary"),
                    ("mimetype", "=", "application/pdf"),
                ]
            )
            for doc in all_docs:
                docs_by_template[doc.res_id] += doc
        for move in self:
            template = move.product_id.product_tmpl_id
            if not template:
                move.has_product_pdf = False
                continue
            move.has_product_pdf = (
                template._pick_product_pdf(docs_by_template[template.id])
                is not None
            )

    def action_open_product_pdf(self):
        """Open this line's product PDF directly in a popup.

        Same pick rule as the product form button
        (``<Internal Reference>.pdf``); the button is visible only when
        such a PDF exists, the error below serves direct RPC callers.
        The popup renders the PDF itself edge-to-edge (frameless
        preview), not the ``product.document`` edit form.

        @return: ``ir.actions.act_window`` dict.
        """
        self.ensure_one()
        template = self.product_id.product_tmpl_id
        if not template:
            raise UserError(
                self.env._("No drawing is attached to %(product)s.")
                % {"product": self.product_id.display_name}
            )
        documents = self.env["product.document"].search(
            template._product_pdf_domain()
        )
        picked = template._pick_product_pdf(documents)
        if picked is None:
            raise UserError(
                self.env._("No drawing is attached to %(product)s.")
                % {"product": self.product_id.display_name}
            )
        preview = self.env["matiamobility.product.pdf.preview"].create(
            {
                "name": picked.name,
                "attachment_id": picked.ir_attachment_id.id,
            }
        )
        return {
            "type": "ir.actions.act_window",
            "name": picked.name,
            "res_model": "matiamobility.product.pdf.preview",
            "res_id": preview.id,
            "view_mode": "form",
            "views": [
                (
                    self.env.ref(
                        "matiamobility_inventory.view_product_pdf_preview_form"
                    ).id,
                    "form",
                )
            ],
            "target": "new",
        }

    def _action_done(self, cancel_backorder=False):
        """Validate stock availability before marking moves done.

        @param cancel_backorder: passed through to super.
        @return: recordset returned by super.
        """
        self._check_matiamobility_no_negative_stock()
        return super()._action_done(cancel_backorder=cancel_backorder)

    def _check_matiamobility_no_negative_stock(self):
        """Raise if any checked move would drive its source quant negative.

        Groups demand per (product, location) so multi-line pickings and MOs
        are judged as a whole. For tracked products with lot-specific lines,
        an additional per-lot check runs where usable stock is
        lot-quants + untracked-quants (mirrors ``_synchronize_quant``).

        @return: None.
        """
        moves = self.filtered(lambda m: m.state not in ("done", "cancel"))
        if not moves:
            return

        Quant = self.env["stock.quant"].sudo()
        demand_total = defaultdict(float)
        meta_total = {}
        demand_lot = defaultdict(float)
        meta_lot = {}

        Company = self.env["res.company"]
        Partner = self.env["res.partner"]
        has_sub_loc = "subcontracting_location_id" in Company._fields
        has_vendor_sub = "property_stock_subcontractor" in Partner._fields
        sub_locs = set()
        if has_sub_loc:
            sub_locs.update(
                moves.mapped("company_id.subcontracting_location_id").ids
            )
        if has_vendor_sub:
            sub_locs.update(
                moves.mapped("picking_id.partner_id.property_stock_subcontractor").ids
            )

        for move in moves:
            if move.is_inventory:
                continue
            if not move.is_storable:
                continue
            if not move.product_id or not move.location_id:
                continue
            if move.location_id.usage != "internal":
                continue
            if move.location_id.id in sub_locs:
                continue
            qty_done = move.quantity or 0.0
            if qty_done <= 0:
                continue
            if move.picking_id and not move.picked:
                continue
            product = move.product_id
            demand = move.product_uom._compute_quantity(
                qty_done, product.uom_id, rounding_method="HALF-UP"
            )
            if product.uom_id.compare(demand, 0.0) <= 0:
                continue
            key = (product.id, move.location_id.id)
            demand_total[key] += demand
            if key not in meta_total:
                meta_total[key] = (product, move.location_id)

            if product.tracking == "none":
                continue
            lines = move.move_line_ids.filtered(lambda ml: ml.quantity and ml.quantity > 0)
            for ml in lines:
                ml_loc = ml.location_id or move.location_id
                if ml_loc.usage != "internal":
                    continue
                if ml_loc.id in sub_locs:
                    continue
                ml_qty = ml.product_uom_id._compute_quantity(
                    ml.quantity, product.uom_id, rounding_method="HALF-UP"
                )
                if product.uom_id.compare(ml_qty, 0.0) <= 0:
                    continue
                lot_id = ml.lot_id.id if ml.lot_id else False
                if not lot_id:
                    continue
                lkey = (product.id, ml_loc.id, lot_id)
                demand_lot[lkey] += ml_qty
                if lkey not in meta_lot:
                    meta_lot[lkey] = (product, ml_loc, ml.lot_id)

        errors = []
        for (product_id, location_id), demand in demand_total.items():
            product, location = meta_total[(product_id, location_id)]
            quants = Quant.search(
                [
                    ("product_id", "=", product_id),
                    ("location_id", "child_of", location_id),
                ]
            )
            onhand = sum(quants.mapped("quantity"))
            if product.uom_id.compare(onhand - demand, 0.0) < 0:
                shortage = demand - onhand
                errors.append(
                    self.env._(
                        "Product %(product)s at location %(location)s would go negative by "
                        "%(shortage)s %(uom)s, which is not allowed. "
                        "(On Hand: %(onhand)s, Demand: %(demand)s)",
                        product=product.display_name,
                        location=location.complete_name,
                        shortage=("%g" % shortage),
                        uom=product.uom_id.name,
                        onhand=("%g" % onhand),
                        demand=("%g" % demand),
                    )
                )

        for (product_id, location_id, lot_id), demand in demand_lot.items():
            product, location, lot = meta_lot[(product_id, location_id, lot_id)]
            lot_quants = Quant.search(
                [
                    ("product_id", "=", product_id),
                    ("location_id", "child_of", location_id),
                    ("lot_id", "=", lot_id),
                ]
            )
            untracked_quants = Quant.search(
                [
                    ("product_id", "=", product_id),
                    ("location_id", "child_of", location_id),
                    ("lot_id", "=", False),
                ]
            )
            usable = sum(lot_quants.mapped("quantity")) + sum(
                untracked_quants.mapped("quantity")
            )
            if product.uom_id.compare(usable - demand, 0.0) < 0:
                shortage = demand - usable
                errors.append(
                    self.env._(
                        "Product %(product)s at location %(location)s for lot %(lot)s "
                        "would go negative by %(shortage)s %(uom)s, which is not allowed. "
                        "(On Hand: %(onhand)s, Demand: %(demand)s)",
                        product=product.display_name,
                        location=location.complete_name,
                        lot=lot.name,
                        shortage=("%g" % shortage),
                        uom=product.uom_id.name,
                        onhand=("%g" % usable),
                        demand=("%g" % demand),
                    )
                )

        if errors:
            raise ValidationError(
                self.env._("Negative stock blocked:\n%s", "\n".join(errors))
            )
