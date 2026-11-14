# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Inspection plans per product template (revisioned)."""

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class QcPlan(models.Model):
    """Revisioned inspection plan: HTML instruction + PDF drawings + criteria."""

    _name = "matiamobility.qc.plan"
    _description = "QC Inspection Plan"
    _inherit = ["mail.thread"]
    _order = "product_tmpl_id, version desc"

    name = fields.Char(
        string="Plan Name",
        required=True,
        help="E.g. template code + revision.",
    )
    product_tmpl_id = fields.Many2one(
        string="Product Template",
        comodel_name="product.template",
        required=True,
        ondelete="cascade",
    )
    version = fields.Integer(
        string="Revision",
        required=True,
        default=1,
    )
    active = fields.Boolean(
        string="Active",
        default=True,
        help="Only one active plan per template; checks always use the active one.",
    )
    html_instruction = fields.Html(
        string="Instruction",
        sanitize=True,
        help="Work instruction shown to the inspector during the check.",
    )
    prepared_by = fields.Many2one(
        string="Prepared By",
        comodel_name="res.users",
        default=lambda self: self.env.user,
        readonly=True,
    )
    prepare_date = fields.Date(
        string="Preparation Date",
        default=fields.Date.context_today,
        readonly=True,
    )
    line_ids = fields.One2many(
        string="Criteria",
        comodel_name="matiamobility.qc.plan.line",
        inverse_name="plan_id",
    )

    _name_version_unique = models.Constraint(
        "UNIQUE(product_tmpl_id, version)",
        _("Plan revision must be unique per product template."),
    )

    @api.ondelete(at_uninstall=False)
    def _unlink_if_active(self):
        """Block deletion of the active plan; deactivate instead.

        Past checks keep their snapshot, but deleting the active plan
        would break the next check with a confusing error.

        :raises UserError: when an active plan is deleted.
        """
        if any(plan.active for plan in self):
            raise UserError(
                _("Deactivate the plan instead of deleting it.")
            )

    @api.constrains("product_tmpl_id", "active")
    def _check_single_active(self):
        """Enforce one active plan per template.

        :raises ValidationError: when a second active plan exists.
        """
        for plan in self:
            if plan.active and self.search_count(
                [
                    ("product_tmpl_id", "=", plan.product_tmpl_id.id),
                    ("active", "=", True),
                    ("id", "!=", plan.id),
                ]
            ):
                raise ValidationError(
                    _(
                        "Only one active plan is allowed for %(tmpl)s.",
                        tmpl=plan.product_tmpl_id.display_name,
                    )
                )


class QcPlanLine(models.Model):
    """One free-text inspection criterion of a plan."""

    _name = "matiamobility.qc.plan.line"
    _description = "QC Plan Criterion"
    _order = "sequence, id"

    plan_id = fields.Many2one(
        string="Plan",
        comodel_name="matiamobility.qc.plan",
        required=True,
        ondelete="cascade",
    )
    sequence = fields.Integer(string="Sequence", default=10)
    name = fields.Char(
        string="Criterion",
        required=True,
        help="E.g. burr check, label content, drawing dimension.",
    )
    note = fields.Char(
        string="Guidance",
        help="How to check this criterion.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Block criteria changes on inactive plans.

        :param vals_list: list of value dicts.
        :raises UserError: when the parent plan is inactive.
        :return: created recordset.
        """
        for vals in vals_list:
            if not vals.get("plan_id"):
                continue
            plan = self.env["matiamobility.qc.plan"].browse(
                vals.get("plan_id")
            )
            if not plan.exists():
                continue
            if not plan.active:
                raise UserError(
                    _("Criteria of an inactive plan cannot change.")
                )
        return super().create(vals_list)

    def write(self, vals):
        """Block criteria changes on inactive plans.

        :param vals: values to write.
        :raises UserError: when the parent plan is inactive.
        :return: True.
        """
        if any(not line.plan_id.active for line in self):
            raise UserError(
                _("Criteria of an inactive plan cannot change.")
            )
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_if_plan_inactive(self):
        """Block deletion from inactive plans.

        :raises UserError: when the parent plan is inactive.
        """
        if any(not line.plan_id.active for line in self):
            raise UserError(
                _("Criteria of an inactive plan cannot be deleted.")
            )
