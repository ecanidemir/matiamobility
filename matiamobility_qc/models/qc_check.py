# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Inspection checks from receipts / manufacturing orders (one per MO)."""

import logging

from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..ncr_stock import is_trusted_migration

_logger = logging.getLogger(__name__)


class QcCheck(models.Model):
    """One inspection execution against the active plan revision."""

    _name = "matiamobility.qc.check"
    _description = "QC Inspection Check"
    _inherit = ["mail.thread"]
    _order = "id desc"

    name = fields.Char(
        string="Check Number",
        # pylint: disable-next=prefer-env-translation
        default=lambda self: _("New"),
        copy=False,
        readonly=True,
        required=True,
        tracking=True,
        help="Unique check number, assigned automatically.",
    )
    state = fields.Selection(
        string="Status",
        selection=[("draft", "In Progress"), ("done", "Done")],
        default="draft",
        required=True,
        tracking=True,
        help="Lifecycle stage: in progress or done.",
    )
    source_type = fields.Selection(
        string="Source",
        selection=[
            ("picking", "Transfer"),
            ("production", "Manufacturing Order"),
        ],
        required=True,
        help="Origin of the inspected quantity: receipt or manufacturing order.",
    )
    picking_id = fields.Many2one(
        string="Source Transfer",
        comodel_name="stock.picking",
        readonly=True,
        help="Transfer the checked quantity comes from, if any.",
    )
    production_id = fields.Many2one(
        string="Source MO",
        comodel_name="mrp.production",
        readonly=True,
        help="Manufacturing order the checked quantity comes from, if any.",
    )
    product_id = fields.Many2one(
        string="Product",
        comodel_name="product.product",
        required=True,
        help="Product inspected in this check.",
    )
    lot_id = fields.Many2one(
        string="Lot/Serial",
        comodel_name="stock.lot",
        domain="[('product_id', '=', product_id)]",
        help="Lot or serial inspected. Mandatory for tracked products.",
    )
    product_uom_qty = fields.Float(
        string="Checked Quantity",
        required=True,
        digits="Product Unit",
        help="Inspected quantity in the unit below.",
    )
    uom_id = fields.Many2one(
        string="Unit",
        comodel_name="uom.uom",
        required=True,
        help="Unit of the inspected quantity.",
    )
    plan_id = fields.Many2one(
        string="Plan",
        comodel_name="matiamobility.qc.plan",
        readonly=True,
        help="Active plan revision, assigned automatically from the "
        "product's active plan; cannot be picked or changed here.",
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
    plan_type = fields.Selection(
        string="Plan Type",
        selection=[
            ("incoming", "Incoming Control"),
            ("production_tracking", "Production Tracking"),
            ("production_control", "Production Control"),
        ],
        readonly=True,
        help="Usage type frozen at check time: receipts run as "
        "incoming control, the final manufacturing order check as "
        "production control (both resolve to the product's single "
        "control plan when the other type has no plan), and the "
        "producer's own tests as production tracking.",
    )
    traceability_info = fields.Text(
        string="Traceability Info",
        help="Component serials, lot numbers and firmware versions "
        "used in this unit/lot (production tracking forms).",
    )
    rework_note = fields.Text(
        string="Rework / Nonconformity Notes",
        help="Failure descriptions and rework performed before retest, "
        "with confirmation that performance is not negatively affected.",
    )
    repeat_no = fields.Integer(
        string="Repeat No",
        default=0,
        readonly=True,
        help="How often this form was retested after a failure "
        "(each rework cycle increments it).",
    )
    attempt_ids = fields.One2many(
        string="Attempts",
        comodel_name="matiamobility.qc.check.attempt",
        inverse_name="check_id",
        readonly=True,
        help="Failed attempts snapshot before each retest.",
    )

    def action_retest(self):
        """Snapshot the failed attempt and reset results for a retest.

        The failed tests and the rework note are frozen into an
        attempt record, the repeat counter increases and every line
        goes back to unset, so the same check record continues until
        it passes (or is finished as failed through the NCR path).

        :raises UserError: when not draft, nothing failed, or the
            rework note is empty.
        :return: True.
        """
        self.ensure_one()
        if self.state != "draft":
            raise UserError(self.env._("Only a draft check can be retested."))
        failed_lines = self.line_ids.filtered(lambda line: line.result == "fail")
        if not failed_lines:
            raise UserError(
                self.env._("Retest is available only after a failed test.")
            )
        if not (self.rework_note or "").strip():
            raise UserError(
                self.env._(
                    "Describe the failure and the rework in Rework / "
                    "Nonconformity Notes before retesting."
                )
            )
        failed_text = "\n".join(
            f"{line.criterion} ({line.note})" if line.note else line.criterion
            for line in failed_lines
        )
        self.env["matiamobility.qc.check.attempt"].create(
            {
                "check_id": self.id,
                "repeat_no": self.repeat_no + 1,
                "operator_id": self.env.user.id,
                "failed_tests": failed_text,
                "rework_note": self.rework_note,
            }
        )
        self.write({"repeat_no": self.repeat_no + 1})
        for line in self.line_ids:
            line.result = "unset"
        return True
    inspector_id = fields.Many2one(
        string="Inspector",
        comodel_name="res.users",
        default=lambda self: self.env.user,
        required=True,
        help="Inspector performing this check.",
    )
    check_date = fields.Date(
        string="Check Date",
        default=fields.Date.context_today,
        required=True,
        help="Date the check was performed.",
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
        help="Overall verdict, derived from the criterion results.",
    )
    finished_by = fields.Many2one(
        string="Finished By",
        comodel_name="res.users",
        readonly=True,
        help="Inspector who finished the check. Set automatically.",
    )
    finish_date = fields.Date(
        string="Finish Date",
        readonly=True,
        help="Date the check was finished. Set automatically.",
    )
    last_reminder_date = fields.Date(
        string="Last Reminder Date",
        readonly=True,
        copy=False,
        help="Last date the stale-check reminder mail was sent "
        "(internal bookkeeping for the daily reminder cron).",
    )
    line_ids = fields.One2many(
        string="Criteria Results",
        comodel_name="matiamobility.qc.check.line",
        inverse_name="check_id",
        help="Per-criterion results of this check.",
    )
    ncr_ids = fields.One2many(
        string="Related NCRs",
        comodel_name="matiamobility.ncr",
        inverse_name="qc_check_id",
        readonly=True,
        help="Nonconforming product records opened from this check.",
    )
    company_id = fields.Many2one(
        string="Company",
        comodel_name="res.company",
        required=True,
        default=lambda self: self.env.company,
        help="Company that owns the inspected quantity.",
    )

    _name_unique = models.Constraint(
        "UNIQUE(name)",
        # pylint: disable-next=prefer-env-translation
        _("Check number must be unique."),
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Assign the check sequence and freeze the active plan.

        The plan snapshot always comes from the product's active
        revision: any plan values in the call are dropped, so a check
        can never open with a picked plan.

        A check opens only from the QC button of a transfer or a
        manufacturing order, so every call must carry a real source
        link (``picking_id`` or ``production_id``); a bare manual
        create from the menu or the list is rejected here, where the
        view ``create="0"`` cannot be bypassed via RPC. Migrated
        history stays transportable through the trusted migration
        token only.

        :param vals_list: list of value dicts.
        :raises UserError: when the call has no source link.
        :return: created recordset.
        """
        trusted = is_trusted_migration(self.env)
        snapshot_kept = set()
        for index, vals in enumerate(vals_list):
            if not trusted:
                if vals.get("state") == "done" or vals.get(
                    "finished_by"
                ) or vals.get("finish_date"):
                    raise UserError(
                        self.env._(
                            "Checks open in draft; finishing stamps "
                            "them automatically."
                        )
                    )
                picking_id = vals.get("picking_id")
                production_id = vals.get("production_id")
                if not picking_id and not production_id:
                    raise UserError(
                        self.env._(
                            "Inspection checks open only from the QC "
                            "button of a transfer or a manufacturing "
                            "order; manual creation is disabled."
                        )
                    )
                if picking_id and not self.env["stock.picking"].browse(
                    picking_id
                ).exists():
                    raise UserError(
                        self.env._(
                            "The source transfer no longer exists; open "
                            "the check again from the transfer."
                        )
                    )
                if production_id and not self.env["mrp.production"].browse(
                    production_id
                ).exists():
                    raise UserError(
                        self.env._(
                            "The source manufacturing order no longer "
                            "exists; open the check again from the order."
                        )
                    )
                if not vals.get("company_id"):
                    if picking_id:
                        vals["company_id"] = self.env["stock.picking"].browse(
                            picking_id
                        ).company_id.id
                    elif production_id:
                        vals["company_id"] = self.env[
                            "mrp.production"
                        ].browse(production_id).company_id.id
            if vals.get("name", self.env._("New")) == self.env._("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "matiamobility.qc.check"
                ) or self.env._("New")
            if trusted and vals.get("plan_id"):
                # Historical snapshot transported verbatim.
                snapshot_kept.add(index)
                if not vals.get("plan_type"):
                    vals["plan_type"] = self.env[
                        "matiamobility.qc.plan"
                    ].browse(vals["plan_id"]).plan_type or False
            else:
                vals.pop("plan_id", None)
                vals.pop("plan_version", None)
                vals.pop("plan_html", None)
                vals.pop("plan_type", None)
        records = super().create(vals_list)
        for index, check in enumerate(records):
            if index not in snapshot_kept:
                check._freeze_plan()
        return records

    def write(self, vals):
        """Block changes to the frozen plan snapshot and finished checks.

        The plan fields are written once by the freeze step; any later
        change is rejected, so the audit trail keeps the revision the
        check actually ran against. A finished check is immutable except
        for the finish stamps: the QC gate reads exactly these fields,
        so post-hoc edits would rewrite history.

        :param vals: values to write.
        :raises UserError: when the plan snapshot is touched outside freeze.
        :return: True.
        """
        if vals.get("product_id") and not is_trusted_migration(self.env):
            for rec in self.filtered("plan_id"):
                if vals["product_id"] != rec.product_id.id:
                    raise UserError(
                        self.env._(
                            "The product cannot be changed once the plan is frozen."
                        )
                    )
        freeze_fields = ("plan_id", "plan_version", "plan_html")
        if any(field in vals for field in freeze_fields) and not is_trusted_migration(
            self.env
        ):
            if not self.env.context.get("qc_freeze_plan"):
                raise UserError(
                    self.env._(
                        "The inspection plan is assigned automatically "
                        "and cannot be changed."
                    )
                )
            # The context alone proves nothing: a freeze write must
            # carry exactly the active template plan's snapshot.
            for rec in self:
                template = rec.product_id.product_tmpl_id
                expected = rec._expected_active_plan(
                    template,
                    rec.production_id.id if rec.production_id else False,
                    self.env.context.get("qc_plan_type"),
                )
                expected_vals = {
                    "plan_id": expected.id or False,
                    "plan_version": expected.version or 0,
                    "plan_html": expected.html_instruction or False,
                }
                if not expected or any(
                    vals.get(field, expected_vals[field])
                    != expected_vals[field]
                    for field in freeze_fields
                ):
                    raise UserError(
                        self.env._(
                            "The inspection plan is assigned automatically "
                            "and cannot be changed."
                        )
                    )
        # State/stamp writes are finish-only: the exact stamp triple
        # under the finish context, from draft, with every criterion
        # resolved. Anything else (reopen, stamp rewrite, direct done
        # with forged stamps) is rejected.
        if "state" in vals or "finished_by" in vals or "finish_date" in vals:
            if is_trusted_migration(self.env):
                pass
            elif self.env.context.get("qc_finish_check") and any(
                rec.picking_id and rec.picking_id.state == "cancel"
                for rec in self
            ):
                raise UserError(
                    self.env._(
                        "This check belongs to a cancelled receipt and "
                        "cannot be finished."
                    )
                )
            elif not (
                self.env.context.get("qc_finish_check")
                and vals.get("state") == "done"
                and vals.get("finished_by") == self.env.user.id
                and vals.get("finish_date") == fields.Date.context_today(self)
                and set(vals) == {"state", "finished_by", "finish_date"}
                and all(rec.state == "draft" for rec in self)
                and all(
                    rec.line_ids
                    and all(
                        line.result != "unset" for line in rec.line_ids
                    )
                    for rec in self
                )
            ):
                raise UserError(
                    self.env._(
                        "A check can only be finished once all criteria "
                        "have results; finished checks cannot be changed."
                    )
                )
        if any(rec.state == "done" for rec in self) and not is_trusted_migration(
            self.env
        ):
            raise UserError(
                self.env._(
                    "Finished checks cannot be changed; open a new check "
                    "if a correction is needed."
                )
            )
        result = super().write(vals)
        for rec in self:
            if (
                rec.state == "done"
                and rec.verdict == "pass"
                and rec.picking_id
            ):
                try:
                    rec.picking_id._qc_attempt_pass_release(rec)
                except Exception:
                    _logger.warning(
                        "QC pass release attempt skipped for %s",
                        rec.name,
                        exc_info=True,
                    )
        return result

    def _expected_active_plan(self, template, production_id=False, wanted_type=None):
        """Pick the active plan a check of this template must freeze.

        An explicit ``wanted_type`` (context key ``qc_plan_type``, set
        by the entry buttons) forces that usage: the operator flow
        asks for production tracking, receipts for incoming quality,
        the final manufacturing order check for production control.
        Incoming and production control form a pair: a product
        normally has one control plan, so each of them resolves to
        the other type when its own type has no plan. Without a
        wanted type, manufacturing checks use the tracking plan when
        one exists and every other check uses the control pair,
        falling back to whichever type is active.

        :param template: product template record.
        :param production_id: source MO id, if any.
        :param wanted_type: forced plan type, or None for default pick.
        :return: plan recordset (empty when none is active).
        """
        plans = self.env["matiamobility.qc.plan"].search(
            [("product_tmpl_id", "=", template.id), ("active", "=", True)]
        )
        pair = ("incoming", "production_control")
        if wanted_type:
            types = [wanted_type]
            if wanted_type in pair:
                types.append(pair[0] if wanted_type == pair[1] else pair[1])
            candidates = plans.filtered(
                lambda plan: plan.plan_type in types
            )
            # Approved revisions are operative; drafts (e.g. a copy
            # started via Edit) only serve when nothing is approved.
            # Within each tier the wanted usage wins over its pair.
            for tier in (candidates.filtered("reviewed_by"), candidates):
                preferred = tier.filtered(
                    lambda plan: plan.plan_type == wanted_type
                )
                picked = (preferred or tier)[:1]
                if picked:
                    return picked
            return plans.browse()
        # Instruction plans are documents, never frozen into checks.
        plans = plans.filtered(
            lambda plan: plan.plan_type
            in ("incoming", "production_tracking", "production_control")
        )
        tracking = plans.filtered(
            lambda plan: plan.plan_type == "production_tracking"
        )
        control = plans.filtered(lambda plan: plan.plan_type in pair)
        incoming = plans.filtered(
            lambda plan: plan.plan_type == "incoming"
        )
        if production_id and tracking:
            return (tracking.filtered("reviewed_by") or tracking)[:1]
        if incoming:
            return (incoming.filtered("reviewed_by") or incoming)[:1]
        if control:
            return (control.filtered("reviewed_by") or control)[:1]
        return (tracking.filtered("reviewed_by") or tracking)[:1]

    def _freeze_plan(self):
        """Copy the active template plan (revision + criteria) into the check.

        :raises UserError: when no active plan exists for the template.
        """
        self.ensure_one()
        template = self.product_id.product_tmpl_id
        wanted_type = self.env.context.get("qc_plan_type") or False
        plan = self._expected_active_plan(
            template,
            self.production_id.id if self.production_id else False,
            wanted_type,
        )
        usage_type = (
            wanted_type
            if wanted_type
            in ("incoming", "production_tracking", "production_control")
            else plan.plan_type
        )
        if not plan:
            raise UserError(
                self.env._(
                    "No active inspection plan for %(tmpl)s; "
                    "open a plan first.",
                    tmpl=template.display_name,
                )
            )
        if not plan.line_ids:
            raise UserError(
                self.env._(
                    "Plan %(plan)s has no criteria; ask the admin to add some.",
                    plan=plan.display_name,
                )
            )
        self.with_context(qc_freeze_plan=True).write(
            {
                "plan_id": plan.id,
                "plan_version": plan.version,
                "plan_html": plan.html_instruction,
                "plan_type": usage_type,
            }
        )
        self.line_ids = [
            (
                0,
                0,
                {
                    "sequence": line.sequence,
                    "criterion": line.name,
                    "target_value": line.target_value,
                },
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
                self.env._("Finished checks or checks with NCRs cannot be deleted.")
            )

    @api.constrains("product_id", "plan_id")
    def _check_plan_template_match(self):
        """The frozen plan must belong to the checked product.

        :raises ValidationError: on a product/plan template mismatch.
        """
        for check in self:
            if check.plan_id and check.product_id and (
                check.plan_id.product_tmpl_id
                != check.product_id.product_tmpl_id
            ):
                raise ValidationError(
                    self.env._(
                        "The inspection plan does not belong to "
                        "%(product)s.",
                        product=check.product_id.display_name,
                    )
                )

    @api.constrains("product_id", "lot_id")
    def _check_lot_required(self):
        """Require a lot/serial on checks of tracked products.

        Mirrors the NCR line tracking rule: a tracked quantity cannot be
        inspected without naming the lot. MO-linked checks are exempt:
        the MO gate pools lots, so a lot-less check is by design there.

        :raises ValidationError: when a tracked product lacks a lot.
        """
        for check in self:
            if check.production_id:
                continue
            if check.product_id.tracking in ("lot", "serial") and not check.lot_id:
                raise ValidationError(
                    self.env._(
                        "Lot/serial is required for tracked product %(product)s.",
                        product=check.product_id.display_name,
                    )
                )

    @api.constrains("production_id", "picking_id", "product_id", "lot_id")
    def _check_single_check(self):
        """Enforce one check per MO, and one per receipt/product/lot.

        Split serial MOs are separate records, so each gets its own check.

        :raises ValidationError: on duplicate checks.
        """
        for check in self:
            if check.production_id:
                # One check per MO *per plan type*: the tracking form
                # (operator) and the warehouse incoming check coexist.
                check_type = check.plan_id.plan_type or False
                siblings = self.search(
                    [
                        ("production_id", "=", check.production_id.id),
                        ("id", "!=", check.id),
                    ]
                ).filtered(lambda s: (s.plan_id.plan_type or False) == check_type)
                if siblings:
                    # A second check is allowed only while the done
                    # checks do not yet cover what the MO produced
                    # (MO quantity raised after the first check).
                    covered = 0.0
                    for sibling in siblings.filtered(
                        lambda s: s.state == "done"
                    ):
                        qty = sibling.product_uom_qty
                        if sibling.uom_id != sibling.product_id.uom_id:
                            qty = sibling.uom_id._compute_quantity(
                                qty, sibling.product_id.uom_id
                            )
                        covered += qty
                    if check_type == "incoming":
                        # Warehouse check covers what was actually produced.
                        produced = (
                            check.production_id.qty_produced
                            or check.production_id.qty_producing
                            or check.production_id.product_qty
                            or 0.0
                        )
                    else:
                        produced = (
                            check.production_id.qty_producing
                            or check.production_id.product_qty
                            or 0.0
                        )
                    if covered >= produced:
                        raise ValidationError(
                            self.env._(
                                "Manufacturing order %(mo)s already has a "
                                "check covering its produced quantity.",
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
                    self.env._(
                        "This receipt line already has a check for %(product)s.",
                        product=check.product_id.display_name,
                    )
                )

    @api.constrains(
        "company_id", "picking_id", "production_id", "source_type"
    )
    def _check_company_matches_source(self):
        """A check lives in its source transfer/order's company.

        :raises ValidationError: on a company mismatch with the source.
        """
        for check in self:
            source_company = False
            if check.picking_id:
                source_company = check.picking_id.company_id
            elif check.production_id:
                source_company = check.production_id.company_id
            if source_company and check.company_id != source_company:
                raise ValidationError(
                    self.env._(
                        "The check company must match the source "
                        "transfer company."
                    )
                )

    @api.constrains("product_id", "picking_id")
    def _check_product_on_picking(self):
        """A receipt check can only inspect products on its transfer.

        :raises ValidationError: when the product is not on the picking.
        """
        for check in self:
            if not check.picking_id:
                continue
            picking = check.picking_id
            picking_products = picking.move_ids.filtered(
                lambda move: move.state != "cancel"
            ).product_id | picking.move_line_ids.product_id
            if check.product_id not in picking_products:
                raise ValidationError(
                    self.env._(
                        "The checked product is not on this transfer."
                    )
                )

    def action_mark_all_pass(self):
        """Mark every criterion as passed in one click.

        The operator then flips only the actually failed criteria
        back to fail. Draft checks only; finished checks stay frozen.

        :raises UserError: when the check is not a draft.
        :return: True.
        """
        self.ensure_one()
        if self.state != "draft":
            raise UserError(self.env._("Only a draft check can be marked."))
        self.line_ids.write({"result": "pass"})
        return True

    def action_finish(self):
        """Finish the check once every criterion has a result.

        :return: True.
        :raises UserError: when results are missing.
        """
        self.ensure_one()
        if not self.line_ids:
            raise UserError(self.env._("Add at least one criterion result."))
        if any(line.result == "unset" for line in self.line_ids):
            raise UserError(
                self.env._("Every criterion needs a pass/fail result.")
            )
        if self.picking_id and self.picking_id.state == "cancel":
            raise UserError(
                self.env._(
                    "This check belongs to a cancelled receipt and "
                    "cannot be finished."
                )
            )
        if self.state != "draft":
            raise UserError(
                self.env._("Only a draft check can be finished.")
            )
        self.with_context(qc_finish_check=True).write(
            {
                "state": "done",
                "finished_by": self.env.user.id,
                "finish_date": fields.Date.context_today(self),
            }
        )
        # Warehouse loop closed: notify the order responsible so the
        # production manager reviews both forms and closes the order.
        if (
            self.plan_type == "incoming"
            and self.production_id
            and self.verdict == "pass"
        ):
            activity_type = self.env.ref(
                "mail.mail_activity_data_todo", raise_if_not_found=False
            )
            self.env["mail.activity"].create(
                {
                    "res_model_id": self.env["ir.model"]._get_id("mrp.production"),
                    "res_id": self.production_id.id,
                    "activity_type_id": activity_type.id if activity_type else False,
                    "user_id": self.production_id.user_id.id,
                    "summary": self.env._(
                        "Warehouse QC passed: %(name)s", name=self.name
                    ),
                    "note": self.env._(
                        "Incoming check %(name)s passed. Review the "
                        "tracking and warehouse forms, then close the order.",
                        name=self.name,
                    ),
                    "date_deadline": fields.Date.today(),
                }
            )
        return True

    @api.model
    def _cron_stale_check_reminders(self):
        """Remind rule recipients when a draft check goes stale.

        Daily cron: a draft check waiting at least the
        ``qc_check_stale`` rule's reminder_days (measured from the
        last reminder, or creation before the first reminder)
        gets one grouped reminder mail, then again every
        reminder_days days. Inactive rules stay silent and are
        not stamped. Checks on cancelled sources are excluded:
        they can never be finished, so reminding would only
        noise the queue.

        :return: number of reminders sent.
        """
        today = fields.Date.context_today(self)
        rule = (
            self.env["matiamobility.ncr.notify.rule"]
            .sudo()
            ._ensure_stage("qc_check_stale")
        )
        if not rule.active:
            return 0
        days = rule.reminder_days if rule.reminder_days and rule.reminder_days > 0 else 3
        candidates = self.search([("state", "=", "draft")])
        sent = 0
        for rec in candidates:
            try:
                if rec.picking_id and rec.picking_id.state == "cancel":
                    continue
                if rec.production_id and rec.production_id.state == "cancel":
                    continue
                base = rec.last_reminder_date or (
                    rec.create_date.date() if rec.create_date else today
                )
                waiting = (today - base).days
                if waiting < days:
                    continue
                recipients = rec._stale_reminder_recipients(rule)
                if not recipients:
                    continue
                rec._send_stale_reminder(recipients, waiting)
                rec.sudo().write({"last_reminder_date": today})
                sent += 1
            except Exception:
                _logger.warning(
                    "Stale QC check reminder skipped for %s", rec.name,
                    exc_info=True,
                )
                continue
        return sent

    def _stale_reminder_recipients(self, rule):
        """Resolve the stale-check rule recipients for this check.

        Mirrors the NCR rule flags: managers from the NCR manager
        group, the inspector when Reporter is on, plus the rule's
        extra people; inactive and foreign-company users dropped.

        :param rule: the ``qc_check_stale`` notify rule record.
        :return: res.users recordset.
        """
        self.ensure_one()
        users = self.env.user.browse()
        if rule.to_managers:
            group = self.env.ref("matiamobility_qc.group_ncr_manager", raise_if_not_found=False)
            if group:
                users |= group.sudo().user_ids
        if rule.to_reporter and self.inspector_id:
            users |= self.inspector_id
        users |= rule.extra_user_ids
        company = self.company_id
        return users.sudo().filtered(
            lambda user: user.active
            and (not company or company.id in user.sudo().company_ids.ids)
        )

    def _send_stale_reminder(self, recipients, waiting_days):
        """Send one grouped reminder mail for this stale check.

        Same mechanics as the NCR notification email: one chatter
        message plus one outgoing mail for every recipient that
        has an email address.

        :param recipients: res.users recordset from the rule.
        :param waiting_days: days since creation/last reminder.
        :return: True.
        """
        self.ensure_one()
        source = (
            self.picking_id.display_name
            or self.production_id.display_name
            or ""
        )
        summary = self.env._(
            "Reminder: QC check waiting: %s", self.name
        )
        note = self.env._(
            "This QC check has been waiting %(days)s days without "
            "being finished. Product: %(product)s. Origin: "
            "%(origin)s. Please complete the inspection.",
            days=waiting_days,
            product=self.product_id.display_name,
            origin=source,
        )
        body = Markup("%s<br/>%s") % (escape(note), escape(self.name))
        sender = self.env.user
        partners = recipients.mapped("partner_id")
        message = (
            self.sudo()
            .env["mail.message"]
            .sudo()
            .create(
                {
                    "model": self._name,
                    "res_id": self.id,
                    "subject": summary,
                    "body": body,
                    "message_type": "user_notification",
                    "subtype_id": self.env.ref("mail.mt_note").id,
                    "author_id": sender.partner_id.id,
                    "email_from": sender.partner_id.email_formatted,
                    "partner_ids": [(6, 0, partners.ids)],
                }
            )
        )
        emailed = recipients.sudo().filtered(
            lambda user: (user.email or "").strip()
        )
        if emailed:
            mail = (
                self.env["mail.mail"]
                .sudo()
                .create(
                    {
                        "subject": summary,
                        "body_html": body,
                        "email_from": (
                            sender.partner_id.email_formatted
                            or self.env.company.email_formatted
                            or message.email_from
                        ),
                        "email_to": ", ".join(
                            user.email.strip() for user in emailed
                        ),
                        "recipient_ids": [(6, 0, partners.ids)],
                        "mail_message_id": message.id,
                        "auto_delete": False,
                    }
                )
            )
            self.env["mail.notification"].sudo().create(
                [
                    {
                        "mail_message_id": message.id,
                        "mail_mail_id": mail.id,
                        "res_partner_id": user.partner_id.id,
                        "mail_email_address": user.email.strip(),
                        "notification_type": "email",
                        "notification_status": "ready",
                    }
                    for user in emailed
                ]
            )
        return True

    def action_open_ncr(self):
        """Open the NCR wizard prefilled from this check.

        :return: wizard window action.
        :raises UserError: when the check did not fail.
        """
        self.ensure_one()
        if self.verdict != "fail":
            raise UserError(
                self.env._(
                    "An NCR can only be opened from a failed check."
                )
            )
        picking = self.picking_id
        production = self.production_id
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Open NCR"),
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
    _order = "sequence, id"

    check_id = fields.Many2one(
        string="Check",
        comodel_name="matiamobility.qc.check",
        required=True,
        ondelete="cascade",
        help="Parent inspection check.",
    )
    sequence = fields.Integer(
        string="Sequence",
        default=10,
        help="Line order in the check.",
    )
    criterion = fields.Char(
        string="Criterion",
        required=True,
        readonly=True,
        help="Frozen from the plan revision.",
    )
    target_value = fields.Char(
        string="Target Value",
        readonly=True,
        help="Target value frozen from the plan revision.",
    )
    result = fields.Selection(
        string="Result",
        selection=[
            ("unset", "Not Checked"),
            ("pass", "Pass"),
            ("fail", "Fail"),
        ],
        default="unset",
        required=True,
        help="Pass or fail for this criterion.",
    )
    note = fields.Char(
        string="Note",
        help="Finding or remark for this criterion.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Block results on finished checks.

        :param vals_list: list of value dicts.
        :raises UserError: when the parent check is done.
        :return: created recordset.
        """
        if is_trusted_migration(self.env):
            return super().create(vals_list)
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
                    self.env._("Results of a finished check cannot change.")
                )
        return super().create(vals_list)

    def write(self, vals):
        """Block edits on finished checks.

        :param vals: values to write.
        :raises UserError: when the parent check is done.
        :return: True.
        """
        if is_trusted_migration(self.env):
            return super().write(vals)
        if any(line.check_id.state != "draft" for line in self):
            raise UserError(
                self.env._("Results of a finished check cannot change.")
            )
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_if_check_done(self):
        """Block deletion from finished checks.

        :raises UserError: when the parent check is done.
        """
        if is_trusted_migration(self.env):
            return
        if any(line.check_id.state != "draft" for line in self):
            raise UserError(
                self.env._("Results of a finished check cannot be deleted.")
            )


class QcCheckAttempt(models.Model):
    """Snapshot of one failed attempt before a retest (audit trail)."""

    _name = "matiamobility.qc.check.attempt"
    _description = "QC Check Attempt"
    _order = "repeat_no desc"

    check_id = fields.Many2one(
        string="Check",
        comodel_name="matiamobility.qc.check",
        required=True,
        ondelete="cascade",
        help="Parent inspection check.",
    )
    repeat_no = fields.Integer(
        string="Repeat No",
        required=True,
        help="Retest number this snapshot belongs to.",
    )
    operator_id = fields.Many2one(
        string="Operator",
        comodel_name="res.users",
        readonly=True,
        help="User who triggered the retest.",
    )
    failed_tests = fields.Text(
        string="Failed Tests",
        readonly=True,
        help="Failed criteria (with notes) at the moment of the retest.",
    )
    rework_note = fields.Text(
        string="Rework / Nonconformity Notes",
        readonly=True,
        help="Rework explanation frozen at the moment of the retest.",
    )
