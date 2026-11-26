# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Estimated-price flow: PO confirm, priceless receipt, price carry-over.

pp-01 field decision (binding): the estimated price travels in
``price_unit``; no separate ``x_estimated_price`` field exists. The module
carries a single price carrier (``price_unit``) plus wizard fallbacks
(``0.0`` / supplierinfo) that are already zero-tolerant. These tests pin
that behavior so the pp-03 flow (confirm with 0/estimated price, validate
the receipt without a price, keep RES/MO chains running) cannot regress.

Scope: company-agnostic TransactionCase (rolls back, no prod/staging
writes). Production scope is TR company only; the code paths under test
carry no company-specific price branch.

Every test documents one acceptance clause:
01-02: 0 / estimated-price PO confirms without a price block.
03: IN receipt validates priceless.
04-05: move wizard proposes target/supplierinfo prices (the 0.0 origin).
06-08: move-to-other-PO carries/beats fallbacks, never writes a stray 0.0.
11-12: confirmed-source repeats of 06/07 (chain-cancel + fallback + refresh).
09: MO-to-subcontract convert wizard passes its price through verbatim.
10: RES over-supply growth prices the delta from the PO line price_unit.
"""

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


ESTIMATE = 77.5


@tagged("post_install", "-at_install")
class TestPp03EstimatedPrice(TransactionCase):
    """Estimated price stays in price_unit across PO/receipt/move/growth."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.vendor_a = cls.env["res.partner"].create(
            {"name": "TEST PP03 Vendor A", "supplier_rank": 1}
        )
        cls.vendor_b = cls.env["res.partner"].create(
            {"name": "TEST PP03 Vendor B", "supplier_rank": 1}
        )
        cls.prod_plain = cls.env["product.product"].create(
            {"name": "TEST PP03 Plain", "is_storable": True}
        )
        cls.comp_sub = cls.env["product.product"].create(
            {"name": "TEST PP03 Sub Comp", "is_storable": True}
        )
        cls.finished_sub = cls.env["product.product"].create(
            {"name": "TEST PP03 Sub Finished", "is_storable": True}
        )
        cls.comp_mo = cls.env["product.product"].create(
            {"name": "TEST PP03 MO Comp", "is_storable": True}
        )
        cls.finished_mo = cls.env["product.product"].create(
            {"name": "TEST PP03 MO Finished", "is_storable": True}
        )

    def _make_po(self, product, qty, price, vendor=None):
        """Create a draft PO with a single line."""
        return self.env["purchase.order"].create(
            {
                "partner_id": (vendor or self.vendor_a).id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "product_qty": qty,
                            "price_unit": price,
                        },
                    )
                ],
            }
        )

    def test_01_zero_price_po_confirms(self):
        """A 0-price PO confirms; no price guard blocks it."""
        po = self._make_po(self.prod_plain, 5.0, 0.0)
        po.button_confirm()
        self.assertEqual(po.state, "purchase")
        self.assertEqual(po.order_line[:1].price_unit, 0.0)

    def test_02_estimated_price_po_confirms(self):
        """An estimated-price PO confirms with the estimate intact."""
        po = self._make_po(self.prod_plain, 5.0, ESTIMATE)
        po.button_confirm()
        self.assertEqual(po.state, "purchase")
        self.assertEqual(po.order_line[:1].price_unit, ESTIMATE)

    def test_03_priceless_receipt_validates(self):
        """The IN receipt of a 0-price PO validates without a price."""
        po = self._make_po(self.prod_plain, 5.0, 0.0)
        po.button_confirm()
        receipt = po.picking_ids.filtered(
            lambda p: p.picking_type_id.code == "incoming"
            and p.state not in ("done", "cancel")
        )[:1]
        self.assertTrue(
            receipt,
            "PO %s formed no open incoming receipt" % po.name,
        )
        for move in receipt.move_ids:
            move.quantity = move.product_uom_qty
        receipt.button_validate()
        self.assertEqual(receipt.state, "done")
        self.assertEqual(po.order_line[:1].price_unit, 0.0)

    def test_04_move_wizard_onchange_keeps_target_price(self):
        """Onchange proposes the existing target line price, not 0.0."""
        source = self._make_po(self.prod_plain, 2.0, ESTIMATE)
        target = self._make_po(self.prod_plain, 1.0, 10.0, vendor=self.vendor_b)
        wiz = self.env["matiamobility.purchase.move.wizard"].create(
            {
                "po_line_id": source.order_line[:1].id,
                "target_po_id": target.id,
            }
        )
        wiz._onchange_target_po_id()
        self.assertEqual(wiz.price_unit, 10.0)

    def test_05_move_wizard_onchange_proposes_supplierinfo(self):
        """Onchange proposes supplierinfo for a new line, 0.0 without it."""
        self.env["product.supplierinfo"].create(
            {
                "partner_id": self.vendor_b.id,
                "product_tmpl_id": self.prod_plain.product_tmpl_id.id,
                "price": 5.0,
            }
        )
        source = self._make_po(self.prod_plain, 2.0, ESTIMATE)
        target = self._make_po(self.prod_plain, 1.0, 10.0, vendor=self.vendor_b)
        other = self.env["product.product"].create(
            {"name": "TEST PP03 Other", "is_storable": True}
        )
        target.order_line[:1].write({"product_id": other.id})
        wiz = self.env["matiamobility.purchase.move.wizard"].create(
            {
                "po_line_id": source.order_line[:1].id,
                "target_po_id": target.id,
            }
        )
        wiz._onchange_target_po_id()
        self.assertEqual(wiz.price_unit, 5.0)

    def test_06_move_to_other_po_carries_source_price(self):
        """A 0.0 wizard price on a new line falls back to the source."""
        source = self._make_po(self.prod_plain, 2.0, ESTIMATE)
        target = self._make_po(self.prod_plain, 1.0, 10.0, vendor=self.vendor_b)
        other = self.env["product.product"].create(
            {"name": "TEST PP03 Other 2", "is_storable": True}
        )
        target.order_line[:1].write({"product_id": other.id})
        source.order_line[:1].action_move_to_other_po(target, price_unit=0.0)
        moved = target.order_line.filtered(
            lambda line: not line.display_type
            and line.product_id.id == self.prod_plain.id
        )[:1]
        self.assertTrue(moved, "target PO gained no line for the product")
        self.assertEqual(moved.price_unit, ESTIMATE)
        self.assertEqual(moved.product_qty, 2.0)

    def test_07_move_to_other_po_keeps_existing_target_price(self):
        """A 0.0 wizard price never zeroes an existing target line."""
        source = self._make_po(self.prod_plain, 2.0, ESTIMATE)
        target = self._make_po(self.prod_plain, 1.0, 10.0, vendor=self.vendor_b)
        source.order_line[:1].action_move_to_other_po(target, price_unit=0.0)
        grown = target.order_line.filtered(
            lambda line: not line.display_type
            and line.product_id.id == self.prod_plain.id
        )[:1]
        self.assertTrue(grown, "target PO lost its line")
        self.assertEqual(grown.product_qty, 3.0)
        self.assertEqual(grown.price_unit, 10.0)

    def test_08_move_to_other_po_explicit_price_beats_supplierinfo(self):
        """An explicit wizard price wins over supplierinfo on a new line."""
        self.env["product.supplierinfo"].create(
            {
                "partner_id": self.vendor_b.id,
                "product_tmpl_id": self.prod_plain.product_tmpl_id.id,
                "price": 5.0,
            }
        )
        source = self._make_po(self.prod_plain, 2.0, ESTIMATE)
        target = self._make_po(self.prod_plain, 1.0, 10.0, vendor=self.vendor_b)
        other = self.env["product.product"].create(
            {"name": "TEST PP03 Other 3", "is_storable": True}
        )
        target.order_line[:1].write({"product_id": other.id})
        source.order_line[:1].action_move_to_other_po(
            target, price_unit=ESTIMATE
        )
        moved = target.order_line.filtered(
            lambda line: not line.display_type
            and line.product_id.id == self.prod_plain.id
        )[:1]
        self.assertTrue(moved, "target PO gained no line for the product")
        self.assertEqual(moved.price_unit, ESTIMATE)

    def test_09_convert_wizard_price_passthrough(self):
        """MO-to-subcontract wizard carries its price to the PO line."""
        # Pin the conversion-gate inputs: the company must not be US and
        # the product must not sit under Finished Goods
        # (common.conversion_block_reason; precedent
        # test_picking_compact.py pins the country the same way).
        tr = self.env["res.country"].search([("code", "=", "TR")], limit=1)
        self.assertTrue(tr, "TR country missing in test database")
        self.env.company.country_id = tr
        self.finished_mo.product_tmpl_id.categ_id = self.env[
            "product.category"
        ].create({"name": "TEST PP03 Components"})
        bom = self.env["mrp.bom"].create(
            {
                "type": "normal",
                "product_tmpl_id": self.finished_mo.product_tmpl_id.id,
                "product_qty": 1.0,
                "bom_line_ids": [
                    (0, 0, {"product_id": self.comp_mo.id, "product_qty": 1.0})
                ],
            }
        )
        mo = self.env["mrp.production"].create(
            {
                "product_id": self.finished_mo.id,
                "product_qty": 2.0,
                "bom_id": bom.id,
            }
        )
        wiz = self.env["matiamobility.purchase.convert.wizard"].create(
            {
                "mo_id": mo.id,
                "partner_id": self.vendor_a.id,
                "price_unit": ESTIMATE,
            }
        )
        action = wiz.action_confirm()
        po = self.env["purchase.order"].browse(action["res_id"])
        self.assertEqual(po.order_line[:1].price_unit, ESTIMATE)
        self.assertEqual(po.order_line[:1].product_qty, 2.0)

    def test_10_oversupply_amount_delta_uses_po_price(self):
        """RES over-supply prices its delta from the PO line estimate."""
        # Pin the conversion-gate inputs like test_09 does: a US-country
        # company (or a Finished Goods product) would make
        # _collect_oversupply block the RES line instead of growing it
        # (common.conversion_block_reason; stock_picking.py:48 raises
        # the collected blocks).
        tr = self.env["res.country"].search([("code", "=", "TR")], limit=1)
        self.assertTrue(tr, "TR country missing in test database")
        self.env.company.country_id = tr
        self.finished_sub.product_tmpl_id.categ_id = self.env[
            "product.category"
        ].create({"name": "TEST PP03 Sub Components"})
        # One finished unit needs exactly one component (per_unit=1.0),
        # so a one-finished-unit extra closes the delta math exactly:
        # delta = floor(1.0/1.0) = 1, delta_finished = 1*1.0 = 1.0,
        # amount = 1.0 * price_unit (res_oversupply_wizard.py:351-359,
        # stock_picking.py:82,145-152).
        warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", self.env.company.id)], limit=1
        )
        if warehouse:
            internal_type = self.env["stock.picking.type"].search(
                [
                    ("code", "=", "internal"),
                    ("warehouse_id", "=", warehouse.id),
                ],
                limit=1,
            )
            if not internal_type:
                # Synthetic CI warehouses can lack an internal
                # operation type while real configured warehouses
                # always have one; the RES chain below opens
                # through it (HOT 2026-11-20 pattern).
                stock = warehouse.lot_stock_id
                self.env["stock.picking.type"].create(
                    {
                        "name": "TEST PP03 Internal",
                        "code": "internal",
                        "sequence_code": "PP03-INT",
                        "warehouse_id": warehouse.id,
                        "default_location_src_id": stock.id,
                        "default_location_dest_id": stock.id,
                    }
                )
        self.env["mrp.bom"].create(
            {
                "type": "subcontract",
                "product_tmpl_id": self.finished_sub.product_tmpl_id.id,
                "product_qty": 1.0,
                "subcontractor_ids": [(4, self.vendor_a.id)],
                "bom_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.comp_sub.id,
                            "product_qty": 1.0,
                        },
                    )
                ],
            }
        )
        po = self._make_po(self.finished_sub, 3.0, ESTIMATE)
        po.button_confirm()
        line = po.order_line[:1]
        # RES moves carry no purchase line, so po.picking_ids cannot see
        # them; resolve by origin like the module itself does
        # (purchase_order._get_x_subcontract_missing).
        resupplies = self.env["stock.picking"].search(
            [
                ("origin", "=", po.name),
                ("company_id", "=", po.company_id.id),
            ]
        ).filtered(
            lambda p: p.picking_type_id.code == "internal"
            and p.location_id.usage == "internal"
            and p.location_dest_id.usage == "internal"
            and p.state not in ("done", "cancel")
        )
        self.assertTrue(
            resupplies,
            "PO %s formed no RES transfer (pickings: %s)"
            % (
                po.name,
                ", ".join(
                    "%s/%s/%s"
                    % (
                        p.name,
                        p.picking_type_id.code,
                        p.state,
                    )
                    for p in po.picking_ids
                ),
            ),
        )
        picking = resupplies[0]
        move = picking.move_ids.filtered(
            lambda m: m.product_id.id == self.comp_sub.id
            and m.state not in ("done", "cancel")
        )[:1]
        self.assertTrue(
            move,
            "RES %s carries no open move for the component" % picking.name,
        )
        extra_in_move_uom = self.comp_sub.uom_id._compute_quantity(
            1.0, move.product_uom, rounding_method="HALF-UP"
        )
        move.quantity = move.product_uom_qty + extra_in_move_uom
        result = picking.button_validate()
        self.assertIsInstance(
            result,
            dict,
            "RES %s validated instead of opening the over-supply wizard"
            % picking.name,
        )
        self.assertEqual(
            result.get("res_model"), "matiamobility.res.oversupply.wizard"
        )
        wiz = self.env["matiamobility.res.oversupply.wizard"].browse(
            result["res_id"]
        )
        wiz_line = wiz.line_ids.filtered(
            lambda wl: not wl.is_allowance
            and wl.po_line_id.id == line.id
        )[:1]
        self.assertTrue(
            wiz_line,
            "wizard %s holds no growth line for the PO line" % wiz.id,
        )
        self.assertAlmostEqual(wiz_line.delta_qty, 1.0, places=2)
        self.assertAlmostEqual(
            wiz_line.amount_delta, 1.0 * ESTIMATE, places=2
        )
        self.assertAlmostEqual(
            wiz_line.amount_delta,
            wiz_line.delta_qty * line.price_unit,
            places=2,
        )
        self.assertEqual(line.price_unit, ESTIMATE)

    def test_11_confirmed_move_carries_source_price(self):
        """Confirmed source, new target line: estimate carries over."""
        source = self._make_po(self.prod_plain, 2.0, ESTIMATE)
        source.button_confirm()
        other = self.env["product.product"].create(
            {"name": "TEST PP03 Other 4", "is_storable": True}
        )
        target = self._make_po(other, 1.0, 10.0, vendor=self.vendor_b)
        target.button_confirm()
        source.order_line[:1].action_move_to_other_po(target, price_unit=0.0)
        moved = target.order_line.filtered(
            lambda line: not line.display_type
            and line.product_id.id == self.prod_plain.id
        )[:1]
        self.assertTrue(moved, "target PO gained no line for the product")
        self.assertEqual(moved.price_unit, ESTIMATE)
        self.assertEqual(moved.product_qty, 2.0)
        self.assertEqual(source.order_line[:1].product_qty, 0.0)

    def test_12_confirmed_move_keeps_existing_target_price(self):
        """Confirmed source, existing target line: target price survives."""
        source = self._make_po(self.prod_plain, 2.0, ESTIMATE)
        source.button_confirm()
        target = self._make_po(self.prod_plain, 1.0, 10.0, vendor=self.vendor_b)
        target.button_confirm()
        source.order_line[:1].action_move_to_other_po(target, price_unit=0.0)
        grown = target.order_line.filtered(
            lambda line: not line.display_type
            and line.product_id.id == self.prod_plain.id
        )[:1]
        self.assertTrue(grown, "target PO lost its line")
        self.assertEqual(grown.product_qty, 3.0)
        self.assertEqual(grown.price_unit, 10.0)
