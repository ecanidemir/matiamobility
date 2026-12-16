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

    @api.model
    def _find_matiamobility_available_location(
        self,
        product,
        location,
        demand,
        lot=False,
        company_ids=None,
        skip_ids=None,
    ):
        """Find an internal location holding enough of the product.

        Candidates are the requested location's stocked descendants
        first, then the sibling locations under the same parent (same
        warehouse by construction). Only ``internal`` locations whose
        on-hand covers ``demand`` qualify; lot-filtered when ``lot`` is
        given. Other companies' quants never count, shared
        (company-less) quants always count.

        @param product: ``product.product`` record.
        @param location: ``stock.location`` the user asked for.
        @param demand: needed quantity in the product UoM.
        @param lot: ``stock.lot`` record or False.
        @param company_ids: company ids allowed to consume the stock.
        @param skip_ids: location ids to exclude (source, fason).
        @return: ``stock.location`` record or False.
        """
        if not product or not location:
            return False
        Location = self.env["stock.location"]
        skip = set(skip_ids or []) | {location.id}
        candidate_ids = []
        domains = [
            [("id", "child_of", location.id), ("usage", "=", "internal")]
        ]
        if location.location_id:
            domains.append(
                [
                    ("location_id", "=", location.location_id.id),
                    ("usage", "=", "internal"),
                ]
            )
        for domain in domains:
            for loc in Location.search(domain):
                if loc.id not in skip and loc.id not in candidate_ids:
                    candidate_ids.append(loc.id)
        if not candidate_ids:
            return False
        quant_domain = [
            ("product_id", "=", product.id),
            ("location_id", "in", candidate_ids),
        ]
        if lot:
            quant_domain.append(("lot_id", "=", lot.id))
        allowed = set(company_ids or [])
        onhand_by_loc = defaultdict(float)
        for quant in self.env["stock.quant"].sudo().search(quant_domain):
            if (
                allowed
                and quant.company_id
                and quant.company_id.id not in allowed
            ):
                continue
            onhand_by_loc[quant.location_id.id] += quant.quantity or 0.0
        best_id = False
        best_qty = 0.0
        for loc_id, qty in onhand_by_loc.items():
            if (
                product.uom_id.compare(qty - demand, 0.0) >= 0
                and qty > best_qty
            ):
                best_id = loc_id
                best_qty = qty
        if not best_id:
            return False
        return Location.browse(best_id)

    def _action_done(self, cancel_backorder=False):
        """Validate stock availability before marking moves done.

        @param cancel_backorder: passed through to super.
        @return: recordset returned by super.
        """
        self._check_matiamobility_no_negative_stock()
        return super()._action_done(cancel_backorder=cancel_backorder)

    def _check_matiamobility_no_negative_stock(self):
        """Raise if any checked move would drive its source quant negative.

        Demand is judged at the EXACT location Odoo deducts from: when a
        move already carries detailed lines, each line's own location
        counts; otherwise the move's source location counts. Quant
        searches use ``=`` on purpose -- a parent location's demand is
        never covered by its children's stock, because Odoo deducts from
        the exact location and would otherwise leave the parent negative
        (e.g. scrap from WHTR/Stock while the product sits in
        WHTR/Stock/OTS Storage/7D).
        For tracked products with lot-specific lines, an additional
        per-lot check runs on lot quants only: lot-less rows are the
        stray rows the quant cleanup deletes, they cannot cover a
        lot-specific demand. Other companies' quants never count. When a
        location falls short, the error suggests a stocked alternative
        found by ``_find_matiamobility_available_location``.

        @return: None.
        """
        moves = self.filtered(lambda m: m.state not in ("done", "cancel"))
        if not moves:
            return

        Quant = self.env["stock.quant"].sudo()
        demand_exact = defaultdict(float)
        meta_exact = {}
        co_exact = defaultdict(set)
        demand_line = defaultdict(float)
        meta_line = {}
        co_line = defaultdict(set)
        demand_lot = defaultdict(float)
        meta_lot = {}
        co_lot = defaultdict(set)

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
            if move.picking_id and not move.picked:
                continue
            product = move.product_id
            lines = move.move_line_ids.filtered(
                lambda ml: (ml.quantity or 0.0) > 0 and ml.state != "cancel"
            )
            if lines:
                for ml in lines:
                    ml_loc = ml.location_id or move.location_id
                    if not ml_loc or ml_loc.usage != "internal":
                        continue
                    if ml_loc.id in sub_locs:
                        continue
                    ml_qty = ml.product_uom_id._compute_quantity(
                        ml.quantity,
                        product.uom_id,
                        rounding_method="HALF-UP",
                    )
                    if product.uom_id.compare(ml_qty, 0.0) <= 0:
                        continue
                    key = (product.id, ml_loc.id)
                    demand_line[key] += ml_qty
                    if key not in meta_line:
                        meta_line[key] = (product, ml_loc)
                    if move.company_id:
                        co_line[key].add(move.company_id.id)
                    lot_id = ml.lot_id.id if ml.lot_id else False
                    if not lot_id:
                        continue
                    lkey = (product.id, ml_loc.id, lot_id)
                    demand_lot[lkey] += ml_qty
                    if lkey not in meta_lot:
                        meta_lot[lkey] = (product, ml_loc, ml.lot_id)
                    if move.company_id:
                        co_lot[lkey].add(move.company_id.id)
                continue
            qty_done = move.quantity or 0.0
            if qty_done <= 0:
                continue
            demand = move.product_uom._compute_quantity(
                qty_done, product.uom_id, rounding_method="HALF-UP"
            )
            if product.uom_id.compare(demand, 0.0) <= 0:
                continue
            key = (product.id, move.location_id.id)
            demand_exact[key] += demand
            if key not in meta_exact:
                meta_exact[key] = (product, move.location_id)
            if move.company_id:
                co_exact[key].add(move.company_id.id)

        def _own_quants(quants, allowed):
            """Drop other companies' quants (shared rows always count).

            @param quants: ``stock.quant`` recordset.
            @param allowed: company ids of the demanding moves.
            @return: filtered recordset.
            """
            if not allowed:
                return quants
            return quants.filtered(
                lambda q: not q.company_id or q.company_id.id in allowed
            )

        def _suggest_alternative(product, location, demand, lot, allowed):
            """Suggest a stocked location when the exact source is short.

            Never raises: any lookup failure means no suggestion.

            @param product: ``product.product`` record.
            @param location: exact ``stock.location`` that fell short.
            @param demand: needed quantity in the product UoM.
            @param lot: ``stock.lot`` record or False.
            @param allowed: company ids of the demanding moves.
            @return: extra message sentence or "".
            """
            try:
                alternative = self._find_matiamobility_available_location(
                    product,
                    location,
                    demand,
                    lot=lot,
                    company_ids=set(allowed),
                    skip_ids=sub_locs,
                )
            except Exception:
                return ""
            if not alternative:
                return ""
            try:
                available = sum(
                    quant.quantity or 0.0
                    for quant in Quant.search(
                        [
                            ("product_id", "=", product.id),
                            ("location_id", "=", alternative.id),
                        ]
                        + (
                            [("lot_id", "=", lot.id)]
                            if lot
                            else []
                        )
                    )
                    if not allowed
                    or not quant.company_id
                    or quant.company_id.id in allowed
                )
            except Exception:
                return ""
            return " " + self.env._(
                "Sufficient stock available at %(location)s: %(qty)s %(uom)s.",
                location=alternative.display_name,
                qty=("%g" % available),
                uom=product.uom_id.name,
            )

        def _check_bucket(demands, meta, co_map, lot=False):
            """Check one demand bucket against exact-location quants.

            @param demands: {(product id, location id): demand}.
            @param meta: {(product id, location id): (product, location)}.
            @param co_map: {(product id, location id): {company ids}}.
            @param lot: ``stock.lot`` record or False (lot bucket).
            @return: None (appends to errors).
            """
            for (product_id, location_id), demand in demands.items():
                product, location = meta[(product_id, location_id)]
                domain = [
                    ("product_id", "=", product_id),
                    ("location_id", "=", location_id),
                ]
                if lot:
                    domain.append(("lot_id", "=", lot.id))
                quants = _own_quants(
                    Quant.search(domain),
                    co_map[(product_id, location_id)],
                )
                onhand = sum(quants.mapped("quantity"))
                if product.uom_id.compare(onhand - demand, 0.0) >= 0:
                    continue
                shortage = demand - onhand
                allowed = co_map[(product_id, location_id)]
                if lot:
                    message = self.env._(
                        "Product %(product)s at location %(location)s for lot %(lot)s "
                        "would go negative by %(shortage)s %(uom)s, which is not allowed. "
                        "(On Hand: %(onhand)s, Demand: %(demand)s)",
                        product=product.display_name,
                        location=location.complete_name,
                        lot=lot.name,
                        shortage=("%g" % shortage),
                        uom=product.uom_id.name,
                        onhand=("%g" % onhand),
                        demand=("%g" % demand),
                    )
                else:
                    message = self.env._(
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
                errors.append(
                    message
                    + _suggest_alternative(
                        product, location, demand, lot, allowed
                    )
                )

        errors = []
        _check_bucket(demand_exact, meta_exact, co_exact)
        _check_bucket(demand_line, meta_line, co_line)
        by_lot = defaultdict(dict)
        for (product_id, _location_id, lot_id), demand in demand_lot.items():
            by_lot[(product_id, lot_id)][_location_id] = demand
        for (product_id, lot_id), loc_demands in by_lot.items():
            sample_lid = next(iter(loc_demands))
            _product, _loc, lot = meta_lot[(product_id, sample_lid, lot_id)]
            bucket = {
                (product_id, lid): demand
                for lid, demand in loc_demands.items()
            }
            meta = {
                (product_id, lid): (meta_lot[(product_id, lid, lot_id)][0],
                                    meta_lot[(product_id, lid, lot_id)][1])
                for lid in loc_demands
            }
            co = {
                (product_id, lid): co_lot[(product_id, lid, lot_id)]
                for lid in loc_demands
            }
            _check_bucket(bucket, meta, co, lot=lot)

        if errors:
            raise ValidationError(
                self.env._("Negative stock blocked:\n%s", "\n".join(errors))
            )
