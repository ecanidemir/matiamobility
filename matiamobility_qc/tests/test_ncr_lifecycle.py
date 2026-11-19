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
