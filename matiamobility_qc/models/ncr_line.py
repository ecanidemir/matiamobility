# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""NCR lines: one product/quantity/lot entry per segregated batch.

A single NCR may hold several lines (e.g. two defects of one transfer), and
several NCRs may reference the same product/lot — each line carries its own
quantity and closing documents, so dispositions stay independent.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..ncr_stock import stocked_lot_ids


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
    available_lot_ids = fields.Many2many(
        string="Available Lots",
        comodel_name="stock.lot",
        compute="_compute_available_lots",
        store=False,
        help="Lots of this product with on-hand stock in the warehouse's "
        "Stock and Spare locations; the current lot stays selectable.",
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
        string="Disposition Move",
        comodel_name="stock.move",
        readonly=True,
        help="Disposition move created at decision and completed at closing.",
    )
    scrap_id = fields.Many2one(
        string="Scrap Order",
        comodel_name="stock.scrap",
        readonly=True,
        help="Scrap order created at decision and validated at closing.",
    )

    _qty_positive = models.Constraint(
        "CHECK(product_uom_qty > 0)",
        _("Line quantity must be positive."),
    )

    @api.depends("product_id", "ncr_id.warehouse_id", "lot_id")
    def _compute_available_lots(self):
        """List lots selectable for this batch (Stock/Spare on-hand).

        One indexed quant read per batch; batches on one form are few.
        The current lot is always kept, so reviewing older records never
        loses the stored value. The field must stay in the view arch
        (even invisible): the web client only computes fields present in
        the arch spec, otherwise the dropdown sees an empty list.

        :return: None (writes computed fields).
        """
        for line in self:
            warehouse = line.ncr_id.warehouse_id
            if not warehouse.exists():
                warehouse = (
                    self.env["matiamobility.ncr"]
                    ._default_warehouse_for_company(self.env.company)
                )
            avail = stocked_lot_ids(self.env, warehouse, line.product_id)
            own = line.lot_id.id if line.lot_id else False
            ids = set(avail)
            if own:
                ids.add(own)
            line.available_lot_ids = self.env["stock.lot"].browse(sorted(ids))

    @api.onchange("product_id")
    def _onchange_product_id(self):
        """Default the unit from the product (the user cannot pick one).

        :return: None (updates the form values).
        """
        for line in self:
            if line.product_id:
                line.uom_id = line.product_id.uom_id

    # Closing writes only these (manager, during the close action).
    _CLOSING_DOC_FIELDS = frozenset({"closing_move_id", "scrap_id"})

    def _is_closing_docs_write(self, vals):
        """Allow execution documents on lines during decide/close.

        Draft execution docs are stamped at decision (submitted) and
        completed at closing (decided), so the plain draft-only rule
        would block them. Narrowly scoped: execution context + closing
        document fields only + NCR Manager.

        :param vals: values being written.
        :return: True when this is the manager's execution stamp.
        """
        return (
            self.env.context.get("ncr_execution")
            and set(vals) <= self._CLOSING_DOC_FIELDS
            and self.env.user.has_group(
                "matiamobility_qc.group_ncr_manager"
            )
        )

    def _is_split_create(self):
        """Allow the split wizard (manager) to build child lines.

        Children are born submitted with their description already locked,
        so the plain draft-only rule would block their creation.

        :return: True when a manager builds lines under the split context.
        """
        return (
            self.env.context.get("ncr_split")
            and self.env.user.has_group(
                "matiamobility_qc.group_ncr_manager"
            )
        )

    @api.model_create_multi
    def create(self, vals_list):
        """Block line creation on non-draft NCRs (RPC bypass guard).

        Plain manual entries also fill the unit from the product and
        verify on-hand availability; button, split, removed-part, and
        migration flows carry their own checks and skip both.

        :param vals_list: list of value dicts.
        :raises UserError: when the parent NCR is not a draft.
        :return: created recordset.
        """
        if self.env.context.get("ncr_migration"):
            return super().create(vals_list)
        if self._is_split_create():
            # Split children are born submitted with a locked description;
            # the manager-only wizard verified everything already.
            return super().create(vals_list)
        plain = not any(
            self.env.context.get(flag)
            for flag in ("ncr_part", "ncr_from_button")
        )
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
            if plain and not vals.get("uom_id") and vals.get("product_id"):
                product = self.env["product.product"].browse(
                    vals.get("product_id")
                )
                if product.exists():
                    vals["uom_id"] = product.uom_id.id
        created = super().create(vals_list)
        if plain:
            for line in created:
                line._check_availability()
            created.mapped("ncr_id")._sync_source_location()
        return created

    def write(self, vals):
        """Block line edits on non-draft NCRs.

        Plain draft edits re-verify availability and re-derive the
        header source; execution writes (closing documents) skip both.

        :param vals: values to write.
        :raises UserError: when the parent NCR is not a draft.
        :return: True.
        """
        if self.env.context.get("ncr_migration"):
            return super().write(vals)
        for line in self:
            if line.ncr_id.state == "draft":
                continue
            if (
                line.ncr_id.state in ("submitted", "decided")
                and self._is_closing_docs_write(vals)
            ):
                continue
            raise UserError(
                _("Lines can only change while the NCR is a draft.")
            )
        res = super().write(vals)
        if any(
            self.env.context.get(flag)
            for flag in (
                "ncr_split",
                "ncr_part",
                "ncr_from_button",
                "ncr_execution",
            )
        ):
            return res
        if all(line.ncr_id.state == "draft" for line in self):
            if set(vals) & {
                "product_id",
                "product_uom_qty",
                "uom_id",
                "lot_id",
                "origin_location_id",
            }:
                for line in self:
                    line._check_availability()
            self.mapped("ncr_id")._sync_source_location()
        return res

    def unlink(self):
        """Re-derive the header source after batch removal.

        Delete protection itself lives in :meth:`_unlink_if_parent_live`
        (draft or cancelled only); the sync only runs for draft parents
        in a plain context.

        :return: True.
        """
        parents = self.mapped("ncr_id")
        res = super().unlink()
        parents._sync_source_location()
        return res

    def _check_availability(self):
        """Verify the batch quantity exists at the origin location.

        Same rule as the creation wizard: on-hand minus quantities
        reserved by others, lot-aware when a lot is set. Sudo-read:
        availability is already visible through the product/lot
        dropdowns, so this adds no new data exposure.

        :raises UserError: when the origin cannot cover the quantity.
        """
        self.ensure_one()
        if not self.origin_location_id or not self.product_id:
            return
        domain = [
            ("product_id", "=", self.product_id.id),
            ("location_id", "=", self.origin_location_id.id),
        ]
        if self.lot_id:
            domain.append(("lot_id", "=", self.lot_id.id))
        available = sum(
            quant.quantity - quant.reserved_quantity
            for quant in self.env["stock.quant"].sudo().search(domain)
        )
        unit = self.uom_id or self.product_id.uom_id
        needed = unit._compute_quantity(
            self.product_uom_qty, self.product_id.uom_id
        )
        if available < needed:
            raise UserError(
                _(
                    "Only %(avail)s available for %(product)s in %(loc)s.",
                    avail=available,
                    product=self.product_id.display_name,
                    loc=self.origin_location_id.display_name,
                )
            )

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
