# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""MO work center grouping tests (TransactionCase, rollback)."""

from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "matiamobility_manufacturing")
class TestMoWorkcenter(TransactionCase):
    """Stored first-workorder workcenter is groupable in the MO list."""

    def test_00_field_is_stored(self):
        """Field must be stored or list Group By cannot use it."""
        field = self.env["mrp.production"]._fields["matia_workcenter_id"]
        self.assertTrue(field.store, "matia_workcenter_id must be stored")
        self.assertEqual(field.comodel_name, "mrp.workcenter")

    def test_01_first_workorder_wins(self):
        """Empty -> False; multiple -> lowest sequence workcenter."""
        wc_a = self.env["mrp.workcenter"].create(
            {"name": "TEST WC-A", "code": "TWA"}
        )
        wc_b = self.env["mrp.workcenter"].create(
            {"name": "TEST WC-B", "code": "TWB"}
        )
        finished = self.env["product.product"].create(
            {"name": "TEST WC FG", "is_storable": True}
        )
        comp = self.env["product.product"].create(
            {"name": "TEST WC COMP", "is_storable": True}
        )
        bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": finished.product_tmpl_id.id,
                "product_qty": 1.0,
                "bom_line_ids": [
                    (0, 0, {"product_id": comp.id, "product_qty": 1.0})
                ],
            }
        )
        mo = self.env["mrp.production"].create(
            {
                "product_id": finished.id,
                "product_qty": 1.0,
                "bom_id": bom.id,
            }
        )
        self.assertFalse(mo.matia_workcenter_id)
        self.env["mrp.workorder"].create(
            {
                "name": "TEST WO late",
                "production_id": mo.id,
                "workcenter_id": wc_b.id,
                "sequence": 10,
            }
        )
        self.env["mrp.workorder"].create(
            {
                "name": "TEST WO early",
                "production_id": mo.id,
                "workcenter_id": wc_a.id,
                "sequence": 5,
            }
        )
        mo.invalidate_recordset(["matia_workcenter_id"])
        self.assertEqual(mo.matia_workcenter_id, wc_a)

    def test_02_read_group_by_workcenter(self):
        """Group By on the new field must return groups."""
        groups = self.env["mrp.production"]._read_group(
            [], groupby=["matia_workcenter_id"], aggregates=["__count"]
        )
        self.assertIsInstance(groups, list)
