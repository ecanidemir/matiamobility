# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Inspection checks from receipts / manufacturing orders (one per MO)."""

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class QcCheck(models.Model):
    """One inspection execution against the active plan revision."""

    _name = "matiamobility.qc.check"
    _description = "QC Inspection Check"
    _inherit = ["mail.thread"]
    _order = "id desc"

    name = fields.Char(
        string="Check Number",
        default=lambda self: _("New"),
        copy=False,
        readonly=True,
        required=True,
        tracking=True,
    )
    state = fields.Selection(
        string="Status",
        selection=[("draft", "In Progress"), ("done", "Done")],
        default="draft",
        required=True,
        tracking=True,
    )
    source_type = fields.Selection(
        string="Source",
        selection=[
            ("picking", "Transfer"),
            ("production", "Manufacturing Order"),
        ],
        required=True,
    )
    picking_id = fields.Many2one(
        string="Source Transfer",
        comodel_name="stock.picking",
        readonly=True,
    )
    production_id = fields.Many2one(
        string="Source Manufacturing Order",
        comodel_name="mrp.production",
        readonly=True,
    )
    product_id = fields.Many2one(
        string="Product",
        comodel_name="product.product",
        required=True,
    )
    lot_id = fields.Many2one(
        string="Lot/Serial",
        comodel_name="stock.lot",
        domain="[('product_id', '=', product_id)]",
    )
    product_uom_qty = fields.Float(
        string="Checked Quantity",
        required=True,
        digits="Product Unit",
    )
    uom_id = fields.Many2one(
        string="Unit",
        comodel_name="uom.uom",
        required=True,
    )
    plan_id = fields.Many2one(
        string="Plan",
        comodel_name="matiamobility.qc.plan",
        readonly=True,
        help="Active plan at check time.",
    )
    plan_version = fields.Integer(
        string="Plan Revision",
        readonly=True,
        help="Frozen revision number for audit.",
    )
    plan_html = fields.Html(
        string="Instruction Snapshot",
        readonly=True,
        sanitize=True,
        help="Plan instruction frozen at check time.",
    )
    inspector_id = fields.Many2one(
        string="Inspector",
        comodel_name="res.users",
        default=lambda self: self.env.user,
        required=True,
    )
    check_date = fields.Date(
        string="Check Date",
        default=fields.Date.context_today,
        required=True,
    )
    verdict = fields.Selection(
        string="Verdict",
        selection=[
            ("pending", "Pending"),
            ("pass", "Pass"),
            ("fail", "Fail"),
        ],
        compute="_compute_verdict",
        store=True,
        tracking=True,
    )
    line_ids = fields.One2many(
        string="Criteria Results",
        comodel_name="matiamobility.qc.check.line",
        inverse_name="check_id",
    )
    ncr_ids = fields.One2many(
        string="Related NCRs",
        comodel_name="matiamobility.ncr",
        inverse_name="qc_check_id",
        readonly=True,
    )
    company_id = fields.Many2one(
        string="Company",
        comodel_name="res.company",
        required=True,
        default=lambda self: self.env.company,
    )

    _name_unique = models.Constraint(
        "UNIQUE(name)",
        _("Check number must be unique."),
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Assign the check sequence and freeze the active plan.

        :param vals_list: list of value dicts.
        :return: created recordset.
        """
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "matiamobility.qc.check"
                ) or _("New")
        records = super().create(vals_list)
        for check in records:
            check._freeze_plan()
        return records

    def _freeze_plan(self):
        """Copy the active template plan (revision + criteria) into the check.

        :raises UserError: when no active plan exists for the template.
        """
        self.ensure_one()
        template = self.product_id.product_tmpl_id
        plan = self.env["matiamobility.qc.plan"].search(
            [("product_tmpl_id", "=", template.id), ("active", "=", True)],
            limit=1,
        )
        if not plan:
            raise UserError(
                _(
                    "No active inspection plan for %(tmpl)s.",
                    tmpl=template.display_name,
                )
            )
        if not plan.line_ids:
            raise UserError(
                _(
                    "Plan %(plan)s has no criteria; ask the admin to add some.",
                    plan=plan.display_name,
                )
            )
        self.write(
            {
                "plan_id": plan.id,
                "plan_version": plan.version,
                "plan_html": plan.html_instruction,
            }
        )
        self.line_ids = [
            (
                0,
                0,
                {"criterion": line.name, "guidance": line.note},
            )
            for line in plan.line_ids
        ]

    @api.depends("line_ids.result")
    def _compute_verdict(self):
        """Derive the verdict from criterion results.

        Fail wins over pass; anything unset keeps pending.

        :return: None (writes computed fields).
        """
        for check in self:
            results = check.line_ids.mapped("result")
            if "fail" in results:
                check.verdict = "fail"
            elif results and all(result == "pass" for result in results):
                check.verdict = "pass"
            else:
                check.verdict = "pending"

    @api.ondelete(at_uninstall=False)
    def _unlink_if_closed(self):
        """Block deletion of finished checks or checks with NCRs.

        :raises UserError: when the check is done or has NCRs.
        """
        if any(
            check.state == "done" or check.ncr_ids for check in self
        ):
            raise UserError(
                _("Finished checks or checks with NCRs cannot be deleted.")
            )

    @api.constrains("production_id", "picking_id", "product_id", "lot_id")
    def _check_single_check(self):
        """Enforce one check per MO, and one per receipt/product/lot.

        Split serial MOs are separate records, so each gets its own check.

        :raises ValidationError: on duplicate checks.
        """
        for check in self:
            if check.production_id and self.search_count(
                [
                    ("production_id", "=", check.production_id.id),
                    ("id", "!=", check.id),
                ]
            ):
                raise ValidationError(
                    _(
                        "Manufacturing order %(mo)s already has a check.",
                        mo=check.production_id.display_name,
                    )
                )
            if check.picking_id and self.search_count(
                [
                    ("picking_id", "=", check.picking_id.id),
                    ("product_id", "=", check.product_id.id),
                    ("lot_id", "=", check.lot_id.id or False),
                    ("id", "!=", check.id),
                ]
            ):
                raise ValidationError(
                    _(
                        "This receipt line already has a check for %(product)s.",
                        product=check.product_id.display_name,
                    )
                )

    def action_finish(self):
        """Finish the check once every criterion has a result.

        :return: True.
        :raises UserError: when results are missing.
        """
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("Add at least one criterion result."))
        if any(line.result == "unset" for line in self.line_ids):
            raise UserError(
                _("Every criterion needs a pass/fail result.")
            )
        self.write({"state": "done"})
        return True

    def action_open_ncr(self):
        """Open the NCR wizard prefilled from this check.

        :return: wizard window action.
        """
        self.ensure_one()
        picking = self.picking_id
        production = self.production_id
        return {
            "type": "ir.actions.act_window",
            "name": _("Open NCR"),
            "res_model": "matiamobility.ncr.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_source_type": self.source_type,
                "default_picking_id": picking.id if picking else False,
                "default_production_id": production.id
                if production
                else False,
                "default_qc_check_id": self.id,
                "default_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product_id.id,
                            "product_uom_qty": self.product_uom_qty,
                            "uom_id": self.uom_id.id,
                            "lot_id": self.lot_id.id or False,
                        },
                    )
                ],
            },
        }


class QcCheckLine(models.Model):
    """One criterion result inside a check (plan snapshot)."""

    _name = "matiamobility.qc.check.line"
    _description = "QC Check Criterion Result"
    _order = "id"

    check_id = fields.Many2one(
        string="Check",
        comodel_name="matiamobility.qc.check",
        required=True,
        ondelete="cascade",
    )
    criterion = fields.Char(
        string="Criterion",
        required=True,
        readonly=True,
        help="Frozen from the plan revision.",
    )
    guidance = fields.Char(string="Guidance", readonly=True)
    result = fields.Selection(
        string="Result",
        selection=[
            ("unset", "Not Checked"),
            ("pass", "Pass"),
            ("fail", "Fail"),
        ],
        default="unset",
        required=True,
    )
    note = fields.Char(string="Note")

    @api.model_create_multi
    def create(self, vals_list):
        """Block results on finished checks.

        :param vals_list: list of value dicts.
        :raises UserError: when the parent check is done.
        :return: created recordset.
        """
        for vals in vals_list:
            if not vals.get("check_id"):
                continue
            check = self.env["matiamobility.qc.check"].browse(
                vals.get("check_id")
            )
            if not check.exists():
                continue
            if check.state != "draft":
                raise UserError(
                    _("Results of a finished check cannot change.")
                )
        return super().create(vals_list)

    def write(self, vals):
        """Block edits on finished checks.

        :param vals: values to write.
        :raises UserError: when the parent check is done.
        :return: True.
        """
        if any(line.check_id.state != "draft" for line in self):
            raise UserError(
                _("Results of a finished check cannot change.")
            )
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_if_check_done(self):
        """Block deletion from finished checks.

        :raises UserError: when the parent check is done.
        """
        if any(line.check_id.state != "draft" for line in self):
            raise UserError(
                _("Results of a finished check cannot be deleted.")
            )
