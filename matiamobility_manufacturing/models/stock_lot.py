# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Block invalid finished-good lot/serial names at creation.

The MO form passes ``matia_validate_format`` in the ``lot_producing_ids``
context; only then is the Matia format enforced. Everywhere else (supplier
lots, other documents) creation stays free.
"""

from odoo import _, api, models
from odoo.exceptions import ValidationError

from ..wizards.produce_wizard import _validate_tekrmd_serial, _validate_ywwnn


class StockLot(models.Model):
    """Validate MO-linked lot/serial names before the record exists."""

    _inherit = "stock.lot"

    @api.model
    def _matia_check_name(self, name, product):
        """Raise when a finished-good name breaks the Matia format.

        @param name: candidate lot/serial name.
        @param product: ``product.product`` (single) or falsy.
        @raises ValidationError: on format violation.
        """
        if not product:
            return
        default_code = product.default_code or ""
        if (
            product.tracking == "serial"
            and default_code.startswith("TEKRMD")
            and len(default_code) >= 2
            and default_code[-2:].isdigit()
            and 1 <= int(default_code[-2:]) <= 8
        ):
            _validate_tekrmd_serial(self.env, name)
        else:
            _validate_ywwnn(self.env, name)

    @api.model
    def _matia_product_from_context(self):
        """Read the finished product from the MO form context.

        @return: ``product.product`` or False.
        """
        if not self.env.context.get("matia_validate_format"):
            return False
        product_id = self.env.context.get("default_product_id")
        if not product_id:
            return False
        return self.env["product.product"].browse(product_id)

    @api.model
    def create(self, vals_list):
        """Block invalid names when created from the MO form.

        @param vals_list: create values (dict or list, Odoo 19).
        @return: the created record(s).
        """
        product = self._matia_product_from_context()
        if product:
            dicts = vals_list if isinstance(vals_list, list) else [vals_list]
            for vals in dicts:
                if vals.get("name"):
                    self._matia_check_name(vals["name"], product)
        return super().create(vals_list)

    @api.model
    def name_create(self, name):
        """Block invalid quick-created names from the MO form tags widget.

        @param name: typed tag name.
        @return: (id, display_name) of the created lot.
        """
        product = self._matia_product_from_context()
        if product:
            self._matia_check_name(name, product)
        return super().name_create(name)
