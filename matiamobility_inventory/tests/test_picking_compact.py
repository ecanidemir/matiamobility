# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Compact picking print helpers (post-install)."""

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestPickingCompact(TransactionCase):
    """Single-Depot vs From+To, short names, lot column, formatting."""

    def _make_picking(self, code, seq):
        """Build an in-memory picking with the given type markers."""
        ptype = self.env["stock.picking.type"].new(
            {"code": code, "sequence_code": seq}
        )
        return self.env["stock.picking"].new(
            {"picking_type_id": ptype}
        )

    def test_single_depot_matrix(self):
        """IN/OUT/RES/MO print single Depot, INT prints From+To."""
        self.assertTrue(self._make_picking("incoming", "IN")._matia_compact_is_single_depot())
        self.assertTrue(self._make_picking("outgoing", "OUT")._matia_compact_is_single_depot())
        self.assertTrue(self._make_picking("internal", "RES")._matia_compact_is_single_depot())
        self.assertTrue(self._make_picking("mrp_operation", "MO")._matia_compact_is_single_depot())
        self.assertFalse(self._make_picking("internal", "INT")._matia_compact_is_single_depot())

    def test_receipt_side_matrix(self):
        """Receipts read the destination side, others the source side."""
        self.assertTrue(self._make_picking("incoming", "IN")._matia_compact_is_receipt())
        self.assertTrue(self._make_picking("mrp_operation", "MO")._matia_compact_is_receipt())
        self.assertFalse(self._make_picking("outgoing", "OUT")._matia_compact_is_receipt())
        self.assertFalse(self._make_picking("internal", "RES")._matia_compact_is_receipt())
        self.assertFalse(self._make_picking("internal", "INT")._matia_compact_is_receipt())

    def test_short_location_strips_stock_root(self):
        """TR shortens WHTR/Stock root, others hide warehouse root only."""
        company = self.env.company
        tr = self.env["res.country"].search([("code", "=", "TR")], limit=1)
        us = self.env["res.country"].search([("code", "=", "US")], limit=1)
        self.assertTrue(tr and us)
        company.country_id = tr
        picking = self.env["stock.picking"].new({"company_id": company.id})
        loc = self.env["stock.location"].new(
            {"complete_name": "WHTR/Stock/OTS Storage/7E"}
        )
        self.assertEqual(
            picking._matia_compact_short_location(loc), "OTS Storage/7E"
        )
        company.country_id = us
        loc2 = self.env["stock.location"].new(
            {"complete_name": "WHUS/Stock/Shelf"}
        )
        self.assertEqual(
            picking._matia_compact_short_location(loc2), "Stock/Shelf"
        )

    def test_has_serial_drives_lot_column(self):
        """Lot column appears only when a line carries a lot."""
        picking = self.env["stock.picking"].new({})
        self.assertFalse(picking._matia_compact_has_serial())

    def test_format_qty_strips_trailing_zeros(self):
        """Whole numbers print bare, fractions keep precision."""
        picking = self.env["stock.picking"].new({})
        uom = self.env["uom.uom"].new({"rounding": 0.01})
        self.assertEqual(
            picking._matia_compact_format_qty(5.0, uom), "5"
        )

    def _make_shelf_setup(self):
        """Parent stock location with one shelf, product and IN picking."""
        company = self.env.company
        parent = self.env["stock.location"].create(
            {
                "name": "TEST Compact Stock",
                "usage": "internal",
                "company_id": company.id,
            }
        )
        shelf = self.env["stock.location"].create(
            {
                "name": "TEST Shelf 52D",
                "location_id": parent.id,
                "usage": "internal",
                "company_id": company.id,
            }
        )
        product = self.env["product.product"].create(
            {"name": "TEST COMPACT DEPOT", "is_storable": True}
        )
        ptype = self.env["stock.picking.type"].new(
            {"code": "incoming", "sequence_code": "IN"}
        )
        picking = self.env["stock.picking"].new(
            {"picking_type_id": ptype, "company_id": company.id}
        )
        return parent, shelf, product, picking

    def test_depot_prefers_line_destination(self):
        """Assigned lines beat the generic move destination."""
        parent, shelf, product, picking = self._make_shelf_setup()
        move = self.env["stock.move"].new(
            {
                "product_id": product.id,
                "product_uom": product.uom_id.id,
                "product_uom_qty": 2.0,
                "location_dest_id": parent.id,
                "move_line_ids": [
                    (0, 0, {"location_dest_id": shelf.id, "quantity": 2.0})
                ],
            }
        )
        self.assertEqual(
            picking._matia_compact_depot_for_move(move), "TEST Shelf 52D"
        )

    def test_depot_falls_back_to_putaway_rule(self):
        """Open moves predict the shelf from the putaway rule."""
        parent, shelf, product, picking = self._make_shelf_setup()
        self.env["stock.putaway.rule"].create(
            {
                "product_id": product.id,
                "location_in_id": parent.id,
                "location_out_id": shelf.id,
                "company_id": self.env.company.id,
            }
        )
        move = self.env["stock.move"].new(
            {
                "product_id": product.id,
                "product_uom": product.uom_id.id,
                "product_uom_qty": 2.0,
                "location_dest_id": parent.id,
            }
        )
        self.assertEqual(
            picking._matia_compact_depot_for_move(move), "TEST Shelf 52D"
        )

    def test_from_prefers_line_source(self):
        """Outbound depot reads reservation shelves, not the type."""
        _parent, shelf, product, picking = self._make_shelf_setup()
        picking.picking_type_id = self.env["stock.picking.type"].new(
            {"code": "outgoing", "sequence_code": "OUT"}
        )
        move = self.env["stock.move"].new(
            {
                "product_id": product.id,
                "product_uom": product.uom_id.id,
                "product_uom_qty": 1.0,
                "move_line_ids": [
                    (0, 0, {"location_id": shelf.id, "quantity": 1.0})
                ],
            }
        )
        self.assertEqual(
            picking._matia_compact_depot_for_move(move), "TEST Shelf 52D"
        )
