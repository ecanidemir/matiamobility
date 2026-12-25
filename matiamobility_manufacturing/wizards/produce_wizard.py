# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Controlled produce wizard: time + lot/serial + availability + QC gate.

Entry point is :meth:`mrp.production.button_mark_done` (both Produce and
Produce All call it in Odoo 19). Confirm writes durations, quantities and
lots, then delegates to the standard close so the built-in consumption and
backorder wizards still chain afterwards.
"""

import re
from collections import Counter, defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command
from odoo.tools import float_compare

_TEKRMD_SERIAL_RE = re.compile(r"^(\d{2})([A-L])(\d{2})([A-H])(\d{2})$")
_YWWNN_RE = re.compile(r"^(\d{2})(\d{2})(\d{2})$")


def _validate_tekrmd_serial(env, name):
    """Validate a TEKRMD finished-good serial (YY + month A-L + day + model A-H + seq).

    Format: 26J16B01 = year 26, month J, day 16, model B, 2nd unit that day.
    Length is fixed at 8; any other length fails the regex.

    @param env: environment used for the translated message.
    @param name: candidate serial string.
    @raises ValidationError: on any format violation.
    """
    match = _TEKRMD_SERIAL_RE.match(name or "")
    if not match:
        raise ValidationError(
            env._(
                "Serial '%(name)s' is invalid. TEKRMD format is 8 characters: "
                "YY + month (A-L) + day (01-31) + model (A-H) + sequence, "
                "e.g. 26J16B01.",
                name=name,
            )
        )
    day = int(match.group(3))
    seq = int(match.group(5))
    if not 1 <= day <= 31:
        raise ValidationError(
            env._("Serial '%(name)s' has an invalid day (01-31).", name=name)
        )
    if not 1 <= seq <= 99:
        raise ValidationError(
            env._("Serial '%(name)s' has an invalid sequence (01-99).", name=name)
        )


def _validate_ywwnn(env, name):
    """Validate a YYWWNN lot/serial (year + ISO week 01-53 + sequence).

    @param env: environment used for the translated message.
    @param name: candidate lot/serial string.
    @raises ValidationError: on any format violation.
    """
    match = _YWWNN_RE.match(name or "")
    if not match:
        raise ValidationError(
            env._(
                "Lot/serial '%(name)s' is invalid. Format is 6 digits: "
                "YY + week (01-53) + sequence, e.g. 264001.",
                name=name,
            )
        )
    week = int(match.group(2))
    if not 1 <= week <= 53:
        raise ValidationError(
            env._("Lot/serial '%(name)s' has an invalid week (01-53).", name=name)
        )


class ManufacturingProduceWizardWoLine(models.TransientModel):
    """One work order row with the actual time to record."""

    _name = "matiamobility.manufacturing.produce.wizard.wo.line"
    _description = "Controlled Produce Workorder Line"

    wizard_id = fields.Many2one(
        string="Wizard",
        comodel_name="matiamobility.manufacturing.produce.wizard",
        required=True,
        ondelete="cascade",
    )
    wo_id = fields.Many2one(
        string="Work Order",
        comodel_name="mrp.workorder",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    operation_id = fields.Many2one(
        string="Operation",
        comodel_name="mrp.routing.workcenter",
        related="wo_id.operation_id",
        readonly=True,
    )
    wo_display = fields.Char(
        string="Work Order",
        related="wo_id.display_name",
        readonly=True,
    )
    duration_expected = fields.Float(
        string="Expected (min)",
        related="wo_id.duration_expected",
        readonly=True,
    )
    wo_state = fields.Selection(
        string="WO State",
        related="wo_id.state",
        readonly=True,
    )
    duration = fields.Float(
        string="Actual (min)",
        required=True,
        help="Actual time in minutes; writes to the work order timeline.",
    )


class ManufacturingProduceWizardConsumedLine(models.TransientModel):
    """One consumed-move row with the lots actually used."""

    _name = "matiamobility.manufacturing.produce.wizard.consumed.line"
    _description = "Controlled Produce Consumed Line"

    wizard_id = fields.Many2one(
        string="Wizard",
        comodel_name="matiamobility.manufacturing.produce.wizard",
        required=True,
        ondelete="cascade",
    )
    move_id = fields.Many2one(
        string="Move",
        comodel_name="stock.move",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    product_id = fields.Many2one(
        string="Component",
        comodel_name="product.product",
        related="move_id.product_id",
        readonly=True,
    )
    tracking = fields.Selection(
        string="Tracking",
        related="product_id.tracking",
        readonly=True,
    )
    expected_qty = fields.Float(
        string="To Consume",
        readonly=True,
        help="Planned quantity for this produce run (move UoM).",
    )
    product_uom_id = fields.Many2one(
        string="Unit",
        comodel_name="uom.uom",
        related="move_id.product_uom",
        readonly=True,
    )
    lot_id = fields.Many2one(
        string="Lot",
        comodel_name="stock.lot",
        domain="[('id', 'in', available_lot_ids)]",
        help="Lot-tracked components: the lot consumed.",
    )
    lot_ids = fields.Many2many(
        string="Serials",
        comodel_name="stock.lot",
        relation="matiamobility_mfg_consume_lot_rel",
        column1="wizard_line_id",
        column2="lot_id",
        domain="[('id', 'in', available_lot_ids)]",
        help="Serial-tracked components: pick the consumed serials from stock.",
    )
    available_lot_ids = fields.Many2many(
        string="Available Lots",
        comodel_name="stock.lot",
        compute="_compute_available_lots",
        store=False,
        help="Lots of this component with stock at the source location.",
    )

    @api.depends("move_id", "move_id.product_id", "move_id.location_id")
    def _compute_available_lots(self):
        """List usable component lots: free stock plus this move's own lots.

        The dropdown offers only usable lots; picked serials are still
        validated at confirm (presence, stock).

        The field must stay in the view arch (even invisible): the web
        client only computes fields present in the arch spec, otherwise
        the dropdown sees an empty list.

        @return: None (writes computed fields).
        """
        for line in self:
            avail = line._available_lot_quantities()
            own = (
                line.move_id.move_line_ids.lot_id
                if line.move_id
                else self.env["stock.lot"]
            )
            line.available_lot_ids = self.env["stock.lot"].browse(list(avail)) | own

    @api.model
    def _available_lot_quantities(self, move=False):
        """Map free lots to free quantities for a move.

        Free means on-hand minus reserved by other moves; lots already on
        this move's lines are the caller's business (prefill/validation).

        Shared by the dropdown compute and the no-choice autofill in
        :meth:`ManufacturingProduceWizard.default_get`.

        @param move: ``stock.move`` (single) or False (uses the line's move).
        @return: {lot id: free quantity} with positive quantities only.
        """
        move = move or self.move_id
        totals = {}
        location = move.location_id if move else False
        if (
            move
            and move.product_id
            and location
            and location.usage == "internal"
        ):
            quants = (
                self.env["stock.quant"]
                .sudo()
                .search(
                    [
                        ("product_id", "=", move.product_id.id),
                        ("lot_id", "!=", False),
                        ("location_id", "child_of", location.id),
                    ]
                )
            )
            for quant in quants:
                entry = totals.setdefault(quant.lot_id.id, [quant.lot_id, 0.0])
                entry[1] += quant.quantity - quant.reserved_quantity
            totals = {
                lot_id: qty
                for lot_id, (lot, qty) in totals.items()
                if move.product_id.uom_id.compare(qty, 0.0) > 0
            }
        return totals


class ManufacturingProduceWizardByproductLine(models.TransientModel):
    """One by-product move row with the quantity to record."""

    _name = "matiamobility.manufacturing.produce.wizard.byproduct.line"
    _description = "Controlled Produce Byproduct Line"

    wizard_id = fields.Many2one(
        string="Wizard",
        comodel_name="matiamobility.manufacturing.produce.wizard",
        required=True,
        ondelete="cascade",
    )
    move_id = fields.Many2one(
        string="Move",
        comodel_name="stock.move",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    product_id = fields.Many2one(
        string="By-Product",
        comodel_name="product.product",
        related="move_id.product_id",
        readonly=True,
    )
    product_uom_id = fields.Many2one(
        string="Unit",
        comodel_name="uom.uom",
        related="move_id.product_uom",
        readonly=True,
    )
    quantity = fields.Float(
        string="Quantity",
        required=True,
    )


class ManufacturingProduceWizard(models.TransientModel):
    """Collect time, lots and checks, then run the standard close."""

    _name = "matiamobility.manufacturing.produce.wizard"
    _description = "Controlled MO Produce"

    mo_id = fields.Many2one(
        string="Manufacturing Order",
        comodel_name="mrp.production",
        required=True,
        readonly=True,
    )
    product_id = fields.Many2one(
        string="Product",
        comodel_name="product.product",
        related="mo_id.product_id",
        readonly=True,
    )
    product_tracking = fields.Selection(
        string="Finished Tracking",
        related="mo_id.product_tracking",
        readonly=True,
    )
    product_default_code = fields.Char(
        string="Product Code",
        related="product_id.default_code",
        readonly=True,
    )
    company_id = fields.Many2one(
        string="Company",
        comodel_name="res.company",
        related="mo_id.company_id",
        readonly=True,
    )
    qty_producing = fields.Float(
        string="Quantity Producing",
        readonly=True,
        digits="Product Unit",
    )
    manual_duration = fields.Float(
        string="Total Time (min)",
        help="Actual time for orders without work orders.",
    )
    open_wo_count = fields.Integer(
        string="Open Work Orders",
        compute="_compute_mo_flags",
        store=False,
    )
    sole_wo_id = fields.Many2one(
        string="Work Order",
        comodel_name="mrp.workorder",
        compute="_compute_mo_flags",
        store=False,
        readonly=True,
    )
    sole_prompt = fields.Char(
        string="Measured Time Question",
        compute="_compute_mo_flags",
        store=False,
        readonly=True,
    )
    sole_details = fields.Char(
        string="Workcenter and Operation",
        compute="_compute_mo_flags",
        store=False,
        readonly=True,
    )
    sole_duration = fields.Float(
        string="Actual Time (min)",
        help="Actual time for this run (total, must be above one minute).",
    )
    is_tekrmd = fields.Boolean(
        string="Is TEKRMD",
        compute="_compute_is_tekrmd",
        store=False,
    )
    has_workorders = fields.Boolean(
        string="Has Work Orders",
        compute="_compute_mo_flags",
        store=False,
    )
    workorder_line_ids = fields.One2many(
        string="Work Orders",
        comodel_name="matiamobility.manufacturing.produce.wizard.wo.line",
        inverse_name="wizard_id",
    )
    consumed_line_ids = fields.One2many(
        string="Components",
        comodel_name="matiamobility.manufacturing.produce.wizard.consumed.line",
        inverse_name="wizard_id",
    )
    byproduct_line_ids = fields.One2many(
        string="By-Products",
        comodel_name="matiamobility.manufacturing.produce.wizard.byproduct.line",
        inverse_name="wizard_id",
    )
    qc_status = fields.Char(
        string="QC Status",
        compute="_compute_qc",
        store=False,
        readonly=True,
    )
    qc_ok = fields.Boolean(
        string="QC OK",
        compute="_compute_qc",
        store=False,
    )
    qc_applies = fields.Boolean(
        string="QC Applies",
        compute="_compute_qc",
        store=False,
    )

    @api.model
    def default_get(self, fields_list):
        """Prefill quantity, work orders, components and by-products.

        @param fields_list: fields the client asked for.
        @return: defaults dict with O2M create commands.
        """
        res = super().default_get(fields_list)
        mo_id = self.env.context.get("default_mo_id") or res.get("mo_id")
        if not mo_id:
            return res
        mo = self.env["mrp.production"].browse(mo_id)
        if not mo.exists():
            return res
        remaining = mo.product_qty - mo.qty_produced
        qty = mo.qty_producing
        if mo.product_uom_id.compare(qty, 0.0) <= 0:
            qty = remaining
        if mo.product_uom_id.compare(qty, 0.0) < 0:
            qty = 0.0
        res["qty_producing"] = qty
        factor = qty / mo.product_qty if mo.product_uom_id.compare(mo.product_qty, 0.0) > 0 else 0.0
        open_wos = mo.workorder_ids.filtered(lambda w: w.state not in ("done", "cancel"))
        if "workorder_line_ids" in fields_list:
            wo_lines = []
            for wo in open_wos:
                wo_lines.append(
                    Command.create(
                        {
                            "wo_id": wo.id,
                            "duration": wo.duration,
                        }
                    )
                )
            if wo_lines:
                res["workorder_line_ids"] = wo_lines
        if "sole_duration" in fields_list and len(open_wos) == 1:
            res["sole_duration"] = open_wos.duration
            # Prefill from the operator page entry when present (the
            # manager confirms or edits it in the wizard before close).
            if (
                "x_operator_minutes" in open_wos._fields
                and open_wos.x_operator_minutes
            ):
                res["sole_duration"] = open_wos.x_operator_minutes
        if "consumed_line_ids" in fields_list:
            consumed = []
            line_model = self.env[
                "matiamobility.manufacturing.produce.wizard.consumed.line"
            ]
            for move in mo.move_raw_ids.filtered(lambda m: m.state not in ("done", "cancel")):
                expected = move.product_uom_qty * factor
                vals = {"move_id": move.id, "expected_qty": expected}
                tracking = move.product_id.tracking
                if tracking == "serial":
                    # Pre-fill what Odoo reserved: the user reviews/edits the
                    # picks instead of retyping, but an empty list still fails.
                    reserved = [
                        ml.lot_id.id
                        for ml in move.move_line_ids.sorted("id")
                        if ml.lot_id
                        and ml.product_uom_id.compare(ml.quantity, 0.0) > 0
                    ]
                    if reserved:
                        vals["lot_ids"] = [(6, 0, reserved)]
                    else:
                        # No reservation: when the available stock leaves no
                        # choice (exactly the needed single-unit serials),
                        # pre-fill them; any ambiguity stays manual.
                        units = move.product_uom._compute_quantity(
                            expected,
                            move.product_id.uom_id,
                            rounding_method="HALF-UP",
                        )
                        if move.product_id.uom_id.compare(units, round(units)) == 0:
                            avail = line_model._available_lot_quantities(move)
                            one_each = all(
                                move.product_id.uom_id.compare(qty, 1.0) == 0
                                for qty in avail.values()
                            )
                            if (
                                avail
                                and one_each
                                and len(avail) == int(round(units))
                            ):
                                vals["lot_ids"] = [(6, 0, sorted(avail))]
                elif tracking == "lot":
                    lots = move.move_line_ids.mapped("lot_id")
                    if len(lots) == 1:
                        vals["lot_id"] = lots.id
                    else:
                        # No reservation: a single stocked lot means no choice.
                        avail = line_model._available_lot_quantities(move)
                        if len(avail) == 1:
                            vals["lot_id"] = next(iter(avail))
                consumed.append(Command.create(vals))
            if consumed:
                res["consumed_line_ids"] = consumed
        if "byproduct_line_ids" in fields_list:
            byproducts = []
            for move in mo.move_byproduct_ids.filtered(lambda m: m.state not in ("done", "cancel")):
                qty_done = move.quantity
                if move.product_uom.compare(qty_done, 0.0) <= 0:
                    qty_done = move.product_uom_qty * factor
                byproducts.append(
                    Command.create({"move_id": move.id, "quantity": qty_done})
                )
            if byproducts:
                res["byproduct_line_ids"] = byproducts
        return res

    @api.depends("product_default_code")
    def _compute_is_tekrmd(self):
        """Flag TEKRMD finished goods (8-char serial rule applies).

        The format itself is enforced at confirm with a naming message;
        no banner is shown (user decision: warnings suffice).

        @return: None (writes computed fields).
        """
        for wizard in self:
            # Single decision point: TEKRMD finished goods use the 8-char
            # serial; everything else tracked uses YYWWNN.
            wizard.is_tekrmd = bool((wizard.product_default_code or "").startswith("TEKRMD"))

    @api.depends("mo_id", "qty_producing")
    def _compute_mo_flags(self):
        """Flag open work-order presence for view visibility.

        Open means neither done nor cancelled: only those accept time.
        A MO with only finished WO rows falls back to manual time.
        Also exposes the single-WO shortcut (no table for one row).

        @return: None (writes computed fields).
        """
        for wizard in self:
            open_wos = (
                wizard.mo_id.workorder_ids.filtered(
                    lambda w: w.state not in ("done", "cancel")
                )
                if wizard.mo_id
                else self.env["mrp.workorder"]
            )
            wizard.has_workorders = bool(open_wos)
            wizard.open_wo_count = len(open_wos)
            wizard.sole_wo_id = open_wos[:1].id if len(open_wos) == 1 else False
            wizard.sole_prompt = False
            wizard.sole_details = False
            if len(open_wos) == 1 and wizard.mo_id and wizard.mo_id.product_id:
                wizard.sole_prompt = self.env._(
                    "What is the measured time to produce %(qty)g %(uom)s of %(product)s?",
                    qty=wizard.qty_producing or 0.0,
                    uom=wizard.mo_id.product_uom_id.display_name,
                    product=wizard.mo_id.product_id.display_name,
                )
                wo = open_wos[:1]
                wizard.sole_details = self.env._(
                    "Workcenter: %(wc)s / Operation: %(op)s",
                    wc=wo.workcenter_id.display_name or "-",
                    op=wo.operation_id.display_name or wo.display_name,
                )

    @api.onchange("qty_producing")
    def _onchange_qty_producing(self):
        """Refresh component hints when the produce quantity changes.

        Lines were prefilled for the opening quantity; only the numeric
        hints refresh here, user-entered lots and serials are never touched.

        @return: None (writes onchange values).
        """
        mo = self.mo_id
        if not mo or mo.product_uom_id.compare(mo.product_qty, 0.0) <= 0:
            return
        factor = self.qty_producing / mo.product_qty
        for line in self.consumed_line_ids:
            move = line.move_id
            if not move:
                continue
            line.expected_qty = move.product_uom_qty * factor

    @api.depends("mo_id")
    def _compute_qc(self):
        """Report whether the QC gate is satisfied.

        Skipped when the QC module is absent. A plan for the product
        template requires a done check with a pass verdict.

        @return: None (writes computed fields).
        """
        for wizard in self:
            wizard.qc_applies = False
            wizard.qc_ok = True
            wizard.qc_status = self.env._("No QC plan: free to produce.")
            if "matiamobility.qc.check" not in self.env:
                continue
            if "matiamobility.qc.plan" not in self.env:
                continue
            if not wizard.mo_id or not wizard.mo_id.product_id:
                continue
            template = wizard.mo_id.product_id.product_tmpl_id
            plan = self.env["matiamobility.qc.plan"].sudo().search(
                [("product_tmpl_id", "=", template.id), ("active", "=", True)],
                limit=1,
            )
            if not plan:
                continue
            wizard.qc_applies = True
            check = self.env["matiamobility.qc.check"].sudo().search(
                [("production_id", "=", wizard.mo_id.id)], limit=1
            )
            if check and check.state == "done" and check.verdict == "pass":
                wizard.qc_ok = True
                wizard.qc_status = self.env._("QC passed (%(check)s).", check=check.display_name)
            elif check:
                wizard.qc_ok = False
                wizard.qc_status = self.env._(
                    "QC check %(check)s is not passed (state %(state)s, verdict %(verdict)s).",
                    check=check.display_name,
                    state=check.state,
                    verdict=check.verdict,
                )
            else:
                wizard.qc_ok = False
                wizard.qc_status = self.env._("QC plan exists but no check was run.")

    def action_open_qc(self):
        """Open the MO's QC check, creating it when missing.

        @return: check form action.
        @raises UserError: when the QC module is absent.
        """
        self.ensure_one()
        if "matiamobility.qc.check" not in self.env:
            raise UserError(self.env._("QC module is not installed."))
        check = self.env["matiamobility.qc.check"].search(
            [("production_id", "=", self.mo_id.id)], limit=1
        )
        if not check:
            check = self.env["matiamobility.qc.check"].create(
                {
                    "source_type": "production",
                    "production_id": self.mo_id.id,
                    "product_id": self.mo_id.product_id.id,
                    "product_uom_qty": self.mo_id.product_qty,
                    "uom_id": self.mo_id.product_uom_id.id,
                    "company_id": self.mo_id.company_id.id,
                }
            )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("QC Check"),
            "res_model": "matiamobility.qc.check",
            "res_id": check.id,
            "view_mode": "form",
            "target": "new",
        }

    def _check_guards(self, mo):
        """Validate state, quantity and the QC gate.

        @param mo: the manufacturing order (single).
        @return: remaining quantity in the MO UoM.
        @raises UserError: on guard violation.
        """
        if mo.state not in ("confirmed", "progress", "to_close"):
            raise UserError(
                self.env._("Order %(mo)s is not ready to produce (state %(state)s).",
                  mo=mo.display_name, state=mo.state)
            )
        if mo.product_uom_id.compare(self.qty_producing, 0.0) <= 0:
            raise UserError(self.env._("Producing quantity must be positive."))
        remaining = mo.product_qty - mo.qty_produced
        if mo.product_uom_id.compare(self.qty_producing, remaining) > 0:
            raise UserError(
                self.env._(
                    "Producing %(qty)s exceeds the remaining %(remaining)s.",
                    qty=self.qty_producing,
                    remaining=remaining,
                )
            )
        # QC gate removed (locked 2026-11-12): production no longer waits for QC.
        return remaining

    @api.model
    def _check_availability(self, mo, factor):
        """Hard stop when components on hand cannot cover this run.

        Free stock (on-hand minus every reservation) plus this run's
        own reserved share must cover the need: another order's
        reservation never counts beyond the held cap, but the run
        is never blocked by its own. Own lines count whether
        picked or not, capped at
        the total reservation held on the in-scope quants: picking on
        the order form writes picked lines, and excluding them counted
        the run's own reservation against itself (WHTR/MO/26-00049-002:
        14 picked and selected, free 12, need 14 falsely reported
        short), while the cap keeps manual picked inflation from
        creating credit beyond what is actually held. Mirrors the
        negative-stock block language (product / location / on-hand /
        need). All shortages are collected and
        reported in a single error so one fix cycle covers every
        missing component (staging WHUS/MO/26-00071 showed one-by-one
        raises hiding the next shortage). A single shortage keeps the
        original one-move message.

        @param mo: the manufacturing order (single).
        @param factor: share of the full order this run produces.
        @raises ValidationError: on any shortage.
        """
        quant_model = self.env["stock.quant"].sudo()
        short = []
        for move in mo.move_raw_ids.filtered(lambda m: m.state not in ("done", "cancel")):
            product = move.product_id
            if not product or not move.is_storable:
                continue
            if not move.location_id or move.location_id.usage != "internal":
                continue
            demand = move.product_uom_qty * factor
            if move.product_uom.compare(demand, 0.0) <= 0:
                continue
            need = move.product_uom._compute_quantity(
                demand, product.uom_id, rounding_method="HALF-UP"
            )
            quants = quant_model.search(
                [
                    ("product_id", "=", product.id),
                    ("location_id", "child_of", move.location_id.id),
                ]
            )
            held = sum(quants.mapped("reserved_quantity"))
            usable = sum(quants.mapped("quantity")) - held
            # Own lines count whether picked or not (the order form
            # writes picked selections), but never beyond the
            # reservation actually held on the in-scope quants: a
            # manually inflated picked line is a plan, not stock.
            own_qty = 0.0
            for line in move.move_line_ids:
                if line.product_uom_id.compare(line.quantity, 0.0) <= 0:
                    continue
                own_qty += line.product_uom_id._compute_quantity(
                    line.quantity, move.product_uom, rounding_method="HALF-UP"
                )
            own_credit = move.product_uom._compute_quantity(
                own_qty, product.uom_id, rounding_method="HALF-UP"
            )
            usable += min(own_credit, held)
            if product.uom_id.compare(usable - need, 0.0) < 0:
                short.append((product, move.location_id, need, usable))
        if short:
            items = "\n".join(product.display_name for product, _loc, _need, _on in short)
            raise ValidationError(
                self.env._(
                    "To start production, all components must be in stock. "
                    "Supply the missing quantities, then press Produce again."
                    "\n\nShortages:\n%(items)s",
                    items=items,
                )
            )

    def _write_workorder_times(self):
        """Validate actual times (> 1 min), then start/finish and set them.

        Locked 2026-11-12: every open work order gets ``button_start()``
        (unless already running), then ``button_finish()``, and only then
        the entered duration is written. Whether the native timeline shows
        the full span is verified on staging via ``time_ids``.
        Single-WO orders use the plain ``sole_duration`` field (no table);
        multi-WO orders use the line list.

        @raises UserError: when a time is missing or not above one minute.
        """
        self._compute_mo_flags()
        if self.open_wo_count == 1 and self.sole_wo_id:
            wo = self.sole_wo_id
            if wo.state not in ("done", "cancel"):
                if float_compare(self.sole_duration, 1.0, precision_digits=2) <= 0:
                    raise UserError(
                        self.env._(
                            "Enter the time spent on %(wo)s (minutes, above one minute).",
                            wo=wo.display_name,
                        )
                    )
                if wo.state != "progress":
                    wo.button_start()
                wo.button_finish()
                if float_compare(wo.duration, self.sole_duration, precision_digits=2) != 0:
                    wo.write({"duration": self.sole_duration})
            return
        for line in self.workorder_line_ids:
            if line.wo_id.state in ("done", "cancel"):
                continue
            if float_compare(line.duration, 1.0, precision_digits=2) <= 0:
                raise UserError(
                    self.env._(
                        "Enter the time spent on %(wo)s (minutes, above one minute).",
                        wo=line.wo_id.display_name,
                    )
                )
        for line in self.workorder_line_ids:
            wo = line.wo_id
            if wo.state in ("done", "cancel"):
                continue
            if wo.state != "progress":
                wo.button_start()
            wo.button_finish()
            if float_compare(wo.duration, line.duration, precision_digits=2) != 0:
                wo.write({"duration": line.duration})

    def _find_or_create_lot(self, product, name):
        """Reuse an existing lot or create it (company-aware).

        @param product: ``product.product`` (single).
        @param name: lot/serial name.
        @return: ``stock.lot`` record.
        """
        lot = self.env["stock.lot"].search(
            [
                ("name", "=", name),
                ("product_id", "=", product.id),
                "|",
                ("company_id", "=", False),
                ("company_id", "=", self.mo_id.company_id.id),
            ],
            limit=1,
        )
        if lot:
            return lot
        return self.env["stock.lot"].create(
            {
                "name": name,
                "product_id": product.id,
                "company_id": self.mo_id.company_id.id,
            }
        )

    def _apply_finished_lots(self, mo):
        """Concurrency re-guard for the finished lots/serials (decision 2026-11-12).

        The single implementation lives in :meth:`_check_finished_preset`
        (single source: ``lot_producing_ids`` on the MO form); this is its
        second call site, not a second implementation. The pre-window
        :meth:`_precheck_produce` is the user-facing gate: when it fails
        the window never opens, so a failure here can only mean the lots
        were edited while the window was open — a new violation, never the
        same error shown twice. The confirm-time call is kept (not
        removed) because the wizard never writes ``lot_producing_ids`` and
        a concurrent form edit would otherwise slip invalid serials into
        the close.

        @param mo: the manufacturing order (single).
        @raises ValidationError: on missing or malformed lots/serials.
        """
        self._check_finished_preset(mo, self.qty_producing)

    @api.model
    def _precheck_produce(self, mo):
        """Light sequential guards before the duration window opens.

        Order (locked 2026-11-12): stock availability, reservations and
        picked lots on the order form, picked-lot cover, then the finished
        lot/serial preset. Anything failing raises and the duration window
        never opens, so the user fixes reservations before entering time.
        Confirm re-runs the same checks because the data may change while
        the window is open.

        @param mo: the manufacturing order (single).
        @return: effective producing quantity.
        @raises UserError/ValidationError: on guard violation.
        """
        remaining = mo.product_qty - mo.qty_produced
        qty = mo.qty_producing
        if mo.product_uom_id.compare(qty, 0.0) <= 0:
            qty = remaining
        factor = qty / mo.product_qty if mo.product_uom_id.compare(mo.product_qty, 0.0) > 0 else 0.0
        self._check_availability(mo, factor)
        self._check_form_lots(mo, qty)
        self._check_form_lot_stock(mo)
        self._check_finished_preset(mo, qty)
        return qty

    @api.model
    def _check_finished_preset(self, mo, qty):
        """Validate the finished lot/serial already set on the order form.

        @param mo: the manufacturing order (single).
        @param qty: effective producing quantity.
        @raises ValidationError: on missing or malformed lots/serials.
        """
        product = mo.product_id
        tracking = mo.product_tracking
        if tracking == "none" or not product:
            return
        lots = mo.lot_producing_ids.filtered(lambda l: l.product_id == product)
        if tracking == "lot":
            if len(lots) != 1:
                raise ValidationError(
                    self.env._(
                        "A lot number is required for this product. Create one "
                        'with the "Generate Lot" button or enter it manually, '
                        "then press Produce again."
                    )
                )
            _validate_ywwnn(self.env, lots.name)
            return
        serials = sorted(set(lots.mapped("name")))
        expected = mo.product_uom_id._compute_quantity(
            qty, product.uom_id, rounding_method="HALF-UP"
        )
        if product.uom_id.compare(len(serials), expected) != 0:
            raise ValidationError(
                self.env._(
                    "A serial number is required for this product. Create one "
                    'with the "Generate Serial" button or enter it manually, '
                    "then press Produce again."
                )
            )
        check = _validate_tekrmd_serial
        code = product.default_code or ""
        if not (
            code.startswith("TEKRMD")
            and len(code) >= 2
            and code[-2:].isdigit()
            and 1 <= int(code[-2:]) <= 8
        ):
            check = _validate_ywwnn
        for serial in serials:
            check(self.env, serial)

    def _check_form_lots(self, mo, qty_producing=None):
        """Validate reservations and lots on the order's own move lines.

        Components are selected on the MO form (not in this wizard):
        every open storable move with demand must be reserved
        (quantity set, i.e. Check availability ran) and every tracked
        line must carry its lot/serial. All missing moves are collected
        and reported in a single error (staging WHUS/MO/26-00071 showed
        one-by-one raises hiding the next shortage): reservations raise
        first as one UserError, then lot/serial shortfalls as one
        ValidationError. Single-item failures keep the original messages.

        @param mo: the manufacturing order (single).
        @param qty_producing: run quantity; defaults to the wizard value
            (pre-window checks pass the pre-window quantity explicitly
            since no wizard record exists there yet).
        @raises UserError/ValidationError: on missing reservation or lots.
        """
        qty = qty_producing if qty_producing is not None else self.qty_producing
        unreserved = []
        lot_missing = []
        serial_short = []
        for move in mo.move_raw_ids.filtered(lambda m: m.state not in ("done", "cancel")):
            product = move.product_id
            if not product or not move.is_storable:
                continue
            if not move.location_id or move.location_id.usage != "internal":
                continue
            if move.product_uom.compare(move.product_uom_qty, 0.0) <= 0:
                continue
            lines = move.move_line_ids.filtered(
                lambda ml: ml.product_uom_id.compare(ml.quantity, 0.0) > 0
            )
            if not lines:
                unreserved.append(product.display_name)
                continue
            tracking = product.tracking
            if tracking == "none":
                continue
            if tracking == "lot":
                if any(not ml.lot_id for ml in lines):
                    lot_missing.append(product.display_name)
                continue
            units = move.product_uom._compute_quantity(
                move.product_uom_qty, product.uom_id, rounding_method="HALF-UP"
            )
            if mo.product_uom_id.compare(mo.product_qty, 0.0) > 0:
                units = units * qty / mo.product_qty
            lotted = sum(
                ml.product_uom_id._compute_quantity(
                    ml.quantity, product.uom_id, rounding_method="HALF-UP"
                )
                for ml in lines
                if ml.lot_id
            )
            if product.uom_id.compare(lotted, units) < 0:
                serial_short.append((product, units, lotted))
        if unreserved:
            raise UserError(
                self.env._(
                    "To start production, all components must be reserved. "
                    "Please run Check availability first, then press Produce again."
                    "\n\nMissing:\n%(products)s",
                    products="\n".join(unreserved),
                )
            )
        if lot_missing or serial_short:
            if not serial_short and len(lot_missing) == 1:
                raise ValidationError(
                    self.env._(
                        "Lot is required for %(product)s.",
                        product=lot_missing[0],
                    )
                )
            if not lot_missing and len(serial_short) == 1:
                product, units, have = serial_short[0]
                raise ValidationError(
                    self.env._(
                        "%(product)s needs %(units)g serial(s) for this run, only %(have)g picked.",
                        product=product.display_name,
                        units=units,
                        have=have,
                    )
                )
            items = list(lot_missing) + [
                self.env._(
                    "%(product)s (needs %(units)g serial(s), picked %(have)g)",
                    product=product.display_name,
                    units=units,
                    have=have,
                )
                for product, units, have in serial_short
            ]
            raise ValidationError(
                self.env._(
                    "Missing lots/serials for this run: %(items)s.",
                    items=", ".join(items),
                )
            )

    def _check_form_lot_stock(self, mo):
        """Block when picked lots cannot cover their lines.

        Product-level availability may pass on other lots; this checks
        the lot the user picked. Only that lot's quants count, net of
        reservations, plus this run's own share of the same lot:
        lot-less quants never cover a lot-specific line, and other
        orders' reservations never count. Own lines count whether picked
        or not, capped at the lot's total reservation: a manually typed
        line is a plan, not extra stock, but the reservation it holds
        must not count against itself (WHTR/MO/26-00085: 15 selected
        from a 25-unit lot was reported as only 10 available). Needs are
        summed per lot so several lines of the same lot cannot each pass
        on the same reservation. All shortfalls are collected and
        reported in a single error; a single shortfall keeps the
        original message.

        @param mo: the manufacturing order (single).
        @raises ValidationError: when a picked lot cannot cover the line.
        """
        quant_model = self.env["stock.quant"].sudo()
        short = []
        for move in mo.move_raw_ids.filtered(lambda m: m.state not in ("done", "cancel")):
            product = move.product_id
            if not product or not move.is_storable:
                continue
            if not move.location_id or move.location_id.usage != "internal":
                continue
            domain = [
                ("product_id", "=", product.id),
                ("location_id", "child_of", move.location_id.id),
            ]
            need_by_lot = defaultdict(float)
            own_by_lot = defaultdict(float)
            for line in move.move_line_ids.filtered(
                lambda ml: ml.product_uom_id.compare(ml.quantity, 0.0) > 0
                and ml.lot_id
            ):
                qty = line.product_uom_id._compute_quantity(
                    line.quantity, product.uom_id, rounding_method="HALF-UP"
                )
                if product.uom_id.compare(qty, 0.0) <= 0:
                    continue
                need_by_lot[line.lot_id] += qty
                own_by_lot[line.lot_id] += qty
            for lot, need in need_by_lot.items():
                lot_quants = quant_model.search(
                    domain + [("lot_id", "=", lot.id)]
                )
                held = sum(lot_quants.mapped("reserved_quantity"))
                usable = sum(lot_quants.mapped("quantity")) - held
                # Own lines are a plan, never extra stock: credit them only
                # up to the reservation actually held on the lot.
                usable += min(own_by_lot[lot], held)
                if product.uom_id.compare(usable - need, 0.0) < 0:
                    short.append(
                        (lot, move.location_id, usable, need, product)
                    )
        if len(short) == 1:
            lot, location, usable, need, product = short[0]
            raise ValidationError(
                self.env._(
                    "Lot %(lot)s at %(location)s holds %(usable)s %(uom)s "
                    "but %(need)s is needed for %(product)s.",
                    lot=lot.display_name,
                    location=location.complete_name,
                    usable=("%g" % usable),
                    uom=product.uom_id.name,
                    need=("%g" % need),
                    product=product.display_name,
                )
            )
        if short:
            items = "; ".join(
                self.env._(
                    "%(lot)s at %(location)s for %(product)s: holds %(usable)s "
                    "%(uom)s, needs %(need)s",
                    lot=lot.display_name,
                    location=location.complete_name,
                    usable=("%g" % usable),
                    uom=product.uom_id.name,
                    need=("%g" % need),
                    product=product.display_name,
                )
                for lot, location, usable, need, product in short
            )
            raise ValidationError(
                self.env._(
                    "Picked lots cannot cover this run: %(items)s.",
                    items=items,
                )
            )

    def _check_consumed_lot_availability(
        self, move, lot, need=None, reserved=None
    ):
        """Block when the chosen lot itself cannot cover the need.

        Product-level availability may pass on other lots; this checks the
        lot the user picked: that lot's quants net of reservations, plus
        this run's own reserved share of the same lot. Lot-less quants
        never cover a lot-specific move.

        The check runs after ``set_qty_producing`` rewrites the component
        lines into picked plan lines, so the live picked-inclusive
        own share no longer reflects the pre-rewrite reservation.
        The caller therefore passes the
        pre-rewrite snapshot; the cap at the lot's total reserved keeps
        manual inflation (which is never extra stock) blocked while a
        genuine reservation still counts.

        @param move: ``stock.move`` (single, quantity already set).
        @param lot: chosen ``stock.lot``.
        @param need: quantity to cover in the product UoM (defaults to the
            whole move quantity).
        @param reserved: this move's lot share in the move UoM, snapshotted
            before ``set_qty_producing`` rewrote the lines (defaults to the
            live picked-inclusive own share for the lot, capped at the
            held reservation; truthful only before the rewrite).
        @raises ValidationError: when the lot cannot cover the need.
        """
        product = move.product_id
        if need is None:
            need = move.product_uom._compute_quantity(
                move.quantity, product.uom_id, rounding_method="HALF-UP"
            )
        if product.uom_id.compare(need, 0.0) <= 0:
            return
        quant_model = self.env["stock.quant"].sudo()
        domain = [
            ("product_id", "=", product.id),
            ("location_id", "child_of", move.location_id.id),
        ]
        lot_quants = quant_model.search(domain + [("lot_id", "=", lot.id)])
        held = sum(lot_quants.mapped("reserved_quantity"))
        usable = sum(lot_quants.mapped("quantity")) - held
        if reserved is None:
            # Same rule as the snapshot branch: own lines count whether
            # picked or not, capped at the held reservation, so a
            # picked form selection is credited here too and manual
            # inflation still cannot exceed what is held.
            own_qty = 0.0
            for line in move.move_line_ids:
                if not line.lot_id or line.lot_id.id != lot.id:
                    continue
                if line.product_uom_id.compare(line.quantity, 0.0) <= 0:
                    continue
                own_qty += line.product_uom_id._compute_quantity(
                    line.quantity, move.product_uom, rounding_method="HALF-UP"
                )
            usable += min(
                move.product_uom._compute_quantity(
                    own_qty, product.uom_id, rounding_method="HALF-UP"
                ),
                held,
            )
        else:
            # This move cannot own more of the lot than is reserved in
            # total: caps self-referential inflation (a manually inflated
            # line is never extra stock).
            usable += min(
                move.product_uom._compute_quantity(
                    reserved, product.uom_id, rounding_method="HALF-UP"
                ),
                held,
            )
        if product.uom_id.compare(usable - need, 0.0) < 0:
            raise ValidationError(
                self.env._(
                    "Lot %(lot)s at %(location)s holds %(usable)s %(uom)s "
                    "but %(need)s is needed for %(product)s.",
                    lot=lot.display_name,
                    location=move.location_id.complete_name,
                    usable=("%g" % usable),
                    uom=product.uom_id.name,
                    need=("%g" % need),
                    product=product.display_name,
                )
            )

    def _assign_consumed_lots(self, mo, reserved_snap=None):
        """Write consumed lots onto move lines (presence enforced).

        Consumed lots keep supplier values: format is NOT validated here,
        only presence. Serial moves are normalized to one line per unit.

        @param mo: the manufacturing order (single).
        @param reserved_snap: pre-``set_qty_producing`` reservation snapshot
            from :meth:`_snapshot_reserved_lots` (or None for the live
            picked-inclusive own share, only truthful before the rewrite).
        @raises ValidationError: on missing lots or count mismatch.
        """
        for line in self.consumed_line_ids:
            move = line.move_id
            if move.state in ("done", "cancel"):
                continue
            tracking = move.product_id.tracking
            if tracking == "none":
                continue
            if move.product_uom.compare(move.quantity, 0.0) <= 0:
                continue
            if tracking == "lot":
                if not line.lot_id:
                    raise ValidationError(
                        self.env._("Lot is required for %(product)s.",
                          product=move.product_id.display_name)
                    )
                if line.lot_id.product_id != move.product_id:
                    raise ValidationError(
                        self.env._("Lot %(lot)s belongs to another product.",
                          lot=line.lot_id.display_name)
                    )
                snap = (
                    reserved_snap.get(move.id, {}) if reserved_snap else {}
                )
                self._check_consumed_lot_availability(
                    move, line.lot_id, reserved=snap.get(line.lot_id.id)
                )
                for move_line in move.move_line_ids:
                    if not move_line.lot_id and move_line.product_uom_id.compare(
                        move_line.quantity, 0.0
                    ) > 0:
                        move_line.lot_id = line.lot_id.id
                continue
            serials = line.lot_ids.mapped("name")
            units = move.product_uom._compute_quantity(
                move.quantity, move.product_id.uom_id, rounding_method="HALF-UP"
            )
            if move.product_id.uom_id.compare(units, round(units)) != 0:
                raise ValidationError(
                    self.env._("Fractional quantity cannot take serials (%(product)s).",
                      product=move.product_id.display_name)
                )
            units = int(round(units))
            unit_lines = self._normalize_unit_lines(move, units)
            if len(serials) > units:
                # Partial produce with a full reservation: the prefill carries
                # more serials than this run consumes. Keep exactly the serials
                # still reserved on the remaining lines; anything else in this
                # situation is ambiguous and stays a hard error below.
                # Multiset-aware: a duplicated reservation can never satisfy
                # the counts, so it falls through to the hard error.
                still_reserved = [
                    ml.lot_id.name for ml in unit_lines if ml.lot_id
                ]
                still_counts = Counter(still_reserved)
                entered_counts = Counter(serials)
                if len(still_reserved) == units and all(
                    entered_counts[name] >= count
                    for name, count in still_counts.items()
                ):
                    serials = still_reserved
            if len(serials) != units:
                raise ValidationError(
                    self.env._(
                        "%(product)s consumes %(units)d unit(s): select exactly "
                        "%(units)d serial(s) (%(have)d selected).",
                        product=move.product_id.display_name,
                        units=units,
                        have=len(serials),
                    )
                )
            reserved_counts = Counter(
                ml.lot_id.name for ml in unit_lines if ml.lot_id
            )
            entered_counts = Counter(serials)
            missing = [
                name
                for name, count in reserved_counts.items()
                if entered_counts[name] < count
            ]
            if missing:
                raise ValidationError(
                    self.env._(
                        "Serial(s) %(names)s are reserved for %(product)s and "
                        "must stay in the list. Reserved: %(reserved)s.",
                        names=", ".join(sorted(missing)),
                        product=move.product_id.display_name,
                        reserved=", ".join(sorted(reserved_counts)),
                    )
                )
            # Serials without a line yet: assign them to the open unit lines.
            free_serials = list(
                (
                    entered_counts - reserved_counts
                ).elements()
            )
            open_lines = [ml for ml in unit_lines if not ml.lot_id]
            if len(free_serials) != len(open_lines):
                raise ValidationError(
                    self.env._(
                        "%(product)s has %(open)d open unit line(s) for "
                        "%(free)d new serial(s); fix the component lines.",
                        product=move.product_id.display_name,
                        open=len(open_lines),
                        free=len(free_serials),
                    )
                )
            free_counts = Counter(free_serials)
            lots = {}
            for serial, count in free_counts.items():
                lot = self._find_or_create_lot(move.product_id, serial)
                self._check_serial_availability(move, lot, count)
                lots[serial] = lot
            for move_line, serial in zip(open_lines, free_serials):
                move_line.lot_id = lots[serial].id

    def _snapshot_reserved_lots(self, mo):
        """Snapshot the run's lot reservation per move and lot.

        Captured after the pre-window-equivalent guards and before
        ``set_qty_producing`` rewrites the component lines into picked plan
        lines. Pre-rewrite form lines count whether picked or not:
        selecting a lot on the order form writes picked lines backed by
        a real reservation, and excluding them dropped that genuine
        share (WHTR/MO/26-00049-002). The snapshot lets
        :meth:`_check_consumed_lot_availability` credit the reservation
        after the rewrite (capped at the lot's total reserved, so
        manual inflation stays blocked).

        @param mo: the manufacturing order (single).
        @return: ``{move id: {lot id: qty in the move UoM}}``.
        """
        snap = {}
        for move in mo.move_raw_ids.filtered(
            lambda m: m.state not in ("done", "cancel")
        ):
            per_lot = {}
            for line in move.move_line_ids:
                if not line.lot_id:
                    continue
                if line.product_uom_id.compare(line.quantity, 0.0) <= 0:
                    continue
                qty = line.product_uom_id._compute_quantity(
                    line.quantity, move.product_uom, rounding_method="HALF-UP"
                )
                per_lot[line.lot_id.id] = per_lot.get(line.lot_id.id, 0.0) + qty
            if per_lot:
                snap[move.id] = per_lot
        return snap

    def _check_serial_availability(self, move, lot, needed):
        """Block when the typed serial itself has no stock to consume.

        That serial's quants net of reservations, plus this run's own
        reserved share of the same serial, must cover the need: another
        order's reservation of the serial never counts.

        @param move: ``stock.move`` (single).
        @param lot: ``stock.lot`` entered by the user.
        @param needed: units of this lot required by the move.
        @raises ValidationError: when the lot cannot cover the need.
        """
        product = move.product_id
        if product.uom_id.compare(needed, 0.0) <= 0:
            return
        quants = self.env["stock.quant"].sudo().search(
            [
                ("product_id", "=", product.id),
                ("lot_id", "=", lot.id),
                ("location_id", "child_of", move.location_id.id),
            ]
        )
        available = sum(quants.mapped("quantity")) - sum(
            quants.mapped("reserved_quantity")
        )
        available += move.product_uom._compute_quantity(
            move._matia_own_reserved_qty(lot=lot),
            product.uom_id,
            rounding_method="HALF-UP",
        )
        if product.uom_id.compare(available - needed, 0.0) < 0:
            raise ValidationError(
                self.env._(
                    "Serial %(lot)s at %(location)s: %(need)s needed but "
                    "%(available)s on hand.",
                    lot=lot.display_name,
                    location=move.location_id.complete_name,
                    need=("%g" % needed),
                    available=("%g" % available),
                )
            )

    def _normalize_unit_lines(self, move, units):
        """Split move lines so every unit has its own line.

        Lines that already carry a lot must be unit lines already.

        @param move: ``stock.move`` (single).
        @param units: expected unit count (int).
        @return: ordered list of unit-quantity move lines.
        @raises ValidationError: on fractional lines or count mismatch.
        """
        product_uom = move.product_id.uom_id
        unit_lines = []
        for move_line in move.move_line_ids.sorted("id"):
            qty = move_line.product_uom_id._compute_quantity(
                move_line.quantity, product_uom, rounding_method="HALF-UP"
            )
            if product_uom.compare(qty, 0.0) <= 0:
                continue
            if product_uom.compare(qty, round(qty)) != 0:
                raise ValidationError(
                    self.env._("Fractional line quantity cannot take serials (%(product)s).",
                      product=move.product_id.display_name)
                )
            count = int(round(qty))
            if move_line.lot_id and count != 1:
                raise ValidationError(
                    self.env._("Lotted line must be a single unit (%(product)s).",
                      product=move.product_id.display_name)
                )
            unit_qty = product_uom._compute_quantity(
                1.0, move_line.product_uom_id, rounding_method="HALF-UP"
            )
            move_line.write({"quantity": unit_qty})
            unit_lines.append(move_line)
            for _ignore in range(count - 1):
                unit_lines.append(
                    move_line.copy({"quantity": unit_qty, "lot_id": False})
                )
        if len(unit_lines) != units:
            raise ValidationError(
                self.env._(
                    "%(product)s has %(lines)d unit lines for %(units)d units; "
                    "fix the lines manually.",
                    product=move.product_id.display_name,
                    lines=len(unit_lines),
                    units=units,
                )
            )
        return unit_lines

    def _apply_byproducts(self, mo):
        """Write by-product quantities from the wizard.

        @param mo: the manufacturing order (single).
        """
        for line in self.byproduct_line_ids:
            move = line.move_id
            if move.state in ("done", "cancel"):
                continue
            if move.product_uom.compare(line.quantity, 0.0) < 0:
                raise UserError(
                    self.env._("Negative by-product quantity (%(product)s).",
                      product=move.product_id.display_name)
                )
            vals = {"quantity": line.quantity}
            if move.product_uom.compare(line.quantity, 0.0) > 0:
                vals["picked"] = True
            else:
                vals["picked"] = False
            move.write(vals)

    def action_confirm(self):
        """Validate everything, write it, then run the standard close.

        Order (locked 2026-11-12): guards, availability, finished lots
        (MO form, concurrency re-guard), raw form lots, raw lot stock,
        work-order times, qty_producing + set_qty_producing, manual duration
        (WO-less only), consumed/by-product lines, chatter, then the standard
        close (which may chain the consumption/backorder wizards). The
        availability/form/finished checks mirror the pre-window gates
        because the data may change while the window is open.

        @return: close action of the standard flow (may chain the
            consumption/backorder wizards).
        """
        self.ensure_one()
        mo = self.mo_id
        if mo.product_uom_id.compare(mo.product_qty, 0.0) <= 0:
            raise UserError(self.env._("Order quantity must be positive."))
        self._check_guards(mo)
        factor = self.qty_producing / mo.product_qty
        self._check_availability(mo, factor)
        self._apply_finished_lots(mo)
        self._check_form_lots(mo)
        self._check_form_lot_stock(mo)
        # Snapshot before _write_workorder_times finishes the work orders:
        # afterwards no open WO is left and the manual branch would wrongly trigger.
        had_workorders = bool(
            mo.workorder_ids.filtered(lambda w: w.state not in ("done", "cancel"))
        )
        self._write_workorder_times()
        reserved_snap = self._snapshot_reserved_lots(mo)
        mo.write({"qty_producing": self.qty_producing})
        mo.set_qty_producing()
        if not had_workorders:
            if float_compare(self.manual_duration, 1.0, precision_digits=2) <= 0:
                raise UserError(
                    self.env._("Enter the total time (min, above one minute).")
                )
            mo.write({"manual_duration": self.manual_duration})
        self._assign_consumed_lots(mo, reserved_snap)
        self._apply_byproducts(mo)
        mo.message_post(
            body=self.env._(
                "Controlled produce: %(qty)s %(uom)s, time recorded, lots validated.",
                qty=self.qty_producing,
                uom=mo.product_uom_id.display_name,
            )
        )
        res = mo.with_context(skip_produce_wizard=True).button_mark_done()
        if res is True:
            return {"type": "ir.actions.act_window_close"}
        return res
