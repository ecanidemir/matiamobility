# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Guided consumed-part entry for a rework job.

The wizard asks which BOM row is consumed, how much of it, and what
happens to the defective part it replaces (nothing, scrap, or a
follow-up NCR). The consumed row must be a first-level line of the
repaired product's manufacturing BOM (own company first, otherwise
the other company's BOM); without any BOM no material can be
consumed. Free product entry is gone: the component and unit follow
the picked BOM row. The follow-up NCR is opened at job finish,
stock-free (the part has no separate stock; it is tracked inside the
parent unit).
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models.ncr_rework import (
    assert_job_bom_line,
    assert_job_bom_product,
    resolve_job_bom,
)
from ..ncr_stock import (
    available_qty_at,
    stock_spare_location_ids,
    stocked_location_ids,
    stocked_lot_ids,
    user_visible_lot_ids,
)


class NcrReworkConsumeWizard(models.TransientModel):
    """Add one consumed BOM row (and its removed part, if any)."""

    _name = "matiamobility.ncr.rework.consume.wizard"
    _description = "NCR Repair Consume Part"

    job_id = fields.Many2one(
        string="Repair Job",
        comodel_name="matiamobility.ncr.rework",
        required=True,
        readonly=True,
        help="Open job receiving this consumed part.",
    )
    bom_line_ids = fields.Many2many(
        string="BOM Lines",
        comodel_name="mrp.bom.line",
        compute="_compute_wizard_bom",
        store=False,
        help="First-level BOM rows of the job's bill of materials; "
        "consumption rows are picked from these rows only.",
    )
    bom_line_id = fields.Many2one(
        string="BOM Line",
        comodel_name="mrp.bom.line",
        required=True,
        help="BOM row being consumed: the component and its variant "
        "come from this row.",
    )
    bom_product_ids = fields.Many2many(
        string="BOM Products",
        comodel_name="product.product",
        compute="_compute_wizard_bom",
        store=False,
        help="Products allowed as consumed parts: the first-level "
        "components of the job's bill of materials.",
    )
    product_id = fields.Many2one(
        string="Product",
        comodel_name="product.product",
        required=True,
        readonly=True,
        check_company=True,
        help="New component taken from stock (from the BOM row above).",
    )
    product_uom_qty = fields.Float(
        string="Changed Quantity",
        required=True,
        digits="Product Unit",
        help="Consumed quantity in the line unit.",
    )
    uom_id = fields.Many2one(
        string="Unit",
        comodel_name="uom.uom",
        required=True,
        readonly=True,
    )
    lot_id = fields.Many2one(
        string="Consumed Lot",
        comodel_name="stock.lot",
        domain="[('id', 'in', available_lot_ids)]",
        check_company=True,
        help="Required for lot/serial tracked components.",
    )
    available_lot_ids = fields.Many2many(
        string="Available Lots",
        comodel_name="stock.lot",
        compute="_compute_available_lots",
        store=False,
        help="Lots of this product with free stock in the NCR "
        "warehouse Stock/Spare scope (or at the source location "
        "once picked); the current lot stays selectable.",
    )
    source_location_id = fields.Many2one(
        string="Source Location",
        comodel_name="stock.location",
        required=False,
        domain="[('id', 'in', available_source_location_ids)]",
        help="Shelf the stock is taken from; empty means automatic: "
        "the quantity is taken from the NCR warehouse stock (and "
        "its spare locations) when the job finishes.",
    )
    available_source_location_ids = fields.Many2many(
        string="Available Source Locations",
        comodel_name="stock.location",
        compute="_compute_available_source_locations",
        store=False,
        help="Stock and Spare locations of the NCR warehouse holding "
        "on-hand stock of this product; the source can only be "
        "picked from here. The current source stays selectable.",
    )
    available_qty = fields.Float(
        string="On Hand",
        compute="_compute_available_qty",
        store=False,
        digits="Product Unit",
        help="Free quantity of this product at the source location "
        "(lot-aware when a lot is set); without a source, the NCR "
        "warehouse stock (and its spare locations) in total.",
    )
    removed_mode = fields.Selection(
        string="Removed Part Decision",
        selection=[
            ("scrap", "Scrap Removed Part"),
            ("ncr", "Open Follow-up NCR"),
        ],
        help="What happens to the defective part this component replaces: "
        "leave empty when there is none, scrap it (documentary), or open "
        "a follow-up NCR for it.",
    )
    removed_product_id = fields.Many2one(
        string="Removed Part",
        comodel_name="product.product",
        check_company=True,
        help="Defective part taken out of the repaired unit.",
    )
    removed_product_uom_qty = fields.Float(
        string="Removed Quantity",
        digits="Product Unit",
        help="Removed quantity in the removed unit.",
    )
    removed_uom_id = fields.Many2one(
        string="Removed Unit",
        comodel_name="uom.uom",
        help="Unit of the removed quantity.",
    )
    removed_lot_id = fields.Many2one(
        string="Removed Lot",
        comodel_name="stock.lot",
        domain="[('product_id', '=', removed_product_id)]",
        check_company=True,
        help="Lot or serial of the removed part, if known.",
    )

    @api.depends("job_id")
    def _compute_wizard_bom(self):
        """List the job BOM's rows and components for the row domain.

        :return: None (writes computed fields).
        """
        for wizard in self:
            bom = resolve_job_bom(
                self.env, wizard.job_id.product_id, wizard.job_id.company_id
            )
            wizard.bom_line_ids = bom.bom_line_ids if bom else False
            wizard.bom_product_ids = bom.bom_line_ids.product_id if bom else False

    @api.depends("product_id", "source_location_id")
    def _compute_available_lots(self):
        """List free-stock lots for the consumed component.

        Same rule as the NCR batch rows: the NCR warehouse
        Stock/Spare scope, narrowed to the picked source. Sudo-found
        ids are filtered through a user-scope search that never
        raises; the current lot is kept only when readable.

        :return: None (writes computed fields).
        """
        for wizard in self:
            sudo_ids = stocked_lot_ids(
                self.env,
                wizard.job_id.ncr_id.warehouse_id,
                wizard.product_id,
                wizard.source_location_id or False,
            )
            visible_ids = user_visible_lot_ids(
                self.env, sudo_ids, wizard.lot_id
            )
            wizard.available_lot_ids = self.env["stock.lot"].browse(
                visible_ids
            )

    @api.depends("product_id", "source_location_id")
    def _compute_available_source_locations(self):
        """List locations selectable as the consumption source.

        Only Stock/Spare shelves of the NCR warehouse holding
        on-hand stock of this product. The current source stays
        selectable. The field must stay in the view arch (even
        invisible), same rule as the lot list.

        :return: None (writes computed fields).
        """
        for wizard in self:
            avail = stocked_location_ids(
                self.env,
                wizard.job_id.ncr_id.warehouse_id,
                wizard.product_id,
            )
            own = (
                wizard.source_location_id.id
                if wizard.source_location_id
                else False
            )
            ids = set(avail)
            if own:
                ids.add(own)
            wizard.available_source_location_ids = self.env[
                "stock.location"
            ].browse(sorted(ids))

    @api.depends("product_id", "source_location_id", "lot_id")
    def _compute_available_qty(self):
        """Show the free quantity behind the finish guard (lot-aware).

        With a source picked, the free stock at that shelf; without
        one, the NCR warehouse Stock/Spare scope in total.

        :return: None (writes computed fields).
        """
        for wizard in self:
            if wizard.source_location_id:
                wizard.available_qty = available_qty_at(
                    self.env,
                    wizard.product_id,
                    wizard.source_location_id,
                    wizard.lot_id,
                )
                continue
            scope_ids = stock_spare_location_ids(
                self.env, wizard.job_id.ncr_id.warehouse_id
            )
            domain = [
                ("product_id", "=", wizard.product_id.id),
                ("location_id", "child_of", scope_ids),
                ("quantity", ">", 0),
            ]
            if wizard.lot_id:
                domain.append(("lot_id", "=", wizard.lot_id.id))
            wizard.available_qty = sum(
                quant.quantity - quant.reserved_quantity
                for quant in self.env["stock.quant"]
                .sudo()
                .search(domain)
            )

    @api.onchange("bom_line_id")
    def _onchange_bom_line_id(self):
        """Derive the component and unit from the picked BOM row.

        :return: None (updates the form values).
        """
        for wizard in self:
            if wizard.bom_line_id:
                wizard.product_id = wizard.bom_line_id.product_id
                wizard.uom_id = wizard.bom_line_id.product_id.uom_id

    @api.model
    def default_get(self, fields_list):
        """Prefill the job from the context.

        :param fields_list: fields to compute defaults for.
        :return: defaults dict.
        """
        defaults = super().default_get(fields_list)
        job = self.env["matiamobility.ncr.rework"].browse(
            defaults.get("job_id") or self.env.context.get("default_job_id")
        )
        if job.exists():
            defaults["job_id"] = job.id
        return defaults

    def action_open_product_forecast(self):
        """Open the standard availability forecast of the component.

        Read-only drill-down (same as the job line button), so a
        reservation blocking this consumption can be found and
        released on its own document. The context is pinned to the
        product (see the line method).

        :return: ``stock_forecasted`` client action.
        """
        self.ensure_one()
        action = self.product_id.action_product_forecast_report()
        action["context"] = {
            "active_model": "product.product",
            "active_id": self.product_id.id,
        }
        return action

    def action_confirm(self):
        """Validate and create the consumption line on the job.

        :return: close-window action.
        :raises UserError: on wrong job state, missing rights, a BOM row
            outside the job BOM (or any row when the job has no BOM),
            or incomplete removed-part data.
        """
        self.ensure_one()
        job = self.job_id
        if job.state not in ("open", "in_progress"):
            raise UserError(
                _(
                    "Consumed parts can only be added to an open job."
                )
            )
        if not self.env.user.has_group(
            "matiamobility_qc.group_ncr_manager"
        ) and job.operator_id != self.env.user:
            raise UserError(
                _(
                    "Only the technician or a manager can change lines "
                    "of %s.",
                    job.name,
                )
            )
        if not self.bom_line_id:
            raise UserError(
                _(
                    "Select the BOM line of %(job)s first: consumption "
                    "rows come from the bill of materials.",
                    job=job.name,
                )
            )
        assert_job_bom_line(self.env, job, self.bom_line_id)
        product = self.bom_line_id.product_id
        if not self.product_id or self.product_id != product:
            self.product_id = product
        if not self.uom_id or self.uom_id != product.uom_id:
            self.uom_id = product.uom_id
        assert_job_bom_product(self.env, job, product)
        if not self.product_uom_qty or self.product_uom_qty <= 0:
            raise UserError(
                _(
                    "Enter a positive changed quantity for %s.",
                    product.display_name,
                )
            )
        if self.removed_product_id and not self.removed_mode:
            raise UserError(
                _(
                    "Set how the removed part of %s is handled (scrap "
                    "or follow-up NCR).",
                    job.name,
                )
            )
        if self.removed_mode:
            if not self.removed_product_id:
                raise UserError(
                    _(
                        "Set the removed part of %s first.",
                        job.name,
                    )
                )
            if not self.removed_uom_id or not (
                self.removed_product_uom_qty > 0
            ):
                raise UserError(
                    _(
                        "Removed quantity and unit are required for the "
                        "removed part of %(job)s: enter how much was taken out.",
                        job=job.name,
                    )
                )
        self.env["matiamobility.ncr.rework.line"].create(
            {
                "job_id": job.id,
                "bom_line_id": self.bom_line_id.id,
                "product_id": product.id,
                "product_uom_qty": self.product_uom_qty,
                "uom_id": self.uom_id.id,
                "lot_id": self.lot_id.id or False,
                "source_location_id": self.source_location_id.id,
                "removed_mode": self.removed_mode or False,
                "removed_product_id": self.removed_product_id.id or False,
                "removed_product_uom_qty": self.removed_product_uom_qty or 0.0,
                "removed_uom_id": self.removed_uom_id.id or False,
                "removed_lot_id": self.removed_lot_id.id or False,
            }
        )
        return {"type": "ir.actions.act_window_close"}
