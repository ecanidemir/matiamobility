"""Remind the seller to update the purchase side after a manual sale edit.

The OCA bridge syncs purchase edits to the sale order, never the reverse: a
quantity, price, discount, or product change made directly on a linked sale
line (or a hand-added line on a linked order) leaves the counterpart purchase
order stale. These overrides post a single non-blocking chatter reminder on
the sale order naming the changed fields and linking the purchase order, so
the buyer can adjust the purchase side proportionally. Values, states, and
the OCA flow are untouched: only ``message_post`` runs, and a posting failure
is logged instead of raised. Edits arriving through the purchase-side sync
carry the ``SKIP_SO_REMINDER`` context flag (set by ``purchase_order_line``),
so an OCA-synced write never reminds the user to update the purchase order
it just came from.
"""

import logging

from odoo import api, models

_logger = logging.getLogger(__name__)

#: Sale line fields watched for manual edits on linked lines.
SO_REMINDER_FIELDS = ("product_uom_qty", "price_unit", "discount", "product_id")

#: Sale line fields carried to the editable counterpart purchase order.
#: ``product_uom_qty`` maps to the purchase ``product_qty``.
PO_PRICE_SYNC_FIELDS = ("price_unit", "discount", "product_uom_qty", "product_id")

#: Purchase states that still accept a synced price.
PO_EDITABLE_STATES = ("draft", "sent")

#: Context flag suppressing the reminder for purchase-side sync writes.
SKIP_SO_REMINDER = "skip_intercompany_so_reminder"


class SaleOrderLine(models.Model):
    """Deliver intercompany sales to the selling company's customer location.

    Also remind the seller to update the counterpart purchase order after a
    manual edit of a linked line (or a hand-added line on a linked order).
    """

    _inherit = "sale.order.line"

    def _get_location_final(self):
        """Return the delivery destination of this line.

        When the customer is another company of the same database, the
        customer's own stock location belongs to that other company and cannot
        be used by this delivery. The customer location of the selling company
        is used instead. A shipping address that differs from the customer is
        respected, because it is a real delivery address.
        """
        self.ensure_one()
        order = self.order_id
        seller_order = order.sudo()
        if not seller_order.auto_purchase_order_id:
            return super()._get_location_final()
        partner = seller_order.partner_id
        if seller_order.partner_shipping_id != partner:
            return super()._get_location_final()
        dest_company = partner.commercial_partner_id.ref_company_ids[:1]
        if dest_company and dest_company != seller_order.company_id:
            loc = partner.with_company(
                seller_order.company_id
            ).property_stock_customer
            if not loc:
                return super()._get_location_final()
            return self.env["stock.location"].browse(loc.id)
        return super()._get_location_final()

    @api.model_create_multi
    def create(self, vals_list):
        """Sync new lines with the counterpart purchase order.

        @param vals_list: values for the new sale lines.
        @return: the created lines.

        Lines created by the OCA bridge already carry
        ``auto_purchase_line_id`` and stay silent; only hand-added product
        lines on an order linked to a purchase order trigger one reminder
        per sale order. Lines on an SO -> PO sale order are added to the
        counterpart purchase while it is still editable, with a reminder
        once it is confirmed.
        """
        lines = super().create(vals_list)
        if self.env.context.get(SKIP_SO_REMINDER):
            return lines
        try:
            manual = lines.filtered(
                lambda line: not line.display_type
                and not line.auto_purchase_line_id
                and line.order_id.sudo().auto_purchase_order_id
            )
        except Exception:
            _logger.warning("Intercompany manual-line check failed", exc_info=True)
            return lines
        for order in manual.order_id:
            purchase = order.sudo().auto_purchase_order_id
            if not purchase:
                continue
            names = ", ".join(
                line.display_name
                for line in manual.filtered(lambda line: line.order_id == order)
            )
            self._post_intercompany_reminder(
                order,
                self.env._(
                    "You added the manual line %(line)s to this intercompany "
                    "sale order; remember to update the counterpart purchase "
                    "order %(po)s accordingly.",
                    line=names,
                    po=purchase._get_html_link(),
                ),
            )
        self._sync_created_lines_to_po(lines)
        return lines

    def write(self, vals):
        """Remind the seller after a manual edit of a linked line.

        @param vals: field values to write on the sale lines.
        @return: True when every write succeeded.

        One reminder per sale order names every watched field present in
        ``vals``; lines without a purchase counterpart stay silent, and
        purchase-side sync writes (``SKIP_SO_REMINDER`` context) never
        remind.

        Price, discount, quantity and product edits on an SO -> PO sale
        order are carried to the counterpart purchase order while it is
        still editable (draft/RFQ); once confirmed the purchase keeps its
        values and the reminder below is the only trace. The sync never
        breaks the sale write: failures are logged.
        """
        changed = [field for field in SO_REMINDER_FIELDS if field in vals]
        linked = (
            self.filtered(lambda line: line.auto_purchase_line_id)
            if changed and not self.env.context.get(SKIP_SO_REMINDER)
            else self.browse()
        )
        result = super().write(vals)
        if linked:
            labels = {
                "product_uom_qty": self.env._("Quantity"),
                "price_unit": self.env._("Unit Price"),
                "discount": self.env._("Discount"),
                "product_id": self.env._("Product"),
            }
            try:
                orders = linked.order_id
            except Exception:
                _logger.warning(
                    "Intercompany reminder order lookup failed", exc_info=True
                )
                return result
            for order in orders:
                purchase = order.sudo().auto_purchase_order_id
                if not purchase:
                    continue
                self._post_intercompany_reminder(
                    order,
                    self.env._(
                        "You changed %(fields)s on an intercompany sale line; "
                        "remember to update the counterpart purchase order "
                        "%(po)s accordingly.",
                        fields=", ".join(labels[field] for field in changed),
                        po=purchase._get_html_link(),
                    ),
                )
        self._sync_intercompany_po_price(vals)
        return result

    def _sync_intercompany_po_price(self, vals):
        """Carry a sale edit to the editable counterpart purchase.

        @param vals: the values just written on the sale lines.
        @return: None. Failures are logged and never break the sale write.

        ``price_unit``/``discount`` travel as-is, ``product_uom_qty`` maps
        to the purchase ``product_qty``, and ``product_id`` carries the new
        product with its description. All only while the purchase order is
        still editable (draft/RFQ): a confirmed purchase keeps its values
        and gets the manual reminder instead. The purchase write runs with
        ``SKIP_SO_REMINDER`` so it never loops back onto the sale order
        (our purchases skip the OCA price sync by design).
        """
        if self.env.context.get(SKIP_SO_REMINDER):
            return
        price_changed = [field for field in PO_PRICE_SYNC_FIELDS if field in vals]
        if not price_changed:
            return
        try:
            lines = self.filtered(
                lambda line: not line.display_type and line.product_id
            )
        except Exception:
            _logger.warning("Intercompany price sync pre-check failed", exc_info=True)
            return
        for line in lines:
            try:
                with self.env.cr.savepoint():
                    line._sync_single_po_price(price_changed)
            except Exception:  # noqa: BLE001 - logged, never raised
                _logger.warning(
                    "Intercompany price sync failed for %s", line.display_name,
                    exc_info=True,
                )

    def _sync_single_po_price(self, price_changed):
        """Sync one sale line's values to its purchase counterpart.

        @param price_changed: subset of ``PO_PRICE_SYNC_FIELDS`` just written.
        @return: None.
        """
        self.ensure_one()
        order = self.order_id.sudo()
        purchase = order.x_intercompany_purchase_id
        if not purchase:
            return
        purchase = purchase.sudo()
        if purchase.state not in PO_EDITABLE_STATES:
            self._post_intercompany_reminder(
                self.order_id,
                self.env._(
                    "You changed %(fields)s on an intercompany sale line; "
                    "remember to update the counterpart purchase order "
                    "%(po)s accordingly.",
                    fields=", ".join(
                        {
                            "price_unit": self.env._("Unit Price"),
                            "discount": self.env._("Discount"),
                            "product_uom_qty": self.env._("Quantity"),
                            "product_id": self.env._("Product"),
                        }[field]
                        for field in price_changed
                    ),
                    po=purchase._get_html_link(),
                ),
            )
            return
        if purchase.currency_id != order.currency_id:
            _logger.warning(
                "Intercompany price not synced for %s: SO currency %s vs "
                "PO currency %s; purchase values kept.",
                self.display_name,
                order.currency_id.name,
                purchase.currency_id.name,
            )
            return
        counterpart = purchase.order_line.filtered(
            lambda po_line: po_line.x_intercompany_sale_line_id.id == self.id
        )[:1]
        if not counterpart:
            _logger.warning(
                "Intercompany price sync skips %s: no purchase line is "
                "linked to this sale line.",
                self.display_name,
            )
            return
        sync_vals = {}
        for field in price_changed:
            if field == "product_uom_qty":
                sync_vals["product_qty"] = self.product_uom_qty
            elif field == "product_id":
                sync_vals["product_id"] = self.product_id.id
                sync_vals["name"] = self.name
                sync_vals["product_uom_id"] = self.product_uom_id.id
            else:
                sync_vals[field] = self[field]
        counterpart.with_context(**{SKIP_SO_REMINDER: True}).write(sync_vals)

    def unlink(self):
        """Mirror line removal on the editable counterpart purchase.

        @return: True when every deletion succeeded.

        Counterpart purchase lines disappear with their sale line while the
        purchase is still editable (draft/RFQ); once confirmed the purchase
        keeps its lines and the seller gets the manual reminder instead.
        The sync never breaks the sale deletion: failures are logged.
        """
        if self.env.context.get(SKIP_SO_REMINDER):
            return super().unlink()
        try:
            doomed = self._collect_intercompany_counterparts()
        except Exception:
            _logger.warning(
                "Intercompany unlink pre-check failed", exc_info=True
            )
            return super().unlink()
        res = super().unlink()
        for order, line_name, po_line in doomed:
            try:
                with self.env.cr.savepoint():
                    self._drop_intercompany_counterpart(order, line_name, po_line)
            except Exception:  # noqa: BLE001 - logged, never raised
                _logger.warning(
                    "Intercompany unlink sync failed for %s", line_name,
                    exc_info=True,
                )
        return res

    def _collect_intercompany_counterparts(self):
        """Snapshot counterpart purchase lines before the sale lines vanish.

        @return: list of (sale order, sale line name, purchase line) tuples.
        """
        doomed = []
        pairs = self.filtered(
            lambda line: not line.display_type and line.product_id
        )
        for line in pairs:
            order = line.order_id
            purchase = order.sudo().x_intercompany_purchase_id
            if not purchase:
                continue
            counterpart = (
                purchase.sudo()
                .order_line.filtered(
                    lambda po_line: po_line.x_intercompany_sale_line_id.id == line.id
                )[:1]
            )
            if counterpart:
                doomed.append((order, line.display_name, counterpart))
        return doomed

    def _drop_intercompany_counterpart(self, order, line_name, po_line):
        """Delete one counterpart purchase line, or remind when confirmed.

        @param order: the sale order losing the line.
        @param line_name: display name of the removed sale line.
        @param po_line: the linked purchase order line (sudoed).
        @return: None.
        """
        purchase = po_line.order_id
        if purchase.state not in PO_EDITABLE_STATES:
            self._post_intercompany_reminder(
                order,
                self.env._(
                    "You removed the line %(line)s from this intercompany "
                    "sale order; remember to update the counterpart purchase "
                    "order %(po)s accordingly.",
                    line=line_name,
                    po=purchase._get_html_link(),
                ),
            )
            return
        po_line.unlink()

    def _sync_created_lines_to_po(self, lines):
        """Add newly created sale lines to the editable counterpart purchase.

        @param lines: the sale lines just created.
        @return: None. Failures are logged and never break the sale write.

        Lines land on the counterpart purchase order while it is still
        editable (draft/RFQ) with the same product, quantity, price and
        discount. Once confirmed, the purchase is untouched and the seller
        gets the manual reminder instead.
        """
        if self.env.context.get(SKIP_SO_REMINDER):
            return
        try:
            fresh = lines.filtered(
                lambda line: not line.display_type and line.product_id
            )
        except Exception:
            _logger.warning(
                "Intercompany new-line sync pre-check failed", exc_info=True
            )
            return
        for order in fresh.order_id:
            try:
                with self.env.cr.savepoint():
                    self._sync_created_lines_for_order(
                        order,
                        fresh.filtered(lambda line: line.order_id == order),
                    )
            except Exception:  # noqa: BLE001 - logged, never raised
                _logger.warning(
                    "Intercompany new-line sync failed for %s", order.name,
                    exc_info=True,
                )

    def _sync_created_lines_for_order(self, order, order_lines):
        """Add new lines of one sale order to its counterpart purchase.

        @param order: the sale order receiving the new lines.
        @param order_lines: the new product lines of that order.
        @return: None.
        """
        order_sudo = order.sudo()
        purchase = order_sudo.x_intercompany_purchase_id
        if not purchase:
            return
        purchase = purchase.sudo()
        if purchase.state not in PO_EDITABLE_STATES:
            names = ", ".join(order_lines.mapped("display_name"))
            self._post_intercompany_reminder(
                order,
                self.env._(
                    "You added the manual line %(line)s to this intercompany "
                    "sale order; remember to update the counterpart purchase "
                    "order %(po)s accordingly.",
                    line=names,
                    po=purchase._get_html_link(),
                ),
            )
            return
        if purchase.currency_id != order_sudo.currency_id:
            _logger.warning(
                "Intercompany new lines not synced for %s: SO currency %s vs "
                "PO currency %s; purchase lines kept.",
                order_sudo.name,
                order_sudo.currency_id.name,
                purchase.currency_id.name,
            )
            return
        purchase_line = self.env["purchase.order.line"].sudo().with_company(
            purchase.company_id.id
        )
        for line in order_lines:
            purchase_line.create(
                {
                    "order_id": purchase.id,
                    "product_id": line.product_id.id,
                    "product_qty": line.product_uom_qty,
                    "product_uom_id": line.product_uom_id.id,
                    "price_unit": line.price_unit,
                    "discount": line.discount,
                    "name": line.name,
                    "date_planned": order_sudo.commitment_date or order_sudo.date_order,
                    "x_intercompany_sale_line_id": line.id,
                }
            )

    def _post_intercompany_reminder(self, order, body):
        """Post a reminder on the sale order without ever breaking the write.

        @param order: sale order receiving the chatter note.
        @param body: translated HTML body, purchase link included.
        """
        try:
            order.message_post(body=body)
        except Exception:
            _logger.warning("Intercompany edit reminder failed", exc_info=True)
