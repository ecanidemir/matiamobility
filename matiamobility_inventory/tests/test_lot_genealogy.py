# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Lot genealogy archive tests (business, post-install)."""

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestLotGenealogy(TransactionCase):
    """Archive lines show 15 history on the lot form, write nothing to stock."""

    @classmethod
    def setUpClass(cls):
        """Create tracked products and lots shared by the tests."""
        super().setUpClass()
        cls.finished = cls.env["product.product"].create(
            {"name": "TEST GEN FG", "tracking": "serial", "is_storable": True}
        )
        cls.comp = cls.env["product.product"].create(
            {"name": "TEST GEN COMP", "tracking": "lot", "is_storable": True}
        )
        cls.finished_lot = cls.env["stock.lot"].create(
            {"name": "TESTGEN-FG-01", "product_id": cls.finished.id}
        )
        cls.comp_lot = cls.env["stock.lot"].create(
            {"name": "TESTGEN-COMP-01", "product_id": cls.comp.id}
        )
        cls.company = cls.env.company

    def test_manufactured_line_visible_on_lot(self):
        """A manufactured line appears on the finished lot with its component lot."""
        self.env["matiamobility.lot.genealogy"].create(
            {
                "finished_lot_id": self.finished_lot.id,
                "kind": "manufactured",
                "component_product_id": self.comp.id,
                "component_lot_id": self.comp_lot.id,
                "quantity": 2.0,
                "source_ref_15": "15:WHUS/MO/23-00023",
                "source_date_15": fields.Date.today(),
                "company_id": self.company.id,
            }
        )
        self.assertRecordValues(
            self.finished_lot.genealogy_line_ids,
            [
                {
                    "kind": "manufactured",
                    "component_product_id": self.comp.id,
                    "component_lot_id": self.comp_lot.id,
                    "quantity": 2.0,
                    "source_ref_15": "15:WHUS/MO/23-00023",
                }
            ],
        )

    def test_manufactured_without_component_blocked(self):
        """Manufactured lines without a component product are rejected."""
        with self.assertRaises(ValidationError):
            self.env["matiamobility.lot.genealogy"].create(
                {
                    "finished_lot_id": self.finished_lot.id,
                    "kind": "manufactured",
                    "quantity": 1.0,
                    "source_ref_15": "15:WHUS/MO/23-00017",
                    "company_id": self.company.id,
                }
            )

    def test_receipt_line_without_component_allowed(self):
        """Receipt lines carry the supplier, no component is needed."""
        supplier = self.env["res.partner"].create({"name": "TEST GEN SUPPLIER"})
        line = self.env["matiamobility.lot.genealogy"].create(
            {
                "finished_lot_id": self.comp_lot.id,
                "kind": "receipt",
                "quantity": 10.0,
                "source_ref_15": "15:WHUS/IN/24-00112",
                "partner_id": supplier.id,
                "company_id": self.company.id,
            }
        )
        self.assertFalse(line.component_product_id)
        self.assertEqual(line.partner_id, supplier)
