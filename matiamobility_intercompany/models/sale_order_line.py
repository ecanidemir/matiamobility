from odoo import models


class SaleOrderLine(models.Model):
    """Deliver intercompany sales to the selling company's customer location."""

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
