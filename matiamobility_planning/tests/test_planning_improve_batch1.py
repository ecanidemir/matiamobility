# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Improve batch-1 (TransactionCase, rollback).

1. Phantom netting: a phantom kit's own on-hand must erode its net
   (net = max(0, demand - avail)), while its pool share stays 0.
2. RFQ update price: bumping a draft PO line keeps the old price and
   posts a chatter note with the kept vs current price.
3. Rate labels: every money column carries its rate-date basis
   (buy-day vs today) in the Excel headers.
"""

import json
import pathlib

from odoo.tests import TransactionCase, tagged

from ..controllers import plan_export


@tagged("post_install", "matiamobility_planning")
class TestPhantomNetting(TransactionCase):
    """Phantom kits net their own stock (no stock moves)."""

    def _whtr_stock(self):
        """Internal WHTR/Stock location (name-matched by the planner)."""
        parent = self.env["stock.location"].create(
            {"name": "WHTR", "usage": "view"}
        )
        return self.env["stock.location"].create(
            {
                "name": "Stock",
                "location_id": parent.id,
                "usage": "internal",
            }
        )

    def test_01_phantom_nets_own_stock(self):
        """3 on hand of a phantom kit with demand 5 nets to 2.

        Components see the netted demand (2 x 2 = 4), not the gross
        demand (5 x 2 = 10).
        """
        kit = self.env["product.product"].create(
            {"name": "TEST phantom kit", "is_storable": True}
        )
        comp = self.env["product.product"].create(
            {"name": "TEST phantom comp", "is_storable": True}
        )
        self.env["mrp.bom"].create(
            {
                "product_tmpl_id": kit.product_tmpl_id.id,
                "product_qty": 1.0,
                "type": "phantom",
                "bom_line_ids": [
                    (0, 0, {"product_id": comp.id, "product_qty": 2.0})
                ],
            }
        )
        loc = self._whtr_stock()
        self.assertTrue(
            loc.complete_name.startswith("WHTR/Stock"),
            "test location must read as WHTR/Stock, got %s"
            % loc.complete_name,
        )
        self.env["stock.quant"]._update_available_quantity(kit, loc, 3.0)
        plan = self.env["matiamobility.planning.plan"].create(
            {
                "name": "TEST phantom net",
                "company_id": self.env.company.id,
                "state": "draft",
                "target_json": json.dumps({str(kit.id): 5}),
                "currency_id": self.env.company.currency_id.id,
            }
        )
        self.env["matiamobility.planning.plan"].action_explode_and_net(
            plan.id
        )
        kit_line = plan.line_ids.filtered(
            lambda ln: ln.product_id.id == kit.id
        )
        comp_line = plan.line_ids.filtered(
            lambda ln: ln.product_id.id == comp.id
        )
        self.assertEqual(len(kit_line), 1)
        self.assertEqual(len(comp_line), 1)
        self.assertEqual(float(kit_line.order_qty), 2.0)
        self.assertEqual(float(comp_line.order_qty), 4.0)


@tagged("post_install", "matiamobility_planning")
class TestRfqUpdatePriceNote(TransactionCase):
    """Update-mode bumps keep the PO price and note the drift."""

    def test_02_update_keeps_price_and_notes_drift(self):
        """Qty bump 5 -> 8 keeps price 10, chatter notes 10 vs 12."""
        unit = self.env.ref("uom.product_uom_unit")
        product = self.env["product.product"].create(
            {"name": "TEST update price", "is_storable": True}
        )
        seller = self.env["res.partner"].create(
            {"name": "TEST update seller"}
        )
        company = self.env.company
        plan = self.env["matiamobility.planning.plan"].create(
            {
                "name": "TEST update price plan",
                "company_id": company.id,
                "state": "supplier_review",
                "target_json": json.dumps({str(product.id): 8}),
                "currency_id": company.currency_id.id,
            }
        )
        line = self.env["matiamobility.planning.line"].create(
            {
                "plan_id": plan.id,
                "product_id": product.id,
                "order_qty": 8.0,
                "uom_id": unit.id,
                "route_type": "buy",
                "seller_id": seller.id,
                "last_price": 12.0,
                "last_currency_id": company.currency_id.id,
                "last_company_id": company.id,
            }
        )
        picking_type = self.env["stock.picking.type"].search(
            [("code", "=", "incoming"), ("company_id", "=", company.id)],
            limit=1,
        )
        po = self.env["purchase.order"].create(
            {
                "partner_id": seller.id,
                "company_id": company.id,
                "currency_id": company.currency_id.id,
                "picking_type_id": picking_type.id,
                "origin": plan.name,
                "date_order": "2026-01-05 10:00:00",
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "product_qty": 5.0,
                            "product_uom_id": unit.id,
                            "price_unit": 10.0,
                            "name": product.display_name,
                            "date_planned": "2026-01-05",
                        },
                    )
                ],
            }
        )
        grp = {
            "seller_id": seller.id,
            "seller_name": seller.display_name,
            "currency_id": company.currency_id.id,
            "currency_name": company.currency_id.name,
            "company_id": company.id,
            "lines": line,
            "qty_map": {line.id: 3.0},
        }
        model = self.env["matiamobility.planning.plan"]
        res = model._rfq_add_lines(
            self.env, plan, po, grp, False, {}
        )
        self.assertEqual(res["bumped"], 1)
        self.assertEqual(res["added"], 0)
        self.assertEqual(float(po.order_line.product_qty), 8.0)
        self.assertEqual(float(po.order_line.price_unit), 10.0)
        bodies = " ".join(po.message_ids.mapped("body") or [])
        self.assertIn("price not updated", bodies)
        self.assertIn("10", bodies)
        self.assertIn("12", bodies)
        self.assertEqual(len(po.order_line), 1)


@tagged("post_install", "matiamobility_planning")
class TestRateLabels(TransactionCase):
    """Money columns carry their rate-date basis (screen + Excel)."""

    def test_03_tree_headers_carry_rate_basis(self):
        """Plan tree headers name the rate behind each money column."""
        headers, _has_level = plan_export._plan_headers(
            [{"is_header": False}]
        )
        joined = " | ".join(headers)
        self.assertIn("USD (buy-day rate)", joined)
        self.assertIn("Est. USD (buy-day rate)", joined)

    def test_04_supplier_headers_carry_rate_basis(self):
        """Supplier sheet headers name the rate behind each column."""
        joined = " | ".join(plan_export._supplier_v2_headers())
        self.assertIn("USD (buy-day rate)", joined)
        self.assertIn("PO Total USD (buy-day rate)", joined)

    def test_05_money_legend_single_sentence(self):
        """One sentence separates subtotal / rolled / retained."""
        legend = plan_export._money_basis_legend()
        self.assertEqual(len(legend), 2)
        text = " ".join(legend)
        self.assertIn("Subtotal", text)
        self.assertIn("rolled", text)
        self.assertIn("retained", text)
        for _line in legend:
            self.assertTrue(_line.endswith("."))

    def test_06_rate_tags_present_in_arch(self):
        """Rate-basis tags survive in the rendered arch (regression)."""
        xml_dir = (pathlib.Path(__file__).resolve().parents[1]
                   / "static" / "src" / "xml")
        plan = (xml_dir / "plan.xml").read_text(encoding="utf-8")
        cost = (xml_dir / "cost.xml").read_text(encoding="utf-8")
        self.assertGreaterEqual(plan.count("buy-day rate"), 2)
        self.assertGreaterEqual(cost.count("buy-day rate"), 2)
