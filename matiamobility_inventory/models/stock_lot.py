# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Odoo 15 genealogy tab on the lot/serial form."""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class StockLot(models.Model):
    """Expose archive genealogy lines on ``stock.lot``.

    The One2many holds no column (computed reverse relation), so adding
    it changes no table and cannot hit the deploy-window stored-field trap.

    Lots are always shared across Matia companies (TR+US use common serial
    numbers): creation reuses an existing (name, product) record instead of
    opening a company-specific duplicate, and new lots are born shared
    (``company_id=False``). The core uniqueness check forbids a shared
    record next to a company-specific twin, so duplicates cannot return.
    """

    _inherit = "stock.lot"

    genealogy_line_ids = fields.One2many(
        "matiamobility.lot.genealogy",
        "finished_lot_id",
        string="Odoo 15 Genealogy",
        help="What the Odoo 15 manufacturing order consumed for this lot, "
        "or which supplier delivery brought it in (archive, read-only).",
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Create lots as shared records, reusing an active twin.

        Looks up an active lot with the same name and product in any
        company. When found, the existing record is shared (its company
        is cleared) and returned instead of creating a duplicate. New
        lots are always created company-less.

        @param vals_list: create values, one dict per lot.
        @return: the shared or newly created lots.
        """
        records = self.browse()
        for vals in vals_list:
            vals = dict(vals, company_id=False)
            name = vals.get("name")
            product_id = vals.get("product_id")
            existing = False
            if name and product_id:
                existing = self.sudo().search(
                    [("name", "=", name),
                     ("product_id", "=", product_id)],
                    limit=1)
            if existing:
                if existing.company_id:
                    existing.sudo().company_id = False
                records |= self.browse(existing.id)
            else:
                records |= super().create([vals])
        return records

    def write(self, vals):
        """Block company assignment while a same-name twin exists.

        Setting a company on a lot that has another active record with
        the same name and product would recreate the TR/US duplicates
        and trip the core uniqueness check, so it is refused up front.

        @param vals: write values.
        @return: super result.
        """
        if vals.get("company_id"):
            for lot in self:
                twin = self.sudo().search(
                    [("name", "=", lot.name),
                     ("product_id", "=", lot.product_id.id),
                     ("id", "!=", lot.id)],
                    limit=1)
                if twin:
                    raise ValidationError(
                        self.env._("Lot %(lot)s is shared across companies; "
                          "a company cannot be set while %(twin)s exists.")
                        % {"lot": lot.display_name,
                           "twin": twin.display_name})
        return super().write(vals)
