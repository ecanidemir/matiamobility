from odoo import models


class StockMoveLine(models.Model):
    """Expose the lot of an intercompany delivery to the other company."""

    _inherit = "stock.move.line"

    def _get_intercompany_lot(self):
        """Return this line's lot, made shareable between companies.

        Odoo 19 supports lots shared by several companies: a lot without a
        company can be used by any of them. The shipped lot or serial number
        must keep its name on the receiving side, so the existing lot is shared
        instead of being duplicated under a new name.
        """
        self.ensure_one()
        lot = self.lot_id.sudo()
        if lot.company_id:
            lot.company_id = False
        return lot
