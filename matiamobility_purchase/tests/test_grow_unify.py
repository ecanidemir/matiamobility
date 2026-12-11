# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Grow-in-place unification: PO quantity increase and IN over-receipt.

One shared helper grows the open subcontract chain (receipt demand
aligned, MO grown, RES demand scaled) instead of letting the standard
flow open a parallel receipt, MO and RES. Fallback cases stay standard.
"""

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install", "matiamobility_purchase")
class TestGrowUnify(TransactionCase):
    """Eligible chains grow in place; everything else stays standard."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.vendor = cls.env["res.partner"].create(
            {"name": "TEST GROW Vendor", "supplier_rank": 1}
        )
        cls.comp = cls.env["product.product"].create(
            {"name": "TEST GROW Comp", "is_storable": True}
        )
        cls.finished = cls.env["product.product"].create(
            {"name": "TEST GROW Finished", "is_storable": True}
        )
        cls.plain = cls.env["product.product"].create(
            {"name": "TEST GROW Plain", "is_storable": True}
        )
        cls.env["product.supplierinfo"].create(
            {
                "partner_id": cls.vendor.id,
                "product_tmpl_id": cls.finished.product_tmpl_id.id,
                "price": 10.0,
            }
        )
        warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        assert warehouse, "warehouse missing in test database"
        internal_type = cls.env["stock.picking.type"].search(
            [("code", "=", "internal"), ("warehouse_id", "=", warehouse.id)],
            limit=1,
        )
        if not internal_type:
            stock = warehouse.lot_stock_id
            cls.env["stock.picking.type"].create(
                {
                    "name": "TEST GROW Internal",
                    "code": "internal",
                    "sequence_code": "GRW-INT",
                    "warehouse_id": warehouse.id,
                    "default_location_src_id": stock.id,
                    "default_location_dest_id": stock.id,
                }
            )
        cls.bom = cls.env["mrp.bom"].create(
            {
                "type": "subcontract",
                "product_tmpl_id": cls.finished.product_tmpl_id.id,
                "product_qty": 1.0,
                "subcontractor_ids": [(4, cls.vendor.id)],
                "bom_line_ids": [
                    (0, 0, {"product_id": cls.comp.id, "product_qty": 1.0})
                ],
            }
        )

    def _make_po(self, product, qty):
        """Create a draft PO with a single line for the vendor."""
        return self.env["purchase.order"].create(
            {
                "partner_id": self.vendor.id,
                "order_line": [
                    (
                        0,
                        0,
                        {"product_id": product.id, "product_qty": qty, "price_unit": 10.0},
                    )
                ],
            }
        )

    def test_grow_in_place_no_parallel_chain(self):
        """PO increase grows the open MO and aligns the receipt."""
        po = self._make_po(self.finished, 2.0)
        po.button_confirm()
        line = po.order_line[:1]
        open_receipts = line.move_ids.filtered(
            lambda m: m.state not in ("done", "cancel") and m.picking_id
        )
        self.assertEqual(len(open_receipts), 1, "expected one open receipt move")
        mo = open_receipts.move_orig_ids.production_id.filtered(
            lambda m: m.state in ("confirmed", "progress")
        )
        self.assertEqual(len(mo), 1, "expected one open subcontract MO")
        raw_before = sum(mo.move_raw_ids.mapped("product_uom_qty"))
        line.write({"product_qty": 4.0})
        line.invalidate_recordset()
        self.assertEqual(line.product_qty, 4.0)
        open_after = line.move_ids.filtered(
            lambda m: m.state not in ("done", "cancel") and m.picking_id
        )
        self.assertEqual(
            len(open_after), 1, "a second receipt move was created (parallel chain)"
        )
        self.assertEqual(
            line._get_qty_procurement(),
            line.product_qty,
            "receipt demand not aligned with the PO line",
        )
        mo.invalidate_recordset()
        self.assertEqual(mo.product_qty, 4.0, "MO did not grow in place")
        self.assertEqual(
            sum(mo.move_raw_ids.mapped("product_uom_qty")),
            raw_before * 2,
            "raw (RES) demand did not scale",
        )

    def test_fallback_without_subcontract_bom(self):
        """A plain product keeps the standard path (no MO, no error)."""
        po = self._make_po(self.plain, 1.0)
        po.button_confirm()
        line = po.order_line[:1]
        line.write({"product_qty": 3.0})
        self.assertEqual(line.product_qty, 3.0)
        self.assertFalse(
            self.env["mrp.production"].search([("origin", "=", po.name)]),
            "no MO expected for a plain product",
        )

    def test_draft_po_not_grown(self):
        """Draft POs have no chain: write stays standard."""
        po = self._make_po(self.finished, 1.0)
        line = po.order_line[:1]
        line.write({"product_qty": 2.0})
        self.assertEqual(line.product_qty, 2.0)
        self.assertFalse(
            self.env["mrp.production"].search([("origin", "=", po.name)]),
            "no MO expected for a draft PO",
        )
