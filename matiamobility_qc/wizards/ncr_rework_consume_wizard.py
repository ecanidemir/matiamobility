# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Guided consumed-part entry for a rework job.

The wizard asks the two questions up front: which component is consumed,
and what happens to the defective part it replaces (nothing, scrap, or
a follow-up NCR). The consumed component must be a first-level line of
the repaired product's manufacturing BOM (own company first, otherwise
the other company's BOM); without any BOM no material can be consumed.
The follow-up NCR is opened at job finish, stock-free (the part has no
separate stock; it is tracked inside the parent unit).
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models.ncr_rework import (
    assert_job_bom_product,
    bom_allowed_products,
    resolve_job_bom,
)


class NcrReworkConsumeWizard(models.TransientModel):
    """Add one consumed component (and its removed part, if any)."""

    _name = "matiamobility.ncr.rework.consume.wizard"
    _description = "NCR Repair Consume Part"

    job_id = fields.Many2one(
        string="Repair Job",
        comodel_name="matiamobility.ncr.rework",
        required=True,
        readonly=True,
        help="Open job receiving this consumed part.",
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
        check_company=True,
        help="New component taken from stock.",
    )
    product_uom_qty = fields.Float(
        string="Quantity",
        required=True,
        digits="Product Unit",
        help="Consumed quantity in the line unit.",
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
        help="Required for lot/serial tracked components.",
    )
    source_location_id = fields.Many2one(
        string="Source Location",
        comodel_name="stock.location",
        required=True,
        help="Stock is taken from here into production.",
    )
    removed_mode = fields.Selection(
        string="Removed Part",
        selection=[
            ("scrap", "Scrap Removed Part"),
            ("ncr", "Open Follow-up NCR"),
        ],
        help="What happens to the defective part this component replaces: "
        "leave empty when there is none, scrap it (documentary), or open "
        "a follow-up NCR for it.",
    )
    removed_product_id = fields.Many2one(
        string="Removed Product",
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
        string="Removed Lot/Serial",
        comodel_name="stock.lot",
        domain="[('product_id', '=', removed_product_id)]",
        check_company=True,
        help="Lot or serial of the removed part, if known.",
    )

    @api.depends("job_id")
    def _compute_wizard_bom(self):
        """List the job BOM's first-level components for the product domain.

        :return: None (writes computed fields).
        """
        for wizard in self:
            bom = resolve_job_bom(
                self.env, wizard.job_id.product_id, wizard.job_id.company_id
            )
            wizard.bom_product_ids = bom_allowed_products(bom)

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

    def action_confirm(self):
        """Validate and create the consumption line on the job.

        :return: close-window action.
        :raises UserError: on wrong job state, missing rights, a product
            outside the job BOM (or any product when the job has no BOM),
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
        assert_job_bom_product(self.env, job, self.product_id)
        if not self.product_uom_qty or self.product_uom_qty <= 0:
            raise UserError(
                _(
                    "Enter a positive quantity for %s.",
                    self.product_id.display_name,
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
                        "Set the removed product of %s first.",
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
                "product_id": self.product_id.id,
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
