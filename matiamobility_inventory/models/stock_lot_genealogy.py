# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Read-only genealogy of Odoo 15 lots (finished serial -> components).

Odoo 15 history was migrated as lot master cards plus opening balances only;
stock moves were not replayed, so the built-in 19 traceability report is
empty for pre-migration lots. This model stores the 15 bill-of-consumption
per finished lot as archive lines (one-shot import, no stock impact), shown
on the lot form. Records are never written by business flows.
"""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class StockLotGenealogy(models.Model):
    """One archive line: what went into (or delivered) a 15 lot.

    ``manufactured`` lines name one consumed component of the 15 MO that
    produced the finished lot (component lot empty for untracked
    consumables). ``receipt`` lines name the supplier delivery that brought
    a purchased lot in (no components by definition).
    """

    _name = "matiamobility.lot.genealogy"
    _description = "Lot Genealogy (Odoo 15 Archive)"
    _order = "source_date_15, id"

    finished_lot_id = fields.Many2one(
        "stock.lot",
        string="Lot/Serial",
        required=True,
        index=True,
        ondelete="cascade",
        help="The Odoo 15 lot whose history this line describes.",
    )
    kind = fields.Selection(
        [("manufactured", "Manufactured"), ("receipt", "Receipt")],
        string="Kind",
        required=True,
        default="manufactured",
        help="Manufactured: component consumed by the 15 MO. "
        "Receipt: supplier delivery of a purchased lot.",
    )
    component_product_id = fields.Many2one(
        "product.product",
        string="Component",
        ondelete="restrict",
        help="Consumed product (manufactured lines only).",
    )
    component_lot_id = fields.Many2one(
        "stock.lot",
        string="Component Lot/Serial",
        ondelete="restrict",
        help="Lot of the consumed component, when tracked.",
    )
    quantity = fields.Float(
        string="Quantity",
        help="Consumed (manufactured) or received (receipt) quantity.",
    )
    product_uom_id = fields.Many2one(
        "uom.uom",
        string="Unit",
        ondelete="restrict",
        help="Unit of the quantity, when the 15 unit mapped to 19.",
    )
    source_ref_15 = fields.Char(
        string="Source (Odoo 15)",
        required=True,
        help="15 document, e.g. 15:WHUS/MO/23-00023 or 15:WHUS/IN/24-00112.",
    )
    source_date_15 = fields.Date(
        string="Source Date",
        help="Date of the 15 manufacturing order or receipt.",
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Supplier",
        ondelete="restrict",
        help="Supplier of a receipt line (manufactured lines leave empty).",
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        help="Company of the finished lot (record-rule scope).",
    )

    @api.constrains("kind", "component_product_id")
    def _check_manufactured_component(self):
        """Require a component product on manufactured lines.

        @return: None, raises ValidationError on manufactured lines
            without a component product.
        """
        bad = self.filtered(
            lambda line: line.kind == "manufactured"
            and not line.component_product_id
        )
        if bad:
            raise ValidationError(
                self.env._(
                    "Manufactured genealogy on %(lot)s needs a component product."
                )
                % {"lot": bad[0].finished_lot_id.display_name}
            )
