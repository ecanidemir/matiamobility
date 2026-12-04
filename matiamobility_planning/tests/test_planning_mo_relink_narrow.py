# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""MO relink is narrowed to the plan's own MOs (TransactionCase, rollback).

The relink lookup inside ``action_create_mos`` must only consider
``plan.mo_ids``: a foreign/manual MO (even with a coincidental matching
origin), a done plan MO, or a plan MO under another operation type must
never be relinked. The revive cycle (unrelease -> rebuild clears the
line link -> release) still re-binds the plan's own old MO instead of
creating a duplicate.
"""

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "matiamobility_planning")
class TestPlanningMoRelinkNarrow(TransactionCase):
    """Relink scope: plan.mo_ids only, done/wrong-type excluded."""

    def _make_plan_line(self, name, qty=5.0):
        """Plan + make line + normal BOM for the product."""
        product = self.env["product.product"].create(
            {"name": name, "is_storable": True}
        )
        plan = self.env["matiamobility.planning.plan"].create(
            {
                "name": "TEST-MPP-%s" % name,
                "company_id": self.env.company.id,
                "target_json": "{}",
                "currency_id": self.env.company.currency_id.id,
            }
        )
        line = self.env["matiamobility.planning.line"].create(
            {
                "plan_id": plan.id,
                "product_id": product.id,
                "order_qty": qty,
                "uom_id": product.uom_id.id,
                "route_type": "make",
            }
        )
        self.env["mrp.bom"].create(
            {
                "product_tmpl_id": product.product_tmpl_id.id,
                "product_qty": 1.0,
                "type": "normal",
            }
        )
        return plan, line, product

    def _plan_picking(self, plan, code="mrp_operation"):
        """Operation type the production code resolves for the plan."""
        return self.env["stock.picking.type"].search(
            [
                ("code", "=", code),
                ("company_id", "=", plan.company_id.id),
            ],
            limit=1,
        )

    def _make_mo(self, plan, product, qty=5.0, state="draft",
                 picking=False, origin=True):
        """Draft MO fixture mirroring the plan's own creation vals."""
        vals = {
            "product_id": product.id,
            "product_qty": qty,
            "product_uom_id": product.uom_id.id,
            "bom_id": self.env["mrp.bom"].search(
                [
                    ("product_tmpl_id", "=", product.product_tmpl_id.id),
                    ("type", "=", "normal"),
                ],
                limit=1,
            ).id,
            "company_id": plan.company_id.id,
            "origin": plan.name if origin else "TEST-MANUAL",
        }
        if picking:
            vals["picking_type_id"] = picking.id
        mo = self.env["mrp.production"].create(vals)
        if state != "draft":
            mo.write({"state": state})
        return mo

    def test_foreign_mo_same_origin_not_relinked(self):
        """A manual MO with a coincidental origin is not relinked."""
        plan, line, product = self._make_plan_line("RELINK-FOREIGN")
        foreign = self._make_mo(
            plan, product, picking=self._plan_picking(plan))
        res = self.env["matiamobility.planning.plan"].action_create_mos(
            plan.id, [line.id]
        )
        self.assertEqual(res["relinked"], [])
        self.assertEqual(len(res["created"]), 1)
        line.invalidate_recordset()
        self.assertTrue(line.mo_id)
        self.assertNotEqual(line.mo_id.id, foreign.id)

    def test_done_plan_mo_not_relinked(self):
        """A done plan MO is never a relink candidate."""
        plan, line, product = self._make_plan_line("RELINK-DONE")
        done_mo = self._make_mo(
            plan, product, picking=self._plan_picking(plan), state="done")
        plan.write({"mo_ids": [(4, done_mo.id)]})
        res = self.env["matiamobility.planning.plan"].action_create_mos(
            plan.id, [line.id]
        )
        self.assertEqual(res["relinked"], [])
        self.assertEqual(len(res["created"]), 1)
        line.invalidate_recordset()
        self.assertNotEqual(line.mo_id.id, done_mo.id)

    def test_wrong_picking_type_not_relinked(self):
        """A plan MO under another operation type is not relinked."""
        plan, line, product = self._make_plan_line("RELINK-PICKING")
        other = self._make_mo(
            plan, product,
            picking=self._plan_picking(plan, code="incoming"))
        self.assertTrue(other.picking_type_id)
        plan.write({"mo_ids": [(4, other.id)]})
        res = self.env["matiamobility.planning.plan"].action_create_mos(
            plan.id, [line.id]
        )
        self.assertEqual(res["relinked"], [])
        self.assertEqual(len(res["created"]), 1)
        line.invalidate_recordset()
        self.assertNotEqual(line.mo_id.id, other.id)

    def test_revive_relinks_old_plan_mo(self):
        """Unrelease/rebuild keeps the plan's old MO: zero new MOs."""
        plan, line, product = self._make_plan_line("RELINK-REVIVE")
        first = self.env["matiamobility.planning.plan"].action_create_mos(
            plan.id, [line.id]
        )
        self.assertEqual(len(first["created"]), 1)
        old_id = first["created"][0]["id"]
        # Rebuild drops the line link; plan.mo_ids keeps the MO.
        line.write({"mo_id": False})
        plan.invalidate_recordset()
        self.assertIn(old_id, plan.mo_ids.ids)
        res = self.env["matiamobility.planning.plan"].action_create_mos(
            plan.id, [line.id]
        )
        self.assertEqual(res["created"], [])
        self.assertEqual(len(res["relinked"]), 1)
        self.assertEqual(res["relinked"][0]["id"], old_id)
        line.invalidate_recordset()
        self.assertEqual(line.mo_id.id, old_id)
