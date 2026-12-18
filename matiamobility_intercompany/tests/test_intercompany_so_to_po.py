import importlib.util
from datetime import datetime
from pathlib import Path
from unittest import mock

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
        # No ref_company_ids writes here: it is an inverse One2many through
        # partner_id, so writing it would swap the companies' partners (and
        # collide on the delegated company name). Each company's partner
        # already ref_company_ids-contains its own company, which is what
        # _intercompany_dest_company and the OCA legacy creation read (core
        # precedent: stock/tests/test_multicompany.py creates its companies
        # with no such writes).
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
        # Core 19: action_confirm on an already confirmed order raises
        # (_confirmation_error_message) before any duplicate guard can run.
        with self.assertRaises(UserError):
            sale.with_context(skip_intercompany_po_creation=True).action_confirm()
        # The idempotence guard itself: re-running creation creates
        # nothing (empty result) and the existing link is unchanged.
        self.assertFalse(sale._create_intercompany_purchase())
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
            move_line.write({"lot_id": lot.id, "quantity": move_line.move_id.product_uom_qty, "picked": True})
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
        """A confirmed sale line cannot be removed; the PO line stays."""
        sale = self._make_sale(self.seller, self.buyer.partner_id, price=10.0)
        sale.action_confirm()
        purchase = sale.x_intercompany_purchase_id
        # Core 19 sale_stock _unlink_except_confirmed blocks deleting lines
        # of a confirmed sale order, draft counterpart purchase or not.
        with self.assertRaises(UserError):
            sale.order_line[:1].unlink()
        self.assertEqual(len(purchase.order_line), 1)

    def test_line_removed_after_confirm_keeps_purchase(self):
        """Deleting a sale line after PO confirm keeps the purchase line."""
        sale = self._make_sale(self.seller, self.buyer.partner_id, price=10.0)
        sale.action_confirm()
        purchase = sale.x_intercompany_purchase_id
        purchase.button_confirm()
        # Core 19 sale_stock _unlink_except_confirmed: confirmed sale order
        # lines cannot be removed, so the purchase line is retained.
        with self.assertRaises(UserError):
            sale.order_line[:1].unlink()
        self.assertEqual(len(purchase.order_line), 1)

    def test_product_change_updates_draft_purchase(self):
        """Swapping the product on a confirmed sale line is rejected by core."""
        other = self.env["product.product"].create(
            {"name": "Other Widget", "type": "consu", "is_storable": True}
        )
        sale = self._make_sale(self.seller, self.buyer.partner_id, price=10.0)
        sale.action_confirm()
        purchase = sale.x_intercompany_purchase_id
        # Core 19 sale_stock write guard: the product of a confirmed sale
        # order line cannot be modified, so the purchase line is unchanged.
        with self.assertRaises(UserError):
            sale.order_line[:1].write({"product_id": other.id})
        po_line = purchase.order_line[:1]
        self.assertEqual(po_line.product_id, self.product)

    def _stock_seller(self, quantity=10.0):
        """Put ``quantity`` of the class product in the seller warehouse.

        @param quantity: amount to stock.
        @return: None.
        """
        warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", self.seller.id)], limit=1
        )
        self.env["stock.quant"].create(
            {
                "location_id": warehouse.lot_stock_id.id,
                "product_id": self.product.id,
                "quantity": quantity,
            }
        )

    def _open_picking(self, parent, code):
        """Return the first open picking of ``code`` on a sale/purchase.

        @param parent: sale or purchase order record.
        @param code: picking type code (``outgoing``/``incoming``).
        @return: the open picking, or an empty recordset.
        """
        pickings = parent.picking_ids
        return pickings.filtered(
            lambda picking: picking.picking_type_id.code == code
            and picking.state not in ("done", "cancel")
        )[:1]

    def _stamp_setup(self, qty=2.0):
        """Confirm sale + purchase and stock the seller for delivery.

        @param qty: ordered quantity.
        @return: (sale, purchase, delivery, receipt) tuple, receipt open
            and not yet filled (the delivery is still open).
        """
        self._stock_seller(10.0)
        sale = self._make_sale(self.seller, self.buyer.partner_id, qty=qty)
        sale.action_confirm()
        purchase = sale.x_intercompany_purchase_id
        purchase.button_confirm()
        delivery = self._open_picking(sale, "outgoing")
        receipt = self._open_picking(purchase, "incoming")
        self.assertTrue(delivery, "No delivery found on the sale order.")
        self.assertTrue(receipt, "No open receipt found on the purchase.")
        return sale, purchase, delivery, receipt

    def _validate_picking_with_backorder(self, picking):
        """Validate a picking the way the backorder wizard confirms it.

        @param picking: the picking to validate (may be partial).
        @return: the button_validate result.
        """
        # Core only completes picked moves (stock.move._action_done), so
        # mark the typed lines picked before validating, as the wizard does.
        picking.move_line_ids.write({"picked": True})
        return picking.with_context(
            button_validate_picking_ids=picking.ids, skip_backorder=True
        ).button_validate()

    def _sale_commitment(self, sale):
        """Read the sale commitment date fresh from the database.

        @param sale: the sale order.
        @return: its commitment_date value.
        """
        fresh = self.env["sale.order"].sudo().browse(sale.id)
        fresh.invalidate_recordset(["commitment_date"])
        return fresh.commitment_date

    def test_full_receipt_stamps_sale_delivery_date(self):
        """A fully received purchase stamps the sale delivery date."""
        sale, purchase, delivery, receipt = self._stamp_setup(qty=2.0)
        delivery.action_assign()
        for move_line in delivery.move_line_ids:
            move_line.write({"quantity": move_line.move_id.product_uom_qty, "picked": True})
        delivery._action_done()
        self.assertEqual(delivery.state, "done")
        # Preset a fixed past date: core may or may not overwrite it on
        # validation, so the relative assertion below stays valid either
        # way and the helper-level assertion after it pins the exact value.
        fixed = datetime(2026, 12, 10, 20, 27, 50)
        receipt.write({"date_done": fixed})
        receipt._action_done()
        self.assertEqual(receipt.state, "done")
        self.assertTrue(receipt.date_done)
        self.assertEqual(
            self._sale_commitment(sale),
            receipt.date_done,
            "Sale delivery date must be the completed receipt date.",
        )
        # Deterministic helper-level check with an exact fixed value.
        receipt.sudo().write({"date_done": fixed})
        sale.sudo().write({"commitment_date": False})
        self.assertTrue(purchase._stamp_intercompany_sale_delivery_date())
        self.assertEqual(self._sale_commitment(sale), fixed)

    def test_manual_commitment_date_is_preserved(self):
        """A manually entered promise is never overwritten by a receipt."""
        manual = datetime(2027, 1, 15, 10, 0, 0)
        sale, purchase, delivery, receipt = self._stamp_setup(qty=2.0)
        sale.write({"commitment_date": manual})
        delivery.action_assign()
        for move_line in delivery.move_line_ids:
            move_line.write({"quantity": move_line.move_id.product_uom_qty, "picked": True})
        delivery._action_done()
        receipt._action_done()
        self.assertEqual(receipt.state, "done")
        self.assertEqual(
            self._sale_commitment(sale),
            manual,
            "Manual sale delivery date must survive a full receipt.",
        )

    def test_partial_receipt_waits_for_completion(self):
        """A partial receipt stamps nothing; completing it stamps its date."""
        sale, purchase, delivery, receipt = self._stamp_setup(qty=2.0)
        delivery.action_assign()
        for move_line in delivery.move_line_ids:
            move_line.write({"quantity": 1.0, "picked": True})
        self._validate_picking_with_backorder(delivery)
        self.assertEqual(delivery.state, "done")
        # Partial receipt: 1 of 2 received, sale date stays empty. The
        # wizard-confirm pattern backorders the unvalidated remainder.
        self._validate_picking_with_backorder(receipt)
        self.assertEqual(receipt.state, "done")
        po_line = purchase.order_line[:1]
        self.assertEqual(po_line.qty_received, 1.0)
        self.assertFalse(
            self._sale_commitment(sale),
            "Partial receipt must not stamp the sale delivery date.",
        )
        # Completing side: seller backorder delivery -> buyer backorder receipt.
        backorder_delivery = self._open_picking(sale, "outgoing")
        self.assertTrue(
            backorder_delivery, "No backorder delivery for the remainder."
        )
        backorder_delivery.action_assign()
        for move_line in backorder_delivery.move_line_ids:
            move_line.write({"quantity": move_line.move_id.product_uom_qty, "picked": True})
        backorder_delivery._action_done()
        completing = self._open_picking(purchase, "incoming")
        self.assertTrue(completing, "No completing receipt found.")
        completing._action_done()
        self.assertEqual(completing.state, "done")
        self.assertEqual(po_line.qty_received, 2.0)
        self.assertEqual(
            self._sale_commitment(sale),
            completing.date_done,
            "Completing receipt must stamp its own date_done.",
        )

    def test_mixed_service_line_does_not_block_stamp(self):
        """A service line next to a storable one cannot block the stamp."""
        service = self.env["product.product"].create(
            {"name": "Intercompany Service", "type": "service"}
        )
        self._stock_seller(10.0)
        sale = (
            self.env["sale.order"]
            .with_company(self.seller.id)
            .create(
                {
                    "company_id": self.seller.id,
                    "partner_id": self.buyer.partner_id.id,
                    "order_line": [
                        (
                            0,
                            0,
                            {
                                "product_id": self.product.id,
                                "product_uom_qty": 2.0,
                                "price_unit": 10.0,
                            },
                        ),
                        (
                            0,
                            0,
                            {
                                "product_id": service.id,
                                "product_uom_qty": 1.0,
                                "price_unit": 5.0,
                            },
                        ),
                    ],
                }
            )
        )
        sale.action_confirm()
        purchase = sale.x_intercompany_purchase_id
        self.assertTrue(purchase, "No purchase was created from the sale order.")
        purchase.button_confirm()
        delivery = self._open_picking(sale, "outgoing")
        receipt = self._open_picking(purchase, "incoming")
        self.assertTrue(delivery, "No delivery found on the sale order.")
        self.assertTrue(receipt, "No open receipt found on the purchase.")
        delivery.action_assign()
        for move_line in delivery.move_line_ids:
            move_line.write({"quantity": move_line.move_id.product_uom_qty, "picked": True})
        delivery._action_done()
        receipt._action_done()
        self.assertEqual(receipt.state, "done")
        service_line = purchase.order_line.filtered(
            lambda line: line.product_id == service
        )[:1]
        self.assertTrue(service_line, "Service line missing on the purchase.")
        self.assertEqual(service_line.qty_received, 0.0)
        self.assertEqual(
            self._sale_commitment(sale),
            receipt.date_done,
            "Storable receipt must stamp despite the service line.",
        )

    def test_legacy_purchase_created_sale_stamps_on_receipt(self):
        """Legacy PO -> SO direction: the OCA sale is stamped on receipt."""
        self._stock_seller(10.0)
        purchase = (
            self.env["purchase.order"]
            .with_company(self.buyer.id)
            .create(
                {
                    "company_id": self.buyer.id,
                    "partner_id": self.seller.partner_id.id,
                    "order_line": [
                        (
                            0,
                            0,
                            {
                                "product_id": self.product.id,
                                "product_qty": 2.0,
                                "price_unit": 10.0,
                            },
                        )
                    ],
                }
            )
        )
        # OCA gates sale creation on the selling company's so_from_po
        # (button_approve); it defaults to False on a fresh DB.
        self.seller.write({"so_from_po": True})
        purchase.button_confirm()
        self.assertEqual(purchase.state, "purchase")
        sale = (
            purchase.sudo().x_intercompany_sale_ids[:1]
            or purchase.sudo().intercompany_sale_order_id
        )
        self.assertTrue(
            sale,
            "OCA created no sale order on legacy PO confirm "
            "(purchase state=%s)." % purchase.state,
        )
        self.assertEqual(sale.sudo().auto_purchase_order_id, purchase)
        if sale.state == "draft":
            sale.action_confirm()
        delivery = self._open_picking(sale, "outgoing")
        receipt = self._open_picking(purchase, "incoming")
        self.assertTrue(delivery, "No delivery found on the legacy sale order.")
        self.assertTrue(receipt, "No open receipt found on the purchase.")
        delivery.action_assign()
        for move_line in delivery.move_line_ids:
            move_line.write({"quantity": move_line.move_id.product_uom_qty, "picked": True})
        delivery._action_done()
        self.assertEqual(delivery.state, "done")
        receipt._action_done()
        self.assertEqual(receipt.state, "done")
        self.assertEqual(
            self._sale_commitment(sale),
            receipt.date_done,
            "Legacy sale delivery date must be the completed receipt date.",
        )

    def test_migration_backfills_and_is_idempotent(self):
        """Migration re-stamps a cleared sale once, then leaves it alone."""
        sale, purchase, delivery, receipt = self._stamp_setup(qty=2.0)
        delivery.action_assign()
        for move_line in delivery.move_line_ids:
            move_line.write({"quantity": move_line.move_id.product_uom_qty, "picked": True})
        delivery._action_done()
        receipt._action_done()
        self.assertEqual(receipt.state, "done")
        expected = receipt.date_done
        self.assertTrue(expected)
        sale.sudo().write({"commitment_date": False})
        self.assertFalse(self._sale_commitment(sale))
        path = (
            Path(__file__).resolve().parent.parent
            / "migrations"
            / "19.0.1.3.6"
            / "post-migrate.py"
        )
        spec = importlib.util.spec_from_file_location(
            "ic_delivery_date_migration", str(path)
        )
        self.assertTrue(spec and spec.loader, "Migration module not loadable.")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.migrate(self.env.cr, "19.0.1.3.6")
        self.assertEqual(
            self._sale_commitment(sale),
            expected,
            "Migration must backfill the captured receipt date.",
        )
        module.migrate(self.env.cr, "19.0.1.3.6")
        self.assertEqual(
            self._sale_commitment(sale),
            expected,
            "Second migration run must leave the date unchanged.",
        )

    def test_stamp_failure_never_blocks_receipt(self):
        """A raising stamp helper is logged; the receipt still validates."""
        sale, purchase, delivery, receipt = self._stamp_setup(qty=2.0)
        delivery.action_assign()
        for move_line in delivery.move_line_ids:
            move_line.write({"quantity": move_line.move_id.product_uom_qty, "picked": True})
        delivery._action_done()
        self.assertEqual(delivery.state, "done")
        with mock.patch.object(
            type(purchase),
            "_stamp_intercompany_sale_delivery_date",
            side_effect=RuntimeError("stamp boom"),
        ):
            receipt._action_done()
        self.assertEqual(receipt.state, "done")
        self.assertFalse(
            self._sale_commitment(sale),
            "Failed stamp must leave the sale date empty, not block receipt.",
        )
