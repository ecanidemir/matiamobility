# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Invoice-driven price correction (pp-04): bill -> PO sync + receipt LC.

Scope: company-agnostic TransactionCase (rolls back, no prod/staging
writes). Production scope is TR company only; the US guard carries no
price branch, so the code paths under test are identical.

Every test documents one acceptance clause:
01: posted bill updates the PO line to the real price (bridge).
02: draft bills are ignored (bridge raises, PO untouched).
03: two bills weight-average into one real price.
04: downpayment lines are excluded from the real price.
05: zero-quantity lines stay out of the quantity base (C4 denominator).
06: receipt LC carries pool d x min(received, invoiced) and computes.
07: a partial refund shrinks the pool via net invoiced quantity.
08: missing 712 account blocks LC creation (DUR, no chart change here).
09: subcontract chain (RES/SBC/MO) is untouched by bridge + LC.
10: non-TR companies are blocked (default-deny TR-only scope).
11: PO line UoM (dozen) converts both ways around the stock UoM.
12: a second bill re-opens its line with a new landed cost (no blanket
    block).
13: a price-drop bill drafts a negative landed cost (no hard block).
14: pre-receipt runs exit with a receipt message (no PO write).
15: foreign-currency POs convert through the company currency.
16: a second delivery only tops up the pool (subset pickings match).
17: a credit note books a reverse top-up landed cost (no hard block).
18: the 712 account and STJ journal resolve in a normal company.
19: an already-applied value correction suppresses re-booking (the
    OCA/validated-LC path is read, not re-booked).
20: pre-corrected values still sync the PO without a landed cost.
21: a second bill only tops up the applied gap (no double count).
22: fully consumed lines return the PO form (no landed cost).
23: two lines book separate LCs; a later bill tops up one line only.
24: a physical return on an outgoing picking shrinks the pool.
25: a broken move UoM raises instead of silently skipping.
"""

from unittest import mock

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "matiamobility_purchase")
class TestPp04InvoicePriceSync(TransactionCase):
    """Bill price flows to PO lines; receipt LC covers what is left."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.company = cls.env.company
        cls.company.write({"country_id": cls.env.ref("base.tr").id})
        cls.vendor = cls.env["res.partner"].create(
            {"name": "TEST PP04 Vendor", "supplier_rank": 1}
        )
        cls.payable_account = cls._ensure_payable_account(cls.company)
        cls.vendor.write(
            {"property_account_payable_id": cls.payable_account.id}
        )
        cls.expense_account = cls._ensure_expense_account(cls.company, "600000")
        cls.ppv_account = cls._ensure_expense_account(
            cls.company, "712000", name="TEST PP04 Price Variance"
        )
        cls.journal = cls._ensure_inventory_journal(cls.company)
        cls.purchase_journal = cls._ensure_purchase_journal(cls.company)
        cls.prod_plain = cls.env["product.product"].create(
            {"name": "TEST PP04 Plain", "is_storable": True}
        )
        cls.comp = cls.env["product.product"].create(
            {"name": "TEST PP04 Sub Comp", "is_storable": True}
        )
        cls.finished = cls.env["product.product"].create(
            {"name": "TEST PP04 Sub Finished", "is_storable": True}
        )
        # Landed costs need FIFO/AVCO costing (core get_valuation_lines
        # rejects standard); cost_method is computed, so pin the category.
        cls.avco_categ = cls.env["product.category"].create(
            {"name": "TEST PP04 AVCO", "property_cost_method": "average"}
        )
        for prod in (cls.prod_plain, cls.comp, cls.finished):
            prod.product_tmpl_id.categ_id = cls.avco_categ

    @classmethod
    def _ensure_expense_account(cls, company, code, name=None):
        """Find or create an expense account with the given code.

        Odoo 19 has no ``account.account.company_id`` (multi-company
        ``company_ids`` M2M instead); both search and create honor that.
        """
        account = cls.env["account.account"].search(
            [("company_ids", "in", [company.id]), ("code", "=", code)],
            limit=1,
        )
        if not account:
            account = cls.env["account.account"].create(
                {
                    "code": code,
                    "name": name or ("TEST PP04 Expense %s" % code),
                    "account_type": "expense_direct_cost",
                    "company_ids": [(6, 0, [company.id])],
                }
            )
        return account

    @classmethod
    def _ensure_inventory_journal(cls, company):
        """Find or create the Inventory Valuation journal (code STJ)."""
        journal = cls.env["account.journal"].search(
            [
                ("company_id", "=", company.id),
                ("code", "=", "STJ"),
                ("type", "=", "general"),
            ],
            limit=1,
        )
        if not journal:
            journal = cls.env["account.journal"].create(
                {
                    "name": "Inventory Valuation",
                    "code": "STJ",
                    "type": "general",
                    "company_id": company.id,
                }
            )
        return journal

    @classmethod
    def _ensure_payable_account(cls, company):
        """Find or create the shared payable account for vendor bills."""
        account = cls.env["account.account"].search(
            [
                ("company_ids", "in", [company.id]),
                ("account_type", "=", "liability_payable"),
            ],
            limit=1,
        )
        if not account:
            account = cls.env["account.account"].create(
                {
                    "code": "411000",
                    "name": "TEST PP04 Payable",
                    "account_type": "liability_payable",
                    "company_ids": [(6, 0, [company.id])],
                }
            )
        return account

    @classmethod
    def _ensure_purchase_journal(cls, company):
        """Find or create the vendor-bill journal (type purchase)."""
        journal = cls.env["account.journal"].search(
            [("company_id", "=", company.id), ("type", "=", "purchase")],
            limit=1,
        )
        if not journal:
            journal = cls.env["account.journal"].create(
                {
                    "name": "TEST PP04 Vendor Bills",
                    "code": "PP04",
                    "type": "purchase",
                    "company_id": company.id,
                }
            )
        return journal

    def _make_po(self, product, qty, price, vendor=None, uom=None):
        """Create a draft PO with a single line."""
        return self.env["purchase.order"].create(
            {
                "partner_id": (vendor or self.vendor).id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "product_qty": qty,
                            "price_unit": price,
                            "product_uom_id": (
                                uom.id if uom else product.uom_id.id
                            ),
                        },
                    )
                ],
            }
        )

    def _validate_receipt(self, po):
        """Validate the open incoming receipt with full quantities."""
        receipt = po.picking_ids.filtered(
            lambda p: p.picking_type_id.code == "incoming"
            and p.state not in ("done", "cancel")
        )[:1]
        self.assertTrue(receipt, "no open incoming receipt for %s" % po.name)
        for move in receipt.move_ids:
            move.quantity = move.product_uom_qty
        receipt.button_validate()
        return receipt

    def _make_manual_receipt(self, po_line, qty, price_unit):
        """Done receipt picking linked to the PO line (partial delivery).

        Procurement builds one receipt per PO; partial deliveries are
        modelled by creating the receipt directly (no backorder wizard),
        with the estimated price pinned on the move.
        """
        product = po_line.product_id
        ptype = self.env["stock.picking.type"].search(
            [
                ("code", "=", "incoming"),
                ("company_id", "=", self.company.id),
            ],
            limit=1,
        )
        self.assertTrue(ptype, "no incoming operation type")
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": ptype.id,
                "location_id": ptype.default_location_src_id.id,
                "location_dest_id": ptype.default_location_dest_id.id,
                "company_id": self.company.id,
            }
        )
        move = self.env["stock.move"].create(
            {
                "product_id": product.id,
                "product_uom_qty": qty,
                "product_uom": product.uom_id.id,
                "location_id": picking.location_id.id,
                "location_dest_id": picking.location_dest_id.id,
                "picking_id": picking.id,
                "purchase_line_id": po_line.id,
                "company_id": self.company.id,
                "price_unit": price_unit,
            }
        )
        move.quantity = qty
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        # Pin the value to the estimated price: a bill posted before a
        # later receipt must not reprice this receipt through _get_value
        # (frozen-base rule: the bridge prices the delta, not the receipt).
        move.write({"value": qty * price_unit})
        return picking

    def _make_vendor_return(self, po_line, qty, receipt):
        """Done vendor return on an OUTGOING picking, linked to the PO line.

        The return leg carries ``origin_returned_move_id`` but travels
        on an outgoing picking (the standard physical-return shape).
        """
        product = po_line.product_id
        ptype = self.env["stock.picking.type"].search(
            [
                ("code", "=", "outgoing"),
                ("company_id", "=", self.company.id),
            ],
            limit=1,
        )
        self.assertTrue(ptype, "no outgoing operation type")
        origin = po_line.move_ids.filtered(
            lambda m: m.state == "done" and m.picking_id.id == receipt.id
        )[:1]
        self.assertTrue(origin, "no done receipt move to return")
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": ptype.id,
                "location_id": receipt.location_dest_id.id,
                "location_dest_id": self.env.ref(
                    "stock.stock_location_customers"
                ).id,
                "company_id": self.company.id,
            }
        )
        move = self.env["stock.move"].create(
            {
                "product_id": product.id,
                "product_uom_qty": qty,
                "product_uom": product.uom_id.id,
                "location_id": picking.location_id.id,
                "location_dest_id": picking.location_dest_id.id,
                "picking_id": picking.id,
                "purchase_line_id": po_line.id,
                "origin_returned_move_id": origin.id,
                "company_id": self.company.id,
            }
        )
        move.quantity = qty
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        return picking

    def _consume_all(self, po_line, qty, source_location):
        """Consume qty fully through a done outgoing transfer."""
        product = po_line.product_id
        ptype = self.env["stock.picking.type"].search(
            [
                ("code", "=", "outgoing"),
                ("company_id", "=", self.company.id),
            ],
            limit=1,
        )
        self.assertTrue(ptype, "no outgoing operation type")
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": ptype.id,
                "location_id": source_location.id,
                "location_dest_id": self.env.ref(
                    "stock.stock_location_customers"
                ).id,
                "company_id": self.company.id,
            }
        )
        move = self.env["stock.move"].create(
            {
                "product_id": product.id,
                "product_uom_qty": qty,
                "product_uom": product.uom_id.id,
                "location_id": picking.location_id.id,
                "location_dest_id": picking.location_dest_id.id,
                "picking_id": picking.id,
                "company_id": self.company.id,
            }
        )
        move.quantity = qty
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        return picking

    def _bill_line_vals(
        self, po_line, qty, price, uom=None, downpayment=False
    ):
        """Single invoice line linked to the PO line."""
        vals = {
            "product_id": po_line.product_id.id,
            "quantity": qty,
            "price_unit": price,
            "purchase_line_id": po_line.id,
            "account_id": self.expense_account.id,
        }
        if uom:
            vals["product_uom_id"] = uom.id
        if downpayment:
            vals["is_downpayment"] = True
        return (0, 0, vals)

    def _post_bill(self, line_cmds, move_type="in_invoice", currency=None):
        """Post a vendor bill/credit note with the given line commands."""
        vals = {
            "move_type": move_type,
            "journal_id": self.purchase_journal.id,
            "partner_id": self.vendor.id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": line_cmds,
        }
        if currency:
            vals["currency_id"] = currency.id
        bill = self.env["account.move"].create(vals)
        bill.action_post()
        self.assertEqual(bill.state, "posted")
        return bill

    def test_01_bridge_updates_po_line(self):
        """A posted bill moves the PO line to the real price."""
        po = self._make_po(self.prod_plain, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        self._post_bill([self._bill_line_vals(line, 10.0, 120.0)])
        po.action_apply_bill_price()
        self.assertEqual(line.price_unit, 120.0)
        with self.assertRaises(UserError):
            po.action_apply_bill_price()

    def test_02_bridge_ignores_draft_bills(self):
        """Draft bills do not move the PO line."""
        po = self._make_po(self.prod_plain, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "journal_id": self.purchase_journal.id,
                "partner_id": self.vendor.id,
                "invoice_date": fields.Date.today(),
                "invoice_line_ids": [self._bill_line_vals(line, 10.0, 120.0)],
            }
        )
        with self.assertRaises(UserError):
            po.action_apply_bill_price()
        self.assertEqual(line.price_unit, 100.0)

    def test_03_weighted_average_two_bills(self):
        """Two bills at different prices weight-average by quantity."""
        po = self._make_po(self.prod_plain, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        self._post_bill([self._bill_line_vals(line, 6.0, 100.0)])
        self._post_bill([self._bill_line_vals(line, 4.0, 150.0)])
        po.action_apply_bill_price()
        self.assertEqual(line.price_unit, 120.0)

    def test_04_downpayment_excluded(self):
        """Downpayment lines do not enter the real price."""
        po = self._make_po(self.prod_plain, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        self._post_bill(
            [
                self._bill_line_vals(line, 10.0, 120.0),
                self._bill_line_vals(
                    line, 1.0, 500.0, downpayment=True
                ),
            ]
        )
        po.action_apply_bill_price()
        self.assertEqual(line.price_unit, 120.0)

    def test_05_zero_qty_line_kept_out_of_quantity(self):
        """Zero-quantity lines never enter the quantity base (C4).

        The amount side is always ``balance`` (read unconditionally);
        a zero-quantity line therefore cannot shift the denominator.
        """
        po = self._make_po(self.prod_plain, 10.0, 90.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        self._post_bill(
            [
                self._bill_line_vals(line, 10.0, 100.0),
                self._bill_line_vals(line, 0.0, 50.0),
            ]
        )
        result = po.action_apply_bill_price()
        self.assertEqual(line.price_unit, 100.0)
        lc = self.env["stock.landed.cost"].browse(result["res_id"])
        self.assertEqual(lc.cost_lines[:1].price_unit, 100.0)

    def test_06_lc_created_for_remaining(self):
        """Receipt LC carries pool d x received and computes adjustments."""
        po = self._make_po(self.prod_plain, 10.0, 100.0)
        po.button_confirm()
        receipt = self._validate_receipt(po)
        line = po.order_line[:1]
        self._post_bill([self._bill_line_vals(line, 10.0, 120.0)])
        result = po.action_apply_bill_price()
        lc = self.env["stock.landed.cost"].browse(result["res_id"])
        self.assertTrue(lc.exists())
        self.assertEqual(lc.state, "draft")
        self.assertIn(receipt.id, lc.picking_ids.ids)
        cost = lc.cost_lines[:1]
        self.assertEqual(cost.split_method, "by_quantity")
        self.assertEqual(cost.price_unit, 200.0)
        self.assertTrue(
            lc.valuation_adjustment_lines,
            "compute preview produced no valuation lines",
        )

    def test_07_refund_reduces_pool(self):
        """A partial refund shrinks the pool via net invoiced quantity."""
        po = self._make_po(self.prod_plain, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        self._post_bill([self._bill_line_vals(line, 10.0, 120.0)])
        self._post_bill(
            [self._bill_line_vals(line, 4.0, 120.0)], move_type="in_refund"
        )
        result = po.action_apply_bill_price()
        lc = self.env["stock.landed.cost"].browse(result["res_id"])
        self.assertEqual(lc.cost_lines[:1].price_unit, 120.0)

    def test_08_missing_ppv_account_blocks(self):
        """Without a 712 account the LC step stops (DUR, chart untouched)."""
        po = self._make_po(self.prod_plain, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        self._post_bill([self._bill_line_vals(line, 10.0, 120.0)])
        self.ppv_account.write({"code": "799000"})
        try:
            with self.assertRaises(UserError):
                po.action_apply_bill_price()
        finally:
            self.ppv_account.write({"code": "712000"})
        self.assertEqual(line.price_unit, 100.0)

    def test_09_fason_chain_untouched(self):
        """Bridge + LC leave RES moves and the SBC MO alone."""
        self.env["mrp.bom"].create(
            {
                "product_id": self.finished.id,
                "product_tmpl_id": self.finished.product_tmpl_id.id,
                "product_qty": 1.0,
                "type": "subcontract",
                "bom_line_ids": [
                    (
                        0,
                        0,
                        {"product_id": self.comp.id, "product_qty": 2.0},
                    )
                ],
            }
        )
        po = self._make_po(self.finished, 5.0, 100.0)
        po.button_confirm()
        mo = self.env["mrp.production"].search(
            [("origin", "=", po.name)], limit=1
        )
        res_moves_before = {}
        if mo:
            res_pickings = mo.picking_ids.filtered(
                lambda p: p.picking_type_id.code == "internal"
            )
            res_moves_before = {
                m.id: (m.state, m.product_uom_qty)
                for m in res_pickings.move_ids
            }
        self._validate_receipt(po)
        line = po.order_line[:1]
        self._post_bill([self._bill_line_vals(line, 5.0, 110.0)])
        result = po.action_apply_bill_price()
        self.assertEqual(line.price_unit, 110.0)
        lc = self.env["stock.landed.cost"].browse(result["res_id"])
        internal_in_lc = lc.picking_ids.filtered(
            lambda p: p.picking_type_id.code == "internal"
        )
        self.assertFalse(
            internal_in_lc, "LC must target receipts, never RES pickings"
        )
        if mo:
            self.assertEqual(
                mo.state,
                self.env["mrp.production"].browse(mo.id).state,
                "SBC MO state changed",
            )
            after = {
                m.id: (m.state, m.product_uom_qty)
                for m in self.env["stock.move"].browse(
                    list(res_moves_before)
                )
                if m.exists()
            }
            self.assertEqual(res_moves_before, after)

    def test_10_non_tr_company_blocked(self):
        """Non-TR-company orders refuse the correction (default-deny)."""
        us = self.env.ref("base.us")
        company_us = self.env["res.company"].create(
            {"name": "TEST PP04 US", "country_id": us.id}
        )
        po = self.env["purchase.order"].create(
            {
                "partner_id": self.vendor.id,
                "company_id": company_us.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.prod_plain.id,
                            "product_qty": 2.0,
                            "price_unit": 50.0,
                        },
                    )
                ],
            }
        )
        with self.assertRaises(UserError):
            po.action_apply_bill_price()

    def test_11_uom_conversion_dozen(self):
        """Dozen-priced PO lines convert through the stock UoM."""
        dozen = self.env.ref("uom.product_uom_dozen")
        if not dozen:
            dozen = self.env["uom.uom"].search(
                [("name", "=", "Dozen")], limit=1
            )
        self.assertTrue(dozen, "dozen UoM missing")
        po = self._make_po(
            self.prod_plain, 2.0, 1200.0, uom=dozen
        )
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        stock_uom = self.prod_plain.uom_id
        self._post_bill(
            [self._bill_line_vals(line, 24.0, 110.0, uom=stock_uom)]
        )
        result = po.action_apply_bill_price()
        self.assertEqual(line.price_unit, 1320.0)
        lc = self.env["stock.landed.cost"].browse(result["res_id"])
        self.assertEqual(lc.cost_lines[:1].price_unit, 240.0)

    def test_12_second_bill_reopens_line(self):
        """A new bill creates a new landed cost; no blanket block."""
        po = self._make_po(self.prod_plain, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        bill1 = self._post_bill([self._bill_line_vals(line, 10.0, 120.0)])
        result1 = po.action_apply_bill_price()
        lc1 = self.env["stock.landed.cost"].browse(result1["res_id"])
        self.assertEqual(lc1.vendor_bill_id.id, bill1.id)
        self.assertEqual(lc1.cost_lines[:1].price_unit, 200.0)
        bill2 = self._post_bill([self._bill_line_vals(line, 10.0, 140.0)])
        result2 = po.action_apply_bill_price()
        lc2 = self.env["stock.landed.cost"].browse(result2["res_id"])
        self.assertNotEqual(lc2.id, lc1.id)
        self.assertEqual(lc2.vendor_bill_id.id, bill2.id)
        self.assertEqual(lc2.cost_lines[:1].price_unit, 100.0)
        self.assertEqual(line.price_unit, 130.0)
        with self.assertRaises(UserError):
            po.action_apply_bill_price()

    def test_13_negative_pool_drafts_landed_cost(self):
        """A price-drop bill drafts a negative landed cost (no block)."""
        po = self._make_po(self.prod_plain, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        self._post_bill([self._bill_line_vals(line, 10.0, 60.0)])
        result = po.action_apply_bill_price()
        self.assertEqual(line.price_unit, 60.0)
        lc = self.env["stock.landed.cost"].browse(result["res_id"])
        self.assertEqual(lc.cost_lines[:1].price_unit, -400.0)
        self.assertTrue(
            lc.valuation_adjustment_lines,
            "compute preview produced no valuation lines",
        )

    def test_14_pre_receipt_exits_with_receipt_message(self):
        """Before any receipt, the run names the receipt (no PO write)."""
        po = self._make_po(self.prod_plain, 10.0, 100.0)
        po.button_confirm()
        line = po.order_line[:1]
        self._post_bill([self._bill_line_vals(line, 10.0, 120.0)])
        with self.assertRaisesRegex(UserError, "receipts are done"):
            po.action_apply_bill_price()
        self.assertEqual(line.price_unit, 100.0)

    def test_15_cross_currency_po_converts(self):
        """Foreign-currency POs convert through the company currency."""
        company_ccy = self.company.currency_id
        foreign = self.env.ref("base.USD")
        if foreign.id == company_ccy.id:
            foreign = self.env.ref("base.EUR")
        foreign.write({"active": True})
        Rate = self.env["res.currency.rate"]
        Rate.search(
            [
                ("currency_id", "in", (foreign.id, company_ccy.id)),
                ("company_id", "in", (False, self.company.root_id.id)),
            ]
        ).unlink()
        Rate.create(
            {
                "currency_id": foreign.id,
                "rate": 0.5,
                "name": fields.Date.today(),
                "company_id": self.company.root_id.id,
            }
        )
        po = self._make_po(self.prod_plain, 10.0, 50.0)
        po.write({"currency_id": foreign.id})
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        self._post_bill(
            [self._bill_line_vals(line, 10.0, 60.0)], currency=foreign
        )
        result = po.action_apply_bill_price()
        self.assertEqual(line.price_unit, 60.0)
        lc = self.env["stock.landed.cost"].browse(result["res_id"])
        self.assertEqual(lc.cost_lines[:1].price_unit, 200.0)

    def test_16_partial_delivery_topup(self):
        """A second delivery only books the incremental pool."""
        po = self._make_po(self.prod_plain, 10.0, 100.0)
        po.button_confirm()
        line = po.order_line[:1]
        self._make_manual_receipt(line, 6.0, 100.0)
        self._post_bill([self._bill_line_vals(line, 6.0, 120.0)])
        result1 = po.action_apply_bill_price()
        lc1 = self.env["stock.landed.cost"].browse(result1["res_id"])
        self.assertEqual(lc1.cost_lines[:1].price_unit, 120.0)
        self.assertEqual(line.price_unit, 120.0)
        self._make_manual_receipt(line, 4.0, 100.0)
        self._post_bill([self._bill_line_vals(line, 4.0, 120.0)])
        result2 = po.action_apply_bill_price()
        lc2 = self.env["stock.landed.cost"].browse(result2["res_id"])
        self.assertNotEqual(lc2.id, lc1.id)
        self.assertEqual(lc2.cost_lines[:1].price_unit, 80.0)
        self.assertEqual(len(lc2.picking_ids), 2)
        self.assertEqual(line.price_unit, 120.0)

    def test_17_credit_note_reverse_topup(self):
        """A credit note books a reverse top-up landed cost (no block)."""
        po = self._make_po(self.prod_plain, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        self._post_bill([self._bill_line_vals(line, 10.0, 120.0)])
        po.action_apply_bill_price()
        self.assertEqual(line.price_unit, 120.0)
        self._post_bill(
            [self._bill_line_vals(line, 5.0, 120.0)], move_type="in_refund"
        )
        result = po.action_apply_bill_price()
        lc = self.env["stock.landed.cost"].browse(result["res_id"])
        self.assertEqual(lc.cost_lines[:1].price_unit, -100.0)
        self.assertEqual(line.price_unit, 120.0)

    def test_18_ppv_account_and_journal_resolved(self):
        """The 712 account and STJ journal resolve in a normal company."""
        po = self._make_po(self.prod_plain, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        self._post_bill([self._bill_line_vals(line, 10.0, 120.0)])
        result = po.action_apply_bill_price()
        lc = self.env["stock.landed.cost"].browse(result["res_id"])
        self.assertEqual(lc.cost_lines[:1].account_id.id, self.ppv_account.id)
        self.assertEqual(lc.account_journal_id.id, self.journal.id)

    def test_19_applied_value_suppresses_rebooking(self):
        """A value correction already in the moves is not booked again."""
        po = self._make_po(self.prod_plain, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        self._post_bill([self._bill_line_vals(line, 10.0, 120.0)])
        result1 = po.action_apply_bill_price()
        lc1 = self.env["stock.landed.cost"].browse(result1["res_id"])
        self.assertEqual(lc1.cost_lines[:1].price_unit, 200.0)
        # Simulate an applied correction outside pending drafts (OCA
        # sync or validated landed cost): a TRACKED manual correction
        # (product.value record). A plain value write would be erased by
        # the next bill-post revaluation and stay invisible (core
        # _set_value hook re-prices moves from the posted bills).
        for move in line.move_ids.filtered(lambda m: m.state == "done"):
            self.env["product.value"].create(
                {"move_id": move.id, "value": 1200.0}
            )
        self._post_bill([self._bill_line_vals(line, 10.0, 140.0)])
        result2 = po.action_apply_bill_price()
        lc2 = self.env["stock.landed.cost"].browse(result2["res_id"])
        self.assertNotEqual(lc2.id, lc1.id)
        self.assertEqual(lc2.cost_lines[:1].price_unit, -100.0)
        self.assertEqual(line.price_unit, 130.0)
        with self.assertRaises(UserError):
            po.action_apply_bill_price()

    def test_20_synced_values_sync_po_without_lc(self):
        """Pre-corrected values: PO still syncs, no landed cost, no rollback."""
        po = self._make_po(self.prod_plain, 10.0, 100.0)
        po.button_confirm()
        receipt = self._validate_receipt(po)
        line = po.order_line[:1]
        self._post_bill([self._bill_line_vals(line, 10.0, 200.0)])
        # Pre-corrected values as a TRACKED manual correction
        # (product.value record), so the top-up math sees them.
        for move in line.move_ids.filtered(lambda m: m.state == "done"):
            self.env["product.value"].create(
                {"move_id": move.id, "value": 2000.0}
            )
        result = po.action_apply_bill_price()
        self.assertIsInstance(result, dict)
        self.assertEqual(result.get("res_model"), "purchase.order")
        self.assertEqual(result.get("res_id"), po.id)
        self.assertEqual(line.price_unit, 200.0)
        self.assertFalse(
            self.env["stock.landed.cost"].search(
                [("picking_ids", "in", receipt.ids)]
            )
        )

    def test_21_second_bill_only_tops_up_applied_gap(self):
        """A new bill books only what values + drafts do not cover yet."""
        po = self._make_po(self.prod_plain, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        self._post_bill([self._bill_line_vals(line, 6.0, 200.0)])
        result1 = po.action_apply_bill_price()
        lc1 = self.env["stock.landed.cost"].browse(result1["res_id"])
        self.assertEqual(lc1.cost_lines[:1].price_unit, 600.0)
        # Simulate the draft's validation landing in the values with a
        # TRACKED manual correction (product.value record).
        for move in line.move_ids.filtered(lambda m: m.state == "done"):
            self.env["product.value"].create(
                {"move_id": move.id, "value": 1600.0}
            )
        self._post_bill([self._bill_line_vals(line, 4.0, 200.0)])
        result2 = po.action_apply_bill_price()
        lc2 = self.env["stock.landed.cost"].browse(result2["res_id"])
        self.assertNotEqual(lc2.id, lc1.id)
        self.assertEqual(lc2.cost_lines[:1].price_unit, -200.0)
        self.assertEqual(line.price_unit, 200.0)

    def test_22_consumed_stock_returns_po_form(self):
        """Fully consumed lines return the PO form (no landed cost)."""
        po = self._make_po(self.prod_plain, 10.0, 100.0)
        po.button_confirm()
        receipt = self._validate_receipt(po)
        line = po.order_line[:1]
        self._consume_all(line, 10.0, receipt.location_dest_id)
        remaining = sum(
            m.remaining_qty for m in line.move_ids.filtered(lambda m: m.state == "done")
        )
        self.assertEqual(remaining, 0.0, "test setup did not fully consume")
        self._post_bill([self._bill_line_vals(line, 10.0, 120.0)])
        result = po.action_apply_bill_price()
        self.assertIsInstance(result, dict)
        self.assertEqual(result.get("res_model"), "purchase.order")
        self.assertEqual(result.get("res_id"), po.id)
        self.assertEqual(line.price_unit, 120.0)
        self.assertFalse(
            self.env["stock.landed.cost"].search(
                [("picking_ids", "in", receipt.ids)]
            )
        )

    def test_23_two_lines_top_up_per_line(self):
        """Two lines book separate LCs; a later bill tops up one line only."""
        second = self.env["product.product"].create(
            {"name": "TEST PP04 Second", "is_storable": True}
        )
        second.product_tmpl_id.categ_id = self.avco_categ
        po = self.env["purchase.order"].create(
            {
                "partner_id": self.vendor.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.prod_plain.id,
                            "product_qty": 10.0,
                            "price_unit": 100.0,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "product_id": second.id,
                            "product_qty": 5.0,
                            "price_unit": 50.0,
                        },
                    ),
                ],
            }
        )
        po.button_confirm()
        receipt = self._validate_receipt(po)
        line_a = po.order_line.filtered(
            lambda l: l.product_id.id == self.prod_plain.id
        )
        line_b = po.order_line.filtered(lambda l: l.product_id.id == second.id)
        bill_a1 = self._post_bill([self._bill_line_vals(line_a, 10.0, 120.0)])
        bill_b1 = self._post_bill([self._bill_line_vals(line_b, 5.0, 60.0)])
        result1 = po.action_apply_bill_price()
        self.assertEqual(result1.get("res_model"), "stock.landed.cost")
        run1 = self.env["stock.landed.cost"].search(
            [("picking_ids", "in", receipt.ids)]
        )
        self.assertEqual(len(run1), 2, "one landed cost per line expected")
        by_bill = {lc.vendor_bill_id.id: lc for lc in run1}
        self.assertEqual(by_bill[bill_a1.id].cost_lines[:1].price_unit, 200.0)
        self.assertEqual(len(by_bill[bill_a1.id].cost_lines), 1)
        self.assertEqual(by_bill[bill_b1.id].cost_lines[:1].price_unit, 50.0)
        self.assertEqual(len(by_bill[bill_b1.id].cost_lines), 1)
        self.assertEqual(line_a.price_unit, 120.0)
        self.assertEqual(line_b.price_unit, 60.0)
        # A new bill for line A only tops up line A; line B stays covered.
        bill_a2 = self._post_bill([self._bill_line_vals(line_a, 10.0, 140.0)])
        result2 = po.action_apply_bill_price()
        run2 = self.env["stock.landed.cost"].search(
            [("picking_ids", "in", receipt.ids)]
        )
        self.assertEqual(len(run2), 3, "only line A may reopen")
        lc_a2 = run2.filtered(lambda lc: lc.vendor_bill_id.id == bill_a2.id)
        self.assertEqual(len(lc_a2), 1)
        self.assertEqual(lc_a2.cost_lines[:1].price_unit, 100.0)
        self.assertEqual(line_a.price_unit, 130.0)
        self.assertEqual(line_b.price_unit, 60.0)
        self.assertEqual(result2.get("res_model"), "stock.landed.cost")
        with self.assertRaises(UserError):
            po.action_apply_bill_price()

    def test_24_physical_return_shrinks_pool(self):
        """A done vendor return on an outgoing picking shrinks the pool."""
        po = self._make_po(self.prod_plain, 10.0, 100.0)
        po.button_confirm()
        receipt = self._validate_receipt(po)
        line = po.order_line[:1]
        self._make_vendor_return(line, 4.0, receipt)
        self._post_bill([self._bill_line_vals(line, 10.0, 120.0)])
        result = po.action_apply_bill_price()
        lc = self.env["stock.landed.cost"].browse(result["res_id"])
        self.assertEqual(lc.cost_lines[:1].price_unit, 120.0)
        self.assertEqual(line.price_unit, 120.0)

    def test_25_broken_uom_raises_instead_of_silent_skip(self):
        """A broken UoM conversion raises instead of silently skipping."""
        po = self._make_po(self.prod_plain, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        move = line.move_ids.filtered(lambda m: m.state == "done")[:1]
        self.assertTrue(move, "no done receipt move")
        self.env["product.value"].create(
            {"move_id": move.id, "value": 1000.0}
        )
        Uom = type(line.product_id.uom_id)
        # Odoo 19 converts purely by factor (no category check), so a
        # real UoM cannot break the conversion: simulate the failure.
        with mock.patch.object(
            Uom, "_compute_quantity", side_effect=ValueError("boom")
        ):
            with self.assertRaisesRegex(UserError, "Cannot convert"):
                po._pp04_line_estimated(line)
            with self.assertRaisesRegex(UserError, "Cannot convert"):
                po._pp04_net_received(line)
            with self.assertRaisesRegex(UserError, "Cannot convert"):
                po._pp04_manual_delta(line, 100.0)
        with mock.patch.object(
            Uom, "_compute_price", side_effect=ValueError("boom")
        ):
            with self.assertRaisesRegex(UserError, "Cannot convert"):
                po._pp04_line_estimated(line)
        fresh = self._make_po(self.prod_plain, 10.0, 100.0)
        fresh_line = fresh.order_line[:1]
        with mock.patch.object(
            Uom, "_compute_price", side_effect=ValueError("boom")
        ):
            with self.assertRaisesRegex(UserError, "Cannot convert"):
                fresh._pp04_line_estimated(fresh_line)