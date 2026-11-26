from odoo.exceptions import UserError
from odoo.tests import TransactionCase


class TestIntercompanySoToPo(TransactionCase):
    """Sale order confirm creates the draft purchase of the other company."""

    @classmethod
    def setUpClass(cls):
        """Create two companies with partner links and a storable product.

        @return: None. Class fixtures are shared by every test method.
        """
        super().setUpClass()
        cls.seller = cls.env.company
        cls.buyer = cls.env["res.company"].create({"name": "Intercompany Buyer"})
        cls.env.user.company_ids |= cls.buyer
        cls.seller.partner_id.ref_company_ids |= cls.buyer
        cls.buyer.partner_id.ref_company_ids |= cls.seller
        cls.product = cls.env["product.product"].create(
            {
                "name": "Intercompany Widget",
                "type": "consu",
                "is_storable": True,
            }
        )

    def _make_sale(self, company, customer_partner, price=10.0, qty=2.0):
        """Create a draft sale order in one company for the other.

        @param company: company the sale order belongs to.
        @param customer_partner: customer (partner of the other company).
        @param price: unit price carried to the purchase as-is.
        @param qty: ordered quantity.
        @return: the draft sale order.
        """
        return (
            self.env["sale.order"]
            .with_company(company.id)
            .create(
                {
                    "company_id": company.id,
                    "partner_id": customer_partner.id,
                    "order_line": [
                        (
                            0,
                            0,
                            {
                                "product_id": self.product.id,
                                "product_uom_qty": qty,
                                "price_unit": price,
                            },
                        )
                    ],
                }
            )
        )

    def test_confirm_creates_draft_purchase_with_same_price(self):
        """Confirming a sale opens a draft purchase with the same price."""
        sale = self._make_sale(self.seller, self.buyer.partner_id, price=42.5, qty=3.0)
        sale.action_confirm()
        purchase = sale.x_intercompany_purchase_id
        self.assertTrue(purchase, "No purchase was created from the sale order.")
        self.assertEqual(purchase.company_id, self.buyer)
        self.assertEqual(purchase.state, "draft", "Purchase must stay in draft.")
        self.assertEqual(purchase.currency_id, sale.currency_id)
        self.assertEqual(purchase.x_intercompany_sale_id, sale)
        self.assertTrue(sale.x_intercompany_transfer)
        self.assertTrue(purchase.x_intercompany_transfer)
        self.assertEqual(len(purchase.order_line), 1)
        line = purchase.order_line[:1]
        self.assertEqual(line.product_id, self.product)
        self.assertEqual(line.product_qty, 3.0)
        self.assertEqual(line.price_unit, 42.5)

    def test_no_purchase_for_regular_customer(self):
        """A sale to a plain contact creates no intercompany purchase."""
        outsider = self.env["res.partner"].create({"name": "Regular Customer"})
        sale = self._make_sale(self.seller, outsider)
        sale.action_confirm()
        self.assertFalse(sale.x_intercompany_purchase_id)
        self.assertFalse(sale.x_intercompany_transfer)

    def test_no_duplicate_on_second_confirm(self):
        """Confirming twice (or reconfirming) creates only one purchase."""
        sale = self._make_sale(self.seller, self.buyer.partner_id)
        sale.action_confirm()
        first = sale.x_intercompany_purchase_id
        sale.with_context(skip_intercompany_po_creation=True).action_confirm()
        self.assertEqual(sale.x_intercompany_purchase_id, first)
        count = self.env["purchase.order"].search_count(
            [("x_intercompany_sale_id", "=", sale.id)]
        )
        self.assertEqual(count, 1, "Second purchase was created for the same sale.")

    def test_receipt_blocked_before_delivery_done(self):
        """The receipt cannot be validated before the delivery is done."""
        sale = self._make_sale(self.seller, self.buyer.partner_id)
        sale.action_confirm()
        purchase = sale.x_intercompany_purchase_id
        purchase.button_confirm()
        receipt = purchase.picking_ids.filtered(
            lambda picking: picking.picking_type_id.code == "incoming"
            and picking.state not in ("done", "cancel")
        )[:1]
        self.assertTrue(receipt, "No open receipt found on the purchase.")
        with self.assertRaises(UserError):
            receipt._action_done()
        self.assertNotEqual(receipt.state, "done")

    def test_price_sync_updates_draft_purchase(self):
        """A sale price edit reaches the draft purchase automatically."""
        sale = self._make_sale(self.seller, self.buyer.partner_id, price=10.0)
        sale.action_confirm()
        purchase = sale.x_intercompany_purchase_id
        self.assertEqual(purchase.state, "draft")
        sale.order_line[:1].write({"price_unit": 25.0, "discount": 5.0})
        po_line = purchase.order_line.filtered(
            lambda line: line.x_intercompany_sale_line_id.id == sale.order_line[:1].id
        )[:1]
        self.assertTrue(po_line, "No purchase line is linked to the sale line.")
        self.assertEqual(po_line.price_unit, 25.0)
        self.assertEqual(po_line.discount, 5.0)

    def test_price_sync_skipped_after_purchase_confirm(self):
        """A confirmed purchase keeps its price; the seller is reminded."""
        sale = self._make_sale(self.seller, self.buyer.partner_id, price=10.0)
        sale.action_confirm()
        purchase = sale.x_intercompany_purchase_id
        purchase.button_confirm()
        sale.order_line[:1].write({"price_unit": 99.0})
        po_line = purchase.order_line.filtered(
            lambda line: line.x_intercompany_sale_line_id.id == sale.order_line[:1].id
        )[:1]
        self.assertTrue(po_line, "No purchase line is linked to the sale line.")
        self.assertEqual(po_line.price_unit, 10.0)

    def test_out_first_then_po_confirm_fills_receipt(self):
        """A delivery validated before PO confirm still fills the receipt."""
        product = self.env["product.product"].create(
            {"name": "Lot Widget", "type": "consu", "is_storable": True, "tracking": "lot"}
        )
        lot = self.env["stock.lot"].create(
            {"name": "TEST-LOT-1", "product_id": product.id, "company_id": self.seller.id}
        )
        warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", self.seller.id)], limit=1
        )
        self.env["stock.quant"].create(
            {
                "location_id": warehouse.lot_stock_id.id,
                "product_id": product.id,
                "lot_id": lot.id,
                "quantity": 1.0,
            }
        )
        sale = (
            self.env["sale.order"]
            .with_company(self.seller.id)
            .create(
                {
                    "company_id": self.seller.id,
                    "partner_id": self.buyer.partner_id.id,
                    "order_line": [
                        (0, 0, {"product_id": product.id, "product_uom_qty": 1.0})
                    ],
                }
            )
        )
        sale.action_confirm()
        purchase = sale.x_intercompany_purchase_id
        delivery = sale.picking_ids.filtered(
            lambda picking: picking.picking_type_id.code == "outgoing"
        )[:1]
        self.assertTrue(delivery, "No delivery found on the sale order.")
        delivery.action_assign()
        for move_line in delivery.move_line_ids:
            move_line.write({"lot_id": lot.id, "quantity": move_line.product_uom_qty})
        delivery._action_done()
        self.assertEqual(delivery.state, "done")
        # No warning while the purchase is still a draft: the receipt
        # comes with confirmation and pulls this delivery in.
        draft_warnings = self.env["mail.activity"].search(
            [
                ("res_model", "=", "purchase.order"),
                ("res_id", "=", purchase.id),
                ("note", "ilike", "could not be filled from delivery"),
            ]
        )
        self.assertFalse(draft_warnings, "Draft purchase should stay silent.")
        # No receipt exists yet: the purchase is still a draft.
        purchase.button_confirm()
        receipt = purchase.picking_ids.filtered(
            lambda picking: picking.picking_type_id.code == "incoming"
            and picking.state not in ("done", "cancel")
        )[:1]
        self.assertTrue(receipt, "No open receipt found on the purchase.")
        filled = receipt.move_line_ids.filtered(lambda line: line.quantity > 0)
        self.assertTrue(filled, "Receipt lines were not filled from the delivery.")
        self.assertEqual(filled[0].lot_id.name, "TEST-LOT-1")
        self.assertEqual(receipt.intercompany_picking_id, delivery)

    def test_new_line_added_to_draft_purchase(self):
        """A line added after confirm lands on the draft purchase."""
        sale = self._make_sale(self.seller, self.buyer.partner_id, price=10.0)
        sale.action_confirm()
        purchase = sale.x_intercompany_purchase_id
        sale.write(
            {
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 5.0,
                            "price_unit": 7.0,
                        },
                    )
                ]
            }
        )
        new_sale_line = sale.order_line.filtered(
            lambda line: line.product_uom_qty == 5.0
        )[:1]
        self.assertTrue(new_sale_line, "New sale line was not created.")
        new_po_line = purchase.order_line.filtered(
            lambda line: line.x_intercompany_sale_line_id.id == new_sale_line.id
        )[:1]
        self.assertTrue(new_po_line, "New sale line did not reach the purchase.")
        self.assertEqual(new_po_line.product_qty, 5.0)
        self.assertEqual(new_po_line.price_unit, 7.0)

    def test_new_line_after_confirm_reminds_only(self):
        """A line added after PO confirm leaves the purchase untouched."""
        sale = self._make_sale(self.seller, self.buyer.partner_id, price=10.0)
        sale.action_confirm()
        purchase = sale.x_intercompany_purchase_id
        purchase.button_confirm()
        sale.write(
            {
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 5.0,
                            "price_unit": 7.0,
                        },
                    )
                ]
            }
        )
        self.assertEqual(len(purchase.order_line), 1)

    def test_quantity_sync_updates_draft_purchase(self):
        """A sale quantity edit reaches the draft purchase automatically."""
        sale = self._make_sale(self.seller, self.buyer.partner_id, price=10.0)
        sale.action_confirm()
        purchase = sale.x_intercompany_purchase_id
        sale.order_line[:1].write({"product_uom_qty": 9.0})
        po_line = purchase.order_line.filtered(
            lambda line: line.x_intercompany_sale_line_id.id == sale.order_line[:1].id
        )[:1]
        self.assertTrue(po_line, "No purchase line is linked to the sale line.")
        self.assertEqual(po_line.product_qty, 9.0)

    def test_line_removed_from_draft_purchase(self):
        """Deleting a sale line drops its purchase line while editable."""
        sale = self._make_sale(self.seller, self.buyer.partner_id, price=10.0)
        sale.action_confirm()
        purchase = sale.x_intercompany_purchase_id
        sale.order_line[:1].unlink()
        self.assertFalse(
            purchase.order_line,
            "Removed sale line still has a purchase line.",
        )

    def test_line_removed_after_confirm_keeps_purchase(self):
        """Deleting a sale line after PO confirm keeps the purchase line."""
        sale = self._make_sale(self.seller, self.buyer.partner_id, price=10.0)
        sale.action_confirm()
        purchase = sale.x_intercompany_purchase_id
        purchase.button_confirm()
        sale.order_line[:1].unlink()
        self.assertEqual(len(purchase.order_line), 1)

    def test_product_change_updates_draft_purchase(self):
        """Swapping the product on a sale line updates the draft purchase."""
        other = self.env["product.product"].create(
            {"name": "Other Widget", "type": "consu", "is_storable": True}
        )
        sale = self._make_sale(self.seller, self.buyer.partner_id, price=10.0)
        sale.action_confirm()
        purchase = sale.x_intercompany_purchase_id
        sale.order_line[:1].write({"product_id": other.id})
        po_line = purchase.order_line[:1]
        self.assertEqual(po_line.product_id, other)
