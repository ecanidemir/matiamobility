# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Transfer a library criterion onto a replacement, then delete it.

A criterion referenced by plan lines cannot be deleted. This wizard
points every such line at the chosen replacement (copying its name and
default target, with the usual chatter note from the plan-line write
flow), then deletes the now-unused source.
"""

from odoo import api, fields, models
from odoo.exceptions import UserError


class QcCriterionTransfer(models.TransientModel):
    """Move a criterion's plan lines to a replacement and delete it."""

    _name = "matiamobility.qc.criterion.transfer"
    _description = "QC Criterion Transfer"

    criterion_id = fields.Many2one(
        string="Criterion",
        comodel_name="matiamobility.qc.criterion",
        required=True,
        readonly=True,
        ondelete="cascade",
        help="Criterion being transferred; deleted once its lines moved.",
    )
    replacement_id = fields.Many2one(
        string="Transfer To",
        comodel_name="matiamobility.qc.criterion",
        required=True,
        help="Active criterion that replaces the source criterion on "
        "every plan line. Lines receive its name and default target.",
    )
    plan_line_count = fields.Integer(
        string="Plan Lines",
        compute="_compute_plan_counts",
        readonly=True,
        help="Plan lines currently using the source criterion.",
    )
    plan_count = fields.Integer(
        string="Plans",
        compute="_compute_plan_counts",
        readonly=True,
        help="Plans containing at least one line with the source criterion.",
    )
    used_plan_products = fields.Text(
        string="Used in Plans",
        compute="_compute_plan_counts",
        readonly=True,
        help="Products whose plans use the criterion being transferred, "
        "sorted alphabetically.",
    )

    @api.depends("criterion_id")
    def _compute_plan_counts(self):
        """Count usage and list the products of the plans using the source.

        :return: None (writes computed fields).
        """
        for wizard in self:
            if wizard.criterion_id:
                lines = self.env["matiamobility.qc.plan.line"].with_context(
                    active_test=False
                ).search([("criterion_id", "=", wizard.criterion_id.id)])
                wizard.plan_line_count = len(lines)
                plans = lines.mapped("plan_id")
                wizard.plan_count = len(plans)
                product_names = sorted(
                    {
                        plan.product_tmpl_id.display_name
                        if plan.product_tmpl_id
                        else plan.display_name
                        for plan in plans
                    }
                )
                wizard.used_plan_products = (
                    "\n".join(product_names) if product_names else False
                )
            else:
                wizard.plan_line_count = 0
                wizard.plan_count = 0
                wizard.used_plan_products = False

    def action_transfer_and_delete(self):
        """Transfer all lines to the replacement, then delete the source.

        :raises UserError: when the source or replacement is gone, the
            replacement is the source itself, or it is inactive.
        :return: close-window action.
        """
        self.ensure_one()
        Criterion = self.env["matiamobility.qc.criterion"].with_context(
            active_test=False
        )
        source = Criterion.browse(self.criterion_id.id)
        if not source.exists():
            raise UserError(
                self.env._(
                    "Choose a criterion to transfer; it may have been "
                    "deleted already."
                )
            )
        replacement = Criterion.browse(self.replacement_id.id)
        if not replacement.exists():
            raise UserError(
                self.env._(
                    "Choose a replacement criterion; the selected one no "
                    "longer exists."
                )
            )
        if replacement == source:
            raise UserError(
                self.env._(
                    "The replacement must differ from the criterion being "
                    "transferred."
                )
            )
        if not replacement.active:
            raise UserError(
                self.env._(
                    "The replacement criterion is inactive; pick an active "
                    "criterion."
                )
            )
        lines = self.env["matiamobility.qc.plan.line"].with_context(
            active_test=False
        ).search([("criterion_id", "=", source.id)])
        if lines:
            lines.with_context(qc_allow_frozen_lines=True).write(
                {
                    "criterion_id": replacement.id,
                    "name": replacement.name,
                    "target_value": replacement.target_value or False,
                }
            )
        source.unlink()
        return {"type": "ir.actions.act_window_close"}
