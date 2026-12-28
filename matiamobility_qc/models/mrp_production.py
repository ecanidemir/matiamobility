# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Open an NCR from a manufacturing order."""

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class MrpProduction(models.Model):
    """Add the NCR button to manufacturing orders."""

    _inherit = "mrp.production"

    x_has_qc_plan = fields.Boolean(
        string="Has QC Plan",
        compute="_compute_x_has_qc_plan",
        store=False,
        help="Whether the product template has an active inspection plan. "
        "Technical view aid for the QC button; never stored.",
    )
    x_has_incoming_plan = fields.Boolean(
        string="Has Incoming Control Plan",
        compute="_compute_x_has_incoming_plan",
        store=False,
        help="Whether the template has an active incoming control or "
        "production control plan (final quality check on this order); "
        "drives the warehouse button.",
    )
    x_release_dt = fields.Datetime(
        string="Released to Operator",
        readonly=True,
        help="When the production manager released this order to the "
        "shop floor (quantity chosen, materials prepared).",
    )
    x_release_by = fields.Many2one(
        string="Released By",
        comodel_name="res.users",
        readonly=True,
        help="Manager who released this order to the operator page.",
    )
    x_release_qty = fields.Float(
        string="Release Qty",
        readonly=True,
        help="Quantity of the current release tranche, frozen at release.",
    )
    x_released_cum_qty = fields.Float(
        string="Released Total Qty",
        readonly=True,
        help="Cumulative released quantity over all tranches; never "
        "exceeds the order quantity. Revoking a tranche subtracts it.",
    )
    x_bom_operator_tracking = fields.Boolean(
        related="bom_id.x_operator_tracking",
        readonly=True,
        help="True when this order's bill is flagged for the operator page.",
    )
    x_qc_check_ids = fields.One2many(
        string="QC Checks",
        comodel_name="matiamobility.qc.check",
        inverse_name="production_id",
        readonly=True,
        help="Inspection checks recorded for this order.",
    )
    x_operator_summary = fields.Char(
        string="Operator Summary",
        compute="_compute_x_operator_summary",
        help="One-line operator/tracking summary for the manager review.",
    )

    @api.depends(
        "workorder_ids.x_operator_id",
        "workorder_ids.x_operator_minutes",
        "x_qc_check_ids.state",
        "x_qc_check_ids.verdict",
        "x_qc_check_ids.plan_id",
    )
    def _compute_x_operator_summary(self):
        """Summarize operator and tracking outcome for the manager.

        :return: None (writes computed field).
        """
        for order in self:
            parts = []
            operator_names = order.workorder_ids.mapped("x_operator_id.name")
            if operator_names:
                parts.append(
                    self.env._(
                        "Operator: %(names)s",
                        names=", ".join(sorted(set(operator_names))),
                    )
                )
            total_minutes = sum(order.workorder_ids.mapped("x_operator_minutes"))
            if total_minutes:
                parts.append(self.env._("%(min)g min", min=total_minutes))
            tracking = order.x_qc_check_ids.filtered(
                lambda c: c.plan_id.plan_type == "production_tracking"
            )
            if tracking:
                latest = tracking.sorted("id")[-1]
                if latest.state != "done":
                    word = self.env._("in progress")
                elif latest.verdict == "pass":
                    word = self.env._("passed")
                elif latest.verdict == "fail":
                    word = self.env._("failed")
                else:
                    word = self.env._("pending")
                parts.append(
                    self.env._(
                        "Tracking %(name)s: %(word)s (Repeat %(rep)d)",
                        name=latest.name,
                        word=word,
                        rep=latest.repeat_no,
                    )
                )
            order.x_operator_summary = (
                " · ".join(parts) if parts else self.env._("Not started yet")
            )

    def _check_release_permission(self):
        """Raise when the current user may not release/revoke.

        :raises UserError: when the user is neither production
            manager nor the order's responsible user.
        """
        if not (
            self.env.user.has_group("mrp.group_mrp_manager")
            or self.env.user == self.user_id
        ):
            raise UserError(
                self.env._(
                    "Only the production manager or the order responsible "
                    "can release this order."
                )
            )

    def action_release_to_operator(self):
        """Release a tranche of this order to the operator page.

        The manager first sets the quantity to produce now
        (``qty_producing``), checks component availability and prints
        the order form; releasing freezes that quantity as the
        tranche snapshot and stamps the hand-off. A new tranche may
        be released once the previous one is fully produced; until
        then the release can be revoked (see
        :meth:`action_revoke_release`). Only the production manager
        or the order's responsible user may release.

        :raises UserError: when the previous tranche is still open,
            wrong state, no quantity set, quantity exceeds the
            order total, or the user may not release.
        :return: True.
        """
        self.ensure_one()
        self._check_release_permission()
        if self.state not in ("confirmed", "progress"):
            raise UserError(
                self.env._("Only a confirmed order can be released.")
            )
        if not self.qty_producing or self.qty_producing <= 0:
            raise UserError(
                self.env._(
                    "Set the quantity to produce now (Qty Producing) "
                    "before releasing to the operator."
                )
            )
        if self.x_release_dt and self.qty_produced < self.x_released_cum_qty:
            raise UserError(
                self.env._(
                    "The previous release tranche is not produced yet. "
                    "Revoke it first if the operator has not started."
                )
            )
        tranche_qty = self.qty_producing
        new_cum = self.x_released_cum_qty + tranche_qty
        if new_cum > self.product_qty:
            raise UserError(
                self.env._(
                    "Released total (%(cum)s) would exceed the order "
                    "quantity (%(total)s).",
                    cum=new_cum,
                    total=self.product_qty,
                )
            )
        previous_cum = self.x_released_cum_qty
        self.write(
            {
                "x_release_dt": fields.Datetime.now(),
                "x_release_by": self.env.user.id,
                "x_release_qty": tranche_qty,
                "x_released_cum_qty": new_cum,
            }
        )
        if previous_cum:
            # New tranche: clear last tranche's operator stamps so the
            # operator starts fresh on this tranche.
            self.workorder_ids.write(
                {
                    "x_operator_id": False,
                    "x_operator_start_dt": False,
                    "x_operator_finish_dt": False,
                    "x_operator_minutes": 0.0,
                }
            )
        self.message_post(
            body=self.env._(
                "Released to the operator page: %(qty)s unit(s) "
                "(total released: %(cum)s/%(total)s).",
                qty=tranche_qty,
                cum=new_cum,
                total=self.product_qty,
            ),
            subtype_xmlid="mail.mt_note",
        )
        return True

    def action_revoke_release(self):
        """Revoke the current release tranche before work starts.

        Allowed only while no work order has started and the tranche
        was not produced yet; the cumulative released quantity is
        subtracted and the tranche can be re-released with another
        quantity afterwards. The chatter keeps the audit trail.

        :raises UserError: when nothing is released, work already
            started/produced, or the user may not revoke.
        :return: True.
        """
        self.ensure_one()
        self._check_release_permission()
        if not self.x_release_dt:
            raise UserError(self.env._("This order is not released."))
        if self.qty_produced >= self.x_released_cum_qty and self.x_released_cum_qty:
            raise UserError(
                self.env._(
                    "This tranche is already produced and cannot be revoked."
                )
            )
        if self.workorder_ids.filtered("x_operator_start_dt"):
            raise UserError(
                self.env._(
                    "The operator already started; reset the operator "
                    "stamp first, then revoke the release."
                )
            )
        revoked_qty = self.x_release_qty
        self.write(
            {
                "x_release_dt": False,
                "x_release_by": False,
                "x_release_qty": 0.0,
                "x_released_cum_qty": self.x_released_cum_qty - revoked_qty,
            }
        )
        self.message_post(
            body=self.env._(
                "Operator release revoked (was %(qty)s unit(s)).",
                qty=revoked_qty,
            ),
            subtype_xmlid="mail.mt_note",
        )
        return True

    def action_open_ncr(self):
        """Open the NCR wizard prefilled from this order.

        The button is hidden on cancelled orders; the guard below
        closes the RPC remainder with a concrete message.

        :return: wizard window action.
        :raises UserError: on a cancelled manufacturing order.
        """
        self.ensure_one()
        if self.state == "cancel":
            raise UserError(
                self.env._(
                    "Cannot open an NCR from a cancelled manufacturing "
                    "order."
                )
            )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Open NCR"),
            "res_model": "matiamobility.ncr.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_source_type": "production",
                "default_production_id": self.id,
            },
        }

    def action_open_qc_check(self):
        """Open the inspection check of this order (create if missing).

        The plan type comes from the ``qc_plan_type`` context key set
        by the entry buttons: the operator flow asks for production
        tracking, the warehouse flow for production control (the
        final quality check on the same order; its plan resolves to
        the product's incoming plan when no production control plan
        exists). Without context the tracking plan is used when one
        exists, else production control. The button is hidden without
        an active plan; the guard below closes the RPC remainder
        with a concrete message.

        :return: check form action.
        """
        self.ensure_one()
        # Serialize find-or-create against concurrent clicks.
        self.env.cr.execute(
            "SELECT id FROM mrp_production WHERE id = %s FOR UPDATE",
            (self.id,),
        )
        self.invalidate_recordset(
            ["qty_producing", "product_qty", "qty_produced"]
        )
        wanted_type = self.env.context.get("qc_plan_type")
        if not wanted_type:
            template = self.product_tmpl_id or self.product_id.product_tmpl_id
            has_tracking = bool(
                template
                and self.env["matiamobility.qc.plan"].sudo().search_count(
                    [
                        ("product_tmpl_id", "=", template.id),
                        ("plan_type", "=", "production_tracking"),
                        ("active", "=", True),
                    ],
                    limit=1,
                )
            )
            wanted_type = (
                "production_tracking" if has_tracking else "production_control"
            )
        check_model = self.env["matiamobility.qc.check"]
        checks = check_model.search(
            [("production_id", "=", self.id)]
        ).filtered(lambda c: c.plan_type == wanted_type)
        check = checks.filtered(lambda c: c.state == "draft")[:1]
        if not check:
            # Follow-up check for whatever the done checks of this
            # type do not cover yet (MO raised after the first check).
            covered = 0.0
            for sibling in checks.filtered(lambda c: c.state == "done"):
                qty = sibling.product_uom_qty
                if sibling.uom_id != sibling.product_id.uom_id:
                    qty = sibling.uom_id._compute_quantity(
                        qty, sibling.product_id.uom_id
                    )
                covered += qty
            if wanted_type in ("incoming", "production_control"):
                produced = (
                    self.qty_produced or self.qty_producing or self.product_qty or 0.0
                )
            else:
                produced = self.qty_producing or self.product_qty or 0.0
            remainder = produced - covered
            if remainder > 0:
                check = check_model.with_context(qc_plan_type=wanted_type).create(
                    {
                        "source_type": "production",
                        "production_id": self.id,
                        "product_id": self.product_id.id,
                        "product_uom_qty": remainder,
                        "uom_id": self.product_id.uom_id.id,
                        "company_id": self.company_id.id,
                    }
                )
            elif checks:
                check = checks[:1]
            else:
                raise UserError(
                    self.env._(
                        "Produce a quantity first, then open the QC check."
                    )
                )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("QC Check"),
            "res_model": "matiamobility.qc.check",
            "res_id": check.id,
            "view_mode": "form",
        }

    def button_mark_done(self):
        """Block closing while the order's QC lacks a pass (or concession).

        Runs before the controlled-produce wizard path, so both the wizard
        confirm and direct closes pass the same server-side gate (RPC-safe).
        A manager bypass leaves an audit note on the wizard confirm
        (which re-enters with ``skip_produce_wizard`` in context); the
        first click, which only opens the wizard, checks silently.

        :return: super result.
        """
        self._check_qc_gate(
            notify_bypass=bool(
                self.env.context.get("skip_produce_wizard")
            )
        )
        return super().button_mark_done()

    @api.depends("product_id", "product_tmpl_id")
    def _compute_x_has_qc_plan(self):
        """Flag orders whose template has an active inspection plan.

        The QC button shows only when a plan exists; hiding is
        display-only, the check guards stay the enforcing fallback.

        :return: None (writes computed fields).
        """
        plan_model = self.env["matiamobility.qc.plan"].sudo()
        for order in self:
            template = order.product_tmpl_id or order.product_id.product_tmpl_id
            order.x_has_qc_plan = bool(
                template
                and plan_model.search(
                    [
                        ("product_tmpl_id", "=", template.id),
                        ("plan_type", "in", ("incoming", "production_tracking")),
                        ("active", "=", True),
                    ],
                    limit=1,
                )
            )

    @api.depends("product_id", "product_tmpl_id")
    def _compute_x_has_incoming_plan(self):
        """Flag orders whose template has a control-pair plan.

        Incoming quality and production control form a pair (one
        control plan serves both flows), so either type enables the
        final quality check button on the order form.

        :return: None (writes computed fields).
        """
        plan_model = self.env["matiamobility.qc.plan"].sudo()
        for order in self:
            template = order.product_tmpl_id or order.product_id.product_tmpl_id
            order.x_has_incoming_plan = bool(
                template
                and plan_model.search(
                    [
                        ("product_tmpl_id", "=", template.id),
                        (
                            "plan_type",
                            "in",
                            ("incoming", "production_control"),
                        ),
                        ("active", "=", True),
                    ],
                    limit=1,
                )
            )
