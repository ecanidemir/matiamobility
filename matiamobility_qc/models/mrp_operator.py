# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Operator-page tracking flag on BoMs and work order operator stamps.

Quality managers flag which bills of materials run on the operator
page (Quality > Settings list). Flagged work orders get a simple
start/finish stamp with the operator-entered minutes; the official
duration is still written by the controlled produce wizard at close,
prefilled from the operator entry. No core work order timer is used.
"""

from xml.sax.saxutils import escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class StockMove(models.Model):
    """Component move extension: operator fire quantity and note."""

    _inherit = "stock.move"

    x_operator_fire_qty = fields.Float(
        string="Fire Qty",
        help="Component quantity scrapped during assembly, declared "
        "by the operator on the component row.",
    )
    x_operator_note = fields.Char(
        string="Operator Note",
        help="Operator note for this component (late-delivered lot "
        "number, remarks).",
    )
    x_lot_names = fields.Char(
        string="Lots",
        compute="_compute_x_lot_names",
        help="Reserved lot/serial numbers of this move.",
    )
    x_reserved_qty = fields.Float(
        string="Reserved",
        compute="_compute_x_reserved_qty",
        help="Reserved quantity of this move in the product unit of measure.",
    )

    @api.depends("move_line_ids.quantity", "move_line_ids.product_uom_id")
    def _compute_x_reserved_qty(self):
        """Sum reserved quantities converted to the product UoM.

        :return: None (writes computed field).
        """
        for move in self:
            total = 0.0
            for ml in move.move_line_ids:
                if ml.quantity and ml.quantity > 0:
                    total += ml.product_uom_id._compute_quantity(
                        ml.quantity, move.product_id.uom_id
                    )
            move.x_reserved_qty = total

    @api.constrains("x_operator_fire_qty")
    def _check_fire_qty(self):
        """Block negative fire quantities.

        :raises ValidationError: on negative values.
        """
        for move in self:
            if move.x_operator_fire_qty < 0:
                raise ValidationError(
                    self.env._("Fire quantity cannot be negative.")
                )

    @api.depends("move_line_ids.lot_id", "move_line_ids.quantity")
    def _compute_x_lot_names(self):
        """Join reserved lot names of the move.

        :return: None (writes computed field).
        """
        for move in self:
            names = []
            for ml in move.move_line_ids:
                if ml.lot_id and ml.quantity and ml.quantity > 0:
                    if ml.lot_id.name not in names:
                        names.append(ml.lot_id.name)
            move.x_lot_names = ", ".join(names)


class MrpBom(models.Model):
    """BoM extension: operator-page tracking flag and plan indicator."""

    _inherit = "mrp.bom"

    x_operator_tracking = fields.Boolean(
        string="Operator Page Tracking",
        help="When checked, work orders of this bill run on the operator "
        "page (start stamp, instruction, production tracking form). "
        "Unflagged bills keep the classic MO flow managed from the order.",
    )
    x_has_tracking_plan = fields.Boolean(
        string="Has Tracking Plan",
        compute="_compute_x_has_tracking_plan",
        help="True when the product has an active production tracking plan.",
    )

    @api.depends("product_tmpl_id")
    def _compute_x_has_tracking_plan(self):
        """Flag bills whose template has an active tracking plan.

        :return: None (writes computed field).
        """
        plans = self.env["matiamobility.qc.plan"].search(
            [
                ("product_tmpl_id", "in", self.mapped("product_tmpl_id").ids),
                ("plan_type", "=", "production_tracking"),
                ("active", "=", True),
            ]
        )
        planned_ids = set(plans.mapped("product_tmpl_id").ids)
        for bom in self:
            bom.x_has_tracking_plan = bom.product_tmpl_id.id in planned_ids


class MrpWorkorder(models.Model):
    """Work order extension: operator start/finish stamps and minutes."""

    _inherit = "mrp.workorder"

    x_operator_id = fields.Many2one(
        string="Operator",
        comodel_name="res.users",
        readonly=True,
        help="Operator who started this work order on the operator page.",
    )
    x_operator_start_dt = fields.Datetime(
        string="Operator Start",
        readonly=True,
        help="When the operator started this work order (status stamp only).",
    )
    x_operator_finish_dt = fields.Datetime(
        string="Operator Finish",
        readonly=True,
        help="When the operator declared this work order finished.",
    )
    x_operator_minutes = fields.Float(
        string="Operator Minutes",
        help="Minutes entered by the operator at finish; the produce "
        "wizard prefills the official duration from this value.",
    )
    @api.constrains("x_operator_minutes")
    def _check_operator_numbers(self):
        """Block negative operator minutes.

        :raises ValidationError: on negative values.
        """
        for wo in self:
            if wo.x_operator_minutes < 0:
                raise ValidationError(
                    self.env._("Operator minutes cannot be negative.")
                )
    x_operator_status = fields.Selection(
        string="Operator Status",
        selection=[
            ("not_started", "Not Started"),
            ("in_progress", "In Progress"),
            ("finished", "Finished"),
        ],
        compute="_compute_x_operator_status",
        store=True,
        help="Operator-page status derived from the start/finish stamps.",
    )
    x_product_display = fields.Char(
        string="Product",
        related="production_id.product_tmpl_id.display_name",
        readonly=True,
    )
    x_production_ref = fields.Char(
        string="Manufacturing Order",
        related="production_id.name",
        readonly=True,
    )
    x_qty_producing = fields.Float(
        string="Qty Producing",
        related="production_id.qty_producing",
        readonly=True,
    )
    x_product_qty = fields.Float(
        string="Qty To Produce",
        related="production_id.product_qty",
        readonly=True,
    )
    x_has_instruction = fields.Boolean(
        string="Has Instruction",
        related="production_id.product_tmpl_id.qc_has_instruction",
        readonly=True,
    )
    x_has_instruction_steps = fields.Boolean(
        string="Has Production Instruction",
        compute="_compute_x_instruction_lines",
        help="True when the ordered product has an approved "
        "production instruction plan to show under the components.",
    )
    x_instruction_steps_html = fields.Html(
        string="Production Instruction",
        compute="_compute_x_instruction_lines",
        help="Steps of the ordered product's approved instruction "
        "plan, shown inline under the components.",
    )

    @api.depends("production_id.product_tmpl_id")
    def _compute_x_instruction_lines(self):
        """Render the ordered product's approved instruction steps.

        Only approved revisions are operative: draft edits (even
        after a revision-number bump) stay invisible here until a
        manager approves them. Each step becomes a block: heading,
        all its photos (each linking to the full image), then the
        step text — mirroring the PDF step table layout.

        :return: None (writes computed fields).
        """
        plan_model = self.env["matiamobility.qc.plan"]
        for wo in self:
            template = wo.production_id.product_tmpl_id
            plan = plan_model.search(
                [
                    ("product_tmpl_id", "=", template.id),
                    ("plan_type", "=", "instruction"),
                    ("active", "=", True),
                    ("reviewed_by", "!=", False),
                ],
                order="version desc",
                limit=1,
            )
            wo.x_has_instruction_steps = bool(plan)
            if not plan:
                wo.x_instruction_steps_html = False
                continue
            blocks = []
            for idx, line in enumerate(plan.line_ids, 1):
                parts = [
                    '<div style="margin-bottom:28px"><h4>'
                    + escape(self.env._("Step %(n)d", n=idx))
                    + "</h4>"
                ]
                # Serve photos through Odoo's own image routes:
                # data: URIs are stripped by the HTML widget sanitizer.
                # step_photo_ids is ordered by (sequence, id).
                img_uris = [
                    f"/web/image/{photo._name}/{photo.id}/image"
                    for photo in line.step_photo_ids
                    if photo.image
                ]
                if not img_uris and line.step_image:
                    img_uris = [
                        "/web/image/%s/%s/step_image"
                        % ("matiamobility.qc.plan.line", line.id)
                    ]
                if img_uris:
                    thumbs = "".join(
                        f'<a href="{uri}" target="_blank">'
                        f'<img src="{uri}" '
                        'style="height:140px;width:auto;max-width:100%;'
                        'object-fit:contain;border-radius:4px;"/></a>'
                        for uri in img_uris
                    )
                    parts.append(
                        '<div style="display:flex;flex-wrap:wrap;'
                        f'gap:8px;margin:6px 0;">{thumbs}</div>'
                    )
                parts.append(f"<p>{escape(line.name or '')}</p></div>")
                blocks.append("".join(parts))
            wo.x_instruction_steps_html = "".join(blocks)
    x_tracking_info = fields.Char(
        string="Tracking Form",
        compute="_compute_x_tracking_info",
        help="Production tracking form state for this order.",
    )
    x_component_move_ids = fields.One2many(
        string="Components",
        comodel_name="stock.move",
        related="production_id.move_raw_ids",
        readonly=False,
        help="Component moves of the order, shown on the operator page "
        "with per-component fire quantity and note.",
    )
    x_finished_lot_info = fields.Char(
        string="Finished Lot/Serial",
        compute="_compute_x_finished_lot_info",
        help="Finished lot/serial numbers produced so far.",
    )

    @api.depends("x_operator_start_dt", "x_operator_finish_dt")
    def _compute_x_operator_status(self):
        """Derive the operator-page status from the stamps.

        :return: None (writes computed field).
        """
        for wo in self:
            if wo.x_operator_finish_dt:
                wo.x_operator_status = "finished"
            elif wo.x_operator_start_dt:
                wo.x_operator_status = "in_progress"
            else:
                wo.x_operator_status = "not_started"

    def _tracking_checks_by_production(self):
        """Map production ids to their latest tracking check.

        :return: dict mapping production id to check recordset.
        """
        productions = self.mapped("production_id")
        checks = self.env["matiamobility.qc.check"].search(
            [
                ("production_id", "in", productions.ids),
                ("plan_id.plan_type", "=", "production_tracking"),
            ],
            order="id desc",
        )
        result = {}
        for check in checks:
            result.setdefault(check.production_id.id, check)
        return result

    @api.depends("production_id")
    def _compute_x_tracking_info(self):
        """Summarize the tracking form state per work order.

        :return: None (writes computed field).
        """
        by_production = self._tracking_checks_by_production()
        for wo in self:
            check = by_production.get(wo.production_id.id)
            if not check:
                wo.x_tracking_info = self.env._("No tracking form yet")
            elif check.state == "done":
                wo.x_tracking_info = self.env._(
                    "Tracking form %(name)s: %(verdict)s",
                    name=check.name,
                    verdict=check.verdict,
                )
            else:
                done_lines = sum(
                    1 for line in check.line_ids if line.result != "unset"
                )
                wo.x_tracking_info = self.env._(
                    "Tracking form %(name)s: %(done)d/%(total)d tests (Repeat %(rep)d)",
                    name=check.name,
                    done=done_lines,
                    total=len(check.line_ids),
                    rep=check.repeat_no,
                )

    @api.depends("production_id")
    def _compute_x_finished_lot_info(self):
        """Show finished lot/serial numbers produced so far.

        :return: None (writes computed field).
        """
        for wo in self:
            names = wo.production_id.lot_producing_ids.mapped("name")
            wo.x_finished_lot_info = (
                ", ".join(names) if names else self.env._("Not produced yet")
            )

    def _get_or_create_tracking_check(self, plan_type="production_tracking"):
        """Return the order's tracking check, creating it when missing.

        Unlike the MO QC button, creation here uses the planned
        quantity so the form can open at work start, before anything
        was produced. The freeze still picks the tracking plan.

        :return: ``matiamobility.qc.check`` recordset (one record).
        """
        self.ensure_one()
        production = self.production_id
        checks = self.env["matiamobility.qc.check"].search(
            [
                ("production_id", "=", production.id),
                ("plan_id.plan_type", "=", plan_type),
            ],
            order="id desc",
        )
        draft = checks.filtered(lambda c: c.state == "draft")
        if draft:
            return draft[:1]
        if checks:
            return checks[:1]
        qty = (
            production.x_release_qty
            or production.qty_producing
            or production.product_qty
        )
        return self.env["matiamobility.qc.check"].with_context(
            qc_plan_type=plan_type
        ).create(
            {
                "source_type": "production",
                "production_id": production.id,
                "product_id": production.product_id.id,
                "product_uom_qty": qty,
                "uom_id": production.product_id.uom_id.id,
                "company_id": production.company_id.id,
            }
        )

    def action_operator_start(self):
        """Stamp the operator start on this work order.

        :raises UserError: when already started/finished, the bill is
            not flagged, or the order cannot be worked yet.
        """
        self.ensure_one()
        if self.x_operator_finish_dt:
            raise UserError(self.env._("This work order is already finished."))
        if self.x_operator_start_dt:
            raise UserError(self.env._("This work order is already started."))
        if self.state in ("done", "cancel"):
            raise UserError(
                self.env._("Only an open work order can be started.")
            )
        production = self.production_id
        if not production.bom_id.x_operator_tracking:
            raise UserError(
                self.env._(
                    "This bill is not flagged for the operator page "
                    "(Quality > Settings > Operator Tracking BoMs)."
                )
            )
        if production.state not in ("confirmed", "progress"):
            raise UserError(
                self.env._("Only a confirmed manufacturing order can be started.")
            )
        if not production.x_release_dt:
            raise UserError(
                self.env._(
                    "This order is not released to the operator page yet. "
                    "The production manager releases it first."
                )
            )
        self.write(
            {
                "x_operator_id": self.env.user.id,
                "x_operator_start_dt": fields.Datetime.now(),
            }
        )
        self._get_or_create_tracking_check()
        return True

    def action_operator_finish(self):
        """Finish the work order on the operator page.

        Requires the operator start stamp, a positive minute entry and
        a passed production tracking check for the order.

        :raises UserError: when any requirement is missing.
        """
        self.ensure_one()
        if not self.x_operator_start_dt:
            raise UserError(self.env._("Start the work order first."))
        if self.x_operator_finish_dt:
            raise UserError(self.env._("This work order is already finished."))
        if not self.x_operator_minutes or self.x_operator_minutes <= 0:
            raise UserError(
                self.env._("Enter the spent minutes before finishing.")
            )
        check = self._get_or_create_tracking_check()
        if check.state != "done" or check.verdict != "pass":
            # Not ready yet: take the operator straight to the form
            # instead of failing with a cryptic error.
            return self.action_open_operator_tracking()
        self.write({"x_operator_finish_dt": fields.Datetime.now()})
        return True

    def action_operator_reset(self):
        """Clear operator stamps (managers only).

        :raises UserError: when the user lacks the manager group.
        """
        self.ensure_one()
        if not self.env.user.has_group("mrp.group_mrp_manager"):
            raise UserError(
                self.env._("Only production managers can reset the operator stamp.")
            )
        self.write(
            {
                "x_operator_id": False,
                "x_operator_start_dt": False,
                "x_operator_finish_dt": False,
                "x_operator_minutes": 0.0,
            }
        )
        return True

    def action_open_operator_instruction(self):
        """Open the instruction PDF popup for this order's product.

        Always the PDF: when an active instruction-step plan exists
        its steps are shown inline on the operator form instead.

        :return: ``ir.actions.act_window`` dict.
        """
        self.ensure_one()
        template = self.production_id.product_tmpl_id
        return template.action_open_instruction_pdf()

    def action_open_operator_tracking(self):
        """Open (creating if needed) the order's tracking form.

        :return: ``ir.actions.act_window`` dict (form, current target).
        """
        self.ensure_one()
        check = self._get_or_create_tracking_check()
        return {
            "type": "ir.actions.act_window",
            "name": check.name,
            "res_model": "matiamobility.qc.check",
            "res_id": check.id,
            "view_mode": "form",
            "views": [[False, "form"]],
        }
