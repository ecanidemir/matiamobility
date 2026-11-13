# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Single-language product master fields.

Product names and the purchase/receipt/delivery descriptions are shared
codes and technical specs (e.g. ``F2-6.4 VFD``), not translatable prose.
With ``translate=True`` every rename had to be entered twice (TR + EN) and
the second entry was routinely forgotten, so the two languages silently
diverged. These overrides keep one value per field in every language; only
the picking description (``description_picking``) stays translated.
"""

from odoo import fields, models


class ProductTemplate(models.Model):
    """Hold product master texts in a single language.

    Only the ``translate`` flag changes; labels, help texts and everything
    else merge from the core definitions. On upgrade the ORM converts the
    ``jsonb`` columns to plain text keeping the English value
    (``convert_column_translatable`` takes ``->>'en_US'``), so no data is
    lost: the pre-change parity report (``scratch/``) shows zero TR/EN
    conflicts on all four fields.
    """

    _inherit = "product.template"

    name = fields.Char(translate=False)
    description_purchase = fields.Text(translate=False)
    description_pickingin = fields.Text(translate=False)
    description_pickingout = fields.Text(translate=False)
