# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Invoice-driven price correction for purchase orders (pp-04).

Flow (manual, single button): posted vendor bills give the real price,
the PO line is synced to it, and the remaining stock is corrected with
a standard receipt-targeted landed cost. The consumed/sold share needs
NO separate journal entry (anglo=false + periodic books the full bill
amount at closing already).

Design notes (plan ``plans/pp-04-invoice-price-sync.md``):
- Estimated side is the FROZEN base: done receipt ``price_unit`` read
  BEFORE the PO write (never ``move.value``, which carries earlier LCs).
- Real side is ``SUM(balance) / SUM(quantity)`` in the stock UoM and the
  company currency (``balance`` is already FX-converted by Odoo);
  ``in_refund`` lines subtract with abs-normalized signs (real UI data:
  positive quantity, negative balance).
- The PO write converts back through the order currency
  (``_convert``), so foreign-currency POs are safe. All quantities
  and unit prices are normalized to the product (stock) UoM first,
  since receipt moves may carry the PO line UoM instead.
- Pool per line is ``d x min(net received, net invoiced)``; partial
  refunds shrink the pool through the net invoiced quantity.
- Recompute-and-topup: the pool is computed from the FROZEN estimate
  (done receipt ``price_unit`` average read BEFORE the PO write) minus
  the already-booked pool (non-cancelled landed costs of this flow on
  a subset of the gross pickings) minus explicitly tracked manual
  corrections (``product.value`` records on the line's done incoming
  moves, measured against the same frozen estimate). Live
  ``_set_value`` revaluations (bill-post and PO-write hooks re-price
  moves from the posted bills) leave no ``product.value`` record and
  are ignored BY DESIGN: they are recomputation, not bookings. A zero
  residual means covered; a negative residual books a reverse top-up.
  After the PO write the estimate is re-read: a floated estimate means
  an external sync (OCA) repriced the moves, so the line's landed cost
  is skipped (it would double-count).
- The landed cost targets ONLY gross receipt pickings: core
  ``compute_landed_cost`` spreads over every done move of the target
  pickings, so return moves would dilute the pool (verified against
  19.0 ``stock_landed_costs`` source). Returns already shrink the pool.
- A second bill re-opens its line: coverage is per (gross pickings +
  latest bill), never a blanket pickings+bills block.
- One landed cost PER LINE (own pickings + own latest bill + single
  cost line): multi-line re-runs top up per line, and the per-line
  pickings/bill guards keep matching.
- Negative pools are allowed (core books them reversed); no hard block.
- Pre-receipt runs exit with an info message (no doc, no PO write).
- The landed cost is a draft with ``compute_landed_cost()`` applied
  (preview); the user validates it by hand. ``remaining == 0`` lines
  are skipped (no receipt LC without remaining stock).
- Scope is TR only (default-deny): non-TR companies are refused.
"""

import datetime as _dt

from odoo import _, fields, models
from odoo.exceptions import UserError

#: Company country allowed for price correction (TR only; everything
#: else is out of scope).
PP04_ALLOWED_COUNTRY = "TR"

#: Account code pattern for the price-difference (PPV) account (TDHP 712).
PP04_PPV_CODE_PATTERN = "712%"

#: Journal code preferred for receipt landed costs.
PP04_LC_JOURNAL_CODE = "STJ"

#: Bill types feeding the real price.
PP04_BILL_TYPES = ("in_invoice", "in_refund")

#: Account types accepted for the PPV account (expense side only; never
#: an active (150) account, which would net itself off under perpetual).
PP04_PPV_ACCOUNT_TYPES = (
    "expense",
    "expense_direct_cost",
    "expense_depreciation",
)


class PurchaseOrder(models.Model):
    """Apply posted bill prices to PO lines + receipt landed costs."""

    _inherit = "purchase.order"

    def _pp04_check_scope(self):
        """Refuse non-TR companies and non-confirmed orders.

        Default-deny: only TR runs; any other country (including an
        empty one) is refused.

        @return: None.
        """
        self.ensure_one()
        country = (self.company_id.country_id.code or "").upper()
        if country != PP04_ALLOWED_COUNTRY:
            raise UserError(
                self.env._("Price correction is available only for TR companies.")
            )
        if self.state not in ("purchase", "done"):
            raise UserError(
                self.env._("Apply the bill price on a confirmed order (state: %s).")
                % self.state
            )

    def _pp04_bill_lines(self):
        """Posted bill lines linked to this order's lines.

        Downpayment lines are excluded. Product lines of the matched
        bills that carry no ``purchase_line_id`` but match an order
        product stop the run (unattributable amount).

        @return: bill lines (``account.move.line``) for this order.
        """
        self.ensure_one()
        order_lines = self.order_line.filtered(
            lambda l: not l.display_type and l.product_id
        )
        bills = self.env["account.move"].search(
            [
                ("move_type", "in", list(PP04_BILL_TYPES)),
                ("state", "=", "posted"),
                ("company_id", "=", self.company_id.id),
                ("invoice_line_ids.purchase_line_id", "in", order_lines.ids),
            ]
        )
        if not bills:
            raise UserError(
                self.env._("No posted vendor bills are linked to %s yet.") % self.name
            )
        bill_lines = bills.mapped("invoice_line_ids").filtered(
            lambda l: l.purchase_line_id.id in order_lines.ids
            and not l.is_downpayment
        )
        order_product_ids = set(order_lines.mapped("product_id").ids)
        orphans = bills.mapped("invoice_line_ids").filtered(
            lambda l: not l.purchase_line_id
            and not l.is_downpayment
            and l.product_id.id in order_product_ids
        )
        if orphans:
            orphan_products = orphans.mapped("product_id")
            other_lines = self.env["purchase.order.line"].search(
                [
                    ("product_id", "in", orphan_products.ids),
                    ("order_id", "!=", self.id),
                    ("order_id.state", "in", ["purchase", "done"]),
                ]
            )
            others = sorted(set(other_lines.mapped("order_id.name")))
            hint = ""
            if others:
                hint = self.env._(
                    " Also open on: %(orders)s — link the line there first "
                    "if it belongs to that order."
                ) % {"orders": ", ".join(others)}
            raise UserError(
                self.env._(
                    "Bill %(bill)s has product lines without a PO link "
                    "(%(products)s); link them before applying the price."
                    "%(hint)s"
                )
                % {
                    "bill": ", ".join(orphans.mapped("move_id.name")),
                    "products": ", ".join(
                        sorted(set(orphan_products.mapped("display_name")))
                    ),
                    "hint": hint,
                }
            )
        return bill_lines

    def _pp04_line_real(self, po_line, bill_lines):
        """Real unit price from bills, in stock UoM + company currency.

        Amount comes from ``balance`` (company currency), quantity is
        converted to the stock UoM. Refund lines (``in_refund``) subtract:
        signs are normalized per line (real UI data carries a positive
        quantity with a negative balance), so the math holds regardless
        of the sign convention on the stored lines. Zero-quantity lines
        count toward the amount but not the quantity.

        @param po_line: ``purchase.order.line`` (single).
        @param bill_lines: this order's bill lines.
        @return: (real_unit or None, net_qty_stock, net_amount).
        """
        self.ensure_one()
        product = po_line.product_id
        lines = bill_lines.filtered(
            lambda l: l.purchase_line_id.id == po_line.id
        )
        net_qty = 0.0
        net_amount = 0.0
        for bl in lines:
            sign = -1 if bl.move_id.move_type == "in_refund" else 1
            from_uom = bl.product_uom_id or product.uom_id
            try:
                line_qty = from_uom._compute_quantity(
                    bl.quantity, product.uom_id, rounding_method="HALF-UP"
                )
            except Exception:
                raise UserError(
                    self.env._(
                        "Cannot convert %(uom)s to %(stock)s for %(line)s; "
                        "fix the bill UoM first."
                    )
                    % {
                        "uom": from_uom.display_name,
                        "stock": product.uom_id.display_name,
                        "line": bl.display_name,
                    }
                )
            net_qty += sign * abs(line_qty)
            net_amount += sign * abs(bl.balance)
        if product.uom_id.compare(net_qty, 0.0) == 0:
            return None, 0.0, net_amount
        return net_amount / net_qty, net_qty, net_amount

    def _pp04_line_estimated(self, po_line):
        """Frozen estimated unit in the stock UoM (move-price average).

        Quantity-weighted average of done incoming moves, with the move
        price converted to the product UoM first (a receipt move may
        carry the PO line UoM instead). Falls back to the PO line price
        when nothing is received yet (pre-receipt bills).

        @param po_line: ``purchase.order.line`` (single).
        @return: estimated unit price (float, 0.0 when nothing to base on).
        """
        product = po_line.product_id
        moves = po_line.move_ids.filtered(
            lambda m: m.state == "done"
            and m.picking_id
            and m.picking_id.picking_type_id.code == "incoming"
            and not m.origin_returned_move_id
        )
        if not moves:
            try:
                return po_line.product_uom_id._compute_price(
                    po_line.price_unit, product.uom_id
                )
            except Exception:
                raise UserError(
                    self.env._(
                        "Cannot convert %(uom)s to %(stock)s for %(line)s; "
                        "fix the UoM first."
                    )
                    % {
                        "uom": po_line.product_uom_id.display_name,
                        "stock": product.uom_id.display_name,
                        "line": po_line.display_name,
                    }
                )
        total_qty = 0.0
        total_value = 0.0
        for move in moves:
            try:
                qty = move.product_uom._compute_quantity(
                    move.quantity, product.uom_id, rounding_method="HALF-UP"
                )
                unit_price = move.product_uom._compute_price(
                    move.price_unit, product.uom_id
                )
            except Exception:
                raise UserError(
                    self.env._(
                        "Cannot convert %(uom)s to %(stock)s for %(move)s; "
                        "fix the UoM first."
                    )
                    % {
                        "uom": move.product_uom.display_name,
                        "stock": product.uom_id.display_name,
                        "move": move.display_name,
                    }
                )
            total_qty += qty
            total_value += unit_price * qty
        if product.uom_id.compare(total_qty, 0.0) == 0:
            return 0.0
        return total_value / total_qty

    def _pp04_net_received(self, po_line):
        """Net received quantity and gross receipt pickings for a PO line.

        Done incoming moves net of their done returns, in the stock UoM.
        The return leg is collected through ``origin_returned_move_id``
        regardless of picking type (a physical vendor return usually
        travels on an outgoing picking). Returns whose origin is not
        one of this line's gross receipts belong to another flow and
        are ignored. The landed cost targets ONLY the gross receipts
        (core ``compute_landed_cost`` spreads over every done move of
        the target pickings, so return moves would dilute the pool);
        returns already shrink the pool quantity.

        @param po_line: ``purchase.order.line`` (single).
        @return: (net_qty, gross_pickings).
        """
        product = po_line.product_id
        moves = po_line.move_ids.filtered(
            lambda m: m.state == "done" and m.picking_id
        )
        gross = moves.filtered(
            lambda m: m.picking_id.picking_type_id.code == "incoming"
            and not m.origin_returned_move_id
        )
        returns = moves.filtered(
            lambda m: m.origin_returned_move_id
            and m.origin_returned_move_id.id in gross.ids
        )
        net_qty = 0.0
        for move in gross + returns:
            try:
                qty = move.product_uom._compute_quantity(
                    move.quantity, product.uom_id, rounding_method="HALF-UP"
                )
            except Exception:
                raise UserError(
                    self.env._(
                        "Cannot convert %(uom)s to %(stock)s for %(move)s; "
                        "fix the UoM first."
                    )
                    % {
                        "uom": move.product_uom.display_name,
                        "stock": product.uom_id.display_name,
                        "move": move.display_name,
                    }
                )
            net_qty += qty if move in gross else -abs(qty)
        pickings = gross.mapped("picking_id").filtered(
            lambda p: p.state == "done"
        )
        return net_qty, pickings

    def _pp04_remaining(self, po_line):
        """Remaining quantity of a PO line's done receipts, in stock UoM.

        Sums ``remaining_qty`` over the gross receipt moves only (same
        origin-based rule as the net quantity: return legs are excluded
        because the core already nets their consumption into the gross
        remaining). Receipt moves may carry the PO line UoM, so convert
        explicitly (the pool math below is all stock-UoM based).
        """
        product = po_line.product_id
        remaining = 0.0
        moves = po_line.move_ids.filtered(
            lambda m: m.state == "done"
            and m.picking_id
            and m.picking_id.picking_type_id.code == "incoming"
            and not m.origin_returned_move_id
        )
        for move in moves:
            try:
                remaining += move.product_uom._compute_quantity(
                    move.remaining_qty, product.uom_id, rounding_method="HALF-UP"
                )
            except Exception:
                raise UserError(
                    self.env._(
                        "Cannot convert %(uom)s to %(stock)s for %(move)s; "
                        "fix the UoM first."
                    )
                    % {
                        "uom": move.product_uom.display_name,
                        "stock": product.uom_id.display_name,
                        "move": move.display_name,
                    }
                )
        return remaining

    def _pp04_ppv_account(self):
        """Price-difference account (712%) in this order's company.

        Odoo 19 has no ``account.account.company_id`` (multi-company
        ``company_ids`` M2M instead).

        @return: ``account.account`` (single).
        """
        self.ensure_one()
        account = self.env["account.account"].search(
            [
                ("company_ids", "in", [self.company_id.id]),
                ("code", "=like", PP04_PPV_CODE_PATTERN),
                ("active", "=", True),
                ("account_type", "in", list(PP04_PPV_ACCOUNT_TYPES)),
            ],
            order="code",
            limit=1,
        )
        if not account:
            raise UserError(
                self.env._(
                    "No 712 price-difference account exists in %s; "
                    "opening one changes the chart of accounts, so it is "
                    "out of scope here. Ask accounting first."
                )
                % self.company_id.display_name
            )
        return account

    def _pp04_inventory_journal(self):
        """Inventory Valuation journal of this order's company.

        @return: ``account.journal`` (single).
        """
        self.ensure_one()
        journal = self.env["account.journal"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("code", "=", PP04_LC_JOURNAL_CODE),
                ("type", "=", "general"),
            ],
            limit=1,
        )
        if not journal:
            journal = self.env["account.journal"].search(
                [
                    ("company_id", "=", self.company_id.id),
                    ("name", "=", "Inventory Valuation"),
                    ("type", "=", "general"),
                ],
                limit=1,
            )
        if not journal:
            raise UserError(
                self.env._(
                    "No Inventory Valuation journal in %s; "
                    "ask accounting first."
                )
                % self.company_id.display_name
            )
        return journal

    def _pp04_line_latest_bill(self, po_line, bill_lines, prefer_invoices=True):
        """Latest bill feeding one PO line (by date, then id).

        The landed cost links ``vendor_bill_id`` to an invoice, so
        creation (and currency conversion) prefer invoices. The
        covered-guard instead keys on the latest bill of ANY type:
        a newer refund re-opens the line for its residual pool
        (reverse top-up), while re-runs without new bills stay
        covered. No duplicates: once the residual is booked the pool
        math zeroes out and the booking_covered guard raises first.

        @param po_line: ``purchase.order.line`` (single).
        @param bill_lines: this order's bill lines.
        @param prefer_invoices: invoices win over refunds (creation,
            conversion); False for the covered-guard.
        @return: ``account.move`` (single, maybe empty).
        """
        bills = bill_lines.filtered(
            lambda l: l.purchase_line_id.id == po_line.id
        ).mapped("move_id")
        pool = bills
        if prefer_invoices:
            pool = bills.filtered(lambda b: b.move_type == "in_invoice") or bills
        if not pool:
            return self.env["account.move"].browse()
        return pool.sorted(
            lambda b: (b.date or b.invoice_date or _dt.date.min, b.id)
        )[-1:]

    def _pp04_booked_pool(self, po_line, pickings, bill_lines):
        """Pool already booked for this line by either flow (recompute top-up).

        Sums the PPV cost lines of NON-CANCELLED landed costs that carry
        either flow's tag (``pp-04:`` OR ``pp-05:`` — the receipt pool
        is shared, so either flow's booked lines reduce the other's
        delta; two-way idempotency, pp-05), target a SUBSET of this
        line's gross pickings, and are linked to one of this line's
        bills (``vendor_bill_id``). The bill link — not the cost-line
        display name — attributes a landed cost to its line, so the
        match is language-independent (a TR-drafted LC still counts on
        an EN re-run). Validated costs count too: move values are never
        read, so a validated cost must still suppress re-booking.

        @param po_line: ``purchase.order.line`` (single).
        @param pickings: this line's gross receipt pickings.
        @param bill_lines: this order's bill lines.
        @return: booked pool (company currency, 0.0 when none).
        """
        if not pickings:
            return 0.0
        target = set(pickings.ids)
        tags = ("pp-04:%s|" % self.name, "pp-05:%s|" % self.name)
        ppv = self._pp04_ppv_product()
        line_bill_ids = set(
            bill_lines.filtered(
                lambda l: l.purchase_line_id.id == po_line.id
            )
            .mapped("move_id")
            .ids
        )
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
            if not (lc.description or "").startswith(tags):
                continue
            if lc.vendor_bill_id.id not in line_bill_ids:
                continue
            for cl in lc.cost_lines.filtered(
                lambda l: l.product_id.id == ppv.id
            ):
                booked += cl.price_unit
        return booked

    def _pp04_manual_delta(self, po_line, estimated):
        """Explicitly tracked corrections already applied to this line.

        Sums the latest ``product.value`` record per done incoming gross
        move (the tracked manual-correction mechanism behind ``Adjust
        Valuation`` / ``value_manual``), measured against the frozen
        estimate. Only recorded corrections suppress re-booking; live
        ``_set_value`` revaluations from posted bills leave no record
        and are ignored by design (recomputation, not a booking).

        @param po_line: ``purchase.order.line`` (single).
        @param estimated: frozen estimated unit (stock UoM).
        @return: applied delta in company currency (0.0 when none).
        """
        product = po_line.product_id
        moves = po_line.move_ids.filtered(
            lambda m: m.state == "done"
            and m.picking_id
            and m.picking_id.picking_type_id.code == "incoming"
            and not m.origin_returned_move_id
        )
        if not moves:
            return 0.0
        latest_by_move = {}
        records = self.env["product.value"].search(
            [("move_id", "in", moves.ids)],
            order="date desc, id desc",
        )
        for rec in records:
            latest_by_move.setdefault(rec.move_id.id, rec)
        delta = 0.0
        for move in moves:
            rec = latest_by_move.get(move.id)
            if not rec:
                continue
            try:
                move_qty = move.product_uom._compute_quantity(
                    move.quantity, product.uom_id, rounding_method="HALF-UP"
                )
            except Exception:
                raise UserError(
                    self.env._(
                        "Cannot convert %(uom)s to %(stock)s for %(move)s; "
                        "fix the UoM first."
                    )
                    % {
                        "uom": move.product_uom.display_name,
                        "stock": product.uom_id.display_name,
                        "move": move.display_name,
                    }
                )
            delta += rec.value - estimated * move_qty
        return delta

    def _pp04_line_covered(self, po_line, pickings, latest_bill):
        """Whether a non-cancelled LC already covers this line's input.

        Same gross pickings + same latest bill means the same correction
        was already drafted; a new bill (new latest) re-opens the line.

        @return: True when covered.
        """
        if not latest_bill or not pickings:
            return False
        target = set(pickings.ids)
        candidates = self.env["stock.landed.cost"].search(
            [
                ("picking_ids", "in", pickings.ids),
                ("vendor_bill_id", "=", latest_bill.id),
                ("state", "!=", "cancel"),
            ]
        )
        return any(
            set(lc.picking_ids.ids) == target for lc in candidates
        )

    def _pp04_write_line_prices(self, deltas, bills):
        """Write the real (billed) price back to the PO lines.

        Shared by pp-04 and pp-05: the real unit (company currency, stock
        UoM) converts back through the order currency and the line UoM.
        Lines already at the real price are untouched. A delta may carry
        a pre-decided ``new_price`` (pp-04 computes it with the line's
        own bill date); then it is written directly so the decision
        date and the write date cannot drift apart. Callers without it
        (pp-05) keep the overall-bill-date conversion.

        @param deltas: [{"line", "real", ...}] with company-ccy real units;
            a delta may also carry "new_price" (decided price, written as-is).
        @param bills: ``account.move`` recordset (for the conversion date).
        @return: None.
        """
        self.ensure_one()
        company_currency = self.company_id.currency_id
        order_currency = self.currency_id
        latest_overall = bills.sorted(
            lambda b: (b.date or b.invoice_date or _dt.date.min, b.id)
        )[-1:]
        latest_date = latest_overall.date or latest_overall.invoice_date
        for d in deltas:
            po_line = d["line"]
            if "new_price" in d:
                new_price = d["new_price"]
                if self.currency_id.compare_amounts(
                    new_price, po_line.price_unit
                ) != 0:
                    po_line.write({"price_unit": new_price})
                continue
            try:
                real_in_order_ccy = company_currency._convert(
                    d["real"],
                    order_currency,
                    self.company_id,
                    latest_date or fields.Date.today(),
                )
                new_price = po_line.product_id.uom_id._compute_price(
                    real_in_order_ccy, po_line.product_uom_id
                )
            except Exception:
                raise UserError(
                    self.env._(
                        "Cannot convert the real price back to %(uom)s "
                        "for %(product)s."
                    )
                    % {
                        "uom": po_line.product_uom_id.display_name,
                        "product": po_line.product_id.display_name,
                    }
                )
            if self.currency_id.compare_amounts(new_price, po_line.price_unit) != 0:
                po_line.write({"price_unit": new_price})

    def action_apply_bill_price(self):
        """Sync PO lines to posted bill prices + draft receipt landed cost.

        The bridge (PO write) runs whenever a line's real price differs
        from the PO price. The landed cost books only the residual pool:
        the frozen-estimate pool minus booked (non-cancelled flow)
        landed costs minus explicitly tracked manual corrections
        (``product.value`` records). Live ``_set_value`` revaluations
        from posted bills are recomputation, not bookings, and are
        ignored by design. Compute preview is applied, Validate stays
        manual. A synced-but-LC-free run returns success instead of
        rolling the PO write back.

        @return: window action opening the landed cost, or the
            purchase order form when no landed cost is needed.
        """
        self.ensure_one()
        self._pp04_check_scope()
        company_currency = self.company_id.currency_id
        order_currency = self.currency_id
        bill_lines = self._pp04_bill_lines()
        bills = bill_lines.mapped("move_id")
        syncs = []
        needs = []
        booking_covered = False
        any_received = False
        skipped_no_receipt = []
        for po_line in self.order_line.filtered(
            lambda l: not l.display_type and l.product_id
        ):
            line_bills = bill_lines.filtered(
                lambda l: l.purchase_line_id.id == po_line.id
            )
            if not line_bills:
                continue
            if not any(
                m.state == "done"
                and m.picking_id
                and m.picking_id.picking_type_id.code == "incoming"
                for m in po_line.move_ids
            ):
                skipped_no_receipt.append(po_line.display_name)
                continue
            any_received = True
            real, net_bill_qty, _net_amount = self._pp04_line_real(
                po_line, bill_lines
            )
            estimated = self._pp04_line_estimated(po_line)
            if real is None:
                continue
            try:
                # Convert with this line's own latest bill date: one
                # foreign-currency PO can be billed on different days.
                line_latest = self._pp04_line_latest_bill(po_line, bill_lines)
                line_date = (
                    line_latest.date or line_latest.invoice_date
                ) or fields.Date.today()
                real_in_order_ccy = company_currency._convert(
                    real,
                    order_currency,
                    self.company_id,
                    line_date,
                )
                new_price = po_line.product_id.uom_id._compute_price(
                    real_in_order_ccy, po_line.product_uom_id
                )
            except Exception:
                raise UserError(
                    self.env._(
                        "Cannot convert the real price back to %(uom)s "
                        "for %(product)s."
                    )
                    % {
                        "uom": po_line.product_uom_id.display_name,
                        "product": po_line.product_id.display_name,
                    }
                )
            if order_currency.compare_amounts(new_price, po_line.price_unit) != 0:
                syncs.append((po_line, new_price, real))
            if company_currency.is_zero(real - estimated):
                continue
            net_received, pickings = self._pp04_net_received(po_line)
            pool_qty = min(net_received, net_bill_qty)
            if po_line.product_id.uom_id.compare(pool_qty, 0.0) <= 0:
                continue
            pool = (real - estimated) * pool_qty
            if company_currency.is_zero(pool):
                continue
            booked = self._pp04_booked_pool(po_line, pickings, bill_lines)
            manual = self._pp04_manual_delta(po_line, estimated)
            if not company_currency.is_zero(booked + manual):
                pool = company_currency.round(pool - booked - manual)
            if company_currency.is_zero(pool):
                if not company_currency.is_zero(booked + manual):
                    booking_covered = True
                continue
            remaining = self._pp04_remaining(po_line)
            needs.append(
                {
                    "line": po_line,
                    "real": real,
                    "estimated": estimated,
                    "pool": pool,
                    "pickings": pickings,
                    "remaining": remaining,
                }
            )
        if not syncs and not needs:
            if booking_covered:
                raise UserError(
                    self.env._(
                        "A landed cost already covers these receipts "
                        "and bills; validate it instead of creating "
                        "another one."
                    )
                )
            if not any_received:
                raise UserError(
                    self.env._(
                        "No receipts are done for %s yet; apply the bill "
                        "price after the receipt."
                    )
                    % self.name
                )
            raise UserError(
                self.env._("Bill prices already match %s; nothing to apply.")
                % self.name
            )
        # Fail fast on infra prerequisites BEFORE writing anything: a
        # missing PPV account or journal must block before the PO sync,
        # so a DUR never leaves a half-applied order behind. Only when
        # some line could actually need a landed cost.
        account = journal = ppv_product = False
        if needs:
            account = self._pp04_ppv_account()
            journal = self._pp04_inventory_journal()
            ppv_product = self._pp04_ppv_product()
        lc_candidates = [
            d
            for d in needs
            if d["line"].product_id.is_storable
            and d["line"].product_uom_id.compare(d["remaining"], 0.0) > 0
            and d["pickings"]
        ]
        uncovered = [
            d
            for d in lc_candidates
            if not self._pp04_line_covered(
                d["line"],
                d["pickings"],
                self._pp04_line_latest_bill(
                    d["line"], bill_lines, prefer_invoices=False
                ),
            )
        ]
        # Only raise when nothing was synced either: a PO-price bridge
        # plus covered receipts is a partial success, not a duplicate.
        # (Raising here would roll the just-written PO prices back.)
        if lc_candidates and not uncovered and not syncs:
            raise UserError(
                self.env._(
                    "A landed cost already covers these receipts "
                    "and bills; validate it instead of creating "
                    "another one."
                )
            )
        # Single PO-write face (shared helper, also used by pp-05):
        # the bridge prices were pre-computed above with each line's
        # own bill date (fail-fast, no half-applied order) and travel
        # inside the deltas; the helper writes them directly.
        if syncs:
            self._pp04_write_line_prices(
                [
                    {"line": ln, "real": real, "new_price": np}
                    for ln, np, real in syncs
                ],
                bills,
            )
        # Post-write estimate check: an external sync (OCA) reprices
        # done moves on the PO write, floating the frozen estimate.
        # Such lines already carry the price in their moves; booking
        # the pool would double-count, so they are skipped. Without an
        # external sync done moves keep their price, so this is a no-op.
        if uncovered:
            live = []
            for d in uncovered:
                if company_currency.compare_amounts(
                    self._pp04_line_estimated(d["line"]), d["estimated"]
                ) != 0:
                    continue
                live.append(d)
            uncovered = live
        landed = self.env["stock.landed.cost"].browse()
        for d in uncovered:
            line = d["line"]
            line_bills = bill_lines.filtered(
                lambda l, ln=line: l.purchase_line_id.id == ln.id
            ).mapped("move_id")
            # Creation keeps the invoice-preferred "latest" for the
            # vendor_bill_id link; the guard above keys on the latest
            # bill of any type so refunds reopen the line. Duplicates
            # are still impossible: a booked residual zeroes the pool
            # and the booking_covered guard raises first.
            latest_bill = self._pp04_line_latest_bill(line, bill_lines)
            cost_lines = [
                (
                    0,
                    0,
                    {
                        "product_id": ppv_product.id,
                        "name": self.env._(
                            "Price difference %(order)s %(product)s"
                        )
                        % {
                            "order": self.name,
                            "product": line.product_id.display_name,
                        },
                        "price_unit": company_currency.round(d["pool"]),
                        "split_method": "by_quantity",
                        "account_id": account.id,
                    },
                )
            ]
            # One landed cost per line (own pickings + own latest bill +
            # single cost line): a multi-line re-run tops up per line,
            # and the per-line pickings/bill guards keep matching.
            landed |= self.env["stock.landed.cost"].create(
                {
                    "picking_ids": [(6, 0, d["pickings"].ids)],
                    "vendor_bill_id": latest_bill.id,
                    "date": latest_bill.date or fields.Date.today(),
                    "account_journal_id": journal.id,
                    "company_id": self.company_id.id,
                    "description": "pp-04:%s|bills:%s|pickings:%s"
                    % (
                        self.name,
                        ",".join(sorted(line_bills.mapped("name"))),
                        ",".join(sorted(d["pickings"].mapped("name"))),
                    ),
                    "cost_lines": cost_lines,
                }
            )
        for lc in landed:
            lc.compute_landed_cost()
        if landed:
            landed = landed.sorted("id")[0]
            landed_msg = self.env._("Landed cost %s is drafted.") % landed.name
            pool_total = sum(d["pool"] for d in uncovered)
        elif booking_covered and not syncs:
            raise UserError(
                self.env._(
                    "A landed cost already covers these receipts "
                    "and bills; validate it instead of creating "
                    "another one."
                )
            )
        elif not syncs:
            landed_msg = self.env._("No remaining stock, so no landed cost.")
            pool_total = sum(d["pool"] for d in needs)
        else:
            # PO sync without a landed cost (manually corrected values
            # or an externally synced stock): the sync is the whole job.
            # Report it and return the PO form like every other non-LC
            # path (no bool returns, so callers always get an action).
            landed_msg = self.env._(
                "Bill price applied to the purchase order; "
                "no landed cost needed (values already correct)."
            )
            pool_total = sum(d["pool"] for d in needs)
        touched = {line.id for line, _np, _real in syncs}
        touched.update(d["line"].id for d in needs)
        if skipped_no_receipt:
            landed_msg += self.env._(
                " Skipped %(count)d line(s) without done receipts: %(lines)s."
            ) % {
                "count": len(skipped_no_receipt),
                "lines": ", ".join(sorted(skipped_no_receipt)),
            }
        self.message_post(
            body=self.env._(
                "Bill price applied: %(count)d line(s), pool %(pool)s "
                "%(currency)s. %(landed)s"
            )
            % {
                "count": len(touched),
                "pool": company_currency.round(pool_total),
                "currency": company_currency.display_name,
                "landed": landed_msg,
            }
        )
        if landed:
            return {
                "type": "ir.actions.act_window",
                "name": landed.display_name,
                "res_model": "stock.landed.cost",
                "res_id": landed.id,
                "view_mode": "form",
                "target": "current",
            }
        return {
            "type": "ir.actions.act_window",
            "name": self.display_name,
            "res_model": "purchase.order",
            "res_id": self.id,
            "view_mode": "form",
            "target": "current",
        }

    def _pp04_ppv_product(self):
        """Price-variance service product (landed-cost enabled)."""
        self.ensure_one()
        template = self.env.ref(
            "matiamobility_purchase.product_template_ppv", False
        )
        product = template.product_variant_id if template else False
        if not product:
            raise UserError(
                self.env._("The price-variance product is missing; update the module.")
            )
        return product
