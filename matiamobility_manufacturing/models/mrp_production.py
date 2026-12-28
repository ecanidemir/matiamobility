# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Route MO closing through the controlled produce wizard.

Standard Odoo 19 has no separate produce wizard: the Produce / Produce All
buttons both call :meth:`button_mark_done`. This override opens our wizard
first so missing time and lot/serial data blocks the close. Subcontract
orders have no Produce button at all (header replaced in
``mrp_subcontracting``); they bypass the wizard.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_round

from ..wizards.produce_wizard import _validate_tekrmd_serial, _validate_ywwnn

_MONTH_LETTERS = "ABCDEFGHIJKL"


def _tekrmd_model_letter(default_code):
    """Map a TEKRMD product code suffix to its model letter.

    ``TEKRMD01`` -> ``A`` ... ``TEKRMD08`` -> ``H`` (6th serial char).
    Any other code returns False: only TEKRMD items carry a model letter.

    @param default_code: product internal reference.
    @return: model letter or False when the code is not a TEKRMD 01-08 code.
    """
    if not (default_code or "").startswith("TEKRMD"):
        return False
    suffix = (default_code or "")[-2:]
    if not suffix.isdigit():
        return False
    number = int(suffix)
    if not 1 <= number <= 8:
        return False
    return chr(ord("A") + number - 1)


class MrpProduction(models.Model):
    """Add manual time and the controlled-produce entry point."""

    _inherit = "mrp.production"

    manual_duration = fields.Float(
        string="Manual Time (min)",
        copy=False,
        help="Actual time for orders without work orders (minutes).",
    )

    matia_generated_lot_ids = fields.Many2many(
        string="Generated Lots",
        comodel_name="stock.lot",
        relation="matia_mo_gen_lot_rel",
        column1="mo_id",
        column2="lot_id",
        copy=False,
        help="Lots/serials created by the Generate button on this order; "
        "Clear deletes only these when still unused.",
    )

    matia_workcenter_id = fields.Many2one(
        string="Work Center",
        comodel_name="mrp.workcenter",
        compute="_compute_matia_workcenter_id",
        store=True,
        readonly=True,
        help="Work center of the first work order (sequence order); "
        "empty when the order has no work orders. Used for list grouping.",
    )

    can_edit_components = fields.Boolean(
        string="Can Edit Components",
        compute="_compute_can_edit_components",
    )

    def _compute_can_edit_components(self):
        """Flag manager-only component editing (locked 2026-11-13).

        @return: None (writes computed fields).
        """
        can_edit = self.env.user.has_group("mrp.group_mrp_manager")
        for order in self:
            order.can_edit_components = can_edit

    @api.depends("workorder_ids.workcenter_id", "workorder_ids.sequence")
    def _compute_matia_workcenter_id(self):
        """Mirror the first work order's work center (stored, groupable).

        Core ``mrp.production.workcenter_id`` is non-stored, so list
        Group By cannot use it. This field stores the same single-operation
        value (first work order by sequence, then id) for grouping and
        filtering. Empty work orders yield False.

        @return: None (writes computed fields).
        """
        for order in self:
            ranked = order.workorder_ids.sorted(
                key=lambda w: (w.sequence or 0, w.id or 0)
            )
            order.matia_workcenter_id = (
                ranked[:1].workcenter_id.id or False
            ) if ranked else False

    @api.constrains("manual_duration")
    def _check_manual_duration(self):
        """Block negative manual time (also writable outside the wizard).

        @raises ValidationError: on negative values.
        """
        for order in self:
            if order.manual_duration < 0:
                raise ValidationError(self.env._("Manual time cannot be negative."))

    @api.depends(
        "state", "reservation_state", "date_start", "move_raw_ids",
        "move_raw_ids.state", "move_raw_ids.product_uom_qty",
        "move_raw_ids.product_uom", "move_raw_ids.location_id",
        "move_raw_ids.forecast_availability",
        "move_raw_ids.forecast_expected_date",
    )
    def _compute_components_availability(self):
        """Downgrade forecast-based 'available' without free stock.

        Core trusts reservations and warehouse-wide forecasts, which count
        quarantine (NCR) locations and stale incoming receipts. Recheck every
        open storable move against free stock (on-hand minus reserved, plus
        this order's own reservation) under the move's own source location —
        NCR siblings are naturally excluded.
        Only bare 'available' is downgraded; dated 'expected'/'late' and
        empty states are left to core, except the partial-covered case
        below. Quant changes reach this compute indirectly through the
        core forecast fields above. Lot-level detail is intentionally
        coarse here; the produce wizard enforces per-lot cover.

        Partial runs (locked 2026-11-17): judge each move by run coverage
        (shelf-backed run need) instead of full-demand free stock, so the
        header status matches the run the sheet shows. Produce still gates
        on the real stock. Exception: a core 'expected' header is upgraded
        to 'available' only when a partial run is set and every applicable
        move's run need is shelf-covered; a dated 'expected' without that
        cover (or without a partial run) stays core's verdict.

        @return: None (writes computed fields).
        """
        super()._compute_components_availability()
        # Sudo on purpose: quantity totals only, location hierarchy already
        # scopes the company; no record content is exposed.
        quant_model = self.env["stock.quant"].sudo()
        for mo in self:
            if "subcontractor_id" in mo._fields and mo.subcontractor_id:
                continue
            state = mo.components_availability_state
            if state not in ("available", "expected"):
                continue
            # Only a partial run may upgrade a dated 'expected' (see
            # docstring); every other expected stays core's verdict.
            partial_expected = (
                state == "expected" and mo._matia_has_partial_run()
            )
            if state == "expected" and not partial_expected:
                continue
            eligible = False
            for move in mo.move_raw_ids.filtered(
                lambda m: m.state not in ("done", "cancel")
            ):
                product = move.product_id
                if not product or not move.is_storable:
                    continue
                if move.is_inventory:
                    continue
                if not move.location_id or move.location_id.usage != "internal":
                    continue
                if mo._matia_has_partial_run():
                    if move.product_uom.compare(
                        move._matia_covered_run_qty(), move._matia_needed_run_qty()
                    ) < 0:
                        if state == "available":
                            mo.components_availability_state = "unavailable"
                            mo.components_availability = self.env._("Not Available")
                        # Dated expected without cover stays core's verdict.
                        break
                    eligible = True
                    continue
                need = move.product_uom._compute_quantity(
                    move.product_uom_qty, product.uom_id, rounding_method="HALF-UP"
                )
                if product.uom_id.compare(need, 0.0) <= 0:
                    continue
                quants = quant_model.search(
                    [
                        ("product_id", "=", product.id),
                        ("location_id", "child_of", move.location_id.id),
                    ]
                )
                free = sum(quants.mapped("quantity")) - sum(
                    quants.mapped("reserved_quantity")
                )
                # Free stock excludes every reservation, this order's own
                # included; add its share back or a fully reserved order
                # would read Not Available (locked 2026-11-17).
                own = move.product_uom._compute_quantity(
                    move._matia_own_held_qty(),
                    product.uom_id,
                    rounding_method="HALF-UP",
                )
                if product.uom_id.compare(free + own - need, 0.0) < 0:
                    mo.components_availability_state = "unavailable"
                    mo.components_availability = self.env._("Not Available")
                    break
            else:
                if partial_expected and eligible:
                    mo.components_availability_state = "available"
                    mo.components_availability = self.env._("Available")

    def _lot_domain(self):
        """Limit lot searches to this order's product and company scope.

        Archive lots count (name collisions must be avoided).

        @return: domain list for ``stock.lot``.
        """
        self.ensure_one()
        return [
            ("product_id", "=", self.product_id.id),
            "|",
            ("company_id", "=", False),
            ("company_id", "=", self.company_id.id),
        ]

    def _next_ywwnn_serial(self, prefix):
        """Next YYWWNN serial for this product/company in the given week.

        Serials run 01-99 per product per week (locked 2026-11-12).

        @param prefix: 4-char ``YYWW`` prefix.
        @return: full 6-char serial name.
        @raises UserError: when 99 serials already exist.
        """
        self.ensure_one()
        lots = self.env["stock.lot"].search(
            self._lot_domain() + [("name", "=like", prefix + "%")]
        )
        taken = set()
        for name in lots.mapped("name"):
            if len(name) == 6 and name.startswith(prefix) and name[4:].isdigit():
                taken.add(int(name[4:]))
        for seq in range(1, 100):
            if seq not in taken:
                return "%s%02d" % (prefix, seq)
        raise UserError(
            self.env._("No free serial left in week %(prefix)s for %(product)s (01-99 used).")
            % {"prefix": prefix, "product": self.product_id.display_name}
        )

    def _next_tekrmd_serial(self, day_prefix):
        """Next TEKRMD serial for this product/company on the given day.

        @param day_prefix: 6-char ``YY + month + day + model`` prefix.
        @return: full 8-char serial name.
        @raises UserError: when 99 serials already exist.
        """
        self.ensure_one()
        lots = self.env["stock.lot"].search(
            self._lot_domain() + [("name", "=like", day_prefix + "%")]
        )
        taken = set()
        for name in lots.mapped("name"):
            if len(name) == 8 and name.startswith(day_prefix) and name[6:].isdigit():
                taken.add(int(name[6:]))
        for seq in range(1, 100):
            if seq not in taken:
                return "%s%02d" % (day_prefix, seq)
        raise UserError(
            self.env._("No free serial left today for %(product)s (01-99 used).")
            % {"product": self.product_id.display_name}
        )

    def _create_producing_lot(self, name):
        """Create a lot and attach it to this order's produced lots.

        @param name: validated lot/serial name.
        @return: True.
        @raises UserError: when the name already exists for the product.
        """
        self.ensure_one()
        existing = self.env["stock.lot"].search(
            self._lot_domain() + [("name", "=", name)], limit=1
        )
        if existing:
            raise UserError(
                self.env._("Lot/serial '%(name)s' already exists for %(product)s.")
                % {"name": name, "product": self.product_id.display_name}
            )
        lot = self.env["stock.lot"].create(
            {
                "name": name,
                "product_id": self.product_id.id,
                "company_id": self.company_id.id,
            }
        )
        self.write(
            {
                "lot_producing_ids": [(4, lot.id)],
                "matia_generated_lot_ids": [(4, lot.id)],
            }
        )
        return True

    def action_generate_serial(self, workorder=False):
        """Generate the next lot/serial following the Matia standard.

        Lot-tracked finished goods get ``YYWW00``; serial non-TEKRMD goods
        get the next ``YYWWNN`` (01-99 per product/company/week); TEKRMD
        serial goods (code ``TEKRMD01``-``08``) get ``YY + month(A-L) + day
        + model(A-H) + sequence``. Each click creates one lot/serial.

        Bulk serial orders (quantity other than one) follow the standard
        flow: the Assign Serial Numbers wizard opens (locked 2026-11-16),
        so multi-unit orders are split there instead of collecting
        invisible single clicks on the header.

        @param workorder: optional work order passed through to standard.
        @return: True, or the standard result when the standard does not apply.
        """
        if len(self) != 1 or self.product_tracking not in ("lot", "serial"):
            return super().action_generate_serial(workorder)
        self.ensure_one()
        if not self.product_id:
            return super().action_generate_serial(workorder)
        if self.product_tracking == "serial" and self.product_uom_id.compare(
            self.product_qty, 1.0
        ) != 0:
            return super().action_generate_serial(workorder)
        if self.product_tracking == "lot":
            today = fields.Date.context_today(self)
            iso_year, iso_week = today.isocalendar()[0], today.isocalendar()[1]
            name = "%02d%02d00" % (iso_year % 100, iso_week)
            _validate_ywwnn(self.env, name)
            return self._create_producing_lot(name)
        model_letter = _tekrmd_model_letter(self.product_id.default_code)
        if (self.product_id.default_code or "").startswith("TEKRMD") and model_letter:
            today = fields.Date.context_today(self)
            iso_year = today.isocalendar()[0]
            day_prefix = "%02d%s%02d%s" % (
                iso_year % 100,
                _MONTH_LETTERS[today.month - 1],
                today.day,
                model_letter,
            )
            name = self._next_tekrmd_serial(day_prefix)
            _validate_tekrmd_serial(self.env, name)
            return self._create_producing_lot(name)
        if (self.product_id.default_code or "").startswith("TEKRMD"):
            raise UserError(
                self.env._(
                    "Product %(product)s has no model letter (code suffix outside 01-08); enter the serial manually."
                )
                % {"product": self.product_id.display_name}
            )
        today = fields.Date.context_today(self)
        iso_year, iso_week = today.isocalendar()[0], today.isocalendar()[1]
        name = self._next_ywwnn_serial("%02d%02d" % (iso_year % 100, iso_week))
        _validate_ywwnn(self.env, name)
        return self._create_producing_lot(name)

    @api.onchange("lot_producing_ids")
    def _onchange_lot_producing_ids(self):
        """Warn and unlink produced lots breaking the Matia format.

        Creation of invalid names is already blocked in ``stock.lot``
        (MO form context); this handles pre-existing invalid lots picked
        from the dropdown. Saving is additionally guarded by Üret.

        @return: warning dict or None.
        """
        if not self.lot_producing_ids or not self.product_id:
            return None
        model_letter = _tekrmd_model_letter(self.product_id.default_code)
        use_tekrmd = (
            self.product_tracking == "serial"
            and (self.product_id.default_code or "").startswith("TEKRMD")
            and model_letter
        )
        check = _validate_tekrmd_serial if use_tekrmd else _validate_ywwnn
        bad = self.env["stock.lot"]
        for lot in self.lot_producing_ids:
            try:
                check(self.env, lot.name)
            except ValidationError:
                bad |= lot
        if not bad:
            return None
        self.lot_producing_ids = [(3, lot.id) for lot in bad if lot.id]
        return {
            "warning": {
                "title": self.env._("Invalid lot/serial"),
                "message": self.env._(
                    "Removed %(names)s: not in Matia format, so it cannot stay on this order."
                )
                % {"names": ", ".join(bad.mapped("name"))},
            }
        }

    def action_clear_lot_producing_ids(self):
        """Clear produced lots and delete own unused ones.

        The standard only unlinks, leaving just-generated lots behind as
        dead records. Only lots created by the Generate button on THIS
        order (tracked in ``matia_generated_lot_ids``) are deleted, and
        only when linked to no other order and having no quant or
        move-line history. Pre-existing lots are only unlinked, never
        deleted.

        @return: the standard result.
        """
        snapshots = {
            order: (
                order.lot_producing_ids,
                order.matia_generated_lot_ids,
            )
            for order in self
        }
        res = super().action_clear_lot_producing_ids()
        for order, (lots, generated) in snapshots.items():
            order.write(
                {
                    "matia_generated_lot_ids": [
                        (3, lot.id) for lot in generated if lot.id
                    ]
                }
            )
            for lot in lots:
                if lot not in generated:
                    continue
                if lot.product_id != order.product_id:
                    continue
                if lot.company_id and lot.company_id != order.company_id:
                    continue
                other = self.env["mrp.production"].search(
                    [
                        ("id", "!=", order.id),
                        ("lot_producing_ids", "in", lot.id),
                    ],
                    limit=1,
                )
                if other:
                    continue
                if self.env["stock.quant"].search(
                    [("lot_id", "=", lot.id)], limit=1
                ):
                    continue
                if self.env["stock.move.line"].search(
                    [("lot_id", "=", lot.id)], limit=1
                ):
                    continue
                lot.sudo().unlink()
        return res

    def _matia_sorted_moves(self):
        """Component moves for the compact print, three-level sorted.

        Odoo 19 has no ``reserved_availability`` on ``stock.move`` (15
        field, verified via live ``fields_get``); reserved is the sum of
        the move lines in the move UoM. Order (locked 2026-11-13):
        reserved-complete first, then by short location, then by
        product code. Open is run-scaled (locked 2026-11-17) so a partial
        Quantity Producing sorts its own shortfalls last; with no partial
        run the order matches the full-order figure exactly.

        @return: ``stock.move`` recordset, open-shortfall lines last.
        """
        self.ensure_one()
        return self.move_raw_ids.sorted(
            key=lambda m: (
                m.product_uom.compare(m._matia_open_run_qty(), 0.0) > 0,
                m._matia_short_location() or "",
                m.product_id.default_code or "",
            )
        )

    @api.model
    def _matia_format_qty(self, amount, uom):
        """Format a quantity without trailing zeros, locale-aware.

        Whole numbers print bare (``1200``, ``5``), fractions keep
        their decimals (``2,5`` in TR). Locale decimal separator comes
        from the render language; grouping is off so thousands never
        gain separators. Precision follows the UoM rounding.

        @param amount: numeric quantity.
        @param uom: ``uom.uom`` record for precision.
        @return: formatted string.
        """
        rounding = uom.rounding or 0.01
        digits = 0
        while rounding < 1 and digits < 6:
            rounding *= 10
            digits += 1
        value = float_round(amount, precision_digits=digits)
        lang = self.env["res.lang"]._lang_get(self.env.lang or "en_US")
        text = lang.format("%." + str(digits) + "f", value, grouping=False)
        sep = lang.decimal_point or "."
        if sep in text:
            text = text.rstrip("0").rstrip(sep)
        return text

    def _matia_header_workcenters(self):
        """Distinct workcenter names for the single-line print header.

        @return: comma-separated workcenter names (empty when no WO).
        """
        self.ensure_one()
        names = []
        for wo in self.workorder_ids:
            name = wo.workcenter_id.display_name or ""
            if name and name not in names:
                names.append(name)
        return ", ".join(names)

    def _matia_header_duration(self):
        """Total operation time for the single-line print header.

        Sums expected durations (actuals once done), in minutes.

        @return: total minutes as float.
        """
        self.ensure_one()
        field = "duration" if self.state == "done" else "duration_expected"
        return sum(self.workorder_ids.mapped(field))

    def _matia_print_company_name(self):
        """Short company name for the compact MO print header.

        The TR legal title is too long for the header line (locked
        2026-11-13): TR prints ``Matia Robotics A.Ş.``, other
        companies print their full name.

        @return: display name string.
        """
        self.ensure_one()
        if (self.company_id.country_id.code or "") == "TR":
            return "Matia Robotics A.Ş."
        return self.company_id.name or ""

    def _matia_has_partial_run(self):
        """Whether a partial producing run is set (locked 2026-11-17).

        True only when the run addition (target minus already produced)
        sits strictly inside the remaining order quantity. Used by the
        print to switch between run and full-order figures.

        @return: True for a partial run.
        """
        self.ensure_one()
        if self.product_uom_id.compare(self.product_qty, 0.0) <= 0:
            return False
        remaining = self.product_qty - self.qty_produced
        if self.product_uom_id.compare(remaining, 0.0) <= 0:
            return False
        run = self.qty_producing - self.qty_produced
        if self.product_uom_id.compare(run, 0.0) <= 0:
            return False
        return self.product_uom_id.compare(run, remaining) < 0

    def _matia_run_factor(self):
        """Share of the order this print run covers (locked 2026-11-17).

        Scales component needs by (producing - produced) / order, the same
        run-consumption formula core ``_change_producing`` and the consume
        guard use, so the sheet follows the written quantity. Otherwise
        (no run set, full run, nothing remaining) the factor is 1 and every
        number matches the full order exactly as before. Mid-production
        sheets (produced > 0) show the run addition against full demand.

        @return: factor as float.
        """
        self.ensure_one()
        if not self._matia_has_partial_run():
            return 1.0
        return (self.qty_producing - self.qty_produced) / self.product_qty

    def button_mark_done(self):
        """Open the slim duration window instead of closing directly.

        Draft orders are confirmed first (Plan/Start are hidden, locked
        2026-11-12). Then the sequential pre-checks run (availability,
        reservations, lot cover, finished lots); anything failing raises
        and no window opens. Unreserved moves are NOT auto-reserved here
        on purpose (locked 2026-11-13): reservation belongs to the
        standard Check availability button, and auto-reserving inside
        this call fought Odoo's transaction semantics (separate cursor,
        explicit commit, stale reads). The pre-check message tells the
        user to run Check availability first.
        Single in-house orders open the wizard. Empty calls return True;
        multi-selects fall back to the standard flow, which natively
        handles batches.

        @return: wizard window action, or the standard result when the
            wizard does not apply (empty, multi-select, subcontract,
            wrong state).
        """
        if not self:
            return True
        if len(self) != 1:
            return super().button_mark_done()
        if self.env.context.get("skip_produce_wizard"):
            return super().button_mark_done()
        # mrp_subcontracting is optional: field exists only with it.
        if "subcontractor_id" in self._fields and self.subcontractor_id:
            return super().button_mark_done()
        if self.state == "draft":
            self.action_confirm()
        if self.state not in ("confirmed", "progress", "to_close"):
            return super().button_mark_done()
        remaining = self.product_qty - self.qty_produced
        if self.product_uom_id.compare(remaining, 0.0) <= 0:
            return super().button_mark_done()
        # No auto-reserve here (locked 2026-11-13): unreserved moves fail
        # the pre-check below with "run Check availability first".
        self.env["matiamobility.manufacturing.produce.wizard"]._precheck_produce(self)
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Controlled Produce"),
            "res_model": "matiamobility.manufacturing.produce.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_mo_id": self.id},
        }

    def action_assign(self):
        """Reserve for partial runs too (locked 2026-11-17).

        Core ``_action_assign`` skips picked moves, so pressing Check
        availability after Quantity Producing silently reserves nothing;
        and reservations made before Quantity Producing cover the full
        demand, so Consumed keeps showing more than the run need. Partial
        runs therefore take a fully custom path instead of core assign:
        drop the existing lines, reserve what the shelf holds up to the
        run need, and leave the rest open. Consumed then shows only what
        was actually found for the run, like the no-run flow (move
        ``quantity`` is computed from the lines, so no explicit write is
        needed). The path is idempotent: moves already showing shelf
        truth are left alone, so repeated presses cause no line churn.
        Moves with done lines or manual lines are left untouched to
        protect real work, as are full runs; Produce still blocks on
        any shortfall. Pure lot moves are never rebuilt, but their
        picked selections are topped up in place when the run grows:
        the shortage over this run's own held quantity is allocated
        first from the free stock of the already selected lots, in
        existing line order, and any remainder from lots already in
        stock that were not previously selected (new reserved lines,
        FEFO order), so a grown run (prod 14 -> 18) no longer
        stagnates on the old picked quantity while unpicked moves
        rebuild; only a genuine total shelf shortage stays open.
        Mixed moves — lot lines
        plus lot-less positive plan lines left by Quantity Producing —
        are rebuilt too, so the plan placeholders are dropped and the
        shelf truth is reserved for the run. A cleared run (Quantity
        Producing set back to zero after a partial reservation) is
        rebuilt too: the smaller reservation stays flagged
        ``assigned``, which core assign skips.

        @return: the standard action result.
        """
        in_house = self.filtered(
            lambda m: not ("subcontractor_id" in m._fields and m.subcontractor_id)
        )
        partial = in_house.filtered(
            lambda m: m._matia_has_partial_run() or m._matia_stale_full_run()
        )
        rest = self - partial
        res = super(MrpProduction, rest).action_assign() if rest else True
        for mo in partial:
            mo._matia_assign_partial_run()
        return res

    def write(self, vals):
        """Allow component demand growth when the MO quantity grows.

        Raising ``product_qty`` scales ``move_raw_ids`` demand (core and the
        form O2M commands); blocking that scale on on-hand stock would make
        the MO quantity unchangeable without stock. The stock gate stays at
        Produce (wizard ``_check_availability``). Manual component inflation
        without an MO increase stays blocked by the move guard. Only the
        demand (To Consume) side is relaxed; Consumed quantity keeps its
        own producing-flow guard.

        Writes carrying ``qty_producing`` also run under the
        ``matia_allow_lotless_planning`` flag: the MO form save writes
        the component lines in the same call, and core ``write`` does
        not route through ``_set_qty_producing``, so those plan lines
        would otherwise hit the lot guard. Planning only — lots stay
        mandatory at Produce, and writes without ``qty_producing``
        stay blocked as before.

        @param vals: write values.
        @return: super result.
        """
        planning_context = (
            {"matia_allow_lotless_planning": True}
            if "qty_producing" in vals
            else {}
        )
        if "product_qty" in vals and "product_uom_id" not in vals:
            try:
                new_qty = float(vals["product_qty"] or 0.0)
            except (TypeError, ValueError):
                new_qty = None
            if new_qty is not None:
                increased = self.filtered(
                    lambda m: m.product_uom_id.compare(
                        new_qty, m.product_qty
                    )
                    > 0
                )
                rest = self - increased
                if increased and not rest:
                    return super(
                        MrpProduction,
                        increased.with_context(
                            matia_allow_demand_increase=True,
                            **planning_context,
                        ),
                    ).write(vals)
                if increased and rest:
                    super(
                        MrpProduction,
                        increased.with_context(
                            matia_allow_demand_increase=True,
                            **planning_context,
                        ),
                    ).write(vals)
                    return super(
                        MrpProduction, rest.with_context(**planning_context)
                    ).write(vals)
        if planning_context:
            return super(
                MrpProduction, self.with_context(**planning_context)
            ).write(vals)
        return super().write(vals)

    def _set_qty_producing(self, pick_manual_consumption_moves=True):
        """Keep a typed partial quantity without serials (planning runs).

        Core snaps ``qty_producing`` to ``len(lot_producing_ids)`` whenever
        it differs from ``product_qty`` (serial only), so a partial run
        cannot even be typed without serials (typing 15 with no lots
        snaps back to 0 on Enter). Matia uses partial runs for planning
        first (run-scaled print, availability check); the typed quantity
        must survive. Serials stay mandatory at Produce time (the wizard's
        finished-preset gate), so traceability is unaffected.

        The rest is core verbatim (Odoo 19.0,
        ``addons/mrp/models/mrp_production.py::_set_qty_producing``,
        verified against the staging server copy); only the serial snap
        block is dropped. Re-check this method on every Odoo upgrade.
        The whole run executes under the ``matia_allow_lotless_planning``
        context flag, so the lot guard does not block the lot-less plan
        lines written here (planning only; Produce still gates lots).

        @param pick_manual_consumption_moves: core flag, passed through.
        @return: None.
        """
        flagged = self.with_context(matia_allow_lotless_planning=True)
        for move in (
            flagged.move_raw_ids
            | flagged.move_finished_ids.filtered(
                lambda m: m.product_id != flagged.product_id
                or m.product_id.tracking == "serial"
            )
        ):
            is_byproduct = move in flagged.move_byproduct_ids
            # Never update already produced by-product moves.
            if move.picked and (is_byproduct or move.manual_consumption):
                continue

            # sudo needed for portal users
            if move.sudo()._should_bypass_set_qty_producing():
                continue

            new_qty = move.product_uom.round(
                (flagged.qty_producing - flagged.qty_produced)
                * move.unit_factor
            )
            if move.has_tracking != "none":
                relevant_orig_ids = set()
                qty_available = 0
                for move_orig in move.move_orig_ids:
                    if move_orig.state not in ("draft", "cancel"):
                        relevant_orig_ids.add(move_orig.id)
                    if move_orig.state == "done":
                        qty_available += move_orig.product_uom._compute_quantity(
                            move_orig.quantity, move.product_uom
                        )
                qty_taken = 0
                for move_sibling in move.move_orig_ids.move_dest_ids - move:
                    if move_sibling.state == "done":
                        qty_taken += move_sibling.product_uom._compute_quantity(
                            move_sibling.quantity, move.product_uom
                        )
                if relevant_orig_ids and move.product_uom.compare(
                    qty_available, qty_taken
                ) >= 0:
                    new_qty = min(new_qty, qty_available - qty_taken)
            move._set_quantity_done(new_qty)
            if (not move.manual_consumption or pick_manual_consumption_moves) \
                    and move.quantity \
                    and not is_byproduct \
                    and (
                        move.raw_material_production_id
                        or move.product_id.tracking != "serial"
                    ):
                move.picked = True

    def _update_raw_moves(self, factor):
        """Scale raw demand without the on-hand block (planning step).

        The standard Change Quantity wizard
        (``change.production.qty``) scales ``move_raw_ids`` demand BEFORE
        writing the new MO quantity, so neither the same-save MO context
        nor the MO-scaled need check can excuse the write. Raw-move
        scaling is planning by definition (factor comes from the BoM
        ratio); the stock gate stays at Produce. Manual component writes
        outside this path stay blocked.

        @param factor: new MO quantity / old MO quantity.
        @return: super result (update info list).
        """
        return super(
            MrpProduction,
            self.with_context(matia_allow_demand_increase=True),
        )._update_raw_moves(factor)

    def _matia_stale_full_run(self):
        """Whether a partial run left a smaller reservation marked assigned.

        Core assign only touches moves in ``confirmed``, ``waiting`` or
        ``partially_available``; a forced reservation floors at the run
        need and core still flags it ``assigned``. Clearing Quantity
        Producing back to the full order would then leave the smaller
        reservation in place, so such moves must be rebuilt explicitly.

        @return: True when a full-order rebuild is needed.
        """
        self.ensure_one()
        for move in self.move_raw_ids:
            if move.state != "assigned" or move.picked:
                continue
            if any(line.picked for line in move.move_line_ids):
                continue
            if move.product_uom.compare(move.quantity, move.product_uom_qty) < 0:
                return True
        return False

    def _matia_topup_picked_lot_move(self, move):
        """Top up a pure-lot picked move from its selected lots' free stock.

        When Quantity Producing grows after lots were picked, the
        picked lines still cover only the old run (prod
        WHTR/MO/26-00049-002: lines stuck at 14 after 14 -> 18 while
        unpicked moves rebuilt to 18). The shortage (run need minus
        this run's own held quantity, in the move UoM) is allocated
        across the move's existing lots only, in existing line order:
        per lot, free stock is shelf quantity minus reservations for
        quants inside the first picked line's location subtree for
        that lot (``_matia_shelf_quants``, sudo, then lot + location
        ``child_of`` the line location), so sibling-shelf stock is
        never credited to a line sitting elsewhere. Allocation is
        capped in the product UoM (``min(shortage, free)``), converted
        to the line UoM with DOWN rounding, and the shortage is
        decremented only by the actual delta recomputed from the
        final line quantity — never more than the lot's free stock
        in product UoM. When the selected lots' free stock does not
        cover the shortage (user decision 2026-12-25: preserve the
        previous selections, but do not leave a grown run short while
        the shelf holds other lots), phase 2 extends the top-up to
        lots already in stock that were not previously selected:
        shelf quants with free quantity, grouped by (lot, exact
        location), allocated FEFO-style when the lot ``expiry_date``
        field exists (``product_expiry`` installed; expiry ascending,
        no expiry last), otherwise by lot id then location id —
        each chunk capped by the free quantity at that exact
        lot/location and converted DOWN to the move UoM. Phase 2
        creates new lines with ``picked=False`` (standard
        assign-created reserved-line semantics: this run's own held
        and snapshot helpers already count unpicked lines, and the
        user's picked selections stay untouched), so the second
        press sees shortage zero. Only a genuine total shelf
        shortage stays open for Produce to signal. Enough already
        (shortage
        zero or negative — equal/decreased runs stay manual) writes
        nothing, so repeated presses are idempotent.

        Allocation increases the first existing picked line of each
        lot (quantity written in the line's UoM, ``picked`` kept; in
        Odoo 19 the quant reservation is computed from the lines, so
        the reservation follows the write). The inventory lot guard
        requires the increased line quantity to stay within the
        on-hand quantity at its exact location/lot; allocation by
        free stock guarantees that for the single-line case. When the
        pre-check predicts the guard would reject the increase (e.g.
        several lines share one lot/location), a new picked line is
        created for the allocated quantity on the same lot and
        location instead; if even that fails the lot is skipped and
        its shortage stays open rather than breaking availability.

        @param move: ``stock.move`` (single pure-lot picked move).
        @return: None.
        """
        self.ensure_one()
        shortage = (
            move._matia_needed_run_qty() - move._matia_own_held_qty()
        )
        if move.product_uom.compare(shortage, 0.0) <= 0:
            return
        lot_ids = []
        first_picked_line = {}
        for line in move.move_line_ids:
            if line.state in ("done", "cancel") or not line.lot_id:
                continue
            if line.lot_id.id not in lot_ids:
                lot_ids.append(line.lot_id.id)
            if (
                line.lot_id.id not in first_picked_line
                and line.picked
                and line.product_uom_id.compare(line.quantity, 0.0) > 0
            ):
                first_picked_line[line.lot_id.id] = line
        shelf_quants = move._matia_shelf_quants()
        product_uom = move.product_id.uom_id
        for lot_id in lot_ids:
            if move.product_uom.compare(shortage, 0.0) <= 0:
                break
            line = first_picked_line.get(lot_id)
            if not line:
                continue
            line_loc_path = line.location_id.parent_path or "\0"
            lot_quants = shelf_quants.filtered(
                lambda q, lid=lot_id, loc_path=line_loc_path: q.lot_id.id
                == lid
                and (q.location_id.parent_path or "").startswith(loc_path)
            )
            free_product_qty = sum(lot_quants.mapped("quantity")) - sum(
                lot_quants.mapped("reserved_quantity")
            )
            if product_uom.compare(free_product_qty, 0.0) <= 0:
                continue
            # Allocate in the product UoM, capped by this lot's free
            # stock, then convert to the line UoM rounding DOWN so the
            # allocation can never exceed free stock in product UoM.
            shortage_product_qty = move.product_uom._compute_quantity(
                shortage, product_uom, rounding_method="DOWN"
            )
            allocated_product_qty = min(
                shortage_product_qty, free_product_qty
            )
            allocated_line_qty = product_uom._compute_quantity(
                allocated_product_qty,
                line.product_uom_id,
                rounding_method="DOWN",
            )
            if line.product_uom_id.compare(allocated_line_qty, 0.0) <= 0:
                continue
            old_line_qty = line.quantity
            new_line_qty = old_line_qty + allocated_line_qty
            new_product_qty = line.product_uom_id._compute_quantity(
                new_line_qty, product_uom, rounding_method="HALF-UP"
            )
            exact_quants = self.env["stock.quant"]._gather(
                move.product_id, line.location_id, lot_id=line.lot_id
            )
            on_hand = sum(exact_quants.mapped("quantity"))
            guard_would_reject = (
                product_uom.compare(new_product_qty, on_hand) > 0
                or product_uom.compare(
                    on_hand - sum(exact_quants.mapped("reserved_quantity")),
                    0.0,
                )
                < 0
            )
            applied = False
            used_fallback = False
            if not guard_would_reject:
                try:
                    with self.env.cr.savepoint():
                        line.write(
                            {"quantity": new_line_qty, "picked": True}
                        )
                    applied = True
                except ValidationError:
                    applied = False
            if not applied:
                # Phase-1 fallback: new picked line for the allocated
                # quantity on the same lot/location (selected lot only;
                # unselected lots are phase 2 below).
                try:
                    with self.env.cr.savepoint():
                        self.env["stock.move.line"].create(
                            {
                                "move_id": move.id,
                                "product_id": move.product_id.id,
                                "product_uom_id": line.product_uom_id.id,
                                "quantity": allocated_line_qty,
                                "lot_id": line.lot_id.id,
                                "picked": True,
                                "location_id": line.location_id.id,
                                "location_dest_id": line.location_dest_id.id,
                                "package_id": line.package_id.id,
                                "owner_id": line.owner_id.id,
                                "company_id": move.company_id.id,
                            }
                        )
                    applied = True
                    used_fallback = True
                except ValidationError:
                    applied = False
            if applied:
                # Decrement only by the actual delta recomputed from
                # the final line quantities (line UoM -> move UoM).
                if used_fallback:
                    allocated_check_qty = (
                        line.product_uom_id._compute_quantity(
                            allocated_line_qty,
                            move.product_uom,
                            rounding_method="HALF-UP",
                        )
                    )
                else:
                    line.invalidate_recordset(["quantity"])
                    allocated_check_qty = line.product_uom_id._compute_quantity(
                        line.quantity, move.product_uom, rounding_method="HALF-UP"
                    ) - line.product_uom_id._compute_quantity(
                        old_line_qty, move.product_uom, rounding_method="HALF-UP"
                    )
                shortage -= allocated_check_qty
        # Phase 2: the selected lots could not cover the shortage.
        # Extend to lots already in stock that were not previously
        # selected on this move, FEFO-style. Existing picked lines
        # stay untouched; each chunk creates a new unpicked reserved
        # line at the quant group's exact lot/location.
        if move.product_uom.compare(shortage, 0.0) <= 0:
            return
        selected_lot_ids = set(lot_ids)
        free_by_group = {}
        group_lot = {}
        group_location = {}
        for quant in move._matia_shelf_quants():
            if not quant.lot_id or quant.lot_id.id in selected_lot_ids:
                continue
            # Negative-free quants (reserved > quantity, over-reserved
            # by another move) MUST net against the group total here;
            # the allocation loop below skips groups whose netted
            # free quantity is <= 0.
            quant_free_qty = quant.quantity - quant.reserved_quantity
            key = (quant.lot_id.id, quant.location_id.id)
            free_by_group[key] = free_by_group.get(key, 0.0) + quant_free_qty
            group_lot[key] = quant.lot_id
            group_location[key] = quant.location_id

        def _phase2_sort_key(key):
            lot = group_lot[key]
            # expiry_date exists only with product_expiry installed;
            # without the field, FEFO degrades to lot/location order.
            expiry = (
                lot.expiry_date if "expiry_date" in lot._fields else False
            )
            return (
                not expiry,
                expiry or False,
                lot.id,
                key[1],
            )

        for key in sorted(free_by_group, key=_phase2_sort_key):
            if move.product_uom.compare(shortage, 0.0) <= 0:
                break
            free_product_qty = free_by_group[key]
            if product_uom.compare(free_product_qty, 0.0) <= 0:
                continue
            shortage_product_qty = move.product_uom._compute_quantity(
                shortage, product_uom, rounding_method="DOWN"
            )
            allocated_product_qty = min(
                shortage_product_qty, free_product_qty
            )
            allocated_move_qty = product_uom._compute_quantity(
                allocated_product_qty,
                move.product_uom,
                rounding_method="DOWN",
            )
            if move.product_uom.compare(allocated_move_qty, 0.0) <= 0:
                continue
            new_line = self.env["stock.move.line"].browse()
            try:
                with self.env.cr.savepoint():
                    new_line = self.env["stock.move.line"].create(
                        {
                            "move_id": move.id,
                            "product_id": move.product_id.id,
                            "product_uom_id": move.product_uom.id,
                            "quantity": allocated_move_qty,
                            "lot_id": key[0],
                            "picked": False,
                            "location_id": key[1],
                            "location_dest_id": move.location_dest_id.id,
                            "company_id": move.company_id.id,
                        }
                    )
            except ValidationError:
                continue
            new_line.invalidate_recordset(["quantity"])
            allocated_check_qty = move.product_uom._compute_quantity(
                new_line.quantity,
                move.product_uom,
                rounding_method="HALF-UP",
            )
            shortage -= allocated_check_qty

    def _matia_assign_partial_run(self):
        """(Re)serve one partial run, capped at its need.

        Drops existing component lines, then reserves shelf stock up to
        the run need via forced assign (core assign would skip picked
        lines or top up to the full demand). Unpicking first is required
        because ``_do_unreserve`` skips picked moves and lines.

        A manual consumption flag protects real manual work only while
        its lines exist: deleting the manual line in Detailed Operations
        leaves the flag behind, and treating it as protection would block
        the rebuild forever (WHTR/MO/26-00085, 2026-12-17). Such a stale
        flag is cleared here instead of skipped.

        Mixed moves are rebuilt too: a move holding lot lines plus
        lot-less positive plan lines (left by Quantity Producing)
        drops every line and re-reserves from the shelf, so the plan
        placeholders never survive an availability check. Pure lot
        moves (lot lines only) stay protected from the rebuild and
        are topped up in place instead (see
        ``_matia_topup_picked_lot_move``): a grown run allocates its
        shortage first from the selected lots' free stock and then,
        for any remainder, from other lots already in stock (FEFO);
        selections are never dropped or replaced, and an equal or
        decreased run writes nothing. Moves already showing shelf
        truth (no
        lot-less plan lines on tracked products) are left alone by
        the early continue below, so repeated presses stay
        idempotent.

        @return: None.
        """
        self.ensure_one()
        move_model = self.env["stock.move"]
        for move in self.move_raw_ids.filtered(
            lambda m: m.state not in ("done", "cancel")
            and not (m.manual_consumption and m.move_line_ids)
            and not any(line.state == "done" for line in m.move_line_ids)
            and any(
                line.lot_id
                and line.picked
                and line.state not in ("done", "cancel")
                and line.product_uom_id.compare(line.quantity, 0.0) > 0
                for line in m.move_line_ids
            )
            and not any(
                (not line.lot_id)
                and line.state not in ("done", "cancel")
                and line.product_uom_id.compare(line.quantity, 0.0) > 0
                for line in m.move_line_ids
            )
            and not move_model._matia_consume_guard_skips(m)
        ):
            self._matia_topup_picked_lot_move(move)
        for move in self.move_raw_ids.filtered(
            lambda m: m.state not in ("done", "cancel")
            and not (m.manual_consumption and m.move_line_ids)
            and not any(line.state == "done" for line in m.move_line_ids)
            and not (
                any(line.lot_id for line in m.move_line_ids)
                and not any(
                    (not line.lot_id)
                    and line.state not in ("done", "cancel")
                    and line.product_uom_id.compare(line.quantity, 0.0) > 0
                    for line in m.move_line_ids
                )
            )
            and not move_model._matia_consume_guard_skips(m)
        ):
            # A tracked move still carrying lot-less plan lines is
            # not shelf truth yet, even when quantity matches cover.
            has_lotless_plan_line = move.product_id.tracking != "none" and any(
                (not line.lot_id)
                and line.state not in ("done", "cancel")
                and line.product_uom_id.compare(line.quantity, 0.0) > 0
                for line in move.move_line_ids
            )
            if (
                not has_lotless_plan_line
                and move.product_uom.compare(
                    move.quantity, move._matia_covered_run_qty()
                )
                == 0
                and not any(line.picked for line in move.move_line_ids)
            ):
                continue
            move.write({"picked": False, "manual_consumption": False})
            move.move_line_ids.write({"picked": False})
            move._do_unreserve()
            need = move._matia_needed_run_qty()
            if move.product_uom.compare(need, 0.0) > 0:
                move._action_assign(force_qty=need)
