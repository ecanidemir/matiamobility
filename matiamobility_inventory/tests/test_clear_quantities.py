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

    def test_clear_quantities_keeps_skeleton_on_bypassed_move(self):
        """Incoming lines keep lot/location skeleton after clear."""
        product = self.env["product.product"].create(
            {"name": "TEST CLEAR SKELETON", "is_storable": True, "tracking": "lot"}
        )
        picking_type = self.env["stock.picking.type"].search(
            [("code", "=", "incoming")], limit=1
        )
        assert picking_type, "incoming picking type not found"
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": picking_type.id,
                "location_id": picking_type.default_location_src_id.id,
                "location_dest_id": picking_type.default_location_dest_id.id,
            }
        )
        move = self.env["stock.move"].create(
            {
                "product_id": product.id,
                "product_uom_qty": 10.0,
                "product_uom": product.uom_id.id,
                "picking_id": picking.id,
                "location_id": picking_type.default_location_src_id.id,
                "location_dest_id": picking_type.default_location_dest_id.id,
            }
        )
        lot = self.env["stock.lot"].create(
            {"name": "TEST-CLEAR-LOT", "product_id": product.id}
        )
        self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "picking_id": picking.id,
                "product_id": product.id,
                "product_uom_id": product.uom_id.id,
                "location_id": picking_type.default_location_src_id.id,
                "location_dest_id": picking_type.default_location_dest_id.id,
                "lot_id": lot.id,
                "quantity": 4.0,
            }
        )
        self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "picking_id": picking.id,
                "product_id": product.id,
                "product_uom_id": product.uom_id.id,
                "location_id": picking_type.default_location_src_id.id,
                "location_dest_id": picking_type.default_location_dest_id.id,
                "quantity": 0.0,
            }
        )
        self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "picking_id": picking.id,
                "product_id": product.id,
                "product_uom_id": product.uom_id.id,
                "location_id": picking_type.default_location_src_id.id,
                "location_dest_id": picking_type.default_location_dest_id.id,
                "lot_name": "TEST-CLEAR-NEWLOT",
                "quantity": 0.0,
            }
        )
        move.picked = True
        picking.action_clear_done_quantities()
        self.assertEqual(move.quantity, 0.0)
        self.assertFalse(move.picked)
        kept = move.move_line_ids.sorted("id")
        self.assertEqual(len(kept), 2)
        by_lot = {ml.lot_id.id or ml.lot_name or False: ml for ml in kept}
        self.assertIn(lot.id, by_lot)
        self.assertIn("TEST-CLEAR-NEWLOT", by_lot)
        self.assertEqual(by_lot[lot.id].quantity, 0.0)
        self.assertEqual(by_lot["TEST-CLEAR-NEWLOT"].quantity, 0.0)
        self.assertEqual(
            by_lot[lot.id].location_dest_id.id,
            picking_type.default_location_dest_id.id,
        )

    def test_clear_quantities_collapses_junk_to_single_entry(self):
        """Lot-less duplicates collapse to one entry row on clear."""
        product = self.env["product.product"].create(
            {"name": "TEST CLEAR JUNK", "is_storable": True, "tracking": "lot"}
        )
        picking_type = self.env["stock.picking.type"].search(
            [("code", "=", "incoming")], limit=1
        )
        assert picking_type, "incoming picking type not found"
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": picking_type.id,
                "location_id": picking_type.default_location_src_id.id,
                "location_dest_id": picking_type.default_location_dest_id.id,
            }
        )
        move = self.env["stock.move"].create(
            {
                "product_id": product.id,
                "product_uom_qty": 10.0,
                "product_uom": product.uom_id.id,
                "picking_id": picking.id,
                "location_id": picking_type.default_location_src_id.id,
                "location_dest_id": picking_type.default_location_dest_id.id,
            }
        )
        for _i in range(3):
            self.env["stock.move.line"].create(
                {
                    "move_id": move.id,
                    "picking_id": picking.id,
                    "product_id": product.id,
                    "product_uom_id": product.uom_id.id,
                    "location_id": picking_type.default_location_src_id.id,
                    "location_dest_id": picking_type.default_location_dest_id.id,
                    "quantity": 0.0,
                }
            )
        move.picked = True
        picking.action_clear_done_quantities()
        self.assertEqual(move.quantity, 0.0)
        self.assertFalse(move.picked)
        kept = move.move_line_ids.filtered(lambda ml: ml.state not in ("done", "cancel"))
        self.assertEqual(len(kept), 1)
        self.assertFalse(kept.lot_id)
        self.assertFalse(kept.lot_name)
        self.assertEqual(
            kept.location_dest_id.id, picking_type.default_location_dest_id.id
        )

    def test_clear_quantities_creates_entry_row_when_empty(self):
        """A lineless tracked receipt gets one entry row on clear."""
        product = self.env["product.product"].create(
            {"name": "TEST CLEAR EMPTY", "is_storable": True, "tracking": "lot"}
        )
        picking_type = self.env["stock.picking.type"].search(
            [("code", "=", "incoming")], limit=1
        )
        assert picking_type, "incoming picking type not found"
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": picking_type.id,
                "location_id": picking_type.default_location_src_id.id,
                "location_dest_id": picking_type.default_location_dest_id.id,
            }
        )
        move = self.env["stock.move"].create(
            {
                "product_id": product.id,
                "product_uom_qty": 10.0,
                "product_uom": product.uom_id.id,
                "picking_id": picking.id,
                "location_id": picking_type.default_location_src_id.id,
                "location_dest_id": picking_type.default_location_dest_id.id,
            }
        )
        move.picked = True
        picking.action_clear_done_quantities()
        self.assertEqual(move.quantity, 0.0)
        self.assertFalse(move.picked)
        kept = move.move_line_ids.filtered(lambda ml: ml.state not in ("done", "cancel"))
        self.assertEqual(len(kept), 1)
        self.assertFalse(kept.lot_id)
        self.assertEqual(
            kept.location_dest_id.id, picking_type.default_location_dest_id.id
        )
