# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Clear Quantities zeroes quantity and unpicks open lines."""

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestClearQuantitiesUnpick(TransactionCase):
    """Miktarlari Sifirla leaves no picked flag behind."""

    @classmethod
    def setUpClass(cls):
        """Create a picking with one open move marked picked."""
        super().setUpClass()
        cls.product = cls.env["product.product"].create(
            {"name": "TEST CLEAR UNPICK", "is_storable": True}
        )
        picking_type = cls.env["stock.picking.type"].search(
            [("code", "=", "internal")], limit=1
        )
        assert picking_type, "internal picking type not found"
        src = picking_type.default_location_src_id
        dest = picking_type.default_location_dest_id
        assert src and dest, "picking type locations missing"
        cls.picking = cls.env["stock.picking"].create(
            {
                "picking_type_id": picking_type.id,
                "location_id": src.id,
                "location_dest_id": dest.id,
            }
        )
        cls.move = cls.env["stock.move"].create(
            {
                # Odoo 19 stock.move carries no name field; the product
                # and picking already identify the move.
                "product_id": cls.product.id,
                "product_uom_qty": 10.0,
                "product_uom": cls.product.uom_id.id,
                "picking_id": cls.picking.id,
                "location_id": src.id,
                "location_dest_id": dest.id,
            }
        )

    def test_clear_quantities_unpicks_open_move(self):
        """Quantity zeroes and picked clears on open moves."""
        self.move.quantity = 4.0
        self.move.picked = True
        self.picking.action_clear_done_quantities()
        self.assertEqual(self.move.quantity, 0.0)
        self.assertFalse(self.move.picked)

    def test_clear_quantities_unpicks_without_lines(self):
        """Staging shape: zero quantity, picked, no move lines."""
        self.assertEqual(len(self.move.move_line_ids), 0)
        self.move.picked = True
        self.picking.action_clear_done_quantities()
        self.assertEqual(self.move.quantity, 0.0)
        self.assertFalse(self.move.picked)
