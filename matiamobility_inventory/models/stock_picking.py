# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Helpers for transfer operations and the compact picking print.

Adds a header button that zeroes the done quantities of every open
line, so single-product processing no longer needs manual zeroing
of the other lines. Receipt-like moves (source bypasses reservation)
keep their line skeleton (lot/location) so Details stays prefilled;
reserved moves keep the unlinking path that also releases
reservations. Validating after zeroing creates the standard backorder
for the rest. Picked flags are cleared as well so Check Availability
comes back (core hides it while every open line stays picked).

Validation also heals stale Picked flags: core re-flags every move
when it validates without a picked open line, cancelled moves keep
that flag (their compute skips the cancel state) and the stale flag
then suppresses the core auto-pick on the next validation, which
silently moves nothing.

The compact Picking Operations print (MO Compact style) is driven by
the helpers below: single Depot column for IN/OUT/RES/MO, From+To for
INT, shortened internal location names, conditional Lot column, no
barcodes.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_round


class StockPicking(models.Model):
    """Clear done quantities on stock pickings."""

    _inherit = "stock.picking"

    def action_clear_done_quantities(self):
        """Set done quantity to zero and unpick all open moves.

        Moves whose source location bypasses reservation (incoming
        receipts and the like) keep their move-line skeleton: the zero
        writes go straight to the lines (lot/location preserved) instead
        of through ``move.quantity``, whose inverse would unlink
        fully-consumed lines and force location re-picking in Details.
        Subcontract MO sync is suppressed during the zeroing (nothing
        was received, open MOs stay untouched). On tracked moves every
        Details row keeps exactly one entry point: lot/lot_name rows
        stay as skeletons; lot-less zero rows beyond the first are
        assign leftovers and are unlinked, and a lot-less entry row is
        created when none exists, so Details is never empty (the unlink
        and create hooks are neutralised by the zero-quantity sync
        guard). Reserved moves keep the legacy path: the
        ``move.quantity`` write unlinks their lines and releases
        reservations. Clearing ``picked`` (via its inverse, which only
        flips line flags) brings back Check Availability; ``done``/``
        cancel`` moves and lines are untouched.

        @return: True.
        """
        open_moves = self.move_ids.filtered(
            lambda m: m.state not in ("done", "cancel")
        )
        if not open_moves:
            raise UserError(self.env._("There are no open lines to clear."))
        for move in open_moves:
            if move._should_bypass_reservation():
                open_lines = move.move_line_ids.filtered(
                    lambda ml: ml.state not in ("done", "cancel")
                )
                open_lines.with_context(mrp_subcontracting=True).write(
                    {"quantity": 0.0}
                )
                if move.has_tracking != "none":
                    bare = open_lines.filtered(
                        lambda ml: not ml.lot_id and not ml.lot_name
                    ).sorted("id")
                    if open_lines.filtered(lambda ml: ml.lot_id or ml.lot_name):
                        bare.unlink()
                    else:
                        bare[1:].unlink()
                        if not bare:
                            self.env["stock.move.line"].create(
                                {
                                    "move_id": move.id,
                                    "picking_id": move.picking_id.id,
                                    "product_id": move.product_id.id,
                                    "product_uom_id": move.product_uom.id,
                                    "location_id": move.location_id.id,
                                    "location_dest_id": move.location_dest_id.id,
                                    "company_id": move.company_id.id,
                                    "quantity": 0.0,
                                    "picked": False,
                                }
                            )
            else:
                move.quantity = 0
                move.move_line_ids.filtered(
                    lambda ml: ml.state not in ("done", "cancel")
                ).quantity = 0
            if move.picked:
                move.picked = False
        return True

    def _matia_clear_cancelled_picks(self):
        """Clear Picked flags left on cancelled moves.

        Core flags every move when it validates a picking that has no
        picked open line (``picking.move_ids.picked = True``), which
        writes the cancelled moves as well. Their flag never recomputes
        (``_compute_picked`` skips the ``cancel`` state), so it survives
        and the next validation believes a line is already picked: the
        core auto-pick is skipped and nothing is validated (no line
        done, no backorder, only ``date_done`` written).

        Only cancelled moves of open pickings are touched; picked open
        lines keep the user's selection and closed documents are never
        rewritten.

        @return: moves whose flag was cleared.
        """
        open_pickings = self.filtered(
            lambda picking: picking.state not in ("done", "cancel")
        )
        stale = open_pickings.move_ids.filtered(
            lambda move: move.state == "cancel" and move.picked
        )
        if stale:
            stale.picked = False
        return stale

    def button_validate(self):
        """Validate transfers after healing cancelled Picked flags.

        @return: the standard validation result (wizard action or True).
        """
        self._matia_clear_cancelled_picks()
        return super().button_validate()

    def _matia_compact_is_single_depot(self):
        """Whether this picking prints with a single Depot column.

        IN/OUT show their internal side only, RES (Stock to
        subcontractor, code internal like INT) shows its stock source
        only, MO operation receipts show their destination only. True
        INT transfers need both From and To. RES and INT share the
        ``internal`` code, so the operation ``sequence_code`` decides.

        @return: True for single-Depot layout, False for From+To.
        """
        self.ensure_one()
        code = self.picking_type_id.code or ""
        seq = self.picking_type_id.sequence_code or ""
        if code in ("incoming", "outgoing"):
            return True
        if code == "mrp_operation":
            return True
        if code == "internal" and seq == "RES":
            return True
        if seq == "MO":
            return True
        return False

    def _matia_compact_short_location(self, location):
        """Shorten a location name like the MO compact print.

        TR hides the ``WHTR/Stock`` root, other companies hide only
        the warehouse root. Never returns blank. Copy of the
        manufacturing helper on purpose: inventory cannot depend on
        manufacturing (it is the other way around).

        @param location: ``stock.location`` record.
        @return: shortened location name.
        """
        self.ensure_one()
        if not location:
            return ""
        name = location.complete_name or ""
        parts = [part for part in name.split("/") if part]
        if not parts:
            return name
        country = (self.company_id.country_id.code or "")
        if country == "TR" and len(parts) > 2 and parts[1] == "Stock":
            short = "/".join(parts[2:])
        else:
            short = "/".join(parts[1:]) if len(parts) > 1 else name
        return short or parts[-1]

    def _matia_compact_line_locations(self, move, side):
        """Distinct line locations on one side of a move, in line order.

        ``side="in"`` reads ``location_dest_id`` (the actual putaway
        result on receipts), ``side="out"`` reads ``location_id`` (the
        actual reservation shelves on deliveries). Only non-cancelled
        lines are read; empty when the picking has no lines yet.

        @param move: ``stock.move`` record.
        @param side: ``"in"`` or ``"out"``.
        @return: ``stock.location`` recordset (may be empty).
        """
        self.ensure_one()
        field = "location_dest_id" if side == "in" else "location_id"
        found = []
        for line in move.move_line_ids.sorted(key=lambda ml: (ml.id or 0)):
            if line.state == "cancel":
                continue
            loc = line[field]
            if loc and loc not in found:
                found.append(loc)
        return found

    def _matia_compact_putaway_for_move(self, move):
        """Core putaway prediction for one receipt move.

        Same anchor core assign uses: the move destination's
        ``_get_putaway_strategy`` (rules on ``location_in_id``). Only a
        prediction for open pickings without lines; assigned/done
        pickings show their real line destinations instead. Returns
        False when no rule matches.

        @param move: ``stock.move`` record.
        @return: ``stock.location`` record or False.
        """
        self.ensure_one()
        dest = move.location_dest_id
        product = move.product_id
        if not dest or not product:
            return False
        demand = move.product_uom._compute_quantity(
            move.product_uom_qty or 0.0, product.uom_id, rounding_method="HALF-UP"
        )
        putaway = dest._get_putaway_strategy(product, demand)
        if not putaway or putaway == dest:
            return False
        return putaway

    def _matia_compact_from_for_move(self, move):
        """Source side of one move for the compact print.

        Real reservation shelves (line sources) first, move source as
        fallback, shortened.

        @param move: ``stock.move`` record.
        @return: shortened location name(s), comma-separated.
        """
        self.ensure_one()
        locs = self._matia_compact_line_locations(move, "out")
        if locs:
            return ", ".join(
                self._matia_compact_short_location(loc) for loc in locs
            )
        return self._matia_compact_short_location(move.location_id)

    def _matia_compact_to_for_move(self, move):
        """Destination side of one move for the compact print.

        Real line destinations first (actual putaway result), core
        putaway prediction second (open pickings without lines), move
        destination last, shortened.

        @param move: ``stock.move`` record.
        @return: shortened location name(s), comma-separated.
        """
        self.ensure_one()
        locs = self._matia_compact_line_locations(move, "in")
        if locs:
            return ", ".join(
                self._matia_compact_short_location(loc) for loc in locs
            )
        putaway = self._matia_compact_putaway_for_move(move)
        if putaway:
            return self._matia_compact_short_location(putaway)
        return self._matia_compact_short_location(move.location_dest_id)

    def _matia_compact_is_receipt(self):
        """Whether the single Depot column shows the destination side.

        Receipts (IN/MO) print where the goods land (HEDEF), OUT/RES
        print where they are taken from (Kaynak). Same direction rule
        as ``_matia_compact_depot_for_move``; kept separate so the
        header and the cells cannot drift apart.

        @return: True for destination-side layout, False for source.
        """
        self.ensure_one()
        code = self.picking_type_id.code or ""
        seq = self.picking_type_id.sequence_code or ""
        return code in ("incoming", "mrp_operation") or seq == "MO"

    def _matia_compact_depot_for_move(self, move):
        """Internal location name for one move in single-Depot mode.

        Receipts (IN/MO) use the destination side (real line
        destinations, else the putaway rule prediction, else the move
        destination); OUT/RES use the source side (real reservation
        shelves, else the move source).

        @param move: ``stock.move`` record.
        @return: shortened location name (may be empty).
        """
        self.ensure_one()
        if self._matia_compact_is_receipt():
            return self._matia_compact_to_for_move(move)
        code = self.picking_type_id.code or ""
        seq = self.picking_type_id.sequence_code or ""
        if code == "outgoing" or (code == "internal" and seq == "RES"):
            return self._matia_compact_from_for_move(move)
        dest = move.location_dest_id
        src = move.location_id
        if dest and dest.usage == "internal":
            return self._matia_compact_short_location(dest)
        if src and src.usage == "internal":
            return self._matia_compact_short_location(src)
        return self._matia_compact_short_location(dest or src)

    def _matia_compact_has_serial(self):
        """Whether any line carries a lot/serial.

        Drives the conditional Lot column: the column appears only
        when at least one move line has ``lot_id`` or ``lot_name``.

        @return: True when the Lot column must be printed.
        """
        self.ensure_one()
        for line in self.move_line_ids:
            if line.lot_id or line.lot_name:
                return True
        return False

    def _matia_compact_lot_for_move(self, move):
        """Lot/serial summary for one move.

        Distinct lot names in line order (done lines preferred);
        quantities are not repeated here, the Quantity column owns
        them. Empty when the move has no lots.

        @param move: ``stock.move`` record.
        @return: comma-separated lot names or empty string.
        """
        self.ensure_one()
        names = []
        for line in move.move_line_ids.sorted(key=lambda ml: (ml.id or 0)):
            name = line.lot_id.name if line.lot_id else (line.lot_name or "")
            if name and name not in names:
                names.append(name)
        return ", ".join(names)

    def _matia_compact_qty_for_move(self, move):
        """Printable quantity for one move.

        Done pickings show the done quantity, open pickings show the
        demand so the sheet is useful before validation.

        @param move: ``stock.move`` record.
        @return: quantity as float.
        """
        self.ensure_one()
        if self.state == "done":
            return move.quantity or 0.0
        return move.product_uom_qty or 0.0

    @api.model
    def _matia_compact_format_qty(self, amount, uom):
        """Format a quantity without trailing zeros, locale-aware.

        Same rule as the MO compact print: whole numbers print bare,
        fractions keep UoM precision with the render language decimal
        separator and no thousands grouping.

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

    def _matia_compact_sorted_moves(self):
        """Moves in stable print order (product code, then id).

        @return: ``stock.move`` recordset.
        """
        self.ensure_one()
        return self.move_ids.sorted(
            key=lambda m: (
                m.product_id.default_code or "",
                m.product_id.display_name or "",
                m.id or 0,
            )
        )

    def _matia_compact_company_name(self):
        """Short company name for the compact print header.

        Same rule as the MO compact print: TR prints the short legal
        title, other companies print their full name.

        @return: display name string.
        """
        self.ensure_one()
        if (self.company_id.country_id.code or "") == "TR":
            return "Matia Robotics A.Ş."
        return self.company_id.name or ""
