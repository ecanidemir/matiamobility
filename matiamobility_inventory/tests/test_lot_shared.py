# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Shared lot/serial numbers across companies (business rule)."""

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestSharedLot(TransactionCase):
    """Same (name, product) always resolves to one shared record."""

    @classmethod
    def setUpClass(cls):
        """Create a tracked product shared by the tests."""
        super().setUpClass()
        cls.product = cls.env["product.product"].create(
            {"name": "TEST SHARED COMP", "tracking": "lot",
             "is_storable": True}
        )

    def test_new_lot_is_shared(self):
        """New lots are born company-less even with a company given."""
        company = self.env.company
        lot = self.env["stock.lot"].create(
            {"name": "TEST-SHARED-001", "product_id": self.product.id,
             "company_id": company.id})
        self.assertFalse(lot.company_id)

    def test_duplicate_reuses_shared_record(self):
        """A second create with the same name+product returns the first."""
        first = self.env["stock.lot"].create(
            {"name": "TEST-SHARED-002", "product_id": self.product.id})
        second = self.env["stock.lot"].create(
            {"name": "TEST-SHARED-002", "product_id": self.product.id})
        self.assertEqual(second, first)
        self.assertFalse(second.company_id)
        count = self.env["stock.lot"].search_count(
            [("name", "=", "TEST-SHARED-002"),
             ("product_id", "=", self.product.id)])
        self.assertEqual(count, 1)

    def test_company_write_allowed_when_unique(self):
        """Setting a company works while no same-name twin exists."""
        lot = self.env["stock.lot"].create(
            {"name": "TEST-SHARED-003", "product_id": self.product.id})
        lot.write({"company_id": self.env.company.id})
        self.assertEqual(lot.company_id, self.env.company)
