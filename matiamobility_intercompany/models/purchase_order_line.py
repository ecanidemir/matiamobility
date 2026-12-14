"""Sync purchase price edits to the intercompany sale line.

OCA ``purchase_sale_inter_company`` 19.0 syncs purchase line edits to the
generated sale order through ``purchase.order.line.write``. The synced fields
come from ``_get_purchase_sale_line_sync_fields``, which maps only
``product_qty -> product_uom_qty`` in 19.0
(OCA/multi-company, ``purchase_sale_inter_company/models/purchase_order_line.py``).
A price agreed on the purchase order therefore never reached the sale order
after creation, even though the creation path in this module
(``purchase_order._prepare_sale_order_line_data``) already carries the price.

This module extends the OCA hook with ``price_unit -> price_unit``. The OCA
code is untouched: ``write`` still raises its ``UserError`` when the sale
line is not in ``sale`` state, so the draft-order lock behaves exactly as
before, except for one re-entrant no-op: OCA writes the agreed price back
to the purchase line while confirming the sale order, and re-syncing an
identical value must not trip the draft lock, so an equal-valued price is
stored locally without syncing. The only other deliberate exception is the
currency mismatch the creation path already handles: when the two orders do
not share a currency, a raw price copy would be wrong, so the sale price is
left alone and a warning is logged. Quantity sync for those lines is
unaffected.

Every ``super().write`` below runs with the ``SKIP_SO_REMINDER`` context
flag, so the sale lines synced from here never post the manual-edit reminder
defined in ``sale_order_line``: the purchase order is the source of these
writes, and reminding the user to update it would point the wrong way.
"""

import logging

from odoo import api, fields, models

from .sale_order_line import SKIP_SO_REMINDER

_logger = logging.getLogger(__name__)


class PurchaseOrderLine(models.Model):
    """Carry purchase price edits to the intercompany sale line.

    Product sync is out of scope on purpose: OCA 19.0 supports adding new
    lines (via ``create``) but not changing the product of an existing line,
    and this module does not change that.

    The reverse direction (SO -> PO) stores its own line link in
    ``x_intercompany_sale_line_id`` so a sale price edit can find its exact
    purchase counterpart even when a product appears on several lines.
    """

    _inherit = "purchase.order.line"

    x_intercompany_sale_line_id = fields.Many2one(
        comodel_name="sale.order.line",
        string="Intercompany Sale Line",
        readonly=True,
        copy=False,
        index=True,
        help="Sale order line of the other company this purchase line was created from.",
    )

    @api.model
    def _get_purchase_sale_line_sync_fields(self):
        """Add the price pair to the OCA sync map.

        The ``skip_intercompany_price_sync`` context flag drops the pair
        again. It is only used internally by ``write`` below to store the
        purchase price without touching the sale order when the currencies
        differ; the OCA ``write`` reads the same map, so the flag cannot
        leak into any other sync.
        """
        sync_fields = super()._get_purchase_sale_line_sync_fields()
        if self.env.context.get("skip_intercompany_price_sync"):
            return sync_fields
        return dict(sync_fields, price_unit="price_unit")

    def write(self, vals):
        """Sync price edits to the confirmed sale line, currency permitting.

        @param vals: field values to write on the purchase lines.
        @return: True when every write succeeded.

        Lines whose sale order shares the purchase currency go through the
        OCA ``write`` unchanged (price and quantity sync; the draft-order
        lock still raises), except for the confirm-time write-back: when
        the sale line already carries the price being written, the price
        is stored locally without syncing, so an identical value never
        trips the draft lock. Lines with a currency mismatch are split:
        the remaining fields sync normally, then the price is stored on
        the purchase order with the sync flag skipped, so the
        foreign-currency sale price is never overwritten.
        """
        if "price_unit" not in vals:
            return super(PurchaseOrderLine, self.with_context(**{SKIP_SO_REMINDER: True})).write(vals)
        new_price = vals["price_unit"]
        held = self.filtered(lambda line: line._skip_intercompany_price_sync())
        direct = self - held
        echo = direct.filtered(
            lambda line: line._sale_price_equals(new_price)
        )
        sync = direct - echo
        result = True
        if sync:
            result = (
                super(
                    PurchaseOrderLine,
                    sync.with_context(**{SKIP_SO_REMINDER: True}),
                ).write(vals)
                and result
            )
        local_only = held | echo
        rest = {
            field: value
            for field, value in vals.items()
            if field != "price_unit"
        }
        if held and rest:
            # Held lines (SO is the source): other fields stay local
            # too, otherwise a combined form save would push the sale
            # quantity through the OCA sync.
            result = (
                super(
                    PurchaseOrderLine,
                    held.with_context(
                        skip_intercompany_price_sync=True,
                        **{SKIP_SO_REMINDER: True},
                    ),
                ).write(rest)
                and result
            )
        if echo and rest:
            result = (
                super(
                    PurchaseOrderLine,
                    echo.with_context(**{SKIP_SO_REMINDER: True}),
                ).write(rest)
                and result
            )
        if local_only:
            result = (
                super(
                    PurchaseOrderLine,
                    local_only.with_context(
                        skip_intercompany_price_sync=True,
                        **{SKIP_SO_REMINDER: True},
                    ),
                ).write({"price_unit": new_price})
                and result
            )
            for line in held:
                sale_line = line.sudo().intercompany_sale_line_id
                so_ccy = (
                    sale_line.sudo().currency_id.name if sale_line else "?"
                )
                _logger.warning(
                    "Intercompany price not carried for %s: PO currency %s "
                    "vs SO currency %s; sale order price kept.",
                    line.display_name,
                    line.currency_id.name,
                    so_ccy,
                )
        return result

    def _sale_price_equals(self, price):
        """Return whether the linked sale line already carries this price.

        @param price: price about to be written on the purchase line.
        @return: True when a linked sale line exists and its price equals
            the given value (OCA's confirm-time write-back); False
            otherwise, including lines with no linked sale line.
        """
        self.ensure_one()
        sale_line = self.sudo().intercompany_sale_line_id
        if not sale_line:
            return False
        return sale_line.sudo().price_unit == price

    def _skip_intercompany_price_sync(self):
        """Return whether the price of this line must not reach the sale order.

        SO -> PO purchases are excluded on purpose: the sale order is the
        source there, so a purchase price edit must never overwrite it.

        @return: True when the line has a linked sale line in another
            currency (raw copy would be wrong); False otherwise, including
            lines with no linked sale line (nothing to sync to anyway).
        """
        self.ensure_one()
        if self.order_id.sudo().x_intercompany_sale_id:
            return True
        sale_line = self.sudo().intercompany_sale_line_id
        if not sale_line:
            return False
        return self.currency_id.id != sale_line.sudo().currency_id.id
