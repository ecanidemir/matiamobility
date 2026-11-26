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
- Recompute-and-topup: after the PO write, values AND the estimate
  are re-read (est_post floats with the OCA sync, the frozen est does
  not); the landed cost books only the remaining gap (est_post x
  remaining + eligible gross - current values - pending drafts).
  Current is the STORED move value pro-rated to the remaining quantity:
  product standard_price (hence ``remaining_value``) self-updates on
  every posted vendor bill, so ``remaining_value`` would erase the
  billed delta this run must book, while stored values move only via
  OCA syncs, validated landed costs, or manual corrections.
  An OCA-synced remaining stock yields zero need (no ghost landed
  cost); validated landed costs already live in the re-read values, so
  a zero gap means covered and a negative gap books a reverse top-up.
  Pending drafts are subtracted explicitly (validated ones must not
  be, they are already in the values).
- The landed cost targets ONLY gross receipt pickings: core
  ``compute_landed_cost`` spreads over every done move of the target
  pickings, so return moves would dilute the pool (verified against
  19.0 ``stock_landed_costs`` source). Returns already shrink the pool.
- A second bill re-opens its line: coverage is per (gross pickings +
  latest bill), never a blanket pickings+bills block.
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
                _("Price correction is available only for TR companies.")
            )
        if self.state not in ("purchase", "done"):
            raise UserError(
                _("Apply the bill price on a confirmed order (state: %s).")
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
                _("No posted vendor bills are linked to %s yet.") % self.name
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
            raise UserError(
                _(
                    "Bill %(bill)s has product lines without a PO link "
                    "(%(products)s); link them before applying the price."
                )
                % {
                    "bill": ", ".join(orphans.mapped("move_id.name")),
                    "products": ", ".join(
                        sorted(set(orphans.mapped("product_id.display_name")))
                    ),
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
                    _(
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
                return 0.0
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
                continue
            total_qty += qty
            total_value += unit_price * qty
        if product.uom_id.compare(total_qty, 0.0) == 0:
            return 0.0
        return total_value / total_qty

    def _pp04_net_received(self, po_line):
        """Net received quantity and gross receipt pickings for a PO line.

        Done incoming moves net of their done returns, in the stock UoM.
        The returned pickings are pickings too: the landed cost targets
        ONLY the gross receipts (core ``compute_landed_cost`` spreads over
        every done move of the target pickings, so return moves would
        dilute the pool); returns already shrink the pool quantity.

        @param po_line: ``purchase.order.line`` (single).
        @return: (net_qty, gross_pickings).
        """
        product = po_line.product_id
        moves = po_line.move_ids.filtered(
            lambda m: m.state == "done"
            and m.picking_id
            and m.picking_id.picking_type_id.code == "incoming"
        )
        gross = self.env["stock.move"].browse()
        returns = self.env["stock.move"].browse()
        for move in moves:
            if move.origin_returned_move_id:
                returns += move
            else:
                gross += move
        net_qty = 0.0
        for move in gross + returns:
            try:
                qty = move.product_uom._compute_quantity(
                    move.quantity, product.uom_id, rounding_method="HALF-UP"
                )
            except Exception:
                continue
            net_qty += qty if move in gross else -qty
        pickings = gross.mapped("picking_id").filtered(
            lambda p: p.state == "done"
        )
        return net_qty, pickings

    def _pp04_remaining(self, po_line):
        """Remaining quantity of a PO line's done receipts, in stock UoM.

        Receipt moves may carry the PO line UoM, so convert explicitly
        (the pool math below is all stock-UoM based).
        """
        product = po_line.product_id
        remaining = 0.0
        for move in po_line.move_ids.filtered(lambda m: m.state == "done"):
            if (
                not move.picking_id
                or move.picking_id.picking_type_id.code != "incoming"
            ):
                continue
            try:
                remaining += move.product_uom._compute_quantity(
                    move.remaining_qty, product.uom_id, rounding_method="HALF-UP"
                )
            except Exception:
                remaining += move.remaining_qty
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
                _(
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
                _(
                    "No Inventory Valuation journal in %s; "
                    "ask accounting first."
                )
                % self.company_id.display_name
            )
        return journal

    def _pp04_line_latest_bill(self, po_line, bill_lines):
        """Latest bill feeding one PO line (by date, then id).

        @param po_line: ``purchase.order.line`` (single).
        @param bill_lines: this order's bill lines.
        @return: ``account.move`` (single, maybe empty).
        """
        bills = bill_lines.filtered(
            lambda l: l.purchase_line_id.id == po_line.id
        ).mapped("move_id")
        if not bills:
            return self.env["account.move"].browse()
        return bills.sorted(
            lambda b: (b.date or b.invoice_date or _dt.date.min, b.id)
        )[-1:]

    def _pp04_booked_pool(self, po_line, pickings):
        """Pool already booked for this line by either flow (recompute top-up).

        Sums the PPV cost lines of DRAFT landed costs that carry
        either flow's tag (``pp-04:`` OR ``pp-05:`` — the receipt pool
        is shared, so either flow's booked lines reduce the other's
        delta; two-way idempotency, pp-05) and target a SUBSET of this
        line's
        gross pickings: an earlier delivery's LC still counts after a
        later delivery widens the set (equal sets match too). Validated
        landed costs already live inside the re-read move values, so
        counting them again would double-subtract. A renamed product
        breaks the name match (conservative fallback: the pickings+bill
        guard still blocks a full duplicate).

        @param po_line: ``purchase.order.line`` (single).
        @param pickings: this line's gross receipt pickings.
        @return: booked pool (company currency, 0.0 when none).
        """
        if not pickings:
            return 0.0
        target = set(pickings.ids)
        tags = ("pp-04:%s|" % self.name, "pp-05:%s|" % self.name)
        ppv = self._pp04_ppv_product()
        order_name = self.name
        product_name = po_line.product_id.display_name
        want_names = {
            "Price difference %s %s" % (order_name, product_name),
            _("Price difference %(order)s %(product)s")
            % {"order": order_name, "product": product_name},
        }
        booked = 0.0
        candidates = self.env["stock.landed.cost"].search(
            [
                ("picking_ids", "in", pickings.ids),
                ("state", "=", "draft"),
            ]
        )
        for lc in candidates:
            if not set(lc.picking_ids.ids) <= target:
                continue
            if not (lc.description or "").startswith(tags):
                continue
            for cl in lc.cost_lines.filtered(
                lambda l: l.product_id.id == ppv.id and l.name in want_names
            ):
                booked += cl.price_unit
        return booked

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
        Lines already at the real price are untouched.

        @param deltas: [{"line", "real", ...}] with company-ccy real units.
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
                    _(
                        "Cannot convert the real price back to %(uom)s "
                        "for %(product)s."
                    )
                    % {
                        "uom": po_line.product_uom_id.display_name,
                        "product": po_line.product_id.display_name,
                    }
                )
            if po_line.product_uom_id.compare(
                new_price, po_line.price_unit
            ) != 0:
                po_line.write({"price_unit": new_price})

    def action_apply_bill_price(self):
        """Sync PO lines to posted bill prices + draft receipt landed cost.

        Computes the delta per line first, then writes the PO lines
        (the OCA sync, when bound, corrects done moves in place).
        Values and the estimate are re-read after the write; the landed
        cost books only the remaining gap. A synced-but-LC-free run
        returns success instead of rolling the PO write back. Compute
        preview is applied, Validate stays manual.

        @return: window action opening the landed cost, or the
            purchase order form when no landed cost is needed.
        """
        self.ensure_one()
        self._pp04_check_scope()
        company_currency = self.company_id.currency_id
        bill_lines = self._pp04_bill_lines()
        bills = bill_lines.mapped("move_id")
        deltas = []
        any_received = False
        for po_line in self.order_line.filtered(
            lambda l: not l.display_type and l.product_id
        ):
            line_bills = bill_lines.filtered(
                lambda l: l.purchase_line_id.id == po_line.id
            )
            if not line_bills:
                continue
            if any(
                m.state == "done"
                and m.picking_id
                and m.picking_id.picking_type_id.code == "incoming"
                for m in po_line.move_ids
            ):
                any_received = True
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
            remaining = self._pp04_remaining(po_line)
            deltas.append(
                {
                    "line": po_line,
                    "real": real,
                    "estimated": estimated,
                    "pool": pool,
                    "pickings": pickings,
                    "remaining": remaining,
                    "bill_qty": net_bill_qty,
                }
            )
        if not deltas:
            if not any_received:
                raise UserError(
                    _(
                        "No receipts are done for %s yet; apply the bill "
                        "price after the receipt."
                    )
                    % self.name
                )
            raise UserError(
                _("Bill prices already match %s; nothing to apply.")
                % self.name
            )
        latest_overall = bills.sorted(
            lambda b: (b.date or b.invoice_date or _dt.date.min, b.id)
        )[-1:]
        latest_date = latest_overall.date or latest_overall.invoice_date
        po_changed = False
        # Fail fast on infra prerequisites BEFORE writing anything: a
        # missing PPV account or journal must block before the PO sync,
        # so a DUR never leaves a half-applied order behind. Only when
        # some line could actually need a landed cost.
        lc_candidates = [
            d
            for d in deltas
            if d["line"].product_id.is_storable
            and d["line"].product_uom_id.compare(d["remaining"], 0.0) > 0
        ]
        account = journal = ppv_product = False
        if lc_candidates:
            account = self._pp04_ppv_account()
            journal = self._pp04_inventory_journal()
            ppv_product = self._pp04_ppv_product()
        for d in deltas:
            po_line = d["line"]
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
                    _(
                        "Cannot convert the real price back to %(uom)s "
                        "for %(product)s."
                    )
                    % {
                        "uom": po_line.product_uom_id.display_name,
                        "product": po_line.product_id.display_name,
                    }
                )
            if po_line.product_uom_id.compare(
                new_price, po_line.price_unit
            ) != 0:
                po_line.write({"price_unit": new_price})
                po_changed = True
        # Re-read post-write values AND the post-write estimate; book
        # only the remaining gap.
        # need = est_post x remaining + eligible gross - current - drafts.
        # current re-reads STORED move values pro-rated to the remaining
        # quantity: product standard_price (hence remaining_value)
        # self-updates on every posted vendor bill, so remaining_value
        # would erase the billed delta this run must book. Stored values
        # move only via OCA syncs, validated landed costs, or manual
        # corrections -- exactly what a top-up must not repeat.
        # est_post floats with the OCA sync, so an OCA-synced remaining
        # stock is not re-corrected (no ghost landed cost); an untouched
        # stock keeps the frozen estimate and behaves as before.
        # A zero need means covered, a negative need books a reverse
        # top-up (never a silent skip of a real difference).
        lc_deltas = []
        booking_covered = False
        gap_checked = False
        for d in deltas:
            po_line = d["line"]
            if not (
                po_line.product_id.is_storable
                and po_line.product_uom_id.compare(d["remaining"], 0.0)
                > 0
            ):
                continue
            gap_checked = True
            current = sum(
                m.value * (m.remaining_qty / m.quantity) if m.quantity else 0.0
                for m in po_line.move_ids.filtered(
                    lambda m: m.state == "done"
                    and m.picking_id
                    and m.picking_id.picking_type_id.code == "incoming"
                    and not m.origin_returned_move_id
                )
            )
            est_post = self._pp04_line_estimated(po_line)
            eligible = min(d["remaining"], d["bill_qty"])
            gross_elig = (d["real"] - est_post) * eligible
            booked = self._pp04_booked_pool(po_line, d["pickings"])
            base = est_post * d["remaining"]
            need = company_currency.round(
                base + gross_elig - current - booked
            )
            if company_currency.is_zero(need):
                if not company_currency.is_zero(booked):
                    booking_covered = True
                continue
            d["pool"] = need
            lc_deltas.append(d)
        uncovered = [
            d
            for d in lc_deltas
            if not self._pp04_line_covered(
                d["line"],
                d["pickings"],
                self._pp04_line_latest_bill(d["line"], bill_lines),
            )
        ]
        landed = False
        if lc_deltas and not uncovered:
            raise UserError(
                _(
                    "A landed cost already covers these receipts "
                    "and bills; validate it instead of creating "
                    "another one."
                )
            )
        if uncovered:
            all_pickings = self.env["stock.picking"].browse()
            for d in uncovered:
                all_pickings |= d["pickings"]
            in_bills = bills.filtered(
                lambda b: b.move_type == "in_invoice"
            )
            latest_bill = (in_bills or bills).sorted(
                lambda b: (b.date or b.invoice_date or _dt.date.min, b.id)
            )[-1:]
            cost_lines = [
                (
                    0,
                    0,
                    {
                        "product_id": ppv_product.id,
                        "name": _(
                            "Price difference %(order)s %(product)s"
                        )
                        % {
                            "order": self.name,
                            "product": d["line"].product_id.display_name,
                        },
                        "price_unit": company_currency.round(d["pool"]),
                        "split_method": "by_quantity",
                        "account_id": account.id,
                    },
                )
                for d in uncovered
            ]
            landed = self.env["stock.landed.cost"].create(
                {
                    "picking_ids": [(6, 0, all_pickings.ids)],
                    "vendor_bill_id": latest_bill.id,
                    "date": latest_bill.date or fields.Date.today(),
                    "account_journal_id": journal.id,
                    "company_id": self.company_id.id,
                    "description": "pp-04:%s|bills:%s|pickings:%s"
                    % (
                        self.name,
                        ",".join(sorted(bills.mapped("name"))),
                        ",".join(sorted(all_pickings.mapped("name"))),
                    ),
                    "cost_lines": cost_lines,
                }
            )
            landed.compute_landed_cost()
        if landed:
            landed_msg = _("Landed cost %s is drafted.") % landed.name
            pool_total = sum(d["pool"] for d in uncovered)
        elif booking_covered:
            raise UserError(
                _(
                    "A landed cost already covers these receipts "
                    "and bills; validate it instead of creating "
                    "another one."
                )
            )
        elif gap_checked and not po_changed:
            raise UserError(
                _("Bill prices already match %s; nothing to apply.")
                % self.name
            )
        else:
            if po_changed:
                # OCA-first-run (or pre-corrected values): the PO sync
                # is the whole job. Report it and return the PO form
                # like every other non-LC path (no bool returns, so
                # callers always get an action dict).
                landed_msg = _(
                    "Bill price applied to the purchase order; "
                    "no landed cost needed (values already correct)."
                )
            else:
                landed_msg = _("No remaining stock, so no landed cost.")
            pool_total = sum(d["pool"] for d in deltas)
        self.message_post(
            body=_(
                "Bill price applied: %(count)d line(s), pool %(pool)s "
                "%(currency)s. %(landed)s"
            )
            % {
                "count": len(deltas),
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
                _("The price-variance product is missing; update the module.")
            )
        return product
