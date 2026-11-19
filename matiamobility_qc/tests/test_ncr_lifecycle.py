# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html)
"""NCR creation guards and draft defaults (transactional, no stock movement).

The NCR form is unusable without affected batches: ``create`` refuses a
record with no lines. These tests pin that guard and the values a valid
manual NCR starts with, without touching stock.
"""

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from ..models.ncr_rework import plan_auto_consumption


@tagged("standard", "at_install")
class TestNcrLifecycle(TransactionCase):
    """Creation guards for ``matiamobility.ncr``."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Ncr = cls.env["matiamobility.ncr"]
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "NCR Test Warehouse", "code": "NCRT"}
            )
        cls.product = cls.env["product.product"].create(
            {"name": "NCR Test Part", "is_storable": True}
        )
        # The create guard checks real availability at the origin location.
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 5.0
        )

    def _ncr_values(self, **overrides):
        values = {
            "warehouse_id": self.warehouse.id,
            "source_location_id": self.warehouse.lot_stock_id.id,
            "source_type": "standalone",
            "detected_at_location": "warehouse",
            "reporter_id": self.env.user.id,
            "report_date": fields.Date.today(),
        }
        values.update(overrides)
        return values

    def _line_values(self):
        return [
            (
                0,
                0,
                {
                    "product_id": self.product.id,
                    "product_uom_qty": 1.0,
                    "uom_id": self.product.uom_id.id,
                    "origin_location_id": self.warehouse.lot_stock_id.id,
                },
            )
        ]

    def test_create_without_lines_is_blocked(self):
        """An NCR with no affected batches cannot be created at all."""
        with self.assertRaises(UserError):
            self.Ncr.create(self._ncr_values())

    def test_create_with_line_opens_draft(self):
        """A manual NCR with one batch opens as draft with its NCR location."""
        ncr = self.Ncr.create(self._ncr_values(line_ids=self._line_values()))

        self.assertEqual(ncr.state, "draft")
        self.assertEqual(len(ncr.line_ids), 1)
        self.assertTrue(
            ncr.ncr_location_id,
            "The per-warehouse NCR location must be resolved on create.",
        )
        self.assertTrue(ncr.track_stock, "Tracked stock is the default for new NCRs.")
        self.assertFalse(ncr.segregated, "Nothing is segregated before submit.")


@tagged("standard", "at_install")
class TestReworkAutoSource(TransactionCase):
    """Automatic consumption root: the NCR warehouse Stock subtree.

    A line without a source is split across free stock in the Stock
    location and its children at finish; a picked source keeps the
    old single-shelf behavior.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "Auto Source Warehouse", "code": "AUTOSRC"}
            )
        stock = cls.warehouse.lot_stock_id
        cls.shelf_a = cls.env["stock.location"].create(
            {
                "name": "Auto Shelf A",
                "usage": "internal",
                "location_id": stock.id,
            }
        )
        cls.shelf_b = cls.env["stock.location"].create(
            {
                "name": "Auto Shelf B",
                "usage": "internal",
                "location_id": stock.id,
            }
        )
        cls.component = cls.env["product.product"].create(
            {"name": "Auto Source Component", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.component, cls.shelf_a, 3.0
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.component, cls.shelf_b, 2.0
        )
        repaired = cls.env["product.product"].create(
            {"name": "Auto Source Repaired", "is_storable": True}
        )
        # The NCR create guard checks real availability at the origin
        # location, so the repaired product needs stock too (the
        # component quants above are not enough).
        cls.env["stock.quant"]._update_available_quantity(
            repaired, stock, 5.0
        )
        cls.bom_line = (
            cls.env["mrp.bom"]
            .create(
                {
                    "product_tmpl_id": repaired.product_tmpl_id.id,
                    "product_qty": 1.0,
                    "product_uom_id": repaired.uom_id.id,
                    "bom_line_ids": [
                        (
                            0,
                            0,
                            {
                                "product_id": cls.component.id,
                                "product_qty": 1.0,
                                "product_uom_id": cls.component.uom_id.id,
                            },
                        )
                    ],
                }
            )
            .bom_line_ids.filtered(
                lambda bl: bl.product_id == cls.component
            )[:1]
        )
        ncr = cls.env["matiamobility.ncr"].create(
            {
                "warehouse_id": cls.warehouse.id,
                "source_location_id": stock.id,
                "source_type": "standalone",
                "reporter_id": cls.env.user.id,
                "report_date": fields.Date.today(),
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": repaired.id,
                            "product_uom_qty": 1.0,
                            "uom_id": repaired.uom_id.id,
                            "origin_location_id": stock.id,
                        },
                    )
                ],
            }
        )
        cls.job = cls.env["matiamobility.ncr.rework"].with_context(
            ncr_migration=True
        ).create(
            {
                "name": "TEST-AUTO-R1",
                "ncr_id": ncr.id,
                "product_id": repaired.id,
                "product_uom_qty": 1.0,
                "uom_id": repaired.uom_id.id,
                "round": 1,
            }
        )

    def _line(self, qty, source=False):
        return (
            self.env["matiamobility.ncr.rework.line"]
            .with_context(ncr_migration=True)
            .create(
                {
                    "job_id": self.job.id,
                    "product_id": self.component.id,
                    "product_uom_qty": qty,
                    "uom_id": self.component.uom_id.id,
                    "source_location_id": source,
                }
            )
        )

    def test_auto_split_across_sublocations(self):
        """No source: 4.0 splits into 3.0 (A) + 1.0 (B)."""
        line = self._line(4.0)
        plan = plan_auto_consumption(self.env, self.job, line)
        self.assertEqual(len(plan), 2)
        by_loc = {loc: qty for loc, _lot, qty in plan}
        self.assertEqual(by_loc.get(self.shelf_a.id), 3.0)
        self.assertEqual(by_loc.get(self.shelf_b.id), 1.0)
        self.assertEqual(
            line.available_qty,
            5.0,
            "On Hand shows the scope total without a source.",
        )
        self.assertEqual(
            set(line.available_source_location_ids.ids),
            {self.shelf_a.id, self.shelf_b.id},
        )

    def test_auto_short_stock_reports_total(self):
        """No source: 6.0 raises with the subtree total (5.0)."""
        line = self._line(6.0)
        with self.assertRaises(UserError):
            plan_auto_consumption(self.env, self.job, line)

    def test_picked_source_keeps_single_shelf_check(self):
        """Picked source: 4.0 at shelf A (3.0) still fails."""
        self._line(4.0, source=self.shelf_a.id)
        with self.assertRaises(UserError):
            self.job._check_consumption_stock()

    def test_picked_source_with_covering_stock_passes(self):
        """Picked source: 2.0 at shelf A (3.0) passes as before."""
        self._line(2.0, source=self.shelf_a.id)
        self.job._check_consumption_stock()

    def test_forecast_action_returns_client_action(self):
        """Forecast button opens the standard availability report."""
        line = self._line(1.0)
        action = line.action_open_product_forecast()
        self.assertEqual(action.get("tag"), "stock_forecasted")
        self.assertEqual(
            (action.get("context") or {}).get("active_model"),
            "product.product",
            "The forecast must read BOM fields off the product, "
            "not the repair line.",
        )
        self.assertEqual(
            (action.get("context") or {}).get("active_id"),
            self.component.id,
        )

    def _bom_line(self, qty, **overrides):
        values = {
            "job_id": self.job.id,
            "bom_line_id": self.bom_line.id,
            "product_id": self.component.id,
            "product_uom_qty": qty,
            "uom_id": self.component.uom_id.id,
        }
        values.update(overrides)
        return (
            self.env["matiamobility.ncr.rework.line"]
            .with_context(ncr_migration=True)
            .create(values)
        )

    def test_changed_qty_requires_removed_decision(self):
        """A consumed quantity needs the fate decision; details derive."""
        line = self._bom_line(2.0)
        with self.assertRaises(UserError):
            line._check_complete()
        line.with_context(ncr_migration=True).write({"removed_mode": "scrap"})
        line._check_complete()
        line.with_context(ncr_migration=True)._derive_removed_part()
        self.assertEqual(line.removed_product_id, self.component)
        self.assertEqual(line.removed_product_uom_qty, 2.0)
        self.assertEqual(line.removed_uom_id, self.component.uom_id)
        self.assertFalse(line.removed_lot_id)
