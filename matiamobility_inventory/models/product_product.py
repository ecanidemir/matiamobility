# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Product-variant entry points for the convention PDF buttons.

The product form for a variant (``product.product``) inherits the
template form, so the Product PDF / PDF History buttons render there
too. Field values (``has_product_pdf``) delegate through ``_inherits``,
but methods do not — calling the template-only action from a variant
crashed with ``AttributeError`` (staging 2026-11-23). These thin
delegates close that gap.
"""

from odoo import models


class ProductProduct(models.Model):
    """Delegate the PDF buttons of a variant to its template."""

    _inherit = "product.product"

    def action_open_product_pdf(self):
        """Open the convention PDF of this variant's template.

        Same rule and popup as the template button.

        @return: ``ir.actions.act_url`` or ``ir.actions.act_window`` dict.
        """
        self.ensure_one()
        return self.product_tmpl_id.action_open_product_pdf()

    def action_open_product_pdf_history(self):
        """Open archived PDF versions of this variant's template.

        @return: ``ir.actions.act_window`` dict.
        """
        self.ensure_one()
        return self.product_tmpl_id.action_open_product_pdf_history()
