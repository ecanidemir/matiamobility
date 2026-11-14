# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""NCR lines: one product/quantity/lot entry per segregated batch.

A single NCR may hold several lines (e.g. two defects of one transfer), and
several NCRs may reference the same product/lot — each line carries its own
quantity and closing documents, so dispositions stay independent.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class NcrLine(models.Model):
    """One segregated product batch inside an NCR."""

    _name = "matiamobility.ncr.line"
    _description = "NCR Line"
    _order = "id"

    ncr_id = fields.Many2one(
        string="NCR",
        comodel_name="matiamobility.ncr",
        required=True,
        ondelete="cascade",
    )
    company_id = fields.Many2one(
        string="Company",
        comodel_name="res.company",
        related="ncr_id.company_id",
        store=True,
        readonly=True,
    )
    product_id = fields.Many2one(
        string="Product",
        comodel_name="product.product",
        required=True,
        check_company=True,
    )
    product_uom_qty = fields.Float(
        string="Quantity",
        required=True,
        digits="Product Unit",
        help="Segregated quantity in the line unit.",
    )
    uom_id = fields.Many2one(
        string="Unit",
        comodel_name="uom.uom",
        required=True,
    )
    lot_id = fields.Many2one(
        string="Lot/Serial",
        comodel_name="stock.lot",
        domain="[('product_id', '=', product_id)]",
        check_company=True,
        help="Required for lot/serial tracked products.",
    )
    origin_location_id = fields.Many2one(
        string="Source Location",
        comodel_name="stock.location",
        required=True,
        help="Location the quantity was segregated from.",
    )
    segregate_move_id = fields.Many2one(
        string="Segregation Move",
        comodel_name="stock.move",
        readonly=True,
        help="Internal move that placed this batch into the NCR location.",
    )
    closing_move_id = fields.Many2one(
        string="Closing Move",
        comodel_name="stock.move",
        readonly=True,
        help="Internal move executed at closing (return/concession/rework).",
    )
    scrap_id = fields.Many2one(
        string="Scrap Order",
        comodel_name="stock.scrap",
        readonly=True,
        help="Scrap order executed at closing (scrap decision).",
    )

    _qty_positive = models.Constraint(
        "CHECK(product_uom_qty > 0)",
        _("Line quantity must be positive."),
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Block line creation on non-draft NCRs (RPC bypass guard).

        :param vals_list: list of value dicts.
        :raises UserError: when the parent NCR is not a draft.
        :return: created recordset.
        """
        if self.env.context.get("ncr_migration"):
            return super().create(vals_list)
        for vals in vals_list:
            parent = self.env["matiamobility.ncr"].browse(
                vals.get("ncr_id")
            )
            if parent.state != "draft":
                raise UserError(
                    _(
                        "Lines of %(ncr)s can only change in draft.",
                        ncr=parent.display_name,
                    )
                )
        return super().create(vals_list)

    def write(self, vals):
        """Block line edits on non-draft NCRs.

        :param vals: values to write.
        :raises UserError: when the parent NCR is not a draft.
        :return: True.
        """
        if self.env.context.get("ncr_migration"):
            return super().write(vals)
        if any(line.ncr_id.state != "draft" for line in self):
            raise UserError(
                _("Lines can only change while the NCR is a draft.")
            )
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_if_parent_live(self):
        """Block line deletion once the parent NCR left draft.

        :raises UserError: when the parent NCR is not a draft.
        """
        if self.env.context.get("ncr_migration"):
            return
        if any(line.ncr_id.state != "draft" for line in self):
            raise UserError(
                _("Lines can only be deleted while the NCR is a draft.")
            )

    @api.constrains("product_id", "uom_id")
    def _check_uom(self):
        """Reject units that cannot convert into the product unit.

        Odoo 19 has no ``uom.category``; convertibility means sharing a
        reference unit (``uom.uom._has_common_reference``).

        :raises ValidationError: when the unit cannot convert.
        """
        for line in self:
            if not line.product_id or not line.uom_id:
                continue
            product_uom = line.product_id.uom_id
            if not line.uom_id._has_common_reference(product_uom):
                raise ValidationError(
                    _(
                        "Unit %(uom)s is not compatible with product %(product)s.",
                        uom=line.uom_id.display_name,
                        product=line.product_id.display_name,
                    )
                )

    @api.constrains("product_id", "lot_id", "product_uom_qty")
    def _check_tracking(self):
        """Enforce lot/serial rules before any stock move is built.

        :raises ValidationError: when a tracked product lacks a lot, or a
            serial quantity differs from one.
        """
        for line in self:
            tracking = line.product_id.tracking
            if tracking in ("lot", "serial") and not line.lot_id:
                raise ValidationError(
                    _(
                        "Lot/serial is required for tracked product %(product)s.",
                        product=line.product_id.display_name,
                    )
                )
            if tracking == "serial" and line.product_uom_qty != 1:
                raise ValidationError(
                    _(
                        "Serial tracked product %(product)s must move one unit at a time.",
                        product=line.product_id.display_name,
                    )
                )
