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

#: Sale line fields carried to the draft counterpart purchase order.
PO_PRICE_SYNC_FIELDS = ("price_unit", "discount")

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
            return self.env["stock.location"].browse(loc.id)
        return super()._get_location_final()

    @api.model_create_multi
    def create(self, vals_list):
        """Remind the seller when a manual line lands on a linked order.

        @param vals_list: values for the new sale lines.
        @return: the created lines.

        Lines created by the OCA bridge already carry
        ``auto_purchase_line_id`` and stay silent; only hand-added product
        lines on an order linked to a purchase order trigger one reminder
        per sale order.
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
        return lines

    def write(self, vals):
        """Remind the seller after a manual edit of a linked line.

        @param vals: field values to write on the sale lines.
        @return: True when every write succeeded.

        One reminder per sale order names every watched field present in
        ``vals``; lines without a purchase counterpart stay silent, and
        purchase-side sync writes (``SKIP_SO_REMINDER`` context) never
        remind.

        Price edits on an SO -> PO sale order are carried to the counterpart
        purchase order while it is still editable (draft/RFQ); once confirmed
        the purchase keeps its price and the reminder below is the only trace.
        The sync never breaks the sale write: failures are logged.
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
        """Carry a sale price edit to the editable counterpart purchase.

        @param vals: the values just written on the sale lines.
        @return: None. Failures are logged and never break the sale write.

        Only ``price_unit``/``discount`` travel, and only while the purchase
        order is still editable (draft/RFQ): a confirmed purchase keeps its
        price and gets the manual reminder instead. The purchase write runs
        with ``SKIP_SO_REMINDER`` so it never loops back onto the sale order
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
        """Sync one sale line's price to its purchase counterpart.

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
                        {"price_unit": self.env._("Unit Price"),
                         "discount": self.env._("Discount")}[field]
                        for field in price_changed
                    ),
                    po=purchase._get_html_link(),
                ),
            )
            return
        if purchase.currency_id != order.currency_id:
            _logger.warning(
                "Intercompany price not synced for %s: SO currency %s vs "
                "PO currency %s; purchase price kept.",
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
        sync_vals = {field: self[field] for field in price_changed}
        counterpart.with_context(**{SKIP_SO_REMINDER: True}).write(sync_vals)

    def _post_intercompany_reminder(self, order, body):
        """Post a reminder on the sale order without ever breaking the write.

        @param order: sale order receiving the chatter note.
        @param body: translated HTML body, purchase link included.
        """
        try:
            order.message_post(body=body)
        except Exception:
            _logger.warning("Intercompany edit reminder failed", exc_info=True)
