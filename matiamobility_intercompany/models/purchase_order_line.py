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
before. The only deliberate exception is the currency mismatch the creation
path already handles: when the two orders do not share a currency, a raw
price copy would be wrong, so the sale price is left alone and a warning is
logged. Quantity sync for those lines is unaffected.
"""

import logging

from odoo import api, models

_logger = logging.getLogger(__name__)


class PurchaseOrderLine(models.Model):
    """Carry purchase price edits to the intercompany sale line.

    Product sync is out of scope on purpose: OCA 19.0 supports adding new
    lines (via ``create``) but not changing the product of an existing line,
    and this module does not change that.
    """

    _inherit = "purchase.order.line"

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
        lock still raises). Lines with a currency mismatch are split: the
        remaining fields sync normally, then the price is stored on the
        purchase order with the sync flag skipped, so the foreign-currency
        sale price is never overwritten.
        """
        if "price_unit" not in vals:
            return super().write(vals)
        held = self.filtered(lambda line: line._skip_intercompany_price_sync())
        direct = self - held
        result = True
        if direct:
            result = super(PurchaseOrderLine, direct).write(vals) and result
        if held:
            rest = {
                field: value
                for field, value in vals.items()
                if field != "price_unit"
            }
            if rest:
                result = (
                    super(PurchaseOrderLine, held).write(rest) and result
                )
            result = (
                super(
                    PurchaseOrderLine,
                    held.with_context(skip_intercompany_price_sync=True),
                ).write({"price_unit": vals["price_unit"]})
                and result
            )
            for line in held:
                sale_line = line.intercompany_sale_line_id
                _logger.warning(
                    "Intercompany price not carried for %s: PO currency %s "
                    "vs SO currency %s; sale order price kept.",
                    line.display_name,
                    line.currency_id.name,
                    sale_line.sudo().currency_id.name,
                )
        return result

    def _skip_intercompany_price_sync(self):
        """Return whether the price of this line must not reach the sale order.

        @return: True when the line has a linked sale line in another
            currency (raw copy would be wrong); False otherwise, including
            lines with no linked sale line (nothing to sync to anyway).
        """
        self.ensure_one()
        sale_line = self.intercompany_sale_line_id
        if not sale_line:
            return False
        return self.currency_id.id != sale_line.sudo().currency_id.id
