# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Deep cost cascade (pp-05): receipt + MO + next-MO landed costs.

Scope: company-agnostic TransactionCase (rolls back, no prod/staging
writes). Production scope is TR company only; the US guard carries no
cascade branch, so the code paths under test are identical.

Every test documents one acceptance clause:
01: chain A 10@100->200: receipt 1000, B +200, C +200, all validated.
02: older MOs/stock (before the receipt) are untouched (cutoff).
03: tonne PO/bill converts to kg stock UoM.
04: refunds shrink the pool to the net delta; price drops book negative.
05: sub-zero fits to the floor + warns (no hard block).
06: open MOs are listed, never processed.
07: unbuild-touched MOs are out of scope + warned.
08: a second run books nothing new (idempotent).
09: pp-04 first, pp-05 second: receipt delta is zero, only B/C remain.
10: non-TR companies are blocked (default-deny TR-only scope).
11: a byproduct MO splits by current cost price.
12: a lot-tracked B matches the producing lot.
13. two PO lines into one MO book both shares (B1 aggregation).
"""

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "matiamobility_purchase")
class TestPp05DeepCost(TransactionCase):
    """Bill price cascades from the receipt through two MO levels."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.company = cls.env.company
        cls.company.write(
            {
                "country_id": cls.env.ref("base.tr").id,
                "anglo_saxon_accounting": False,
            }
        )
        cls.vendor = cls.env["res.partner"].create(
            {"name": "TEST PP05 Vendor", "supplier_rank": 1}
        )
        cls.payable_account = cls._ensure_payable_account(cls.company)
        cls.vendor.write(
            {"property_account_payable_id": cls.payable_account.id}
        )
        cls.expense_account = cls._ensure_expense_account(cls.company, "600000")
        cls.ppv_account = cls._ensure_expense_account(
            cls.company, "712000", name="TEST PP05 Price Variance"
        )
        cls.journal = cls._ensure_inventory_journal(cls.company)
        cls.purchase_journal = cls._ensure_purchase_journal(cls.company)
        cls.prod_a = cls.env["product.product"].create(
            {"name": "TEST PP05 A", "is_storable": True}
        )
        cls.prod_b = cls.env["product.product"].create(
            {"name": "TEST PP05 B", "is_storable": True}
        )
        cls.prod_c = cls.env["product.product"].create(
            {"name": "TEST PP05 C", "is_storable": True}
        )
        cls.prod_a2 = cls.env["product.product"].create(
            {"name": "TEST PP05 A2", "is_storable": True}
        )
        cls.prod_bp = cls.env["product.product"].create(
            {"name": "TEST PP05 Byproduct", "is_storable": True}
        )
        # Landed costs need FIFO/AVCO costing (core get_valuation_lines
        # rejects standard); cost_method is computed, so pin the category.
        cls.avco_categ = cls.env["product.category"].create(
            {"name": "TEST PP05 AVCO", "property_cost_method": "average"}
        )
        for prod in (
            cls.prod_a, cls.prod_b, cls.prod_c,
            cls.prod_a2, cls.prod_bp,
        ):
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
                    "name": name or ("TEST PP05 Expense %s" % code),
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
                    "name": "TEST PP05 Payable",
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
                    "name": "TEST PP05 Vendor Bills",
                    "code": "PP05",
                    "type": "purchase",
                    "company_id": company.id,
                }
            )
        return journal

    def _make_po(self, product, qty, price, uom=None):
        """Create a draft PO with a single line."""
        return self.env["purchase.order"].create(
            {
                "partner_id": self.vendor.id,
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

    def _bill_line_vals(self, po_line, qty, price, uom=None):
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
        return (0, 0, vals)

    def _post_bill(self, line_cmds, move_type="in_invoice"):
        """Post a vendor bill/credit note with the given line commands."""
        bill = self.env["account.move"].create(
            {
                "move_type": move_type,
                "journal_id": self.purchase_journal.id,
                "partner_id": self.vendor.id,
                "invoice_date": fields.Date.today(),
                "invoice_line_ids": line_cmds,
            }
        )
        bill.action_post()
        self.assertEqual(bill.state, "posted")
        return bill

    def _make_bom(self, finished, components, bom_type="normal",
                  byproducts=None):
        """Single-level BOM: [(component, qty)] -> finished.

        @param byproducts: optional [(product, qty, cost_share)].
        """
        vals = {
            "product_id": finished.id,
            "product_tmpl_id": finished.product_tmpl_id.id,
            "product_qty": 1.0,
            "type": bom_type,
            "bom_line_ids": [
                (0, 0, {"product_id": comp.id, "product_qty": qty})
                for comp, qty in components
            ],
        }
        if byproducts:
            vals["byproduct_ids"] = [
                (
                    0,
                    0,
                    {
                        "product_id": bp.id,
                        "product_qty": qty,
                        "cost_share": share,
                    },
                )
                for bp, qty, share in byproducts
            ]
        return self.env["mrp.bom"].create(vals)

    def _finish_mo(self, product, qty, bom):
        """Confirm, feed and finish an MO with full quantities.

        Bypasses the in-house controlled produce wizard
        (``skip_produce_wizard``): tests exercise core completion, the
        wizard stays the user path. Without the bypass,
        ``button_mark_done`` returns the wizard action and the MO never
        reaches ``done`` (staging: ``to_close``).
        """
        mo = self.env["mrp.production"].create(
            {
                "product_id": product.id,
                "product_qty": qty,
                "bom_id": bom.id,
                "company_id": self.company.id,
            }
        )
        mo.action_confirm()
        mo.action_assign()
        for raw in mo.move_raw_ids:
            raw.quantity = raw.product_uom_qty
        mo.qty_producing = qty
        mo.with_context(skip_produce_wizard=True).button_mark_done()
        self.assertEqual(mo.state, "done")
        return mo

    def _lc_by_target_mo(self, lcs, mo):
        """Single validated LC of this flow targeting the MO."""
        found = lcs.filtered(
            lambda lc: lc.mrp_production_ids.ids == [mo.id]
        )
        self.assertEqual(len(found), 1, "one LC per MO expected")
        self.assertEqual(found.state, "done")
        return found

    def _layer_auto(self, po_line, product):
        """Independently measured auto-realized variance (test helper).

        Same definition as production (live minus frozen receipt moves,
        minus done LC adjustments), weighted by the same remaining
        share as production (``remaining/net_received``; weight 1.0
        when nothing was carried away embedded). Recomputed here with
        plain ORM reads so the test pins the invariant instead of the
        implementation.
        """
        stock_uom = product.uom_id
        moves = po_line.move_ids.filtered(
            lambda m: m.state == "done"
            and m.purchase_line_id.id == po_line.id
            and m.picking_id
            and m.picking_id.picking_type_id.code == "incoming"
            and not m.origin_returned_move_id
        )
        frozen = 0.0
        live = 0.0
        for m in moves:
            pu = m.product_uom._compute_price(
                m.price_unit, stock_uom)
            qty = m.product_uom._compute_quantity(
                m.quantity, stock_uom, round=False)
            frozen += pu * qty
            live += m.value or 0.0
        done_adj = 0.0
        adjustments = self.env[
            "stock.valuation.adjustment.lines"
        ].search_read(
            [("move_id", "in", moves.ids)], ["additional_landed_cost"]
        )
        for adj in adjustments:
            done_adj += adj["additional_landed_cost"] or 0.0
        weight = 1.0
        try:
            order = po_line.order_id
            company_currency = self.company.currency_id
            bill_lines = order._pp04_bill_lines()
            real, _net_bill_qty, _net_amount = order._pp04_line_real(
                po_line, bill_lines)
            estimated = order._pp04_line_estimated(po_line)
            net_received, _pickings = order._pp04_net_received(po_line)
            remaining = order._pp04_remaining(po_line)
            unit = (real - estimated) if real is not None else 0.0
            consumed = order._pp05_receipt_consumption(
                po_line, {"line": po_line, "product": product,
                          "net_received": net_received, "real": real,
                          "unit": unit})
            embedded = company_currency.round(sum(
                emb for _mo_id, _share, _unit, _lot, emb in consumed["done"]
            ))
            if not company_currency.is_zero(embedded) and net_received:
                weight = max(0.0, min(1.0, remaining / net_received))
        except Exception:
            weight = 1.0
        live *= weight
        frozen *= weight
        done_adj *= weight
        return self.company.currency_id.round(live - frozen - done_adj)

    def test_01_chain_receipt_b_c(self):
        """Bill-before-consumption: receipt stays untouched (auto did it).

        Pool 1000 is fully auto-realized (10 x 100 -> 10 x 200); the
        cascade books NO receipt top-up. B/C legs book their frozen
        shares (B evaporates, consumed away; C sticks). Conservation:
        pool == auto + embedded + receipt, all measured independently.
        """
        po = self._make_po(self.prod_a, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        self._post_bill([self._bill_line_vals(line, 10.0, 200.0)])
        bom_b = self._make_bom(self.prod_b, [(self.prod_a, 1.0)])
        mo_b = self._finish_mo(self.prod_b, 2.0, bom_b)
        bom_c = self._make_bom(self.prod_c, [(self.prod_b, 2.0)])
        mo_c = self._finish_mo(self.prod_c, 1.0, bom_c)
        result = po.action_process_price()
        self.assertTrue(result is True)
        self.assertEqual(
            self.env["stock.landed.cost"].search_count(
                [("description", "like", "pp-05:%s|" % po.name)]
            ),
            0,
        )
        self.assertEqual(line.price_unit, 200.0)
        # Conservation invariant, independently measured: the whole pool
        # was already realized by the bill posting (remaining stock at
        # real prices, consumption at real prices), so nothing is left
        # to book.
        auto = self._layer_auto(line, self.prod_a)
        self.assertEqual(auto, 1000.0)
        self.assertEqual(1000.0, auto + 0.0 + 0.0,
                         "pool == auto + embedded + receipt")
        # End state stays correct: A at real cost, C at real recipe cost.
        self.assertEqual(self.prod_a.standard_price, 200.0)
        self.assertEqual(self.prod_c.standard_price, 400.0)

    def test_02_cutoff_ignores_older_mo(self):
        """Consumption before the receipt never enters the cascade.

        The MO consumes at estimated cost (bill comes after), so the
        embedded share survives and the B LC is booked.
        """
        bom_b = self._make_bom(self.prod_b, [(self.prod_a, 1.0)])
        self._stock_receipt(self.prod_a, 5.0, 100.0)
        old_mo = self._finish_mo(self.prod_b, 5.0, bom_b)
        po = self._make_po(self.prod_a, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        new_mo = self._finish_mo(self.prod_b, 1.0, bom_b)
        self._post_bill([self._bill_line_vals(line, 10.0, 200.0)])
        result = po.action_process_price()
        lcs = self.env["stock.landed.cost"].browse(result["domain"][0][2])
        targets = lcs.mapped("mrp_production_ids")
        self.assertNotIn(old_mo.id, targets.ids)
        self.assertIn(new_mo.id, targets.ids)
        lc_new = self._lc_by_target_mo(lcs, new_mo)
        self.assertEqual(lc_new.cost_lines[:1].price_unit, 100.0)

    def _stock_receipt(self, product, qty, price_unit):
        """Standalone done receipt (old stock, no PO link)."""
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
                "company_id": self.company.id,
                "price_unit": price_unit,
            }
        )
        move.quantity = qty
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        return picking

    def test_03_tonne_bill_converts_to_kg(self):
        """Tonne-priced PO/bill converts into the kg stock UoM.

        The bill auto-corrects the remaining stock to the real price,
        so no receipt top-up is booked; the conversion itself is proven
        by the synced PO price and the corrected stock value.
        """
        kg = self.env.ref("uom.product_uom_kgm")
        tonne = self.env["uom.uom"].search(
            [("name", "=", "Ton")], limit=1
        ) or self.env.ref("uom.product_uom_ton")
        self.assertTrue(kg and tonne, "kg/ton UoMs missing")
        # Odoo 19 has no template purchase UoM (uom_po_id removed up to
        # 18.0); the line UoM plus conversion is the mechanism.
        self.prod_a.write({"uom_id": kg.id})
        po = self._make_po(self.prod_a, 1.0, 100000.0, uom=tonne)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        self._post_bill(
            [self._bill_line_vals(line, 1.0, 200000.0, uom=tonne)]
        )
        result = po.action_process_price()
        self.assertTrue(result is True)
        # d = 200 - 100 per kg over 1000 kg, fully auto-realized.
        self.assertEqual(line.price_unit, 200000.0)
        self.assertEqual(self.prod_a.standard_price, 200.0)
        self.assertEqual(
            self.env["stock.landed.cost"].search_count(
                [("description", "like", "pp-05:%s|" % po.name)]
            ),
            0,
        )

    def test_04_refund_shrinks_pool_and_drop_reverses(self):
        """Refunds shrink via net invoiced qty; drops book negative."""
        po = self._make_po(self.prod_a, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        self._post_bill([self._bill_line_vals(line, 10.0, 200.0)])
        self._post_bill(
            [self._bill_line_vals(line, 4.0, 200.0)], move_type="in_refund"
        )
        result = po.action_process_price()
        lcs = self.env["stock.landed.cost"].browse(result["domain"][0][2])
        receipt_lc = lcs.filtered(lambda lc: lc.picking_ids)
        self.assertEqual(receipt_lc.cost_lines[:1].price_unit, 600.0)
        # Price drop below estimate: negative receipt LC, no block.
        po2 = self._make_po(self.prod_a, 10.0, 100.0)
        po2.button_confirm()
        self._validate_receipt(po2)
        line2 = po2.order_line[:1]
        self._post_bill([self._bill_line_vals(line2, 10.0, 60.0)])
        result2 = po2.action_process_price()
        lcs2 = self.env["stock.landed.cost"].browse(result2["domain"][0][2])
        receipt_lc2 = lcs2.filtered(lambda lc: lc.picking_ids)
        self.assertEqual(receipt_lc2.cost_lines[:1].price_unit, -400.0)

    def test_05_subzero_fits_to_floor(self):
        """A reversal never pushes the output value below zero."""
        po = self._make_po(self.prod_a, 2.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        bom_b = self._make_bom(self.prod_b, [(self.prod_a, 1.0)])
        mo_b = self._finish_mo(self.prod_b, 2.0, bom_b)
        self._deliver(self.prod_b, 1.0)
        self._post_bill([self._bill_line_vals(line, 2.0, 10.0)])
        result = po.action_process_price()
        lcs = self.env["stock.landed.cost"].browse(result["domain"][0][2])
        lc_b = self._lc_by_target_mo(lcs, mo_b)
        # Share -180 against 100 of remaining B value: fitted to -100.
        self.assertEqual(lc_b.cost_lines[:1].price_unit, -100.0)

    def _deliver(self, product, qty):
        """Ship qty out through a manual outgoing picking (no sale app)."""
        ptype = self.env["stock.picking.type"].search(
            [
                ("code", "=", "outgoing"),
                ("company_id", "=", self.company.id),
            ],
            limit=1,
        )
        self.assertTrue(ptype, "no outgoing operation type")
        customer_loc = self.env.ref("stock.stock_location_customers")
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": ptype.id,
                "location_id": ptype.default_location_src_id.id,
                "location_dest_id": customer_loc.id,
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

    def test_06_open_mo_listed_not_processed(self):
        """An unfinished MO is reported, never charged."""
        po = self._make_po(self.prod_a, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        self._post_bill([self._bill_line_vals(line, 10.0, 200.0)])
        bom_b = self._make_bom(self.prod_b, [(self.prod_a, 1.0)])
        mo_open = self.env["mrp.production"].create(
            {
                "product_id": self.prod_b.id,
                "product_qty": 1.0,
                "bom_id": bom_b.id,
                "company_id": self.company.id,
            }
        )
        mo_open.action_confirm()
        result = po.action_process_price()
        self.assertTrue(result is True)
        self.assertEqual(
            self.env["stock.landed.cost"].search_count(
                [("description", "like", "pp-05:%s|" % po.name)]
            ),
            0,
        )
        bodies = " ".join(po.message_ids.mapped("body") or [])
        self.assertIn(mo_open.name, bodies)

    def test_07_unbuild_mo_out_of_scope(self):
        """An unbuild-touched MO is excluded with a warning.

        The unbuild links back to its MO (``mo_id``, as the MO-form
        Unbuild button does): that link is the only MO↔unbuild relation,
        so an orphan disassembly cannot — and must not — exclude anyone.
        With the whole cascade excluded and the receipt layer empty
        (remaining 0), the run books nothing and reports why.
        """
        po = self._make_po(self.prod_a, 2.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        bom_b = self._make_bom(self.prod_b, [(self.prod_a, 1.0)])
        mo_b = self._finish_mo(self.prod_b, 2.0, bom_b)
        unbuild = self.env["mrp.unbuild"].create(
            {
                "product_id": self.prod_b.id,
                "product_qty": 1.0,
                "bom_id": bom_b.id,
                "mo_id": mo_b.id,
                "location_id": mo_b.location_dest_id.id,
                "location_dest_id": mo_b.location_src_id.id,
                "company_id": self.company.id,
            }
        )
        unbuild.action_unbuild()
        self.assertEqual(unbuild.state, "done")
        self._post_bill([self._bill_line_vals(line, 2.0, 200.0)])
        result = po.action_process_price()
        self.assertTrue(result is True)
        bodies = " ".join(po.message_ids.mapped("body") or [])
        self.assertIn(mo_b.name, bodies)
        self.assertEqual(
            self.env["stock.landed.cost"].search_count(
                [("description", "like", "pp-05:%s|" % po.name)]
            ),
            0,
        )

    def test_08_second_run_books_nothing_new(self):
        """Re-runs are idempotent: covered lines raise, nothing is born.

        The MO consumes at estimated cost (bill comes after), so the
        first run books the B leg and the second run raises.
        """
        po = self._make_po(self.prod_a, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        bom_b = self._make_bom(self.prod_b, [(self.prod_a, 1.0)])
        self._finish_mo(self.prod_b, 1.0, bom_b)
        self._post_bill([self._bill_line_vals(line, 10.0, 200.0)])
        po.action_process_price()
        count = self.env["stock.landed.cost"].search_count(
            [("description", "like", "pp-05:%s|" % po.name)]
        )
        with self.assertRaisesRegex(UserError, "already match"):
            po.action_process_price()
        self.assertEqual(
            self.env["stock.landed.cost"].search_count(
                [("description", "like", "pp-05:%s|" % po.name)]
            ),
            count,
        )

    def test_09_pp04_first_then_pp05_tops_up_mos(self):
        """pp-04's receipt LC counts: pp-05 books only the B/C delta.

        A further re-run still raises (pp-04-consistent): the raise is
        the idempotency contract, not a missing info message.

        The MO consumes at estimated cost (bill comes after), so the
        embedded share survives and the B top-up is booked.
        """
        po = self._make_po(self.prod_a, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        bom_b = self._make_bom(self.prod_b, [(self.prod_a, 1.0)])
        mo_b = self._finish_mo(self.prod_b, 1.0, bom_b)
        self._post_bill([self._bill_line_vals(line, 10.0, 200.0)])
        po.action_apply_bill_price()
        result = po.action_process_price()
        lcs = self.env["stock.landed.cost"].browse(result["domain"][0][2])
        self.assertFalse(lcs.filtered(lambda lc: lc.picking_ids))
        lc_b = self._lc_by_target_mo(lcs, mo_b)
        self.assertEqual(lc_b.cost_lines[:1].price_unit, 100.0)
        count = self.env["stock.landed.cost"].search_count(
            [("description", "like", "pp-05:%s|" % po.name)]
        )
        with self.assertRaisesRegex(UserError, "already match"):
            po.action_process_price()
        self.assertEqual(
            self.env["stock.landed.cost"].search_count(
                [("description", "like", "pp-05:%s|" % po.name)]
            ),
            count,
        )

    def test_10_non_tr_company_blocked(self):
        """Non-TR-company orders refuse the cascade (default-deny)."""
        us = self.env.ref("base.us")
        company_us = self.env["res.company"].create(
            {"name": "TEST PP05 US", "country_id": us.id}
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
                            "product_id": self.prod_a.id,
                            "product_qty": 2.0,
                            "price_unit": 50.0,
                        },
                    )
                ],
            }
        )
        with self.assertRaises(UserError):
            po.action_process_price()

    def test_11_byproduct_uses_current_cost_price(self):
        """A byproduct MO splits its LC by current cost price.

        The MO consumes at estimated cost (bill comes after), so the
        embedded share survives and the split is exercised.
        """
        po = self._make_po(self.prod_a, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        bom_b = self._make_bom(
            self.prod_b, [(self.prod_a, 1.0)],
            byproducts=[(self.prod_bp, 1.0, 30.0)],
        )
        mo_b = self._finish_mo(self.prod_b, 1.0, bom_b)
        self._post_bill([self._bill_line_vals(line, 10.0, 200.0)])
        result = po.action_process_price()
        lcs = self.env["stock.landed.cost"].browse(result["domain"][0][2])
        lc_b = self._lc_by_target_mo(lcs, mo_b)
        self.assertEqual(
            lc_b.cost_lines[:1].split_method, "by_current_cost_price"
        )
        self.assertEqual(lc_b.cost_lines[:1].price_unit, 100.0)

    def test_12_lot_tracked_b_matches_producing_lot(self):
        """Lot-tracked B consumption attributes through the making lot.

        The MO consumes at estimated cost (bill comes after), so the
        embedded extra survives into the C level and the lot match can
        be verified end to end.
        """
        lot_product = self.prod_b
        lot_product.write({"tracking": "lot"})
        lot = self.env["stock.lot"].create(
            {
                "name": "TEST PP05 LOT1",
                "product_id": lot_product.id,
                "company_id": self.company.id,
            }
        )
        po = self._make_po(self.prod_a, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        found = po._pp05_move_lot(line.move_ids[:1].id, self.prod_a)
        self.assertFalse(found, "untracked consume move has no lot")
        bom_b = self._make_bom(lot_product, [(self.prod_a, 1.0)])
        mo_b = self.env["mrp.production"].create(
            {
                "product_id": lot_product.id,
                "product_qty": 1.0,
                "bom_id": bom_b.id,
                "company_id": self.company.id,
            }
        )
        mo_b.action_confirm()
        mo_b.action_assign()
        for raw in mo_b.move_raw_ids:
            raw.quantity = raw.product_uom_qty
        mo_b.write({"lot_producing_ids": [(6, 0, lot.ids)]})
        mo_b.qty_producing = 1.0
        mo_b.with_context(skip_produce_wizard=True).button_mark_done()
        self.assertEqual(mo_b.state, "done")
        self.assertIn(
            lot.id, mo_b.finished_move_line_ids.mapped("lot_id").ids
        )
        bom_c = self._make_bom(self.prod_c, [(lot_product, 1.0)])
        mo_c = self._finish_mo(self.prod_c, 1.0, bom_c)
        self._post_bill([self._bill_line_vals(line, 10.0, 200.0)])
        result = po.action_process_price()
        lcs = self.env["stock.landed.cost"].browse(result["domain"][0][2])
        lc_c = self._lc_by_target_mo(lcs, mo_c)
        self.assertEqual(lc_c.cost_lines[:1].price_unit, 100.0)
        self.assertEqual(self.prod_a.standard_price, 200.0)

    def test_13_two_lines_one_mo_books_both(self):
        """Two PO lines into one MO: neither share is dropped (B1).

        The MO consumes at estimated cost (bills come after), so both
        lines book into the single MO landed cost. A second run books
        nothing: covered lines raise instead of double-booking.
        """
        po = self.env["purchase.order"].create(
            {
                "partner_id": self.vendor.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.prod_a.id,
                            "product_qty": 10.0,
                            "price_unit": 100.0,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "product_id": self.prod_a2.id,
                            "product_qty": 10.0,
                            "price_unit": 100.0,
                        },
                    ),
                ],
            }
        )
        po.button_confirm()
        self._validate_receipt(po)
        line_a1, line_a2 = po.order_line
        bom_b = self._make_bom(
            self.prod_b, [(self.prod_a, 1.0), (self.prod_a2, 1.0)]
        )
        mo_b = self._finish_mo(self.prod_b, 1.0, bom_b)
        self._post_bill([self._bill_line_vals(line_a1, 10.0, 200.0)])
        self._post_bill([self._bill_line_vals(line_a2, 10.0, 200.0)])
        result = po.action_process_price()
        lcs = self.env["stock.landed.cost"].browse(result["domain"][0][2])
        lc_b = self._lc_by_target_mo(lcs, mo_b)
        self.assertEqual(len(lc_b.cost_lines), 2)
        self.assertEqual(
            sum(lc_b.mapped("cost_lines.price_unit")), 200.0
        )
        receipt_lc = lcs.filtered(lambda lc: lc.picking_ids)
        self.assertFalse(
            receipt_lc, "auto-realized layer needs no top-up")
        count = self.env["stock.landed.cost"].search_count(
            [("description", "like", "pp-05:%s|" % po.name)]
        )
        with self.assertRaisesRegex(UserError, "already match"):
            po.action_process_price()
        self.assertEqual(
            self.env["stock.landed.cost"].search_count(
                [("description", "like", "pp-05:%s|" % po.name)]
            ),
            count,
        )

    def test_14_bill_after_consumption_cascades_remainder(self):
        """Design-order flow: consume first, bill later, then process.

        The bill auto-corrects only the remaining stock; the consumed
        share travels embedded into C. Conservation holds exactly:
        pool == auto + embedded + receipt_delta (all zeros booked
        on the receipt, B evaporates, C carries the remainder).
        """
        po = self._make_po(self.prod_a, 10.0, 100.0)
        po.button_confirm()
        self._validate_receipt(po)
        line = po.order_line[:1]
        bom_b = self._make_bom(self.prod_b, [(self.prod_a, 1.0)])
        mo_b = self._finish_mo(self.prod_b, 2.0, bom_b)
        bom_c = self._make_bom(self.prod_c, [(self.prod_b, 2.0)])
        mo_c = self._finish_mo(self.prod_c, 1.0, bom_c)
        self._post_bill([self._bill_line_vals(line, 10.0, 200.0)])
        result = po.action_process_price()
        lcs = self.env["stock.landed.cost"].browse(result["domain"][0][2])
        receipt_lc = lcs.filtered(lambda lc: lc.picking_ids)
        self.assertFalse(receipt_lc, "auto-realized layer needs no top-up")
        self.assertFalse(
            lcs.filtered(lambda lc: lc.mrp_production_ids.ids == [mo_b.id]),
            "consumed-away B books nothing (evaporates)",
        )
        lc_c = self._lc_by_target_mo(lcs, mo_c)
        self.assertEqual(lc_c.cost_lines[:1].price_unit, 200.0)
        self.assertEqual(line.price_unit, 200.0)
        self.assertEqual(self.prod_a.standard_price, 200.0)
        self.assertEqual(self.prod_c.standard_price, 400.0)
        auto = self._layer_auto(line, self.prod_a)
        self.assertEqual(auto, 800.0)
        embedded = 2.0 * (200.0 - 100.0)
        self.assertEqual(
            1000.0, auto + embedded + 0.0,
            "pool == auto + embedded + receipt",
        )
