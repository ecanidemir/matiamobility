"""Fill the destination receipt of an intercompany delivery.

The sale order is the source document in both directions: confirming it
creates the draft purchase order of the other company. Odoo 19 has no
glue module for stock, so nothing carries the shipped quantities or
lot/serial numbers to the receipt of the buying company. This module
does exactly that, and nothing else: the receipt is left open so the
buying company validates it by hand, and only after the delivery is done.
"""

import logging

from odoo import fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class StockPicking(models.Model):
    """Pair an intercompany delivery with the receipt of the other company."""

    _inherit = "stock.picking"

    # No check_company on purpose: the counterpart transfer always belongs to
    # the other company, so a company check would reject the link itself.
    intercompany_picking_id = fields.Many2one(
        comodel_name="stock.picking",
        string="Intercompany Transfer",
        copy=False,
        index=True,
        help="Transfer of the other company that this transfer is paired with.",
    )

    def _is_intercompany_delivery(self):
        """Return whether this transfer ships goods to another company.

        A transfer is an intercompany delivery when it leaves towards a customer
        or transit location and its sale order is linked to a purchase order
        of another company, in either direction (legacy PO -> SO through
        ``auto_purchase_order_id``, or SO -> PO through
        ``x_intercompany_purchase_id``).
        """
        self.ensure_one()
        sale = self.sale_id.sudo()
        return bool(
            not self.return_id
            and self.location_dest_id.usage in ("customer", "transit")
            and (sale.auto_purchase_order_id or sale.x_intercompany_purchase_id)
        )

    def _is_intercompany_receipt(self):
        """Return whether this transfer receives goods from another company.

        A transfer is an intercompany receipt when it comes in from a vendor
        or transit location and its purchase order was created from a sale
        order of another company (or, for legacy transfers, generated one).
        """
        self.ensure_one()
        if self.return_id or self.picking_type_id.code != "incoming":
            return False
        purchase = self.purchase_id.sudo()
        if not purchase:
            return False
        if purchase.x_intercompany_sale_id:
            return True
        return bool(purchase.intercompany_sale_order_id or purchase.x_intercompany_sale_ids)

    def _get_intercompany_delivery(self):
        """Return the linked delivery of this receipt, done or not.

        @return: the outgoing transfer of the linked sale order, or empty.
        """
        self.ensure_one()
        purchase = self.purchase_id.sudo()
        sale = purchase.x_intercompany_sale_id or purchase.intercompany_sale_order_id
        if not sale:
            legacy = purchase.x_intercompany_sale_ids[:1].sudo()
            sale = legacy or sale
        if not sale:
            return self.env["stock.picking"]
        deliveries = sale.picking_ids.filtered(
            lambda picking: not picking.return_id
            and picking.picking_type_id.code == "outgoing"
            and picking.state not in ("cancel",)
        )
        return deliveries

    def _action_done(self):
        """Validate the transfers, then fill the paired receipts.

        An intercompany receipt cannot be validated before its delivery is
        done: the shipped lots are only known once the seller validates.
        """
        receipts = self.filtered(
            lambda picking: picking.state not in ("done", "cancel")
            and picking._is_intercompany_receipt()
        )
        for receipt in receipts:
            receipt._check_intercompany_delivery_done()
        res = super()._action_done()
        deliveries = self.filtered(
            lambda picking: picking.state == "done"
            and picking._is_intercompany_delivery()
        )
        for delivery in deliveries:
            delivery._sync_intercompany_receipt()
        done_receipts = self.filtered(
            lambda picking: picking.state == "done"
            and picking._is_intercompany_receipt()
        )
        for receipt in done_receipts:
            receipt._stamp_intercompany_sale_delivery_date()
        return res

    def _stamp_intercompany_sale_delivery_date(self):
        """Stamp the linked sale order once this receipt completes its purchase.

        A failure here must never roll back the receipt validation, so
        the work runs in a savepoint and is only logged.
        """
        self.ensure_one()
        try:
            with self.env.cr.savepoint():
                purchase = self.purchase_id.sudo()
                if purchase:
                    purchase._stamp_intercompany_sale_delivery_date()
        except Exception:  # noqa: BLE001 - logged, never raised
            _logger.warning(
                "Intercompany sale delivery date stamp failed for receipt %s",
                self.name,
                exc_info=True,
            )

    def _check_intercompany_delivery_done(self):
        """Block receipt validation while the linked delivery is open.

        At least one linked delivery must be done; otherwise the receipt
        has no shipped lots to receive yet.
        """
        self.ensure_one()
        deliveries = self._get_intercompany_delivery()
        if not deliveries:
            return
        if not deliveries.filtered(lambda picking: picking.state == "done"):
            raise UserError(
                self.env._(
                    "Validate the delivery %(delivery)s first; the receipt "
                    "%(receipt)s cannot be validated before the goods are shipped.",
                    delivery=", ".join(deliveries.mapped("name")),
                    receipt=self.name,
                )
            )

    def _sync_intercompany_receipt(self):
        """Copy the shipped quantities and lots to the destination receipt.

        A problem here must never roll back the delivery, so the work runs in a
        savepoint and is reported with an activity instead of an error.
        """
        self.ensure_one()
        try:
            with self.env.cr.savepoint():
                self._do_sync_intercompany_receipt()
        except Exception as error:  # noqa: BLE001 - reported, never raised
            _logger.exception("Intercompany receipt sync failed for %s", self.name)
            try:
                self._notify_intercompany_sync_failure(error)
            except Exception:  # noqa: BLE001 - never break the delivery
                _logger.exception(
                    "Intercompany sync notification failed for %s", self.name
                )

    def _get_intercompany_purchase(self):
        """Return the purchase order behind this delivery, either direction.

        Legacy PO -> SO transfers link through ``auto_purchase_order_id``;
        SO -> PO transfers use ``x_intercompany_purchase_id``.

        @return: the purchase order of the other company, or an empty recordset.
        """
        self.ensure_one()
        sale = self.sale_id.sudo()
        return sale.x_intercompany_purchase_id or sale.auto_purchase_order_id

    def _do_sync_intercompany_receipt(self):
        """Fill the open receipt of the purchase order behind this delivery."""
        self.ensure_one()
        if (
            self.intercompany_picking_id
            and self.intercompany_picking_id.state not in ("done", "cancel")
        ):
            # This delivery already filled that receipt; running twice would
            # double the received quantities.
            return
        purchase = self._get_intercompany_purchase()
        if not purchase:
            return
        dest_picking = purchase.sudo()._get_intercompany_open_receipt()
        if not dest_picking:
            if purchase.state != "purchase":
                # The purchase is still a draft: its receipt will appear on
                # confirmation and the confirm hook pulls this delivery in.
                # Staying silent keeps the chatter free of noise.
                _logger.info(
                    "Intercompany sync waits for %s: purchase order %s is "
                    "still %s, no receipt yet.",
                    self.name,
                    purchase.name,
                    purchase.state,
                )
                return
            raise UserError(
                self.env._(
                    "No open receipt found on purchase order %(po)s for "
                    "delivery %(delivery)s.",
                    po=purchase.name,
                    delivery=self.name,
                )
            )
        self._fill_intercompany_receipt(dest_picking.sudo(), purchase)

    def _fill_intercompany_receipt(self, dest_picking, purchase):
        """Copy this done delivery into the given receipt.

        A problem here must never roll back the delivery, so callers run
        this in a savepoint and report failures with an activity instead of
        an error.

        @param dest_picking: the open receipt to fill (sudoed).
        @param purchase: the purchase order owning the receipt.
        """
        self.ensure_one()
        # Lock the receipt row: two deliveries validated at the same time must
        # not both fill it.
        self.env.cr.execute(
            "SELECT id FROM stock_picking WHERE id = %s FOR UPDATE",
            (dest_picking.id,),
        )
        dest_picking.invalidate_recordset(["intercompany_picking_id"])
        if dest_picking.intercompany_picking_id:
            if dest_picking.intercompany_picking_id == self:
                # Already filled by this delivery; running again must not
                # double the received quantities.
                return
            if dest_picking.intercompany_picking_id not in self._backorder_chain():
                raise UserError(
                    self.env._(
                        "Receipt %(receipt)s is already paired with delivery "
                        "%(other)s; this delivery was not copied.",
                        receipt=dest_picking.name,
                        other=dest_picking.intercompany_picking_id.name,
                    )
                )
            # Same backorder chain (a partial delivery and its backorders):
            # keep the original pairing and keep filling the same receipt.
        else:
            dest_picking.intercompany_picking_id = self
        self.sudo().intercompany_picking_id = dest_picking
        errors = []
        synced = 0
        for move in self.move_ids.filtered(lambda move: move.state != "cancel"):
            try:
                with self.env.cr.savepoint():
                    if self._sync_intercompany_move(move, dest_picking):
                        synced += 1
            except Exception as move_error:  # noqa: BLE001 - collected below
                _logger.warning(
                    "Intercompany receipt sync failed for %s (%s): %s",
                    dest_picking.name,
                    move.product_id.display_name,
                    move_error,
                )
                errors.append(
                    "%s: %s" % (move.product_id.display_name, move_error)
                )
        if errors:
            if synced == 0:
                raise UserError(
                    self.env._(
                        "Some receipt lines could not be filled: %(errors)s.",
                        errors="; ".join(errors),
                    )
                )
            _logger.warning(
                "Intercompany receipt %s partially filled from delivery %s: "
                "%s line(s) synced, %s failed: %s.",
                dest_picking.name,
                self.name,
                synced,
                len(errors),
                "; ".join(errors),
            )
            self._notify_intercompany_sync_failure(
                UserError(
                    self.env._(
                        "Some receipt lines could not be filled: %(errors)s.",
                        errors="; ".join(errors),
                    )
                )
            )
            return
        self._clear_intercompany_sync_warnings(dest_picking, purchase)

    def _pull_intercompany_from_done_deliveries(self):
        """Fill this open receipt from already validated deliveries.

        Covers the reverse order of operations: the seller validates the
        delivery before the buyer confirms the purchase order, so no receipt
        exists yet when the delivery sync runs. Called when the receipt
        appears (purchase confirm) and from the upgrade migration for
        receipts stuck the same way. Deliveries already paired elsewhere
        are skipped; failures are reported with an activity on the receipt.

        @return: None.
        """
        self.ensure_one()
        if self.intercompany_picking_id:
            return
        self = self.sudo()
        purchase = self.purchase_id
        if not purchase:
            moves_purchase = self.move_ids.purchase_line_id.order_id[:1]
            purchase = moves_purchase or purchase
        if not purchase:
            return
        sale = (
            purchase.x_intercompany_sale_id
            or purchase.intercompany_sale_order_id
            or purchase.x_intercompany_sale_ids[:1]
        )
        if not sale:
            return
        deliveries = (
            sale.picking_ids.filtered(
                lambda picking: picking.state == "done"
                and not picking.return_id
                and picking.picking_type_id.code == "outgoing"
            ).sorted("id")
        )
        for delivery in deliveries.sudo():
            if (
                delivery.intercompany_picking_id
                and delivery.intercompany_picking_id != self
            ):
                continue
            try:
                with self.env.cr.savepoint():
                    delivery._fill_intercompany_receipt(self, purchase)
            except Exception as error:  # noqa: BLE001 - reported, never raised
                _logger.warning(
                    "Intercompany receipt pull failed for %s from %s: %s",
                    self.name,
                    delivery.name,
                    error,
                )
                delivery._notify_intercompany_sync_failure(error)
        if self.intercompany_picking_id:
            self._clear_delivery_side_warnings(purchase)

    def _clear_delivery_side_warnings(self, purchase):
        """Mark delivery-side sync-failure warnings as done after a pull.

        When the delivery was validated first, the failure activity landed
        on the delivery itself; a later successful pull must clear it too.

        @param purchase: the purchase order owning this receipt.
        @return: None.
        """
        self.ensure_one()
        warning = self.env.ref("mail.mail_activity_data_warning")
        stale = (
            self.env["mail.activity"]
            .sudo()
            .search(
                [
                    ("activity_type_id", "=", warning.id),
                    ("note", "ilike", "could not be filled from delivery"),
                    ("res_model", "=", "stock.picking"),
                    ("res_id", "in", (self._get_intercompany_delivery() | self).ids),
                ]
            )
        )
        if stale:
            stale.action_feedback()

    def _backorder_chain(self):
        """Return this transfer and the backorders it was created from.

        Partial deliveries and their backorders belong to one chain and
        share the same destination receipt.
        """
        self.ensure_one()
        chain = self
        node = self.backorder_id
        while node:
            chain |= node
            node = node.backorder_id
        return chain

    def _sync_intercompany_move(self, move, dest_picking):
        """Copy one delivered move to the matching receipt move.

        Return True when at least one receipt line was written, False when
        the move was skipped (no counterpart line or nothing shipped). The
        caller counts True results so a partial sync keeps its successes
        instead of rolling everything back.
        """
        self.ensure_one()
        purchase_line = self._get_intercompany_purchase_line(move, dest_picking)
        if not purchase_line:
            _logger.info(
                "Intercompany sync skips %s: its sale line has no purchase "
                "counterpart (added or edited by hand after the sale order "
                "was created).",
                move.product_id.display_name,
            )
            return False
        dest_move = purchase_line.move_ids.filtered(
            lambda candidate: candidate.picking_id == dest_picking
            and candidate.state not in ("done", "cancel")
        )[:1]
        if not dest_move:
            raise UserError(
                self.env._(
                    "No open receipt line found on purchase order %(po)s for "
                    "product %(product)s.",
                    po=dest_picking.purchase_id.name,
                    product=move.product_id.display_name,
                )
            )
        source_lines = move.move_line_ids.filtered(lambda line: line.quantity > 0)
        if not source_lines:
            return False
        dest_move = dest_move.sudo()
        free_lines = dest_move.move_line_ids
        for source_line in source_lines:
            values = {"quantity": source_line.quantity, "picked": True}
            # Identity follows the DESTINATION lot (name-based reuse may
            # return a different id than the shipped lot): compare what
            # the receipt will actually hold, not the seller's record.
            dest_lot_id = False
            if source_line.lot_id:
                dest_lot_id = self._intercompany_dest_lot(
                    source_line, dest_move
                ).id
                values["lot_id"] = dest_lot_id
            dest_line = self._pick_intercompany_dest_line(
                free_lines, dest_lot_id
            )
            if dest_line:
                if (
                    dest_line.lot_id
                    and dest_lot_id
                    and dest_line.lot_id.id != dest_lot_id
                ):
                    raise UserError(
                        self.env._(
                            "Receipt line for product %(product)s already "
                            "holds lot %(lot)s; shipped lot %(shipped)s was "
                            "not copied. Fix the receipt line by hand.",
                            product=move.product_id.display_name,
                            lot=dest_line.lot_id.name,
                            shipped=source_line.lot_id.name,
                        )
                    )
                free_lines -= dest_line
                dest_line.write(values)
            else:
                self.env["stock.move.line"].sudo().create(
                    dict(dest_move._prepare_move_line_vals(quantity=0), **values)
                )
        return True

    def _get_intercompany_purchase_line(self, move, dest_picking):
        """Return the purchase line matching a delivered move.

        Legacy PO -> SO transfers link lines through
        ``auto_purchase_line_id``. SO -> PO transfers match the exact
        counterpart through ``x_intercompany_sale_line_id`` (same product
        on several lines stays distinct), falling back to a product match
        for lines created before that link existed.

        @param move: the delivered stock move.
        @param dest_picking: the receipt to search in.
        @return: the matching purchase order line, or an empty recordset.
        """
        self.ensure_one()
        sale_line = move.sale_line_id.sudo()
        if sale_line:
            purchase_line = sale_line.auto_purchase_line_id.sudo()
            if purchase_line:
                return purchase_line
            purchase = dest_picking.purchase_id.sudo()
            if not purchase:
                purchase = dest_picking.move_ids.purchase_line_id.order_id[:1].sudo()
            if purchase:
                linked = purchase.order_line.filtered(
                    lambda line: line.x_intercompany_sale_line_id.id == sale_line.id
                )[:1]
                if linked:
                    return linked
                return purchase.order_line.filtered(
                    lambda line: line.product_id == move.product_id
                )[:1]
        return self.env["purchase.order.line"]

    def _pick_intercompany_dest_line(self, free_lines, dest_lot_id=False):
        """Return the receipt line that should receive the shipped quantity.

        Purchase receipts come prefilled with the demanded quantity, so a line
        carrying a quantity is only protected when a user already marked it as
        picked. Any other line is reused: the destination lot (already
        name-resolved to the buyer's scope) first, then the first
        untouched line. Reusing instead of creating keeps the received quantity
        from being counted twice. A line holding a different lot is never
        reused; the caller reports it instead of overwriting user work.

        @param dest_lot_id: resolved receipt lot id (buyer scope), if any.
        """
        if dest_lot_id:
            same_lot = free_lines.filtered(
                lambda line: line.lot_id.id == dest_lot_id
                and not line.picked
            )[:1]
            if same_lot:
                return same_lot
        return free_lines.filtered(lambda line: not line.picked)[:1]

    def _intercompany_dest_lot(self, source_line, dest_move):
        """Return the receipt lot for a shipped line, reusing before sharing.

        If the buyer already has a lot with the same name for the same product
        (shared, or owned by the buyer company), it is reused so no duplicate
        lot is created. Otherwise the shipped lot is shared across companies:
        the share is posted once on the receipt, so the widened visibility
        is explicit instead of silent.
        """
        lot = source_line.lot_id.sudo()
        if not lot.company_id:
            return lot
        existing = (
            self.env["stock.lot"]
            .sudo()
            .search(
                [
                    ("name", "=", lot.name),
                    ("product_id", "=", source_line.product_id.id),
                    "|",
                    ("company_id", "=", False),
                    ("company_id", "=", dest_move.company_id.id),
                ],
                limit=1,
            )
        )
        if existing:
            return existing
        owner = lot.company_id.display_name or ""
        lot.company_id = False
        dest_move.picking_id.message_post(
            body=self.env._(
                "Lot %(lot)s of %(product)s was shared across companies "
                "for this receipt (was owned by %(company)s)."
            )
            % {
                "lot": lot.name,
                "product": source_line.product_id.display_name,
                "company": owner,
            }
        )
        return lot

    def _clear_intercompany_sync_warnings(self, dest_picking, purchase):
        """Mark stale sync-failure warnings as done after a successful sync."""
        warning = self.env.ref("mail.mail_activity_data_warning")
        activities = (
            self.env["mail.activity"]
            .sudo()
            .search(
                [
                    ("activity_type_id", "=", warning.id),
                    ("note", "ilike", "could not be filled from delivery"),
                    "|",
                    "&",
                    ("res_model", "=", "stock.picking"),
                    ("res_id", "=", dest_picking.id),
                    "&",
                    ("res_model", "=", "purchase.order"),
                    ("res_id", "=", purchase.id),
                ]
            )
        )
        if activities:
            activities.action_feedback()

    def _notify_intercompany_sync_failure(self, error):
        """Schedule an activity so a human can complete the receipt."""
        self.ensure_one()
        sale = self.sale_id.sudo()
        purchase = sale.x_intercompany_purchase_id or sale.auto_purchase_order_id
        target = purchase or self
        user = (
            self.company_id.intercompany_sync_notify_user_id or sale.user_id
        )
        if purchase:
            dest_picking = purchase.sudo()._get_intercompany_open_receipt()
            if dest_picking:
                # The work is on the buying side, so notify someone who can
                # actually open that receipt.
                target = dest_picking
            user = (
                purchase.company_id.intercompany_sync_notify_user_id
                or purchase.company_id.intercompany_sale_user_id
                or user
            )
        note = self.env._(
            "The intercompany receipt could not be filled from delivery "
            "%(delivery)s (purchase order %(po)s): %(error)s",
            delivery=self.name,
            po=purchase.name if purchase else "",
            error=str(error),
        )
        target.sudo().activity_schedule(
            "mail.mail_activity_data_warning",
            fields.Date.context_today(self),
            note=note,
            user_id=(user or self.env.user).id,
        )
