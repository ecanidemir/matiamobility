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

from ..wizards.produce_wizard import _validate_tekrmd_serial, _validate_ywwnn

_MONTH_LETTERS = "ABCDEFGHIJKL"


def _tekrmd_model_letter(default_code):
    """Map a TEKRMD product code suffix to its model letter.

    ``TEKRMD01`` -> ``A`` ... ``TEKRMD08`` -> ``H`` (6th serial char).

    @param default_code: product internal reference.
    @return: model letter or False when the suffix is outside 01-08.
    """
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

    @api.constrains("manual_duration")
    def _check_manual_duration(self):
        """Block negative manual time (also writable outside the wizard).

        @raises ValidationError: on negative values.
        """
        for order in self:
            if order.manual_duration < 0:
                raise ValidationError(_("Manual time cannot be negative."))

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
        open storable move against free stock (on-hand minus reserved) under
        the move's own source location — NCR siblings are naturally excluded.
        Only bare 'available' is downgraded; dated 'expected'/'late' and
        empty states are left to core. Quant changes reach this compute
        indirectly through the core forecast fields above. Lot-level detail is
        intentionally coarse here; the produce wizard enforces per-lot cover.

        @return: None (writes computed fields).
        """
        super()._compute_components_availability()
        # Sudo on purpose: quantity totals only, location hierarchy already
        # scopes the company; no record content is exposed.
        quant_model = self.env["stock.quant"].sudo()
        for mo in self:
            if mo.components_availability_state != "available":
                continue
            if "subcontractor_id" in mo._fields and mo.subcontractor_id:
                continue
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
                if product.uom_id.compare(free - need, 0.0) < 0:
                    mo.components_availability_state = "unavailable"
                    mo.components_availability = _("Not Available")
                    break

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
            _("No free serial left in week %(prefix)s for %(product)s (01-99 used).")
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
            _("No free serial left today for %(product)s (01-99 used).")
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
                _("Lot/serial '%(name)s' already exists for %(product)s.")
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

    def action_generate_serial(self):
        """Generate the next lot/serial following the Matia standard.

        Lot-tracked finished goods get ``YYWW00``; serial non-TEKRMD goods
        get the next ``YYWWNN`` (01-99 per product/company/week); TEKRMD
        serial goods (code ``TEKRMD01``-``08``) get ``YY + month(A-L) + day
        + model(A-H) + sequence``. Each click creates one lot/serial.

        @return: True, or the standard result when the standard does not apply.
        """
        if len(self) != 1 or self.product_tracking not in ("lot", "serial"):
            return super().action_generate_serial()
        self.ensure_one()
        if not self.product_id:
            return super().action_generate_serial()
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
                _(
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
                "title": _("Invalid lot/serial"),
                "message": _(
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

    def _assign_raw_moves_committed(self):
        """Reserve open raw moves in a separate committed transaction.

        Decision 2026-11-12 (staging WHUS/MO/26-00072): the old in-request
        ``action_assign()`` lived in the same transaction as the pre-checks,
        so any pre-check raise rolled the reservation back and Close left
        nothing reserved. Assign now commits on its own cursor BEFORE the
        pre-checks run; a later pre-check raise can no longer undo it.

        Stuck-picked reset (same decision): core ``stock.move._action_assign``
        (staging ``stock_move.py:2084``) skips moves with ``picked=True``
        unless ``force_qty`` is set, so old ``picked=True`` moves without any
        move lines (leftover manual touches; nothing manual to protect) can
        never be re-reserved and the pre-check keeps listing them. Such
        line-less moves are reset to ``picked=False`` right before
        ``action_assign``; moves WITH lines are untouched so manual data is
        preserved.

        Scope is deliberately narrow: same user and context (no sudo, no
        privilege change), only ``action_assign`` on this order, then an
        explicit ``cr.commit()``. Nothing else is written on that cursor.
        The ``cr.commit()`` risk is accepted here because reservation data
        is idempotent (re-running Check availability converges) and losing
        it silently was the worse failure. In test mode the separate commit
        is skipped so test transactions stay rollback-safe.

        @return: None.
        @raises UserError/ValidationError: when assign itself fails
            (rolled back, nothing committed).
        """
        self.ensure_one()
        if not self.move_raw_ids.filtered(
            lambda m: m.state not in ("done", "cancel")
        ):
            return
        if getattr(self.pool, "in_test_mode", lambda: False)():
            stuck = self.move_raw_ids.filtered(
                lambda m: m.picked
                and not m.move_line_ids
                and m.state not in ("done", "cancel")
            )
            if stuck:
                stuck.write({"picked": False})
            self.action_assign()
            return
        with self.pool.cursor() as cr:
            try:
                mo_cr = self.with_env(self.env(cr=cr))
                stuck = mo_cr.move_raw_ids.filtered(
                    lambda m: m.picked
                    and not m.move_line_ids
                    and m.state not in ("done", "cancel")
                )
                if stuck:
                    stuck.write({"picked": False})
                mo_cr.action_assign()
            except Exception:
                cr.rollback()
                raise
            else:
                cr.commit()
        # The other cursor committed new move lines; this transaction cached
        # the moves (and their empty line sets) BEFORE that commit, so all
        # three levels must be dropped or the pre-checks below read stale
        # data and report freshly reserved moves as missing (staging
        # WHUS/MO/26-00072: first Produce listed 100+ reserved moves, the
        # second listed only the true 2). Moves first, then their lines.
        self.invalidate_recordset()
        self.move_raw_ids.invalidate_recordset()
        self.move_raw_ids.move_line_ids.invalidate_recordset()

    def button_mark_done(self):
        """Open the slim duration window instead of closing directly.

        Draft orders are confirmed first (Plan/Start are hidden, locked
        2026-11-12). Then open raw moves are reserved (auto Check
        availability — committed immediately so a later pre-check raise
        cannot roll it back; errors raise, never swallowed), and the
        sequential pre-checks run (availability, reservations, lot cover,
        finished lots); anything failing raises and no window opens.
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
        # Auto Check availability (locked 2026-11-12): reserve open raw
        # moves in their own committed transaction (see
        # _assign_raw_moves_committed) so a pre-check raise cannot roll
        # them back; the done/cancel exclusion is explicit here, errors
        # raise (never swallowed).
        self._assign_raw_moves_committed()
        self.env["matiamobility.manufacturing.produce.wizard"]._precheck_produce(self)
        return {
            "type": "ir.actions.act_window",
            "name": _("Controlled Produce"),
            "res_model": "matiamobility.manufacturing.produce.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_mo_id": self.id},
        }
