# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Critical calculation fixes (TransactionCase, rollback).

Covers the four audit findings: last-buy draft leakage, _mo_covers_line
fail-safe direction, unknown-route silent drop, FX-failure visibility.
"""

from unittest import mock

from odoo import fields
from odoo.tests import TransactionCase, tagged

from ..models.procurement_fulfill import _mo_covers_line
from ..models.procurement_helpers import (
    _planning_fx_rate,
    _planning_fx_unverified,
)


@tagged("post_install", "matiamobility_planning")
class TestPlanningCritical4(TransactionCase):
    """Failing-first tests for the four critical fixes."""

    def _product_supplier(self, price_name):
        """Storable product + unrelated supplier partner."""
        product = self.env["product.product"].create(
            {"name": price_name, "is_storable": True}
        )
        supplier = self.env["res.partner"].create(
            {"name": "TEST supplier %s" % price_name}
        )
        return product, supplier

    def test_01_last_buy_ignores_draft_and_sent(self):
        """Only purchase/done POs feed the last-buy snapshot.

        A confirmed PO at 10 USD (older) must win over newer draft
        RFQs at 7 USD and 5 USD plus a newest sent RFQ at 4.50 USD:
        unconfirmed states never count. Sent/to-approve share the
        same exclusion (state vocabulary verified in
        release_common.py: draft/sent/to approve/purchase/done/
        cancel).
        """
        product, supplier = self._product_supplier("LASTBUY")
        po_old = self.env["purchase.order"].create(
            {
                "partner_id": supplier.id,
                "date_order": "2024-01-05 10:00:00",
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "product_qty": 1.0,
                            "price_unit": 10.0,
                            "date_planned": "2024-01-05 10:00:00",
                        },
                    )
                ],
            }
        )
        po_old.button_confirm()
        self.env["purchase.order"].create(
            {
                "partner_id": supplier.id,
                "date_order": "2024-06-05 10:00:00",
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "product_qty": 1.0,
                            "price_unit": 7.0,
                            "date_planned": "2024-06-05 10:00:00",
                        },
                    )
                ],
            }
        )
        self.env["purchase.order"].create(
            {
                "partner_id": supplier.id,
                "date_order": "2024-09-05 10:00:00",
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "product_qty": 1.0,
                            "price_unit": 5.0,
                            "date_planned": "2024-09-05 10:00:00",
                        },
                    )
                ],
            }
        )
        po_sent = self.env["purchase.order"].create(
            {
                "partner_id": supplier.id,
                "date_order": "2024-12-05 10:00:00",
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "product_qty": 1.0,
                            "price_unit": 4.50,
                            "date_planned": "2024-12-05 10:00:00",
                        },
                    )
                ],
            }
        )
        po_sent.write({"state": "sent"})
        self.assertEqual(po_sent.state, "sent")
        self.assertEqual(po_old.state, "purchase")
        buys = self.env["matiamobility.planning.plan"]\
            ._planning_last_buys(self.env, [product.id])
        self.assertIn(product.id, buys)
        self.assertEqual(float(buys[product.id]["price_unit"] or 0.0), 10.0)

    def test_02a_mo_covers_line_sufficient(self):
        """Enough MO quantity with matching UoM covers the line."""
        unit = self.env.ref("uom.product_uom_unit")
        line = mock.Mock()
        line.order_qty = 5.0
        line.uom_id = unit
        mo = mock.Mock()
        mo.product_qty = 5.0
        mo.product_uom_id = unit
        self.assertEqual(_mo_covers_line(mo, line), (True, False))

    def test_02b_mo_covers_line_insufficient(self):
        """Short MO quantity does not cover, UoM itself is fine."""
        unit = self.env.ref("uom.product_uom_unit")
        line = mock.Mock()
        line.order_qty = 5.0
        line.uom_id = unit
        mo = mock.Mock()
        mo.product_qty = 2.0
        mo.product_uom_id = unit
        self.assertEqual(_mo_covers_line(mo, line), (False, False))

    def test_02c_mo_covers_line_uom_failure_is_safe(self):
        """Unresolvable UoM never auto-covers (safe direction)."""
        unit = self.env.ref("uom.product_uom_unit")
        kg = self.env.ref("uom.product_uom_kgm")
        line = mock.Mock()
        line.order_qty = 5.0
        line.uom_id = unit
        mo = mock.Mock()
        mo.product_qty = 5000.0
        mo.product_uom_id = kg
        self.assertEqual(_mo_covers_line(mo, line), (False, True))

    def test_02d_mo_covers_line_zero_need(self):
        """Zero need stays covered (no MO churn)."""
        unit = self.env.ref("uom.product_uom_unit")
        line = mock.Mock()
        line.order_qty = 0.0
        line.uom_id = unit
        mo = mock.Mock()
        mo.product_qty = 0.0
        mo.product_uom_id = unit
        self.assertEqual(_mo_covers_line(mo, line), (True, False))

    def test_02e_unresolvable_uom_skips_with_manual_note(self):
        """An existing MO with unresolvable UoM is skipped, not relinked.

        The open need stays open with a manual-check note instead of
        being silently closed or duplicated.
        """
        unit = self.env.ref("uom.product_uom_unit")
        kg = self.env.ref("uom.product_uom_kgm")
        product = self.env["product.product"].create(
            {"name": "TEST UOMSKIP", "is_storable": True}
        )
        plan = self.env["matiamobility.planning.plan"].create(
            {
                "name": "TEST-MPP-UOM",
                "company_id": self.env.company.id,
                "target_json": "{}",
                "currency_id": self.env.company.currency_id.id,
            }
        )
        line = self.env["matiamobility.planning.line"].create(
            {
                "plan_id": plan.id,
                "product_id": product.id,
                "order_qty": 5.0,
                "uom_id": unit.id,
                "route_type": "make",
            }
        )
        mo = self.env["mrp.production"].create(
            {
                "product_id": product.id,
                "product_qty": 5000.0,
                "product_uom_id": unit.id,
                "bom_id": self.env["mrp.bom"]
                .create(
                    {
                        "product_tmpl_id": product.product_tmpl_id.id,
                        "product_qty": 1.0,
                    }
                )
                .id,
                "company_id": plan.company_id.id,
                "picking_type_id": self.env["stock.picking.type"].search(
                    [
                        ("code", "=", "mrp_operation"),
                        ("company_id", "=", plan.company_id.id),
                    ],
                    limit=1,
                ).id,
                "origin": plan.name,
            }
        )
        mo.write({"product_uom_id": kg.id})
        # Narrowed relink only sees plan.mo_ids (the plan's own MOs).
        plan.write({"mo_ids": [(4, mo.id)]})
        res = self.env["matiamobility.planning.plan"].action_create_mos(
            plan.id, [line.id]
        )
        self.assertEqual(res["created"], [])
        self.assertEqual(res["relinked"], [])
        self.assertEqual(len(res["skipped"]), 1)
        self.assertIn("UoM", res["skipped"][0]["reason"])
        line.invalidate_recordset()
        self.assertFalse(line.mo_id)

    def test_03_unknown_line_excluded_but_flagged(self):
        """Unknown-route lines show 0 total with an explicit flag.

        The grand total numerically ignores them (as before), but the
        row no longer looks priced: total_usd is 0 with no_route set.
        """
        product, supplier = self._product_supplier("UNKNOWNRT")
        plan = self.env["matiamobility.planning.plan"].create(
            {
                "name": "TEST-MPP-UNK",
                "company_id": self.env.company.id,
                "target_json": "{}",
                "currency_id": self.env.company.currency_id.id,
            }
        )
        self.env["matiamobility.planning.line"].create(
            {
                "plan_id": plan.id,
                "product_id": product.id,
                "order_qty": 2.0,
                "uom_id": product.uom_id.id,
                "route_type": "unknown",
                "seller_id": supplier.id,
                "last_price": 10.0,
                "last_currency_id": self.env.company.currency_id.id,
                "last_price_usd": 10.0,
            }
        )
        summary = self.env[
            "matiamobility.planning.plan"
        ].get_supplier_summary(plan.id)
        self.assertEqual(summary["unknown_count"], 1)
        self.assertEqual(summary["unknown_total_usd"], 20.0)
        self.assertEqual(summary["grand_total_usd"], 0.0)
        row = summary["suppliers"][0]["lines"][0]
        self.assertEqual(row["total_usd"], 0.0)
        self.assertTrue(row["no_route"])

    def _eur(self):
        """Active EUR for FX-failure paths (base ships it archived)."""
        eur = self.env["res.currency"].with_context(
            active_test=False).search([("name", "=", "EUR")], limit=1)
        if not eur:
            return self.env["res.currency"].create(
                {"name": "EUR", "symbol": "EUR"}
            )
        if not eur.active:
            eur.write({"active": True})
        return eur

    def test_04a_fx_rate_failure_returns_false(self):
        """A missing rate is False, never a silent 0.0."""
        usd = self.env["res.currency"].search(
            [("name", "=", "USD")], limit=1
        )
        eur = self._eur()
        self.assertTrue(usd and usd.exists())
        rate = _planning_fx_rate(
            self.env,
            eur.id,
            usd.id,
            self.env.company,
            fields.Date.from_string("2000-01-02"),
            {},
        )
        self.assertIs(rate, False)

    def test_04b_last_buy_fx_failure_marks_note(self):
        """FX failure stores no fake price and leaves a row note.

        The internal value is False, but the stored/JSON boundary
        normalizes it to 0.0 (a Float column must never receive
        False); the [FX] note is what survives for the reader.
        """
        usd = self.env["res.currency"].search(
            [("name", "=", "USD")], limit=1
        )
        eur = self._eur()
        plan = self.env["matiamobility.planning.plan"].create(
            {
                "name": "TEST-MPP-FX",
                "company_id": self.env.company.id,
                "target_json": "{}",
                "currency_id": self.env.company.currency_id.id,
            }
        )
        lb = {
            "price_unit": 100.0,
            "currency_id": (eur.id, "EUR"),
            "product_uom": False,
            "order_id": 424242,
            "buy_dt": fields.Datetime.from_string(
                "2000-01-02 10:00:00"
            ),
            "company_id": False,
        }
        vals = self.env[
            "matiamobility.planning.plan"
        ]._last_buy_vals(self.env, plan, usd, lb, {})
        self.assertEqual(vals["last_price_usd"], 0.0)
        self.assertNotIsInstance(vals["last_price_usd"], bool)
        self.assertIn("[FX]", vals.get("note") or "")
        product = self.env["product.product"].create(
            {"name": "TEST FXWRITE", "is_storable": True}
        )
        line = self.env["matiamobility.planning.line"].create(
            {
                "plan_id": plan.id,
                "product_id": product.id,
                "uom_id": product.uom_id.id,
            }
        )
        self.env[
            "matiamobility.planning.plan"
        ]._planning_write_if_changed(line, vals)
        line.invalidate_recordset()
        self.assertEqual(line.last_price_usd, 0.0)
        self.assertIn("[FX]", line.note or "")

    def test_04c_fx_unverified_counted_separately(self):
        """Priced-but-unconverted lines get their own counter.

        Downstream totals still carry them as unpriced (0.0), so no
        consumer crashes and no total changes silently.
        """
        product, supplier = self._product_supplier("FXCOUNT")
        eur = self._eur()
        plan = self.env["matiamobility.planning.plan"].create(
            {
                "name": "TEST-MPP-FXC",
                "company_id": self.env.company.id,
                "target_json": "{}",
                "currency_id": self.env.company.currency_id.id,
            }
        )
        self.env["matiamobility.planning.line"].create(
            {
                "plan_id": plan.id,
                "product_id": product.id,
                "order_qty": 3.0,
                "uom_id": product.uom_id.id,
                "route_type": "buy",
                "seller_id": supplier.id,
                "last_price": 100.0,
                "last_currency_id": eur.id,
                "last_price_usd": 0.0,
            }
        )
        summary = self.env[
            "matiamobility.planning.plan"
        ].get_supplier_summary(plan.id)
        self.assertEqual(summary["fx_unverified_count"], 1)
        self.assertEqual(
            summary["suppliers"][0]["fx_unverified_count"], 1
        )
        row = summary["suppliers"][0]["lines"][0]
        self.assertTrue(row["fx_unverified"])
        self.assertEqual(row["total_usd"], 0.0)
        self.assertEqual(summary["grand_total_usd"], 0.0)

    def test_04e_tree_lazy_fx_failure_resets_cost(self):
        """Lazy tree rows never show a foreign price as USD/TRY.

        When the historical conversion fails, the row carries 0.0
        with the fx_unverified flag (existing badge vocabulary);
        a convertible currency keeps its price unflagged.
        """
        usd = self.env["res.currency"].search(
            [("name", "=", "USD")], limit=1
        )
        eur = self._eur()
        parent = self.env["product.product"].create(
            {"name": "TEST TREELAZY-P", "is_storable": True}
        )
        child = self.env["product.product"].create(
            {"name": "TEST TREELAZY-C", "is_storable": True}
        )
        bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": parent.product_tmpl_id.id,
                "product_qty": 1.0,
                "bom_line_ids": [
                    (0, 0, {"product_id": child.id, "product_qty": 2.0})
                ],
            }
        )
        plan = self.env["matiamobility.planning.plan"].create(
            {
                "name": "TEST-TREELAZY",
                "company_id": self.env.company.id,
                "target_json": "{}",
                "currency_id": usd.id,
            }
        )

        def _row_for(cur_id, cur_name):
            """One lazy row for the child under the given currency."""
            last_buy = {
                child.id: {
                    "price_unit": 100.0,
                    "currency_id": (cur_id, cur_name),
                    "product_uom": False,
                    "partner_id": False,
                    "buy_dt": fields.Datetime.from_string(
                        "2000-01-02 10:00:00"
                    ),
                    "company_id": False,
                }
            }
            rows = self.env[
                "matiamobility.planning.plan"
            ]._planning_sub_items(
                self.env,
                plan,
                parent.id,
                3.0,
                bom,
                {},
                {},
                last_buy,
                set(),
                usd,
                ({}, {}, {}),
                overrides={},
            )
            self.assertEqual(len(rows), 1)
            return rows[0]

        bad = _row_for(eur.id, "EUR")
        self.assertEqual(bad["last_usd"], 0.0)
        self.assertTrue(bad["fx_unverified"])
        good = _row_for(usd.id, "USD")
        self.assertEqual(good["last_usd"], 100.0)
        self.assertFalse(good["fx_unverified"])

    def test_04d_fx_helper_truth_table(self):
        """_planning_fx_unverified flags only real FX failures."""
        usd = self.env["res.currency"].search(
            [("name", "=", "USD")], limit=1
        )
        line = mock.Mock()
        line.last_price = 100.0
        line.last_currency_id = mock.Mock()
        line.last_currency_id.id = 999999
        line.last_price_usd = 0.0
        self.assertTrue(
            _planning_fx_unverified(line, usd.id if usd else False)
        )
        line.last_price_usd = 120.0
        self.assertFalse(
            _planning_fx_unverified(line, usd.id if usd else False)
        )
        line.last_price = 0.0
        line.last_price_usd = 0.0
        self.assertFalse(
            _planning_fx_unverified(line, usd.id if usd else False)
        )
