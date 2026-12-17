# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Inspection plans per product template (revisioned)."""

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

EQUIPMENT_SELECTION = [
    ("caliper", "Caliper"),
    ("micrometer", "Micrometer"),
    ("cmm", "CMM"),
    ("gauge", "Gauge"),
    ("other", "Other (see note)"),
]

SAMPLE_SIZE_SELECTION = [
    ("full_100", "100% Inspection"),
    ("per_lot_5", "5 per Lot"),
    ("per_lot_10", "10 per Lot"),
    ("aql", "AQL Plan"),
    ("fai", "First Piece Approval"),
    ("other", "Other (see note)"),
]


class QcPlan(models.Model):
    """Revisioned inspection plan: HTML instruction + PDF drawings + criteria."""

    _name = "matiamobility.qc.plan"
    _description = "QC Inspection Plan"
    _inherit = ["mail.thread"]
    _order = "product_tmpl_id, version desc"

    name = fields.Char(
        string="Plan Name",
        required=True,
        help="Format: <TEMPLATE CODE> Rev <N> (e.g. M3T2MN15 Rev 2). "
        "Imports set this automatically; keep the format when creating manually.",
    )
    product_tmpl_id = fields.Many2one(
        string="Product Template",
        comodel_name="product.template",
        required=True,
        ondelete="cascade",
        help="Product template this plan inspects.",
    )
    product_image_1920 = fields.Binary(
        string="Product Image",
        related="product_tmpl_id.image_1920",
        readonly=True,
        help="Product photo from the template, shown for recognition.",
    )
    # Selection mirrors product.template.qc_doc_group (qc_doc_matrix);
    # keep the two lists in sync. Only used to show/hide the Purchase tab.
    qc_group = fields.Selection(
        string="QC Product Group",
        selection=[
            ("manufactured", "Manufactured"),
            ("purchased", "Purchased"),
            ("subcontract", "Subcontracted"),
            ("subcontract_manufactured", "Subcontract & Manufactured"),
            ("other", "Other"),
        ],
        related="product_tmpl_id.qc_doc_group",
        readonly=True,
    )
    purchase_description = fields.Text(
        string="Purchase Description",
        related="product_tmpl_id.description_purchase",
        readonly=False,
        help="Purchase description of the template; editable here and "
        "kept in sync with the product.",
    )
    product_seller_ids = fields.One2many(
        string="Suppliers",
        comodel_name="product.supplierinfo",
        inverse_name="product_tmpl_id",
        related="product_tmpl_id.seller_ids",
        readonly=False,
        help="Registered suppliers of the template; add or remove lines here.",
    )
    version = fields.Integer(
        string="Revision",
        required=True,
        default=1,
        help="Revision number; every change opens a new revision.",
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
        help="User who prepared this revision. Set automatically.",
    )
    prepare_date = fields.Date(
        string="Preparation Date",
        default=fields.Date.context_today,
        readonly=True,
        help="Date the revision was prepared. Set automatically.",
    )
    reviewed_by = fields.Many2one(
        string="Reviewed By",
        comodel_name="res.users",
        readonly=True,
        help="Reviewer who approved this revision. "
        "Must differ from the preparer. Set automatically.",
    )
    review_date = fields.Date(
        string="Review Date",
        readonly=True,
        help="Date the revision was approved. Set automatically.",
    )
    line_ids = fields.One2many(
        string="Criteria",
        comodel_name="matiamobility.qc.plan.line",
        inverse_name="plan_id",
        help="Inspection criteria of this revision.",
    )

    _name_version_unique = models.Constraint(
        "UNIQUE(product_tmpl_id, version)",
        # pylint: disable-next=prefer-env-translation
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
                self.env._("Deactivate the plan instead of deleting it.")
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
                    self.env._(
                        "Only one active plan is allowed for %(tmpl)s.",
                        tmpl=plan.product_tmpl_id.display_name,
                    )
                )

    def write(self, vals):
        """Clear the approval when the revision content changes.

        A new instruction or new criteria means a new review is needed;
        the stamp drops so the revision cannot be used as approved.
        Inactive revisions are frozen: only (de)activation itself may
        touch them, never content.

        :param vals: values to write.
        :return: True.
        """
        if "html_instruction" in vals or "line_ids" in vals:
            vals["reviewed_by"] = False
            vals["review_date"] = False
        if set(vals) & {"html_instruction", "line_ids"} and not vals.get(
            "active"
        ):
            frozen = self.filtered(lambda plan: not plan.active)
            if frozen:
                raise UserError(
                    self.env._(
                        "Inactive plan revisions are frozen; open a new "
                        "revision to change the inspection."
                    )
                )
        return super().write(vals)

    def action_approve(self):
        """Approve this revision (reviewer must differ from the preparer).

        :return: True.
        :raises UserError: when already approved or reviewer is the preparer.
        """
        self.ensure_one()
        if self.reviewed_by:
            raise UserError(self.env._("This revision is already approved."))
        if self.prepared_by == self.env.user:
            raise UserError(
                self.env._("The reviewer must differ from the preparer.")
            )
        self.write(
            {
                "reviewed_by": self.env.user.id,
                "review_date": fields.Date.context_today(self),
            }
        )
        return True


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
        help="Parent inspection plan.",
    )
    sequence = fields.Integer(
        string="Sequence",
        default=10,
        help="Line order in the plan.",
    )
    criterion_id = fields.Many2one(
        string="Criterion Library",
        comodel_name="matiamobility.qc.criterion",
        ondelete="set null",
        help="Pick a standard criterion; its name and default target, "
        "tolerance, equipment, sample size and guidance are copied into "
        "this line and stay editable. Deactivating or deleting the "
        "library entry never changes this line.",
    )
    name = fields.Char(
        string="Criterion",
        required=True,
        help="E.g. burr check, label content, drawing dimension.",
    )
    target_value = fields.Char(
        string="Target Value",
        help="Nominal value for numeric criteria "
        "(e.g. 42.0 mm). Leave empty for attribute checks.",
    )
    tolerance = fields.Char(
        string="Tolerance",
        help="Allowed deviation around the target (e.g. +-0.1 mm).",
    )
    equipment = fields.Selection(
        string="Measuring Equipment",
        selection=EQUIPMENT_SELECTION,
        help="Tool used for this criterion; choose Other and describe it in the note when it is not listed.",
    )
    equipment_other = fields.Char(
        string="Other Equipment",
        help="Free-text tool name when the equipment list has no match; filled automatically for migrated values.",
    )
    sample_size = fields.Selection(
        string="Sample Size",
        selection=SAMPLE_SIZE_SELECTION,
        help="How many pieces to inspect; choose Other and describe it in the note when it is not listed.",
    )
    sample_size_other = fields.Char(
        string="Other Sample Size",
        help="Free-text sample description when the sample list has no match; filled automatically for migrated values.",
    )
    note = fields.Char(
        string="Guidance",
        help="How to check this criterion.",
    )

    @api.onchange("criterion_id")
    def _onchange_criterion_id(self):
        """Copy the picked library entry's defaults into this line.

        :return: None. Values stay editable afterwards; later library
            edits do not propagate into existing plan lines.
        """
        if self.criterion_id:
            self.name = self.criterion_id.name
            self.target_value = self.criterion_id.target_value
            self.tolerance = self.criterion_id.tolerance
            self.equipment = self.criterion_id.equipment
            self.equipment_other = self.criterion_id.equipment_other
            self.sample_size = self.criterion_id.sample_size
            self.sample_size_other = self.criterion_id.sample_size_other
            self.note = self.criterion_id.note

    def _clear_parent_approval(self):
        """Drop the approval stamp of approved parent plans.

        Criteria edits mean a new review is needed; the stamp drops so
        the revision cannot be used as approved.

        :return: None.
        """
        approved = self.mapped("plan_id").filtered("reviewed_by")
        if approved:
            approved.write({"reviewed_by": False, "review_date": False})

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
                    self.env._("Criteria of an inactive plan cannot change.")
                )
        records = super().create(vals_list)
        records._clear_parent_approval()
        return records

    def write(self, vals):
        """Block criteria changes on inactive plans.

        :param vals: values to write.
        :raises UserError: when the parent plan is inactive.
        :return: True.
        """
        if any(not line.plan_id.active for line in self):
            raise UserError(
                self.env._("Criteria of an inactive plan cannot change.")
            )
        res = super().write(vals)
        self._clear_parent_approval()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_if_plan_inactive(self):
        """Block deletion from inactive plans.

        :raises UserError: when the parent plan is inactive.
        """
        if any(not line.plan_id.active for line in self):
            raise UserError(
                self.env._("Criteria of an inactive plan cannot be deleted.")
            )
        self._clear_parent_approval()
