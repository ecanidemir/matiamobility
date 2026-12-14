# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Guided consumed-part entry for a rework job.

The wizard asks which BOM component is consumed, how much of it, and what
happens to the defective part it replaces (nothing, scrap, or a
follow-up NCR). The component must be a first-level line of the
repaired product's manufacturing BOM (own company first, otherwise
the other company's BOM); without any BOM no material can be
consumed. Free product entry is gone: the component must come from the
bill of materials, its row resolved sudoed (TR BOM usable from a US
job). The follow-up NCR is opened at job finish,
stock-free (the part has no separate stock; it is tracked inside the
parent unit).
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models.ncr_rework import (
    _bom_line_for_product,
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
        compute_sudo=True,
        store=False,
        help="First-level BOM rows of the job's bill of materials; "
        "consumption rows are picked from these rows only.",
    )
    bom_line_id = fields.Many2one(
        string="BOM Line",
        comodel_name="mrp.bom.line",
        required=False,
        help="BOM row being consumed: resolved automatically from the "
        "picked product, never picked by hand across companies.",
    )
    bom_product_ids = fields.Many2many(
        string="BOM Products",
        comodel_name="product.product",
        compute="_compute_wizard_bom",
        compute_sudo=True,
        store=False,
        help="Products allowed as consumed parts: the first-level "
        "components of the job's bill of materials.",
    )
    product_id = fields.Many2one(
        string="Product",
        comodel_name="product.product",
        required=True,
        domain="[('id', 'in', bom_product_ids)]",
        check_company=False,
        help="New component taken from stock (a first-level component "
        "of the bill of materials above).",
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
        required=True,
        help="What happens to the defective part this component replaces: "
        "scrap it (documentary), or open a follow-up NCR for it. The "
        "removed part itself (product, quantity, lot) follows the "
        "consumed row and the repaired unit automatically.",
    )

    @api.depends("job_id")
    def _compute_wizard_bom(self):
        """List the job BOM's components for the product domain.

        The BOM is sudoed structure metadata (TR BOM readable from a
        US job). Products carry no company rule, so the domain stays
        usable across companies; lines never reach the view.

        :return: None (writes computed fields).
        """
        for wizard in self:
            bom = resolve_job_bom(
                self.env, wizard.job_id.product_id, wizard.job_id.company_id
            )
            if not bom:
                wizard.bom_line_ids = False
                wizard.bom_product_ids = False
                continue
            sudo_lines = bom.bom_line_ids.sudo()
            wizard.bom_line_ids = sudo_lines
            wizard.bom_product_ids = sudo_lines.product_id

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

    @api.onchange("product_id")
    def _onchange_bom_line_id(self):
        """Derive the unit and the sudoed BOM row from the product.

        The row itself may belong to another company, so it is resolved
        sudoed and kept off-view; only the product is picked by hand.

        :return: None (updates the form values).
        """
        for wizard in self:
            if not wizard.product_id:
                wizard.bom_line_id = False
                continue
            wizard.uom_id = wizard.product_id.uom_id
            bom = resolve_job_bom(
                self.env, wizard.job_id.product_id, wizard.job_id.company_id
            )
            wizard.bom_line_id = _bom_line_for_product(bom, wizard.product_id)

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

        The product is picked by hand from the BOM components; its row
        is resolved sudoed so a TR-only BOM works from a US job.

        :return: close-window action.
        :raises UserError: on wrong job state, missing rights, a product
            outside the job BOM (or any product when the job has no BOM),
            or incomplete removed-part data.
        """
        self.ensure_one()
        job = self.job_id
        if job.state not in ("open", "in_progress"):
            raise UserError(
                self.env._(
                    "Consumed parts can only be added to an open job."
                )
            )
        if (
            not self.env.user._is_ncr_manager_or_admin()
            and job.operator_id != self.env.user
        ):
            raise UserError(
                self.env._(
                    "Only the technician or a manager can change lines "
                    "of %s.",
                    job.name,
                )
            )
        if not self.product_id:
            raise UserError(
                self.env._(
                    "Select the product of %(job)s first: consumption "
                    "rows come from the bill of materials.",
                    job=job.name,
                )
            )
        bom = resolve_job_bom(self.env, job.product_id, job.company_id)
        assert_job_bom_product(self.env, job, self.product_id)
        sudo_line = _bom_line_for_product(bom, self.product_id)
        assert_job_bom_line(self.env, job, sudo_line)
        product = self.product_id
        if not self.uom_id or self.uom_id != product.uom_id:
            self.uom_id = product.uom_id
        if not self.product_uom_qty or self.product_uom_qty <= 0:
            raise UserError(
                self.env._(
                    "Enter a positive changed quantity for %s.",
                    product.display_name,
                )
            )
        if not self.removed_mode:
            raise UserError(
                self.env._(
                    "Set how the removed part of %s is handled (scrap "
                    "or follow-up NCR).",
                    job.name,
                )
            )
        self.env["matiamobility.ncr.rework.line"].create(
            {
                "job_id": job.id,
                "bom_line_id": sudo_line.id,
                "product_id": product.id,
                "product_uom_qty": self.product_uom_qty,
                "uom_id": self.uom_id.id,
                "lot_id": self.lot_id.id or False,
                "source_location_id": self.source_location_id.id,
                "removed_mode": self.removed_mode or False,
            }
        )
        return {"type": "ir.actions.act_window_close"}
