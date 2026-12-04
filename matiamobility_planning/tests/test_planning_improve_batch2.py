# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Improve batch-2 (TransactionCase, rollback).

Covers the 8 audit follow-ups with no automatic qty/price change:

1. Coverage source tags: manual (date-matched) POs no longer silently
   mark the plan covered; per-line plan/manual split + doc links, totals
   unchanged, allocation order documented.
2. Rounding: divisible UoMs keep decimals per UoM rounding (units still
   ceil); fractional Needed entry raises instead of silent truncation.
3. Cycle guard: int-tuple path comparison really works; >10-level cuts
   are counted into the summary warning; phantom keeps its level.
4. Edge conflicts: first-wins stays, conflicts are logged.
5. min_qty: release preview groups below-min lines with an explicit
   round / split / as-is choice (default as-is, no auto change).
6. incoming/open_mo: partial cover of the net raises a reduce-order
   warning (no netting change).
7. Screws note: screen says Screws are included in Base.
8. Line lock: direct line writes on released plans are blocked; tree
   child rows carry a per-parent-gross note.
"""

import logging
import pathlib

from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged

from ..models import procurement_helpers as _helpers


@tagged("post_install", "matiamobility_planning")
class TestCoverageSourceTags(TransactionCase):
    """Manual POs are tagged, never silent; totals unchanged."""

    def _make_product(self, name):
        return self.env["product.product"].create(
            {"name": name, "is_storable": True}
        )

    def _make_plan_with_line(self, product, order_qty):
        unit = self.env.ref("uom.product_uom_unit")
        plan = self.env["matiamobility.planning.plan"].create(
            {
                "name": "TEST cov src",
                "company_id": self.env.company.id,
                "state": "draft",
                "target_json": '{"%s": 10}' % product.id,
                "currency_id": self.env.company.currency_id.id,
            }
        )
        line = self.env["matiamobility.planning.line"].create(
            {
                "plan_id": plan.id,
                "product_id": product.id,
                "order_qty": order_qty,
                "uom_id": unit.id,
                "route_type": "buy",
            }
        )
        return plan, line

    def _make_po(self, product, qty, partner):
        company = self.env.company
        picking_type = self.env["stock.picking.type"].search(
            [("code", "=", "incoming"), ("company_id", "=", company.id)],
            limit=1,
        )
        unit = self.env.ref("uom.product_uom_unit")
        return self.env["purchase.order"].create(
            {
                "partner_id": partner.id,
                "company_id": company.id,
                "currency_id": company.currency_id.id,
                "picking_type_id": picking_type.id,
                "origin": "TEST cov src",
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "product_qty": qty,
                            "product_uom_id": unit.id,
                            "price_unit": 1.0,
                            "name": product.display_name,
                            "date_planned": "2026-01-05",
                        },
                    )
                ],
            }
        )

    def test_01_manual_po_tagged_not_silent(self):
        """A date-matched manual PO covers as manual, totals unchanged."""
        product = self._make_product("TEST cov product")
        plan, line = self._make_plan_with_line(product, 10.0)
        seller = self.env["res.partner"].create(
            {"name": "TEST cov seller"}
        )
        self._make_po(product, 6.0, seller)
        model = self.env["matiamobility.planning.plan"]
        cov = model._rfq_coverage_map(self.env, plan)
        entry = cov.get(line.id, {})
        self.assertEqual(float(entry.get("covered", 0.0)), 6.0)
        self.assertEqual(float(entry.get("remaining", 0.0)), 4.0)
        self.assertEqual(float(entry.get("covered_manual", 0.0)), 6.0)
        self.assertEqual(float(entry.get("covered_plan", 0.0)), 0.0)
        self.assertTrue(entry.get("manual_docs"))

    def test_02_plan_linked_po_counts_as_plan(self):
        """A plan-linked PO covers as plan source, manual covers rest."""
        product = self._make_product("TEST cov product 2")
        plan, line = self._make_plan_with_line(product, 10.0)
        seller = self.env["res.partner"].create(
            {"name": "TEST cov seller 2"}
        )
        linked = self._make_po(product, 6.0, seller)
        plan.write({"purchase_order_ids": [(4, linked.id)]})
        manual = self._make_po(product, 5.0, seller)
        self.assertTrue(manual.exists())
        model = self.env["matiamobility.planning.plan"]
        cov = model._rfq_coverage_map(self.env, plan)
        entry = cov.get(line.id, {})
        self.assertEqual(float(entry.get("covered", 0.0)), 10.0)
        self.assertEqual(float(entry.get("remaining", 0.0)), 0.0)
        self.assertEqual(float(entry.get("covered_plan", 0.0)), 6.0)
        self.assertEqual(float(entry.get("covered_manual", 0.0)), 4.0)


@tagged("post_install", "matiamobility_planning")
class TestWholeNumberTargets(TransactionCase):
    """Fractional Needed input raises; nothing is silently cut."""

    def _make_product(self):
        return self.env["product.product"].create(
            {"name": "TEST whole qty", "is_storable": True}
        )

    def test_03_fractional_create_plan_raises(self):
        """2.5 devices are rejected with a whole-number message."""
        product = self._make_product()
        model = self.env["matiamobility.planning.plan"]
        with self.assertRaises(UserError) as ctx:
            model.create_plan(
                [{"product_id": product.id, "qty_input": 2.5}]
            )
        self.assertIn("whole number", str(ctx.exception).lower())

    def test_04_whole_create_plan_still_works(self):
        """Whole quantities keep the old behavior."""
        product = self._make_product()
        model = self.env["matiamobility.planning.plan"]
        res = model.create_plan(
            [{"product_id": product.id, "qty_input": 3}]
        )
        self.assertTrue(res.get("plan_id"))

    def test_05_fractional_save_slot_raises(self):
        """save_slot rejects fractions instead of truncating."""
        product = self._make_product()
        model = self.env["matiamobility.planning.plan"]
        with self.assertRaises(UserError):
            model.save_slot(0, {str(product.id): 2.5})

    def test_06_fractional_set_targets_raises(self):
        """set_targets_and_rebuild rejects fractions as well."""
        product = self._make_product()
        model = self.env["matiamobility.planning.plan"]
        res = model.create_plan(
            [{"product_id": product.id, "qty_input": 1}]
        )
        with self.assertRaises(UserError):
            model.set_targets_and_rebuild(
                res["plan_id"], {str(product.id): 1.5}
            )


@tagged("post_install", "matiamobility_planning")
class TestDivisibleRounding(TransactionCase):
    """Divisible UoMs keep decimals; unit UoMs still ceil."""

    def test_07_kg_keeps_decimals_unit_ceils(self):
        """2.3455 kg nets below 3, 2.3455 units net to 3."""
        kg = self.env.ref("uom.product_uom_kgm")
        unit = self.env.ref("uom.product_uom_unit")
        kit = self.env["product.product"].create(
            {"name": "TEST round kit", "is_storable": True}
        )
        comp_kg = self.env["product.product"].create(
            {"name": "TEST round kg", "is_storable": True, "uom_id": kg.id}
        )
        comp_unit = self.env["product.product"].create(
            {"name": "TEST round unit", "is_storable": True}
        )
        self.env["mrp.bom"].create(
            {
                "product_tmpl_id": kit.product_tmpl_id.id,
                "product_qty": 1.0,
                "type": "normal",
                "bom_line_ids": [
                    (0, 0, {"product_id": comp_kg.id, "product_qty": 0.4691}),
                    (
                        0,
                        0,
                        {"product_id": comp_unit.id, "product_qty": 0.4691},
                    ),
                ],
            }
        )
        plan = self.env["matiamobility.planning.plan"].create(
            {
                "name": "TEST round plan",
                "company_id": self.env.company.id,
                "state": "draft",
                "target_json": '{"%s": 5}' % kit.id,
                "currency_id": self.env.company.currency_id.id,
            }
        )
        self.env["matiamobility.planning.plan"].action_explode_and_net(
            plan.id
        )
        by_pid = {
            ln.product_id.id: float(ln.order_qty or 0.0)
            for ln in plan.line_ids
        }
        self.assertLess(by_pid[comp_kg.id], 3.0)
        self.assertGreaterEqual(by_pid[comp_kg.id], 2.3455 - 1e-9)
        self.assertEqual(by_pid[comp_unit.id], 3.0)


@tagged("post_install", "matiamobility_planning")
class TestLevelCutAndCycle(TransactionCase):
    """Deep trees warn; cycles cannot hang the explosion."""

    def _chain(self, depth):
        prods = [
            self.env["product.product"].create(
                {"name": "TEST chain %d" % i, "is_storable": True}
            )
            for i in range(depth + 1)
        ]
        for i in range(depth):
            self.env["mrp.bom"].create(
                {
                    "product_tmpl_id": prods[i].product_tmpl_id.id,
                    "product_qty": 1.0,
                    "type": "normal",
                    "bom_line_ids": [
                        (0, 0, {"product_id": prods[i + 1].id,
                                "product_qty": 1.0})
                    ],
                }
            )
        return prods

    def test_08_deep_chain_reports_cut_branches(self):
        """An 11-deep chain cuts and the summary says so."""
        prods = self._chain(11)
        plan = self.env["matiamobility.planning.plan"].create(
            {
                "name": "TEST deep plan",
                "company_id": self.env.company.id,
                "state": "draft",
                "target_json": '{"%s": 1}' % prods[0].id,
                "currency_id": self.env.company.currency_id.id,
            }
        )
        summary = self.env[
            "matiamobility.planning.plan"
        ].action_explode_and_net(plan.id)
        cut = summary.get("level_cut") or {}
        self.assertGreaterEqual(int(cut.get("branches", 0)), 1)

    def test_09_cycle_terminates(self):
        """A->B->A either fails at BOM time or explodes safely."""
        prod_a = self.env["product.product"].create(
            {"name": "TEST cycle A", "is_storable": True}
        )
        prod_b = self.env["product.product"].create(
            {"name": "TEST cycle B", "is_storable": True}
        )
        self.env["mrp.bom"].create(
            {
                "product_tmpl_id": prod_a.product_tmpl_id.id,
                "product_qty": 1.0,
                "type": "normal",
                "bom_line_ids": [
                    (0, 0, {"product_id": prod_b.id, "product_qty": 1.0})
                ],
            }
        )
        try:
            self.env["mrp.bom"].create(
                {
                    "product_tmpl_id": prod_b.product_tmpl_id.id,
                    "product_qty": 1.0,
                    "type": "normal",
                    "bom_line_ids": [
                        (
                            0,
                            0,
                            {"product_id": prod_a.id, "product_qty": 1.0},
                        )
                    ],
                }
            )
        except ValidationError:
            return
        plan = self.env["matiamobility.planning.plan"].create(
            {
                "name": "TEST cycle plan",
                "company_id": self.env.company.id,
                "state": "draft",
                "target_json": '{"%s": 1}' % prod_a.id,
                "currency_id": self.env.company.currency_id.id,
            }
        )
        summary = self.env[
            "matiamobility.planning.plan"
        ].action_explode_and_net(plan.id)
        self.assertTrue(summary.get("plan_id"))

    def test_10_edge_conflict_keeps_first_and_logs(self):
        """Conflicting edge quantities keep the first and warn."""
        edges = {}
        self.assertTrue(
            _helpers._planning_edge_add(edges, 1, 2, 3.0)
        )
        self.assertFalse(
            _helpers._planning_edge_add(edges, 1, 2, 4.0)
        )
        self.assertEqual(edges[1][2], 3.0)
        with self.assertLogs(
            "matiamobility_planning.models.procurement_helpers",
            level="WARNING",
        ):
            _helpers._planning_edge_add(edges, 1, 2, 5.0)


@tagged("post_install", "matiamobility_planning")
class TestMinBelowPreview(TransactionCase):
    """Below-min lines group up with an explicit choice."""

    def _make_buy_line(self, order_qty, min_qty):
        unit = self.env.ref("uom.product_uom_unit")
        product = self.env["product.product"].create(
            {"name": "TEST min product", "is_storable": True}
        )
        seller = self.env["res.partner"].create(
            {"name": "TEST min seller"}
        )
        self.env["product.supplierinfo"].create(
            {
                "partner_id": seller.id,
                "product_tmpl_id": product.product_tmpl_id.id,
                "min_qty": min_qty,
                "price": 5.0,
                "currency_id": self.env.company.currency_id.id,
            }
        )
        plan = self.env["matiamobility.planning.plan"].create(
            {
                "name": "TEST min plan",
                "company_id": self.env.company.id,
                "state": "supplier_review",
                "target_json": '{"%s": 3}' % product.id,
                "currency_id": self.env.company.currency_id.id,
            }
        )
        line = self.env["matiamobility.planning.line"].create(
            {
                "plan_id": plan.id,
                "product_id": product.id,
                "order_qty": order_qty,
                "uom_id": unit.id,
                "route_type": "buy",
                "seller_id": seller.id,
            }
        )
        return plan, line

    def test_11_preview_groups_below_min(self):
        """order 3 / min 10 shows up in min_below, not silently."""
        plan, line = self._make_buy_line(3.0, 10.0)
        model = self.env["matiamobility.planning.plan"]
        preview = model.get_release_preview(plan.id)
        found = [
            row
            for row in (preview.get("min_below") or [])
            if row.get("line_id") == line.id
        ]
        self.assertEqual(len(found), 1)
        self.assertEqual(float(found[0].get("min_qty", 0.0)), 10.0)
        self.assertEqual(float(found[0].get("rem", 0.0)), 3.0)

    def test_12_round_choice_raises_rfq_qty(self):
        """'round' sends min_qty; default sends the remainder."""
        plan, line = self._make_buy_line(3.0, 10.0)
        model = self.env["matiamobility.planning.plan"]
        _groups, _skipped = model._rfq_groups(plan)
        default_qty = None
        for grp in _groups:
            if line.id in (grp.get("qty_map") or {}):
                default_qty = grp["qty_map"][line.id]
        self.assertEqual(float(default_qty), 3.0)
        rounded, _skipped = model._rfq_groups(
            plan, min_choices={line.id: "round"}
        )
        rounded_qty = None
        for grp in rounded:
            if line.id in (grp.get("qty_map") or {}):
                rounded_qty = grp["qty_map"][line.id]
        self.assertEqual(float(rounded_qty), 10.0)

    def test_13_split_choice_isolates_line(self):
        """'split' moves the line to its own RFQ group."""
        plan, line = self._make_buy_line(3.0, 10.0)
        model = self.env["matiamobility.planning.plan"]
        split, _skipped = model._rfq_groups(
            plan, min_choices={line.id: "split"}
        )
        solo = [
            grp
            for grp in split
            if list((grp.get("qty_map") or {}).keys()) == [line.id]
        ]
        self.assertEqual(len(solo), 1)


@tagged("post_install", "matiamobility_planning")
class TestIncomingWarn(TransactionCase):
    """Partial incoming/open-MO cover warns without netting."""

    def _make_line(self, incoming, open_mo, net):
        unit = self.env.ref("uom.product_uom_unit")
        product = self.env["product.product"].create(
            {"name": "TEST incoming warn", "is_storable": True}
        )
        plan = self.env["matiamobility.planning.plan"].create(
            {
                "name": "TEST incoming plan",
                "company_id": self.env.company.id,
                "state": "draft",
                "target_json": '{"%s": 1}' % product.id,
                "currency_id": self.env.company.currency_id.id,
            }
        )
        return self.env["matiamobility.planning.line"].create(
            {
                "plan_id": plan.id,
                "product_id": product.id,
                "order_qty": net,
                "net_qty": net,
                "uom_id": unit.id,
                "route_type": "buy",
                "incoming_info": incoming,
                "open_mo_info": open_mo,
            }
        ), plan

    def test_14_partial_cover_warns(self):
        """incoming 2 + open MO 1 on net 10 warns with amounts."""
        line, plan = self._make_line(2.0, 1.0, 10.0)
        model = self.env["matiamobility.planning.plan"]
        summary = model._plan_summary(self.env, plan)
        found = []
        for grp in (summary.get("groups") or {}).values():
            found.extend(
                [
                    ln
                    for ln in grp.get("lines", [])
                    if ln.get("line_id") == line.id
                ]
            )
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].get("supply_warn"))
        self.assertIn("2", found[0]["supply_warn"])

    def test_15_no_incoming_no_warn(self):
        """Zero incoming/open-MO stays silent."""
        line, plan = self._make_line(0.0, 0.0, 10.0)
        model = self.env["matiamobility.planning.plan"]
        summary = model._plan_summary(self.env, plan)
        found = []
        for grp in (summary.get("groups") or {}).values():
            found.extend(
                [
                    ln
                    for ln in grp.get("lines", [])
                    if ln.get("line_id") == line.id
                ]
            )
        self.assertEqual(len(found), 1)
        self.assertFalse(found[0].get("supply_warn"))


@tagged("post_install", "matiamobility_planning")
class TestLineLock(TransactionCase):
    """Released plans refuse direct line writes."""

    def test_16_released_plan_blocks_line_write(self):
        """order_qty write on a released plan raises; bypass works."""
        unit = self.env.ref("uom.product_uom_unit")
        product = self.env["product.product"].create(
            {"name": "TEST line lock", "is_storable": True}
        )
        plan = self.env["matiamobility.planning.plan"].create(
            {
                "name": "TEST line lock plan",
                "company_id": self.env.company.id,
                "state": "draft",
                "target_json": '{"%s": 1}' % product.id,
                "currency_id": self.env.company.currency_id.id,
            }
        )
        line = self.env["matiamobility.planning.line"].create(
            {
                "plan_id": plan.id,
                "product_id": product.id,
                "order_qty": 1.0,
                "uom_id": unit.id,
                "route_type": "buy",
            }
        )
        plan.write({"release_state": "released"})
        with self.assertRaises(UserError):
            line.write({"order_qty": 5.0})
        line.with_context(planning_bypass_lock=True).write(
            {"order_qty": 5.0}
        )
        self.assertEqual(float(line.order_qty), 5.0)


@tagged("post_install", "matiamobility_planning")
class TestBatch2ArchNotes(TransactionCase):
    """UI notes exist in the rendered arch (regression)."""

    def _arch(self, name):
        xml_dir = (
            pathlib.Path(__file__).resolve().parents[1]
            / "static"
            / "src"
            / "xml"
        )
        return (xml_dir / name).read_text(encoding="utf-8")

    def _js(self):
        js_dir = (
            pathlib.Path(__file__).resolve().parents[1]
            / "static"
            / "src"
            / "js"
        )
        return (js_dir / "plan.js").read_text(encoding="utf-8")

    def test_17_screws_note_on_cost_screen(self):
        """Screws-in-Base note is on the cost screen."""
        self.assertIn(
            "Screws are included in Base", self._arch("cost.xml")
        )

    def test_18_plan_notes_in_arch(self):
        """Coverage rule, per-parent gross and level-cut notes exist."""
        plan = self._arch("plan.xml")
        self.assertIn("Manual documents are tagged", plan)
        self.assertIn("per-parent gross", plan)
        self.assertIn("level_cut", plan)
        self.assertIn("Below minimum order", plan)
        self.assertIn("supply_warn", plan)
        self.assertIn("Manual document", plan)

    def test_19_min_choice_plumbing_in_js(self):
        """Release confirm carries the min choices."""
        self.assertIn("relMinChoice", self._js())
        self.assertIn("minChoices", self._js())
