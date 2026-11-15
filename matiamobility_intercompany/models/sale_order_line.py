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
        """
        changed = [field for field in SO_REMINDER_FIELDS if field in vals]
        linked = (
            self.filtered(lambda line: line.auto_purchase_line_id)
            if changed and not self.env.context.get(SKIP_SO_REMINDER)
            else self.browse()
        )
        result = super().write(vals)
        if not linked:
            return result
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
        return result

    def _post_intercompany_reminder(self, order, body):
        """Post a reminder on the sale order without ever breaking the write.

        @param order: sale order receiving the chatter note.
        @param body: translated HTML body, purchase link included.
        """
        try:
            order.message_post(body=body)
        except Exception:
            _logger.warning("Intercompany edit reminder failed", exc_info=True)
