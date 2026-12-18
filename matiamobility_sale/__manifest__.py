# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Matia Sale manifest."""

{
    "name": "Matia Sale",
    "version": "19.0.1.0.0",
    "category": "Matia",
    "summary": "Apply sales order prices to product sales prices and pricelists.",
    "description": """
Matia Sale
==========

Header button on draft and confirmed sales orders (sales users only):
opens a confirmation wizard listing every product line with its effective
order unit price, the converted target template sales price, and the
pricelist fixed price. On confirmation:

* ``product.template.list_price`` is set to the converted target price
  (variant attribute price differences are deducted so other variants
  keep their markup);
* the order pricelist gets (or updates) a template-based fixed-price
  rule (``applied_on='1_product'``, ``compute_price='fixed'``).

Orders without a pricelist skip the pricelist step (noted in the
result message and the chatter summary). Conflicting targets for the
same template abort the whole apply with nothing written.

Bilingual UI: source strings English, full Turkish translation.
""",
    "author": "Matia Robotics",
    "website": "https://matia.cloudpepper.site",
    "license": "AGPL-3",
    "depends": ["sale_management"],
    "data": [
        "security/ir.model.access.csv",
        "views/sale_order_views.xml",
        "wizards/so_price_wizard_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
