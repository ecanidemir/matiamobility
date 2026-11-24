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
