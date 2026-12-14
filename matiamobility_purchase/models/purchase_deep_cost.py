# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Deep cost cascade after invoicing (pp-05): receipt + MO + next-level MO.

Single button (``Process Price``) on the purchase order. The pool math is
pp-04's (``purchase_price_correction.py``): frozen estimated base
(receipt ``price_unit``), real price from posted bills
(``balance``/quantity, refunds signed, downpayments excluded, UoM
converted, ``purchase_line_id`` orphans stop the run). pp-05 reuses those
helpers instead of copying them, then walks the consumption forward:

- receipt layer: FULL pool minus auto-realized variance minus already
  booked PPV (pp-04 ``pp-04:`` and pp-05 ``pp-05:`` tags both count) as
  a receipt landed cost (``by_quantity``; skipped when nothing remains);
- B level: one landed cost per done MO consuming the receipt layer
  (``by_quantity``; byproducts split ``by_current_cost_price``;
  skipped when the MO has no remaining output);
- C level: consuming MOs inherit the B unit extra (weighted average for
  fungible B, lot-matched when the B is lot-tracked).

Conservation invariant (per PO line, company currency)::

    pool == auto + embedded + receipt_delta + ppv_booked

``pool`` is the frozen variance (d x net received); ``auto`` the upward
bill-posting auto-correction already sitting in remaining stock (a
price DROP books in full, pp-04 parity); ``embedded`` the variance
already carried away by consumption at real prices; ``receipt_delta``
the top-up this run books; ``ppv_booked`` prior PPV lines. A negative
receipt delta on an already-booked layer is skipped, never
auto-reversed.

Depth is capped at A→B→C (``visited_mo_ids`` + depth guard); sold,
scrapped, counted-out and internally-relocated shares book NO entry
(the full bill already sits in P&L under anglo=false + periodic).
Open MOs are listed, never processed; unbuild-touched MOs are excluded
with a warning. Everything validates receipt→B→C inside ONE transaction
(no intermediate commit); a re-run books only the new delta.
"""

import datetime as _dt

from odoo import _, fields, models
from odoo.exceptions import UserError

from .purchase_deep_cost_math import (
    fit_pool_to_floor,
    is_flow_tag,
    parse_tag_order,
    pp05_tag,
)

#: Costing methods this flow supports (per-line precondition).
PP05_ALLOWED_COST_METHODS = ("average", "fifo")

#: Company escape for the valuation check (per-line category precondition).
PP05_PERIODIC_VALUATION = "periodic"

#: Maximum cascade depth: A (receipt) -> B (MO) -> C (next MO). No D.
PP05_MAX_DEPTH = 2


class PurchaseOrder(models.Model):
    """Deep price cascade for one purchase order (pp-05)."""

    _inherit = "purchase.order"

    # ------------------------------------------------------------------
    # Entry point
    # ------------------------------------------------------------------
    def action_process_price(self):
        """Validate posted bill prices through receipt + MO + next-MO LCs.

        Reuses the pp-04 pool (frozen base vs posted bills), applies the
        preconditions (TR, average/FIFO, storable, posted, periodic,
        anglo=false, lock dates), walks consumption FIFO from the receipt
        date, then creates and validates (single transaction) the receipt
        top-up, one LC per consuming MO and one per next-level MO.

        @return: window action listing the validated LCs, or True.
        """
        self.ensure_one()
        self._pp04_check_scope()
        self._pp05_check_company_scope()
        company_currency = self.company_id.currency_id
        journal = self._pp04_inventory_journal()
        account = self._pp04_ppv_account()
        bill_lines = self._pp04_bill_lines()
        bills = bill_lines.mapped("move_id")
        latest_bill = self._pp05_latest_bill(bills)
        lc_date = latest_bill.date or latest_bill.invoice_date or fields.Date.today()
        self._pp05_check_lock_dates(journal, lc_date)

        deltas = self._pp05_line_deltas(bill_lines, company_currency)
        if not deltas["deltas"]:
            raise UserError(
                self.env._("Bill prices already match %s; nothing to apply.") % self.name
            )
        self._pp05_lock_rows(deltas)
        plan = self._pp05_build_plan(deltas, company_currency)
        created = self._pp05_execute_plan(
            plan, account, journal, latest_bill, lc_date, company_currency
        )
        if not created and plan["covered"]:
            raise UserError(
                self.env._("Bill prices already match %s; nothing to apply.") % self.name
            )
        self._pp04_write_line_prices(
            [e for e in deltas["deltas"]], bills)
        self._pp05_report(created, plan, company_currency)
        if not created:
            return True
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Validated landed costs %s") % self.name,
            "res_model": "stock.landed.cost",
            "view_mode": "list,form",
            "domain": [("id", "in", [lc.id for lc in created])],
            "target": "current",
        }

    # ------------------------------------------------------------------
    # Preconditions
    # ------------------------------------------------------------------
    def _pp05_check_company_scope(self):
        """Block anglo-saxon companies (design assumes anglo=false).

        Per-line category checks (average/FIFO + periodic + storable)
        happen in ``_pp05_line_deltas`` so one odd line cannot block the
        whole order; the company-level anglo flag changes the meaning of
        every share, so it stops the run.

        @return: None.
        """
        self.ensure_one()
        if self.company_id.anglo_saxon_accounting:
            raise UserError(
                self.env._(
                    "Deep price cascade needs periodic valuation without "
                    "anglo-saxon accounting; %s uses anglo-saxon."
                )
                % self.company_id.display_name
            )

    def _pp05_check_lock_dates(self, journal, lc_date):
        """Refuse LC dates on or before any accounting lock.

        The user-aware fiscal lock comes from
        ``company._get_user_fiscal_lock_date`` (no sudo, current user
        context); the hard/purchase/tax locks are read directly.

        @param journal: inventory journal for the user fiscal lock.
        @param lc_date: ``date`` the landed costs would post on.
        @return: None.
        """
        self.ensure_one()
        company = self.company_id
        user_lock = company._get_user_fiscal_lock_date(journal) or _dt.date.min
        locks = [(self.env._("fiscal lock"), user_lock)]
        for label, value in (
            (self.env._("hard lock"), company.hard_lock_date),
            (self.env._("purchase lock"), company.purchase_lock_date),
            (self.env._("tax lock"), company.tax_lock_date),
        ):
            if value:
                locks.append((label, value))
        for label, lock in locks:
            if lock and lc_date <= lock:
                raise UserError(
                    self.env._(
                        "Landed cost date %(date)s is inside the %(lock)s "
                        "(%(day)s); post the bill outside the locked period."
                    )
                    % {"date": lc_date, "lock": label, "day": lock}
                )

    def _pp05_latest_bill(self, bills):
        """Latest bill by accounting date (then id), in/refund agnostic.

        @param bills: ``account.move`` recordset.
        @return: single ``account.move`` (never empty here).
        """
        return bills.sorted(
            lambda b: (b.date or b.invoice_date or _dt.date.min, b.id)
        )[-1:]

    # ------------------------------------------------------------------
    # Pool per line (pp-04 math, reused)
    # ------------------------------------------------------------------
    def _pp05_line_deltas(self, bill_lines, company_currency):
        """Full pool per eligible PO line (pp-04 pool, reused).

        Lines whose category is not average/FIFO + periodic, or whose
        product is not storable, are skipped (reported, never blocking).

        @param bill_lines: this order's posted bill lines.
        @param company_currency: company ``res.currency``.
        @return: (deltas, skipped) dicts with line/pool/pickings/etc.
        """
        self.ensure_one()
        deltas = []
        skipped = []
        for po_line in self.order_line.filtered(
            lambda l: not l.display_type and l.product_id
        ):
            line_bills = bill_lines.filtered(
                lambda l: l.purchase_line_id.id == po_line.id
            )
            if not line_bills:
                continue
            categ = po_line.product_id.categ_id
            if (
                categ.property_cost_method not in PP05_ALLOWED_COST_METHODS
                or categ.property_valuation != PP05_PERIODIC_VALUATION
                or not po_line.product_id.is_storable
            ):
                skipped.append(po_line)
                continue
            real, net_bill_qty, _net_amount = self._pp04_line_real(
                po_line, bill_lines
            )
            estimated = self._pp04_line_estimated(po_line)
            if real is None:
                continue
            if company_currency.is_zero(real - estimated):
                continue
            net_received, pickings = self._pp04_net_received(po_line)
            pool_qty = min(net_received, net_bill_qty)
            if po_line.product_id.uom_id.compare(pool_qty, 0.0) <= 0:
                continue
            pool = (real - estimated) * pool_qty
            if company_currency.is_zero(pool):
                continue
            has_refund = any(
                l.move_id.move_type == "in_refund" for l in line_bills
            )
            deltas.append(
                {
                    "line": po_line,
                    "product": po_line.product_id,
                    "real": real,
                    "unit": real - estimated,
                    "pool": pool,
                    "pool_qty": pool_qty,
                    "net_received": net_received,
                    "pickings": pickings,
                    "remaining": self._pp04_remaining(po_line),
                    "has_refund": has_refund,
                }
            )
        return {"deltas": deltas, "skipped": skipped}

    def _pp05_receipt_booked(self, po_line, pickings):
        """Pool already booked on the receipt layer by either flow.

        Same subset rule as pp-04 (an earlier delivery's LC still counts
        after a later delivery widens the set), but BOTH ``pp-04:`` and
        ``pp-05:`` tags count: the receipt pool is shared, so either
        flow's booked lines reduce the other's delta.

        @param po_line: ``purchase.order.line`` (single).
        @param pickings: this line's gross receipt pickings.
        @return: booked pool (company currency, 0.0 when none).
        """
        if not pickings:
            return 0.0
        target = set(pickings.ids)
        ppv = self._pp04_ppv_product()
        # Language-invariant match: booked lines were named in the UI
        # language of their run ("Price difference ..." / "Fiyat farkı ..."),
        # but every translation keeps "%(order)s %(product)s" trailing in
        # the same order, so match the invariant tail instead of names.
        tail = "%s %s" % (self.name, po_line.product_id.display_name)
        booked = 0.0
        candidates = self.env["stock.landed.cost"].search(
            [
                ("picking_ids", "in", pickings.ids),
                ("state", "!=", "cancel"),
            ]
        )
        for lc in candidates:
            if not set(lc.picking_ids.ids) <= target:
                continue
            if not is_flow_tag(lc.description or ""):
                continue
            if parse_tag_order(lc.description or "") != self.name:
                continue
            for cl in lc.cost_lines.filtered(
                lambda l: l.product_id.id == ppv.id
                and (l.name or "").endswith(tail)
            ):
                booked += cl.price_unit
        return booked

    def _pp05_lock_rows(self, plan):
        """FOR UPDATE-lock receipt moves + affected products (ID order).

        Matches the recompute-and-topup contract: concurrent runs on the
        same PO serialize here instead of double-booking the pool.

        @param plan: ``_pp05_line_deltas`` output.
        @return: None.
        """
        move_ids = set()
        product_ids = set()
        for entry in plan["deltas"]:
            product_ids.add(entry["product"].id)
            move_ids.update(entry["line"].move_ids.ids)
        for model, ids in (
            ("stock.move", sorted(move_ids)),
            ("product.product", sorted(product_ids)),
        ):
            if not ids:
                continue
            table = self.env[model]._table
            self.env.cr.execute(
                'SELECT id FROM "%s" WHERE id IN %%s ORDER BY id FOR UPDATE'
                % table,
                (tuple(ids),),
            )

    # ------------------------------------------------------------------
    # FIFO walk + cascade plan
    # ------------------------------------------------------------------
    def _pp05_build_plan(self, plan, company_currency):
        """Attribute each line's pool to receipt layer + B + C MOs.

        Conservation invariant (per PO line, company currency)::

            pool == auto + embedded + receipt_delta + ppv_booked

        where ``pool`` is the frozen variance (d x net received),
        ``auto`` the upward bill-posting auto-correction already sitting
        in the layer (drops keep the full frozen pool, pp-04 parity),
        ``embedded`` the variance already carried away by consumption
        (real price minus consume-time cost), ``receipt_delta`` the
        top-up this run books on receipts, and ``ppv_booked`` prior PPV
        lines. A fully booked receipt never blocks the MO legs:
        consumption attribution is independent of receipt coverage.
        ``covered`` marks runs where every layer was already booked
        (idempotent re-run signal); a negative receipt delta on a
        covered layer is skipped, never auto-reversed.

        @param plan: ``_pp05_line_deltas`` output.
        @param company_currency: company ``res.currency``.
        @return: plan dict (receipt/mos/next/covered/open/unbuild/...).
        """
        out = {
            "receipt": [],
            "mos": [],
            "next": [],
            "notes": [],
            "covered": False,
            "open_mos": self.env["mrp.production"].browse(),
            "unbuild_mos": self.env["mrp.production"].browse(),
            "skipped": plan["skipped"],
            "auto_total": 0.0,
            "embedded_total": 0.0,
        }
        visited = set()
        new_bases = set()
        agg_b = {}
        for entry in plan["deltas"]:
            po_line = entry["line"]
            product = entry["product"]
            consumed = self._pp05_receipt_consumption(po_line, entry)
            embedded = company_currency.round(sum(
                emb for _mo_id, _share, _unit, _lot, emb in consumed["done"]
            ))
            if company_currency.is_zero(embedded):
                weight = 1.0
            else:
                net = entry["net_received"] or 0.0
                rem = entry["remaining"] or 0.0
                weight = (rem / net) if net else 1.0
                weight = max(0.0, min(1.0, weight))
            layer = self._pp05_layer_auto(
                po_line, product, skip_auto=entry["has_refund"],
                weight=weight)
            auto = layer["auto"]
            booked = self._pp05_receipt_booked(po_line, entry["pickings"])
            if not company_currency.is_zero(booked):
                out["covered"] = True
            delta = company_currency.round(
                entry["pool"] - auto - embedded - booked)
            if delta < 0.0 and not company_currency.is_zero(booked):
                delta = 0.0
            out["auto_total"] = company_currency.round(
                out["auto_total"] + auto)
            out["embedded_total"] = company_currency.round(
                out["embedded_total"] + embedded)
            if entry["product"].uom_id.compare(entry["remaining"], 0.0) > 0 \
                    and not company_currency.is_zero(delta):
                out["receipt"].append({**entry, "pool": delta})
            for mo_id, share, unit, lot, emb in consumed["done"]:
                tracked = product.tracking != "none"
                lot_id = lot.id if lot else 0
                key = (mo_id, product.id, lot_id) if tracked \
                    else (mo_id, product.id)
                slot = agg_b.setdefault(key, {
                    "mo": self.env["mrp.production"].browse(mo_id),
                    "product": product, "qty": 0.0, "pool": 0.0,
                    "embedded": 0.0,
                    "lot": self.env["stock.lot"].browse(),
                    "top": (0.0, self.env["stock.lot"].browse()),
                })
                slot["qty"] += share
                slot["pool"] += unit * share
                slot["embedded"] += emb
                if share > slot["top"][0]:
                    slot["top"] = (share, lot)
                    slot["lot"] = lot
            out["open_mos"] |= consumed["open"]
            out["unbuild_mos"] |= consumed["unbuild"]
        for key in sorted(agg_b, key=lambda k: (k[0], k[1], k[2] if len(k) > 2 else 0)):
            slot = agg_b[key]
            base = key[:2]
            if base in visited:
                continue
            new_bases.add(base)
            out["mos"].append(
                {"mo": slot["mo"], "product": slot["product"],
                 "qty": slot["qty"], "lot": slot["lot"],
                 "unit": slot["pool"] / slot["qty"] if slot["qty"] else 0.0,
                 "pool": slot["pool"], "embedded": slot["embedded"]}
            )
        visited |= new_bases
        for row in out["mos"]:
            if not company_currency.is_zero(
                    self._pp05_mo_booked(row["mo"], row["product"])):
                out["covered"] = True
        nxt = self._pp05_next_level(out["mos"], visited)
        out["next"] = nxt["rows"]
        for row in out["next"]:
            if not company_currency.is_zero(
                    self._pp05_mo_booked(row["mo"], row["product"])):
                out["covered"] = True
        out["open_mos"] |= nxt["open"]
        out["unbuild_mos"] |= nxt["unbuild"]
        return out

    def _pp05_receipt_moves(self, po_line):
        """Done gross receipt moves pinned to one purchase order line.

        ``po_line.move_ids`` is broad (same-product receipts without a PO
        link ride along); the ``purchase_line_id`` pin keeps the cutoff,
        the layer value and the pool on this line's own receipts.

        @param po_line: ``purchase.order.line`` (single).
        @return: done incoming moves of this line (no returns).
        """
        return po_line.move_ids.filtered(
            lambda m: m.state == "done"
            and m.purchase_line_id.id == po_line.id
            and m.picking_id
            and m.picking_id.picking_type_id.code == "incoming"
            and not m.origin_returned_move_id
        )

    def _pp05_layer_auto(self, po_line, product, skip_auto, weight=1.0):
        """Auto-realized variance on this line's remaining receipt layer.

        The bill posting revalues done receipt moves on its own, so part
        of the pool may already sit in stock before pp-05 runs. Only the
        REMAINING stock is measured here (consumed shares travel embedded
        instead): live/frozen/done-adjustments are weighted by the
        remaining share, so the auto leg never double-counts what the
        embedded leg already carries. Upward drift only (a drop keeps
        the full frozen pool, pp-04 parity); refund-linked lines skip
        netting entirely (refund interplay is unmapped, conservative
        frozen pool).

        @param po_line: ``purchase.order.line`` (single).
        @param product: ``product.product`` (line product).
        @param skip_auto: True to force zero (refunds).
        @param weight: remaining share (0.0-1.0, 1.0 keeps full layer).
        @return: {"auto", "frozen", "live", "done_adj"} (company ccy).
        """
        stock_uom = product.uom_id
        if skip_auto:
            return {"auto": 0.0, "frozen": 0.0, "live": 0.0, "done_adj": 0.0}
        frozen = 0.0
        live = 0.0
        move_ids = []
        for move in self._pp05_receipt_moves(po_line):
            try:
                pu_stock = move.product_uom._compute_price(
                    move.price_unit, stock_uom)
                qty_stock = move.product_uom._compute_quantity(
                    move.quantity, stock_uom, round=False)
            except Exception:
                continue
            frozen += pu_stock * qty_stock
            live += move.value or 0.0
            move_ids.append(move.id)
        done_adj = 0.0
        if move_ids:
            adjustments = self.env[
                "stock.valuation.adjustment.lines"
            ].search_read(
                [("move_id", "in", move_ids)],
                ["additional_landed_cost", "cost_id"],
            )
            done_costs = self.env["stock.landed.cost"].browse(
                list({
                    a["cost_id"][0] for a in adjustments if a["cost_id"]
                })
            ).filtered(lambda lc: lc.state == "done")
            done_ids = set(done_costs.ids)
            for adj in adjustments:
                if adj["cost_id"] and adj["cost_id"][0] in done_ids:
                    done_adj += adj["additional_landed_cost"] or 0.0
        try:
            weight = float(weight)
        except Exception:
            weight = 1.0
        weight = max(0.0, min(1.0, weight))
        live *= weight
        frozen *= weight
        done_adj *= weight
        auto = live - frozen - done_adj
        company_currency = self.company_id.currency_id
        if company_currency.is_zero(auto) or auto < 0.0:
            auto = 0.0
        return {
            "auto": company_currency.round(auto),
            "frozen": company_currency.round(frozen),
            "live": company_currency.round(live),
            "done_adj": company_currency.round(done_adj),
        }

    def _pp05_receipt_consumption(self, po_line, entry):
        """FIFO-attribute the receipt layer to consuming MOs.

        Creation-ordered done moves at/after the first receipt move eat
        older stock first (``Q_before`` reconstructed from current
        on-hand): MO consumption → attributed; sales/deliveries → COGS
        (no entry); scrap moves → loss (no entry); vendor returns →
        already netted in the layer cap; count shortages
        (``is_inventory``) eat old stock first, then the layer, in the
        same FIFO order as normal outs (undistributed either way);
        internal moves (both ends ``internal``, incl. NCR) → relocation,
        outside the walk.

        Only moves of THIS purchase line's receipts anchor the cutoff
        (``purchase_line_id`` pin): other receipts of the same product
        never shift ``first_id``.

        @param po_line: ``purchase.order.line`` (single).
        @param entry: delta entry (pool/pickings/product/unit/real).
        @return: {"done": [(mo_id, qty, unit, lot, embedded)], "open": MOs,
            "unbuild": MOs}. ``embedded`` is the variance carried away
            by this consumption (real price minus consume-time cost);
            zero when the consumption already ran at real prices.
        """
        product = entry["product"]
        stock_uom = product.uom_id
        po_line = entry["line"]
        receipts = self._pp05_receipt_moves(po_line)
        if not receipts:
            return {"done": [], "open": self.env["mrp.production"].browse(),
                    "unbuild": self.env["mrp.production"].browse()}
        first_id = min(m.id for m in receipts)
        layer_cap = entry["net_received"]
        old_stock = self._pp05_stock_before(product, stock_uom, first_id)
        moves, usage, uom_by_id = self._pp05_fetch_moves(product, first_id)
        mo_by_id = self._pp05_prefetch_consumers(moves)
        done = []
        open_mos = self.env["mrp.production"].browse()
        unbuild_mos = self.env["mrp.production"].browse()
        layer_left = layer_cap
        for move in moves:
            if move["origin_returned_move_id"]:
                continue
            src = usage.get(move["location_id"][0])
            dst = usage.get(move["location_dest_id"][0])
            if src == "internal" and dst == "internal":
                continue
            if dst == "internal" and src != "internal":
                continue  # supply: receipts, outputs, count-ins, returns
            mo = mo_by_id.get(
                move["raw_material_production_id"][0]
                if move["raw_material_production_id"] else 0)
            qty = self._pp05_to_stock_uom(move, uom_by_id, stock_uom)
            consume_unit = (
                (move["value"] or 0.0) / qty if qty else 0.0
            )
            if stock_uom.compare(old_stock, 0.0) > 0:
                eaten = min(old_stock, qty)
                old_stock -= eaten
                qty -= eaten
            if mo is not None:
                if mo.unbuild_ids:
                    unbuild_mos |= mo
                    continue
                if mo.state != "done":
                    open_mos |= mo
                    continue
            if move["scrap_id"]:
                # Scrap is a loss by design (no entry): its units are
                # gone, so they still shrink the receipt layer.
                if stock_uom.compare(qty, 0.0) > 0:
                    layer_left = max(0.0, layer_left - qty)
                continue
            if move["is_inventory"]:
                if stock_uom.compare(qty, 0.0) > 0:
                    layer_left = max(0.0, layer_left - qty)
                continue
            if qty <= 0:
                continue
            if mo is None:
                if stock_uom.compare(qty, 0.0) > 0:
                    layer_left = max(0.0, layer_left - qty)
                continue
            share = min(qty, layer_left)
            if stock_uom.compare(share, 0.0) <= 0:
                continue
            layer_left -= share
            lot = self._pp05_move_lot(move["id"], product)
            embedded = (entry["real"] - consume_unit) * share
            done.append((mo.id, share, entry["unit"], lot, embedded))
            if stock_uom.compare(layer_left, 0.0) <= 0:
                break
        return {"done": done, "open": open_mos, "unbuild": unbuild_mos}

    def _pp05_to_stock_uom(self, move_vals, uom_by_id, stock_uom):
        """Convert a ``search_read`` move quantity to the stock UoM.

        Early rounding is disabled (``round=False``); the single final
        rounding happens on the LC cost line (plan §9.3).

        @param move_vals: ``search_read`` row (product_uom + quantity).
        @param uom_by_id: {uom id: record} batch cache.
        @param stock_uom: target UoM.
        @return: quantity float (0.0 when inconvertible).
        """
        from_uom = uom_by_id.get(move_vals["product_uom"][0])
        if not from_uom:
            return 0.0
        try:
            return from_uom._compute_quantity(
                move_vals["quantity"], stock_uom, round=False
            )
        except Exception:
            return 0.0

    def _pp05_fetch_moves(self, product, first_id):
        """Moves of one product at/after a cutoff id + batched caches.

        Cutoff is creation order (``id``), NOT the scheduled ``date``:
        ``stock.move.date`` is the demand/plan date and can predate the
        actual execution, so a datetime cutoff misfires in both
        directions. In these flows creation order equals physical order.

        Done moves drive quantity math; open ones carry zero done
        quantity and only feed the open/unbuild lists (draft/cancelled
        moves are excluded).

        @param product: ``product.product``.
        @param first_id: include moves with this id or newer.
        @return: (moves, {location id: usage}, {uom id: record}).
        """
        moves = self.env["stock.move"].search_read(
            [
                ("product_id", "=", product.id),
                ("state", "not in", ("draft", "cancel")),
                ("company_id", "=", self.company_id.id),
                ("id", ">=", first_id),
            ],
            ["product_uom", "quantity", "value", "raw_material_production_id",
             "scrap_id", "origin_returned_move_id",
             "is_inventory", "location_id", "location_dest_id"],
            order="id",
        )
        locations = self.env["stock.location"].browse(
            list({m["location_id"][0] for m in moves}
                 | {m["location_dest_id"][0] for m in moves})
        )
        usage = {loc.id: loc.usage for loc in locations}
        uoms = self.env["uom.uom"].browse(
            list({m["product_uom"][0] for m in moves})
        )
        return moves, usage, {u.id: u for u in uoms}

    def _pp05_prefetch_consumers(self, moves):
        """Batch-read consuming MOs (state + unbuild link) once.

        Walks classify every consume move without per-row queries: one
        recordset warms ``state`` and ``unbuild_ids`` for all of them.

        @param moves: ``search_read`` rows (raw_material_production_id).
        @return: {mo id: ``mrp.production``} (cache warmed).
        """
        ids = sorted({
            m["raw_material_production_id"][0]
            for m in moves if m["raw_material_production_id"]
        })
        mos = self.env["mrp.production"].browse(ids)
        for mo in mos:
            _warm = (mo.state, bool(mo.unbuild_ids))
        return {mo.id: mo for mo in mos}

    def _pp05_move_lot(self, move_id, product):
        """Primary lot of a done move line (None when untracked/absent).

        @param move_id: ``stock.move`` id.
        @param product: ``product.product``.
        @return: ``stock.lot`` (single, maybe empty).
        """
        if product.tracking == "none":
            return self.env["stock.lot"].browse()
        line = self.env["stock.move.line"].search_read(
            [("move_id", "=", move_id), ("lot_id", "!=", False)],
            ["lot_id", "quantity"],
            order="quantity desc, id",
            limit=1,
        )
        if not line:
            return self.env["stock.lot"].browse()
        return self.env["stock.lot"].browse(line[0]["lot_id"][0])

    def _pp05_stock_before(self, product, stock_uom, first_id):
        """On-hand just before the cutoff (reconstructed, clamped ≥ 0).

        Q_before = now + outs − ins over moves at/after ``first_id``.
        Fresh products naturally yield 0 (all consumption attributed).
        Reconstruction and the walk read the identical move set.

        @param product: ``product.product``.
        @param stock_uom: product stock UoM.
        @param first_id: include moves with this id or newer.
        @return: float quantity.
        """
        moves = self.env["stock.move"].search_read(
            [
                ("product_id", "=", product.id),
                ("state", "=", "done"),
                ("company_id", "=", self.company_id.id),
                ("id", ">=", first_id),
            ],
            ["product_uom", "quantity", "location_id",
             "location_dest_id", "is_inventory", "origin_returned_move_id"],
        )
        locations = self.env["stock.location"].browse(
            list({m["location_id"][0] for m in moves}
                 | {m["location_dest_id"][0] for m in moves})
        )
        usage = {loc.id: loc.usage for loc in locations}
        uoms = self.env["uom.uom"].browse(
            list({m["product_uom"][0] for m in moves})
        )
        uom_by_id = {u.id: u for u in uoms}
        outs = 0.0
        ins = 0.0
        for move in moves:
            if move["origin_returned_move_id"]:
                continue
            qty = self._pp05_to_stock_uom(move, uom_by_id, stock_uom)
            src = usage.get(move["location_id"][0])
            dst = usage.get(move["location_dest_id"][0])
            if src == "internal" and dst == "internal":
                continue
            if move["is_inventory"]:
                if src == "internal":
                    outs += qty
                if dst == "internal":
                    ins += qty
                continue
            if src == "internal":
                outs += qty
            if dst == "internal":
                ins += qty
        return max(0.0, product.qty_available + outs - ins)

    def _pp05_next_level(self, mos, visited):
        """Attribute B extras to consuming (C) MOs.

        Per producing MO: share = embedded extra carried into this MO's
        consumption (real price minus consume-time cost, i.e. the part
        the bill-posting auto-correction did NOT already realize); the
        unit extra spreads over everything the MO produced. Fungible B
        shares the weighted-average rate; lot-tracked B matches the
        producing lot first (pro-rata over the MO's output of that lot),
        then falls back to the average. Depth stops here (no D level).
        No live values are read here: the rate comes from frozen pools
        plus consume-time costs, consistent with the receipt leg.

        @param mos: B-level plan rows (mo/product/qty/lot/unit/pool/embedded).
        @param visited: (mo_id, product_id) keys from the B stage; a C
            row reusing a B-stage key is dropped (cycle guard). Each
            stage aggregates in its own local set first, so a diamond
            (one MO both B and C, different products) keeps both rows.
        @return: {"rows": C rows, "open": MOs, "unbuild": MOs}.
        """
        per_mo = {}
        for row in mos:
            mo = row["mo"]
            slot = per_mo.get(mo.id)
            if slot is None:
                slot = {"mo": mo, "product": mo.product_id,
                        "share": 0.0, "produced": 0.0,
                        "out_ids": [], "lots": {}}
                produced = 0.0
                out_ids = []
                for move in mo.move_finished_ids.filtered(
                    lambda m: m.state == "done"
                    and m.product_id.id == mo.product_id.id
                ):
                    try:
                        qty = move.product_uom._compute_quantity(
                            move.quantity, mo.product_id.uom_id,
                            round=False)
                    except Exception:
                        continue
                    produced += qty
                    out_ids.append(move.id)
                for line in mo.finished_move_line_ids.filtered(
                    lambda l: l.lot_id
                ):
                    try:
                        lqty = line.product_uom_id._compute_quantity(
                            line.quantity, mo.product_id.uom_id,
                            round=False)
                    except Exception:
                        continue
                    lot_slot = slot["lots"].setdefault(
                        line.lot_id.id, {"lot": line.lot_id,
                                         "produced": 0.0})
                    lot_slot["produced"] += lqty
                slot["produced"] = produced
                slot["out_ids"] = out_ids
                per_mo[mo.id] = slot
            slot["share"] += row["embedded"]
        buckets = {}
        for slot in per_mo.values():
            if slot["produced"] <= 0:
                continue
            bucket = buckets.setdefault(
                slot["product"].id,
                {"product": slot["product"], "slots": []})
            bucket["slots"].append(slot)
        out = {"rows": [], "open": self.env["mrp.production"].browse(),
               "unbuild": self.env["mrp.production"].browse()}
        for _b_id, bucket in buckets.items():
            total_share = sum(s["share"] for s in bucket["slots"])
            total_produced = sum(s["produced"] for s in bucket["slots"])
            if total_produced <= 0:
                continue
            avg_rate = total_share / total_produced
            out_ids = sorted(
                {i for s in bucket["slots"] for i in s["out_ids"]})
            if not out_ids:
                continue
            first_out = out_ids[0]
            consumed = self._pp05_b_consumption(
                bucket["product"], first_out)
            out["open"] |= consumed["open"]
            out["unbuild"] |= consumed["unbuild"]
            tracked_b = bucket["product"].tracking != "none"
            agg_c = {}
            for mo_id, qty, lot in consumed["done"]:
                key = (mo_id, lot.id if lot else 0) if tracked_b else mo_id
                slot = agg_c.setdefault(key, {"qty": 0.0, "lot": lot})
                slot["qty"] += qty
            new_c = set()
            order_c = sorted(
                agg_c,
                key=lambda k: (k[0], k[1]) if isinstance(k, tuple) else (k, 0),
            )
            for key in order_c:
                slot = agg_c[key]
                mo_id = key[0] if isinstance(key, tuple) else key
                lot = slot["lot"]
                base = (mo_id, bucket["product"].id)
                if base in visited:
                    continue
                new_c.add(base)
                rate = avg_rate
                if lot:
                    lot_share = 0.0
                    lot_produced = 0.0
                    for slot_mo in bucket["slots"]:
                        lot_slot = slot_mo["lots"].get(lot.id)
                        if not lot_slot:
                            continue
                        frac = (lot_slot["produced"] / slot_mo["produced"]
                                if slot_mo["produced"] > 0 else 0.0)
                        lot_share += slot_mo["share"] * frac
                        lot_produced += lot_slot["produced"]
                    if lot_produced > 0:
                        rate = lot_share / lot_produced
                pool = rate * slot["qty"]
                out["rows"].append(
                    {"mo": self.env["mrp.production"].browse(mo_id),
                     "product": bucket["product"],
                     # C-level pool is entirely embedded variance: the
                     # transferred unit extra times consumed quantity.
                     "pool": pool, "embedded": pool}
                )
            visited |= new_c
        return out

    def _pp05_b_consumption(self, b_product, first_id):
        """Done MOs consuming a B product (open/unbuild sorted out).

        Mirrors the A level: B stock present before the first attributed
        output is reconstructed (``now + outs - ins``) and eaten FIFO
        first; only the remainder is attributed. Older consumption ate
        pre-existing B stock, which carries no extra from this cascade.
        Cutoff is creation order (``id``), like the A level.

        @param b_product: ``product.product`` (a produced B).
        @param first_id: include moves with this id or newer.
        @return: {"done": [(mo_id, qty, lot)], "open": MOs, "unbuild": MOs}.
        """
        stock_uom = b_product.uom_id
        old_stock = self._pp05_stock_before(b_product, stock_uom, first_id)
        moves, usage, uom_by_id = self._pp05_fetch_moves(b_product, first_id)
        mo_by_id = self._pp05_prefetch_consumers(moves)
        done = []
        open_mos = self.env["mrp.production"].browse()
        unbuild_mos = self.env["mrp.production"].browse()
        for move in moves:
            if move["origin_returned_move_id"]:
                continue
            src = usage.get(move["location_id"][0])
            dst = usage.get(move["location_dest_id"][0])
            if src == "internal" and dst == "internal":
                continue
            if dst == "internal" and src != "internal":
                continue
            mo = mo_by_id.get(
                move["raw_material_production_id"][0]
                if move["raw_material_production_id"] else 0)
            qty = self._pp05_to_stock_uom(move, uom_by_id, stock_uom)
            if stock_uom.compare(old_stock, 0.0) > 0:
                eaten = min(old_stock, qty)
                old_stock -= eaten
                qty -= eaten
            if mo is not None:
                if mo.unbuild_ids:
                    unbuild_mos |= mo
                    continue
                if mo.state != "done":
                    open_mos |= mo
                    continue
            if move["scrap_id"]:
                continue
            if move["is_inventory"]:
                continue
            if stock_uom.compare(qty, 0.0) <= 0:
                continue
            if mo is None:
                continue
            done.append(
                (mo.id, qty, self._pp05_move_lot(move["id"], b_product)))
        return {"done": done, "open": open_mos, "unbuild": unbuild_mos}

    # ------------------------------------------------------------------
    # Execute: create + compute + validate (single transaction)
    # ------------------------------------------------------------------
    def _pp05_execute_plan(self, plan, account, journal, latest_bill,
                           lc_date, company_currency):
        """Create, compute and validate receipt + B + C LCs in order.

        One transaction, no intermediate commit (uzman C5): any error
        rolls everything back and a re-run starts clean.

        @return: created ``stock.landed.cost`` recordset (validated).
        """
        created = self.env["stock.landed.cost"].browse()
        notes = plan["notes"]
        if plan["receipt"]:
            created |= self._pp05_make_receipt_lc(
                plan["receipt"], account, journal, latest_bill, lc_date,
                company_currency, notes)
        groups_b = {}
        for row in plan["mos"]:
            groups_b.setdefault(row["mo"].id, []).append(row)
        for rows in groups_b.values():
            created |= self._pp05_make_mo_lc(
                rows, account, journal, latest_bill, lc_date,
                company_currency, notes, level="B")
        groups_c = {}
        for row in plan["next"]:
            groups_c.setdefault(row["mo"].id, []).append(row)
        for rows in groups_c.values():
            created |= self._pp05_make_mo_lc(
                rows, account, journal, latest_bill, lc_date,
                company_currency, notes, level="C")
        for lc in created:
            lc.compute_landed_cost()
        for lc in created:
            lc.button_validate()
        return created

    def _pp05_cost_line_vals(self, name, amount, split, account):
        """One PPV cost-line command (single line per LC, no split round).

        @param name: cost-line label (deterministic, for booked matching).
        @param amount: pool delta (company currency, rounded by caller).
        @param split: ``by_quantity`` or ``by_current_cost_price``.
        @param account: PPV ``account.account``.
        @return: (0, 0, vals) command.
        """
        return (
            0,
            0,
            {
                "product_id": self._pp04_ppv_product().id,
                "name": name,
                "price_unit": amount,
                "split_method": split,
                "account_id": account.id,
            },
        )

    def _pp05_make_receipt_lc(self, entries, account, journal, latest_bill,
                              lc_date, company_currency, notes):
        """Receipt top-up LC (full pool minus booked, both tags counted).

        The cost-line label is byte-identical to pp-04's, so either flow
        recognizes the other's booked lines.

        @return: ``stock.landed.cost`` (single, draft+computed) or empty.
        """
        lines = []
        pickings = self.env["stock.picking"].browse()
        for entry in entries:
            pool = company_currency.round(entry["pool"])
            fitted, capped = fit_pool_to_floor(
                pool, entry["product"].total_value)
            if company_currency.is_zero(fitted):
                continue
            if capped:
                notes.append(
                    self.env._("Fitted to the zero floor (no hard block): %s.")
                    % entry["product"].display_name)
            pickings |= entry["pickings"]
            lines.append(
                self._pp05_cost_line_vals(
                    self.env._("Price difference %(order)s %(product)s")
                    % {"order": self.name,
                       "product": entry["product"].display_name},
                    fitted, "by_quantity", account))
        if not lines or not pickings:
            return self.env["stock.landed.cost"].browse()
        bills = latest_bill
        lc = self.env["stock.landed.cost"].create(
            {
                "target_model": "picking",
                "picking_ids": [(6, 0, pickings.ids)],
                "vendor_bill_id": bills.id,
                "date": lc_date,
                "account_journal_id": journal.id,
                "company_id": self.company_id.id,
                "description": pp05_tag(
                    self.name, bills.mapped("name"),
                    pickings.mapped("name")),
                "cost_lines": lines,
            }
        )
        return lc

    def _pp05_split_for_mo(self, mo):
        """Split method for one MO's LC + zero-former-cost fallback note.

        Byproducts share through ``by_current_cost_price`` (core splits
        by ``cost_share``); without byproducts ``by_quantity``. When the
        finished/byproduct moves carry no value yet, core has nothing to
        split on, so ``by_quantity`` is used and the caller warns.

        @param mo: ``mrp.production`` (single).
        @return: (split_method, fallback_warn bool).
        """
        byproducts = mo.move_byproduct_ids.filtered(
            lambda m: m.state == "done")
        if not byproducts:
            return "by_quantity", False
        former = sum(byproducts.mapped("value")) + sum(
            mo.move_finished_ids.filtered(
                lambda m: m.state == "done").mapped("value"))
        if former <= 0:
            return "by_quantity", True
        return "by_current_cost_price", False

    def _pp05_mo_booked(self, mo, product):
        """Pool already booked on one MO by this flow (exact MO match).

        Language-invariant match (see ``_pp05_receipt_booked``): the
        "%(order)s %(product)s" tail is matched instead of the
        translated label, so a re-run in another UI language still
        sees the booked pool.

        @param mo: ``mrp.production`` (single).
        @param product: consumed ``product.product`` (label part).
        @return: booked pool (company currency, 0.0 when none).
        """
        ppv = self._pp04_ppv_product()
        tail = "%s %s" % (self.name, product.display_name)
        booked = 0.0
        for lc in self.env["stock.landed.cost"].search(
            [
                ("mrp_production_ids", "in", [mo.id]),
                ("state", "!=", "cancel"),
            ]
        ):
            if not (lc.mrp_production_ids.ids == [mo.id]):
                continue
            if not is_flow_tag(lc.description or ""):
                continue
            if parse_tag_order(lc.description or "") != self.name:
                continue
            for cl in lc.cost_lines.filtered(
                lambda l: l.product_id.id == ppv.id
                and (l.name or "").endswith(tail)
            ):
                booked += cl.price_unit
        return booked

    def _pp05_mo_remaining(self, mo):
        """Remaining output of one MO (finished + byproducts, stock UoM).

        A fully consumed/transferred MO has nothing left to adjust: any
        LC on it would evaporate, so the cascade skips it (the C level
        still inherits the embedded share from the walk, unaffected).

        @param mo: ``mrp.production`` (single).
        @return: remaining quantity (float, may be 0.0).
        """
        uom = mo.product_id.uom_id
        total = 0.0
        for move in (
            mo.move_finished_ids | mo.move_byproduct_ids
        ).filtered(lambda m: m.state == "done"):
            try:
                total += move.product_uom._compute_quantity(
                    move.remaining_qty, uom, round=False)
            except Exception:
                continue
        return total

    def _pp05_make_mo_lc(self, rows, account, journal, latest_bill,
                         lc_date, company_currency, notes, level):
        """One LC for a single consuming MO (B or C level).

        One landed cost per MO no matter how many products it consumed:
        each product gets its own cost line (product-pinned label, so
        ``_pp05_mo_booked`` still matches per line and idempotency
        holds). Cost lines book the EMBEDDED share (real price minus
        consume-time cost): post-bill consumption at real prices books
        nothing, pre-bill consumption books the frozen delta. The split
        method is chosen once per MO (``_pp05_split_for_mo``); the zero
        floor is enforced sequentially across the lines so their sum can
        never push the output value below zero. MOs with no remaining
        output are skipped: an LC on them would evaporate
        (nothing to adjust).

        Fason MOs get their own LC (separate cost line); the label pins
        the consumed product so booked matching stays deterministic.

        @param rows: non-empty list of {"mo", "product", "embedded", ...}
            for one MO (level B or C rows).
        @param level: "B" or "C" (description tag only).
        @return: ``stock.landed.cost`` (single) or empty when covered.
        """
        mo = rows[0]["mo"]
        if mo.product_id.uom_id.compare(
                self._pp05_mo_remaining(mo), 0.0) <= 0:
            notes.append(
                self.env._("No remaining output on %s; landed cost skipped.")
                % mo.display_name)
            return self.env["stock.landed.cost"].browse()
        floor_left = mo.product_id.total_value
        pending = []
        for row in rows:
            booked = self._pp05_mo_booked(mo, row["product"])
            pool = company_currency.round(row["embedded"] - booked)
            if company_currency.is_zero(pool):
                continue
            fitted, capped = fit_pool_to_floor(pool, floor_left)
            if capped:
                notes.append(
                    self.env._("Fitted to the zero floor (no hard block): %s.")
                    % mo.display_name)
            if company_currency.is_zero(fitted):
                continue
            floor_left += fitted
            pending.append(
                (self.env._("Price cascade %s %s")
                 % (self.name, row["product"].display_name), fitted))
        if not pending:
            return self.env["stock.landed.cost"].browse()
        split, fallback = self._pp05_split_for_mo(mo)
        if fallback:
            notes.append(
                self.env._("Split fell back to by quantity (no former cost): %s.")
                % mo.display_name)
        fason = bool(
            mo.subcontractor_id
            or (mo.bom_id and mo.bom_id.type == "subcontract")
        )
        tag = pp05_tag(self.name, latest_bill.mapped("name"), [mo.name])
        if fason:
            tag += "|fason"
        return self.env["stock.landed.cost"].create(
            {
                "target_model": "manufacturing",
                "mrp_production_ids": [(6, 0, [mo.id])],
                "vendor_bill_id": latest_bill.id,
                "date": lc_date,
                "account_journal_id": journal.id,
                "company_id": self.company_id.id,
                "description": "%s|level:%s" % (tag, level),
                "cost_lines": [
                    self._pp05_cost_line_vals(name, fitted, split, account)
                    for name, fitted in pending],
            }
        )

    # ------------------------------------------------------------------
    # Report
    # ------------------------------------------------------------------
    def _pp05_report(self, created, plan, company_currency):
        """Chatter summary: pools, conservation, lists, warnings.

        @return: None.
        """
        self.ensure_one()
        total = company_currency.round(
            sum(e["pool"] for e in plan["receipt"])
            + sum(r["embedded"] for r in plan["mos"])
            + sum(r["pool"] for r in plan["next"])
        )
        if not created:
            parts = [
                self.env._("Deep cascade found nothing to book: the pool sits on "
                  "sold or consumed stock, so it stays in P&L.")
            ]
        else:
            parts = [
                self.env._("Deep cascade applied: %(count)d landed cost(s), "
                  "pool %(pool)s %(currency)s.")
                % {"count": len(created),
                   "pool": total,
                   "currency": company_currency.display_name}
            ]
        if plan["open_mos"]:
            parts.append(
                self.env._("Open MOs (listed, not processed; they pick up the "
                  "current cost automatically at closing): %s.")
                % ", ".join(plan["open_mos"].mapped("name")))
        if plan["unbuild_mos"]:
            parts.append(
                self.env._("MOs with unbuild (out of scope): %s.")
                % ", ".join(plan["unbuild_mos"].mapped("name")))
        if plan["skipped"]:
            parts.append(
                self.env._("Lines skipped (non-AVCO/FIFO, non-periodic or "
                    "non-storable): %s.")
                % ", ".join(plan["skipped"].mapped("display_name")))
        for note in plan["notes"]:
            parts.append(note)
        self.message_post(body=" ".join(parts))
