# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""NCR creation wizard: prefill, availability check, segregation.

Opened from a transfer, a manufacturing order, or standalone. Confirms the
user really wants to segregate (the warning banner), moves the quantity to
the warehouse NCR location, and creates the NCR in draft.
"""

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..ncr_location import resolve_ncr_location
from ..ncr_stock import (
    available_qty_at,
    free_lot_ids_at,
    onhand_qty_at,
    stock_spare_location_ids,
    stocked_lot_ids,
    stocked_product_ids,
    user_visible_lot_ids,
)
from ..qc_location import resolve_qc_location


class NcrCreateWizardLine(models.TransientModel):
    """One product batch to segregate."""

    _name = "matiamobility.ncr.wizard.line"
    _description = "NCR Creation Wizard Line"

    wizard_id = fields.Many2one(
        string="NCR Creation",
        comodel_name="matiamobility.ncr.wizard",
        required=True,
        ondelete="cascade",
    )
    product_id = fields.Many2one(
        string="Product",
        comodel_name="product.product",
        required=True,
    )
    product_uom_qty = fields.Float(
        string="Quantity",
        required=True,
        digits="Product Unit",
    )
    full_qty = fields.Float(
        string="Transfer Qty",
        digits="Product Unit",
        help="Quantity of this batch on the source transfer; restored by "
        "Fill All.",
    )
    uom_id = fields.Many2one(
        string="Unit",
        comodel_name="uom.uom",
        required=True,
    )
    source_location_id = fields.Many2one(
        string="Source Location",
        comodel_name="stock.location",
        required=True,
        readonly=True,
        help="Reserved shelf this batch comes from; each batch moves "
        "from its own shelf.",
    )
    lot_id = fields.Many2one(
        string="Lot/Serial",
        comodel_name="stock.lot",
        domain="[('product_id', '=', product_id)]",
    )
    lot_prefilled = fields.Boolean(
        string="Lot Prefilled",
        default=False,
        readonly=True,
        help="Lot comes from the source move line; the cell stays "
        "read-only. Reopen the wizard to correct it.",
    )
    available_lot_ids = fields.Many2many(
        string="Available Lots",
        comodel_name="stock.lot",
        compute="_compute_available_lots",
        store=False,
        help="Lots of this product stocked at the wizard source location "
        "(Stock/Spare scope); the current lot stays selectable.",
    )
    available_qty = fields.Float(
        string="On Hand",
        compute="_compute_available_qty",
        store=False,
        digits="Product Unit",
        help="Free quantity of this product at the source location "
        "(lot-aware when a lot is set). The batch quantity cannot "
        "exceed it.",
    )
    onhand_qty = fields.Float(
        string="Depot Qty",
        compute="_compute_onhand_qty",
        store=False,
        digits="Product Unit",
        help="Total quantity of this product at the source location, "
        "including reserved stock (lot-aware when a lot is set). The "
        "batch quantity can never exceed it.",
    )

    @api.depends(
        "product_id", "source_location_id",
        "wizard_id.warehouse_id", "wizard_id.source_location_id",
        "lot_id",
    )
    def _compute_available_lots(self):
        """List lots selectable for this batch (batch source first).

        Same rule as the NCR batch rows, so manual wizard rows and form
        rows always agree. Batches prefilled from a transfer or MO keep
        their lot only when the user can read it (cross-company lots
        drop out instead of crashing the form); sudo-found ids are
        filtered through a user-scope search that never raises. The
        field must stay in the view arch (even invisible): the web
        client only computes fields present in the arch spec, otherwise
        the dropdown sees an empty list.

        :return: None (writes computed fields).
        """
        for line in self:
            warehouse = line.wizard_id.warehouse_id
            source = (
                line.source_location_id
                or line.wizard_id.source_location_id
            )
            qc_location = resolve_qc_location(
                self.env, warehouse, create=False
            )
            if qc_location and source and source.id == qc_location.id:
                # Quarantine-source batch (receipt fail): its lots sit
                # outside the Stock/Spare scope by design.
                sudo_ids = free_lot_ids_at(self.env, line.product_id, source)
            else:
                sudo_ids = stocked_lot_ids(
                    self.env,
                    warehouse,
                    line.product_id,
                    source,
                )
            visible_ids = user_visible_lot_ids(
                self.env, sudo_ids, line.lot_id
            )
            line.available_lot_ids = self.env["stock.lot"].browse(visible_ids)

    @api.depends(
        "product_id", "source_location_id",
        "wizard_id.source_location_id", "lot_id",
    )
    def _compute_available_qty(self):
        """Show the free quantity at the batch source (lot-aware).

        Same rule as the NCR batch rows (:func:`available_qty_at`), so
        the number shown is the number the confirm guard enforces.
        The field must be in the view arch to recompute on lot/source
        change, same rule as the lot list above.

        :return: None (writes computed fields).
        """
        for line in self:
            source = (
                line.source_location_id
                or line.wizard_id.source_location_id
            )
            line.available_qty = available_qty_at(
                self.env, line.product_id, source, line.lot_id
            )

    @api.depends(
        "product_id", "source_location_id",
        "wizard_id.source_location_id", "lot_id",
    )
    def _compute_onhand_qty(self):
        """Show the depot total at the batch source (lot-aware).

        Same scope as the free quantity above, but including reserved
        stock, so the user sees "free / depot / transfer" side by side.
        The field must be in the view arch to recompute on lot/source
        change, same rule as the lot list above.

        :return: None (writes computed fields).
        """
        for line in self:
            source = (
                line.source_location_id
                or line.wizard_id.source_location_id
            )
            line.onhand_qty = onhand_qty_at(
                self.env, line.product_id, source, line.lot_id
            )

    @api.model_create_multi
    def create(self, vals_list):
        """Fill the unit from the product when the caller did not.

        Prefill code passes the move unit explicitly; manual rows rely
        on the onchange, and this covers the RPC remainder.

        :param vals_list: list of value dicts.
        :return: created recordset.
        """
        for vals in vals_list:
            if not vals.get("uom_id") and vals.get("product_id"):
                product = self.env["product.product"].browse(
                    vals.get("product_id")
                )
                if product.exists():
                    vals["uom_id"] = product.uom_id.id
        return super().create(vals_list)

    @api.onchange("product_id")
    def _onchange_product_id(self):
        """Default the unit from the product; drop the previous lot.

        The lot belonged to the previous product, so keeping it would
        fail at confirm ("lot does not belong to product"). The source
        shelf is reset to the header source for the same reason: the
        prefilled shelf belonged to the previous product's reservation.

        :return: None (updates the transient line only).
        """
        for line in self:
            if line.product_id:
                line.uom_id = line.product_id.uom_id
                line.lot_id = False
                # A new product means a new choice: the old prefill lock
                # must not keep the cleared cell read-only.
                line.lot_prefilled = False
                line.source_location_id = (
                    line.wizard_id.source_location_id
                )


class NcrCreateWizard(models.TransientModel):
    """Collect NCR batches, then segregate and create the NCR."""

    _name = "matiamobility.ncr.wizard"
    _description = "NCR Creation Wizard"

    source_type = fields.Selection(
        string="Source",
        selection=[
            ("picking", "Transfer"),
            ("production", "Manufacturing Order"),
            ("standalone", "Manual Entry"),
        ],
        required=True,
        default="standalone",
        readonly=True,
    )
    picking_id = fields.Many2one(
        string="Source Transfer",
        comodel_name="stock.picking",
        readonly=True,
    )
    production_id = fields.Many2one(
        string="Source MO",
        comodel_name="mrp.production",
        readonly=True,
    )
    warehouse_id = fields.Many2one(
        string="Warehouse",
        comodel_name="stock.warehouse",
        required=True,
    )
    source_location_id = fields.Many2one(
        string="Source Location",
        comodel_name="stock.location",
        required=True,
        domain="[('id', 'in', available_source_location_ids)]",
        help="Stock is taken from here into the NCR location. Only Stock "
        "and Spare locations of this warehouse are listed; pick the "
        "shelf the batches come from.",
    )
    available_source_location_ids = fields.Many2many(
        string="Available Source Locations",
        comodel_name="stock.location",
        compute="_compute_available_source_locations",
        store=False,
        help="Stock and Spare locations of this warehouse; the current "
        "source stays selectable.",
    )
    vendor_id = fields.Many2one(
        string="Vendor",
        comodel_name="res.partner",
        domain="[('is_company', '=', True)]",
    )
    qc_check_id = fields.Many2one(
        string="Source QC Check",
        comodel_name="matiamobility.qc.check",
        readonly=True,
    )
    line_ids = fields.One2many(
        string="Batches to Report",
        comodel_name="matiamobility.ncr.wizard.line",
        inverse_name="wizard_id",
    )
    available_product_ids = fields.Many2many(
        string="Available Products",
        comodel_name="product.product",
        compute="_compute_available_products",
        store=False,
        help="Products with on-hand stock in this warehouse's Stock and "
        "Spare locations. Batches can only be picked from here.",
    )

    @api.depends("warehouse_id")
    def _compute_available_products(self):
        """List products selectable for new batches (Stock/Spare on-hand).

        One quant read per wizard open (never per row), shared
        rule with the NCR form rows.

        :return: None (writes computed fields).
        """
        for wizard in self:
            wizard.available_product_ids = (
                self.env["product.product"]
                .browse(stocked_product_ids(self.env, wizard.warehouse_id))
            )

    @api.depends("warehouse_id", "source_location_id")
    def _compute_available_source_locations(self):
        """List locations selectable as the wizard source.

        Only the warehouse Stock subtree (shelves included) and Spare
        locations; NCR, scrap, and transit locations never appear. The
        current source is always kept, so prefilled transfers and MOs
        keep their stock location. The field must stay in the view arch
        (even invisible), same rule as the lot list.

        :return: None (writes computed fields).
        """
        for wizard in self:
            avail = stock_spare_location_ids(
                self.env, wizard.warehouse_id
            )
            own = (
                wizard.source_location_id.id
                if wizard.source_location_id
                else False
            )
            ids = set(avail)
            if own:
                ids.add(own)
            wizard.available_source_location_ids = self.env[
                "stock.location"
            ].browse(sorted(ids))

    # -- Prefill ----------------------------------------------------------------------
    @api.model
    def default_get(self, fields_list):
        """Prefill warehouse, source, vendor, and lines from the context.

        :param fields_list: fields to compute defaults for.
        :return: defaults dict.
        """
        defaults = super().default_get(fields_list)
        source_type = defaults.get("source_type") or self.env.context.get(
            "default_source_type", "standalone"
        )
        defaults["source_type"] = source_type
        # A QC check passes an explicit failed batch; keep it verbatim.
        explicit_lines = self.env.context.get("default_line_ids")
        if source_type == "picking":
            self._default_from_picking(defaults)
        elif source_type == "production":
            self._default_from_production(defaults)
        else:
            self._default_standalone(defaults)
        if explicit_lines:
            defaults["line_ids"] = self._backfill_line_sources(
                explicit_lines, defaults.get("source_location_id")
            )
        return defaults

    @api.model
    def _backfill_line_sources(self, line_cmds, source_location_id):
        """Fill a missing batch source on explicit wizard lines.

        QC-check batches carry no source (product, quantity, unit, lot
        only); they come from the same shelf the header source points
        at, so the header source is a safe default. Lines that already
        carry a source keep it.

        :param line_cmds: (0, 0, values) commands from the context.
        :param source_location_id: header source id (or False).
        :return: new list of (0, 0, values) commands.
        """
        fixed = []
        for cmd in line_cmds or []:
            if (
                cmd[0] == 0
                and isinstance(cmd[2], dict)
                and not cmd[2].get("source_location_id")
            ):
                vals = dict(cmd[2])
                vals["source_location_id"] = source_location_id
                fixed.append((0, 0, vals))
            else:
                fixed.append(cmd)
        return fixed

    @api.model
    def _most_common_location_id(self, locations):
        """Return the most common internal location id (or False).

        Putaway spreads one transfer across several shelves; the wizard
        has a single source, so the shelf holding the most lines wins.
        Only internal locations count; anything else falls back to the
        caller default.

        :param locations: stock.location recordset (may be empty).
        :return: location id or False.
        """
        candidates = locations.filtered(
            lambda loc: loc.usage == "internal"
        )
        if not candidates:
            return False
        counts = {}
        for loc in candidates:
            counts[loc.id] = counts.get(loc.id, 0) + 1
        return max(counts, key=counts.get)

    def _picking_line_source_id(self, picking):
        """Find the shelf the transfer lines actually sit on.

        Incoming lines sit at their destination shelves after putaway;
        outgoing lines stay at their source shelves; internal lines sit
        at dest once done and at source before. Header locations stay
        at the warehouse root, so they report zero on hand.

        :param picking: stock.picking record (single).
        :return: location id or False when nothing usable found.
        """
        code = picking.picking_type_id.code
        move_lines = picking.move_line_ids
        if move_lines:
            if code == "outgoing":
                locs = move_lines.mapped("location_id")
            elif code == "incoming":
                locs = move_lines.mapped("location_dest_id")
            else:
                if picking.state == "done":
                    locs = move_lines.mapped("location_dest_id")
                else:
                    locs = move_lines.mapped("location_id")
            found = self._most_common_location_id(locs)
            if found:
                return found
        moves = picking.move_ids
        if moves:
            if code == "outgoing":
                locs = moves.mapped("location_id")
            elif code == "incoming":
                locs = moves.mapped("location_dest_id")
            else:
                if picking.state == "done":
                    locs = moves.mapped("location_dest_id")
                else:
                    locs = moves.mapped("location_id")
            return self._most_common_location_id(locs)
        return False

    def _default_from_picking(self, defaults):
        """Prefill from the source transfer.

        Quantities start at zero; the user types only the suspect
        quantity per batch (product, lot, and unit come prefilled).
        The source location follows the actual shelf the lines sit on
        (putaway may move them away from the header location), not the
        header itself; the most common line location wins.

        :param defaults: defaults dict being built (updated in place).
        """
        picking = self.env["stock.picking"].browse(
            defaults.get("picking_id")
            or self.env.context.get("default_picking_id")
        )
        if not picking.exists():
            return
        defaults["picking_id"] = picking.id
        defaults["warehouse_id"] = picking.picking_type_id.warehouse_id.id
        defaults["source_location_id"] = (
            self._picking_line_source_id(picking)
            or picking.location_dest_id.id
        )
        if picking.picking_type_id.code == "incoming" and picking.partner_id:
            defaults["vendor_id"] = picking.partner_id.id
        header_source = defaults["source_location_id"]
        picking_code = picking.picking_type_id.code

        def _row_source(source_loc, dest_loc):
            # The shelf the quantity actually sits on for this row:
            # incoming putaway dest, outgoing source, internal moves
            # dest once done (source shelf before that).
            if picking_code == "incoming":
                chosen = dest_loc
            elif picking_code == "outgoing":
                chosen = source_loc
            elif picking.state == "done":
                chosen = dest_loc
            else:
                chosen = source_loc
            return (chosen or source_loc or dest_loc or header_source).id

        lines = []
        for move_line in picking.move_line_ids:
            if not move_line.product_id or not move_line.quantity:
                continue
            lines.append(
                (
                    0,
                    0,
                    {
                        "product_id": move_line.product_id.id,
                        "product_uom_qty": 0.0,
                        "full_qty": move_line.quantity,
                        "uom_id": move_line.product_uom_id.id,
                        "lot_id": move_line.lot_id.id or False,
                        "source_location_id": _row_source(
                            move_line.location_id, move_line.location_dest_id
                        ),
                    },
                )
            )
        if not lines:
            for move in picking.move_ids:
                lines.append(
                    (
                        0,
                        0,
                        {
                            "product_id": move.product_id.id,
                            "product_uom_qty": 0.0,
                            "full_qty": move.product_uom_qty,
                            "uom_id": move.product_uom.id,
                            "source_location_id": _row_source(
                                move.location_id, move.location_dest_id
                            ),
                        },
                    )
                )
        if lines:
            defaults["line_ids"] = lines

    def _default_from_production(self, defaults):
        """Prefill from the manufacturing order (scope follows MO state).

        Draft and confirmed orders load components; in-progress orders
        load only the not-yet-consumed component moves (done and
        cancelled moves left the shelf or never will); to-close and done
        orders load the finished product, byproducts included (they live
        inside ``move_finished_ids``). Cancelled orders cannot open the
        wizard at all. Quantities start at zero; the user types only the
        suspect quantity per batch (product, lot, and unit come
        prefilled). The source follows the actual move line shelves,
        same rule as transfers. Each move becomes one row per reserved
        move line ((product, lot, unit) split); component moves without
        reserved lines stay unlisted (only reserved components can
        segregate), finished moves without usable lines fall back to
        one row per move. An order with no reserved components opens
        with an empty list; the reserved-only banner is always shown for
        manufacturing orders, so the list stays explained either way.

        :param defaults: defaults dict being built (updated in place).
        :raises UserError: on a cancelled manufacturing order.
        """
        production = self.env["mrp.production"].browse(
            defaults.get("production_id")
            or self.env.context.get("default_production_id")
        )
        if not production.exists():
            return
        if production.state == "cancel":
            raise UserError(
                self.env._(
                    "Cannot open an NCR from a cancelled manufacturing "
                    "order."
                )
            )
        defaults["production_id"] = production.id
        defaults["warehouse_id"] = production.picking_type_id.warehouse_id.id
        if production.state in ("to_close", "done"):
            moves = production.move_finished_ids.filtered(
                lambda move: move.state != "cancel"
            )
            fallback = production.location_dest_id.id
            line_locs = moves.move_line_ids.mapped("location_dest_id")
            if not line_locs:
                line_locs = moves.mapped("location_dest_id")
        else:
            moves = production.move_raw_ids.filtered(
                lambda move: move.state not in ("done", "cancel")
            )
            fallback = production.location_src_id.id
            line_locs = moves.move_line_ids.mapped("location_id")
            if not line_locs:
                line_locs = moves.mapped("location_id")
        defaults["source_location_id"] = (
            self._most_common_location_id(line_locs) or fallback
        )
        finished = production.state in ("to_close", "done")
        lines = []
        for move in moves:
            lines.extend(
                self._mo_move_wizard_lines(
                    move,
                    (
                        "location_dest_id"
                        if finished
                        else "location_id"
                    ),
                    allow_fallback=finished,
                )
            )
        if lines:
            defaults["line_ids"] = lines

    @api.model
    def _mo_move_wizard_lines(self, move, location_field, allow_fallback):
        """Build wizard rows for one MO move (one row per move line).

        A move line carries the real lot and shelf, so each usable line
        becomes its own row with the lot locked and the shelf prefilled.
        Usable means reserved for a component (``quantity > 0`` on
        ``stock.move.line``, the reserved amount — an unreserved move
        has no lines, so it stays unlisted) and produced for a finished
        move. Moves without usable lines fall back to one row per move
        only when the caller allows it (finished product, which sits in
        stock); component moves never fall back.

        :param move: stock.move record (single).
        :param location_field: move line shelf field (``location_id``
            for components, ``location_dest_id`` for finished moves).
        :param allow_fallback: one row per move when no usable lines.
        :return: list of (0, 0, values) commands.
        """
        rows = []
        for move_line in move.move_line_ids:
            if not move_line.product_id or not move_line.quantity:
                continue
            shelf = move_line[location_field]
            rows.append(
                (
                    0,
                    0,
                    {
                        "product_id": move_line.product_id.id,
                        "product_uom_qty": 0.0,
                        "full_qty": move_line.quantity,
                        "uom_id": move_line.product_uom_id.id,
                        "lot_id": move_line.lot_id.id or False,
                        "lot_prefilled": bool(move_line.lot_id),
                        "source_location_id": (
                            shelf.id if shelf else False
                        ),
                    },
                )
            )
        if not rows and allow_fallback:
            fallback_shelf = move[location_field]
            rows.append(
                (
                    0,
                    0,
                    {
                        "product_id": move.product_id.id,
                        "product_uom_qty": 0.0,
                        "full_qty": move.product_uom_qty,
                        "uom_id": move.product_uom.id,
                        "source_location_id": (
                            fallback_shelf.id
                            if fallback_shelf
                            else False
                        ),
                    },
                )
            )
        return rows

    def _default_standalone(self, defaults):
        """Default warehouse/source for a standalone NCR.

        :param defaults: defaults dict being built (updated in place).
        """
        warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", self.env.company.id)], limit=1
        )
        if warehouse:
            defaults["warehouse_id"] = warehouse.id
            defaults["source_location_id"] = warehouse.lot_stock_id.id

    @api.model
    def _detection_stage_for(
        self, source_type, picking_sequence_code=None, mo_state=None
    ):
        """Map the NCR source to its detection stage.

        The sequence code tells apart operation types that share a
        picking code (RES and INT are both internal): incoming
        receipts are caught at incoming inspection, deliveries and
        subcontractor resupplies expose faults in-process, finished
        manufacturing transfers expose finished-good faults at final
        inspection, unfinished orders expose component faults
        in-process, finished orders expose finished-good faults at
        final inspection, and anything else (manual entries, plain
        internal transfers) falls back to the warehouse. The result
        only pre-selects the draft field; the reporter can still
        correct it before submitting.

        :param source_type: wizard source (picking, production, standalone).
        :param picking_sequence_code: operation type prefix (IN, OUT,
            INT, RES, MO) or None.
        :param mo_state: manufacturing order state or None.
        :return: detected_at_location selection key.
        """
        if source_type == "production":
            if mo_state in ("to_close", "done"):
                return "final"
            return "in_process"
        if source_type == "picking":
            if picking_sequence_code == "IN":
                return "incoming"
            if picking_sequence_code in ("OUT", "RES"):
                return "in_process"
            if picking_sequence_code == "MO":
                return "final"
            return "warehouse"
        return "warehouse"

    def _reopen(self):
        """Reopen this wizard so the dialog stays open with fresh values.

        The Odoo 19 web client maps a falsy button result to
        ``ir.actions.act_window_close`` (``action_service.js``), which
        closes the hosting dialog. Every helper button below therefore
        returns this action instead of None.

        :return: window action reopening this wizard record.
        """
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_fill_all(self):
        """Set every row quantity to its prefilled full value.

        Rows without a prefilled value (explicit check batches) keep
        their typed quantity. Filled rows pass the normal confirm
        guards like typed rows.

        :return: action reopening this wizard.
        """
        self.ensure_one()
        for line in self.line_ids:
            if line.full_qty:
                line.product_uom_qty = line.full_qty
        return self._reopen()

    def action_reset_all(self):
        """Reset every row quantity to zero.

        :return: action reopening this wizard.
        """
        self.ensure_one()
        self.line_ids.write({"product_uom_qty": 0.0})
        return self._reopen()

    # -- Confirm ------------------------------------------------------------------------
    def action_confirm(self):
        """Validate and open the draft NCR(s) (no stock moves yet).

        One NCR holds exactly one product: when the batches below carry
        several products, one draft NCR is opened per product, so nobody
        has to split them by hand. A single product keeps the previous
        behaviour (the NCR form opens directly); several products open
        the NCR list filtered to the new records. Rows left at zero are
        skipped silently.

        Stock never moves here: the draft only records the suspect
        batches and waits for Submit, which segregates to the NCR
        location in the same transaction. Cancelling a draft therefore
        touches no stock at all. In the manufacturing path each batch
        segregates from its own reserved shelf (the header keeps the
        first batch origin).

        :return: action opening the created NCR(s).
        :raises UserError: on missing data or on quantities no depot
            could ever cover.
        """
        self.ensure_one()
        if (self.picking_id and self.picking_id.state == "cancel") or (
            self.production_id and self.production_id.state == "cancel"
        ):
            raise UserError(
                self.env._(
                    "Cannot open an NCR from a cancelled source document."
                )
            )
        # Zero-quantity rows are skipped silently: prefill starts every
        # row at zero and the user types (or Fill All restores) only the
        # suspect quantity. Negative rows are kept so the guards below
        # still reject them.
        active_lines = self.line_ids.filtered(
            lambda line: line.product_uom_qty != 0
        )
        if not active_lines:
            raise UserError(
                self.env._(
                    "Enter a quantity for at least one batch before confirming."
                )
            )
        company = self.warehouse_id.company_id
        if self.source_location_id.company_id not in (False, company):
            raise UserError(
                self.env._(
                    "Source location %(loc)s belongs to another company.",
                    loc=self.source_location_id.display_name,
                )
            )
        ncr_location = None
        groups = {}
        for wizard_line in active_lines:
            groups.setdefault(wizard_line.product_id.id, []).append(
                wizard_line
            )
        if self.source_type == "production":
            # Batches may come from several shelves; the header keeps
            # the first batch origin (same first-wins rule the NCR form
            # sync uses). Every batch still segregates from its own
            # shelf below.
            header_source_id = (
                active_lines[0].source_location_id
                or self.source_location_id
            ).id
        else:
            header_source_id = self.source_location_id.id
        # Button flow: the wizard — opened from a transfer, MO, or check —
        # is the only path allowed to set a linked source (see NCR create).
        ncr_model = self.env["matiamobility.ncr"].with_context(
            ncr_from_button=True
        )
        ncrs = self.env["matiamobility.ncr"].browse()
        try:
            ncr_location = self._resolve_ncr_location()
            self._check_lines(company, active_lines)
            for product_id in sorted(groups):
                group_lines = groups[product_id]
                ncr = ncr_model.create(
                    {
                        "company_id": company.id,
                        "warehouse_id": self.warehouse_id.id,
                        "ncr_location_id": ncr_location.id,
                        "source_location_id": header_source_id,
                        "source_type": self.source_type,
                        "picking_id": self.picking_id.id or False,
                        "production_id": self.production_id.id or False,
                        "detected_at_location": self._detection_stage_for(
                            self.source_type,
                            self.picking_id.picking_type_id.sequence_code
                            if self.picking_id
                            else None,
                            self.production_id.state
                            if self.production_id
                            else None,
                        ),
                        "vendor_id": self.vendor_id.id or False,
                        # A prefilled vendor means the fault came with the
                        # goods, so the supplier question starts answered.
                        # Vendorless NCRs stay unanswered for the reporter.
                        "supplier_related": (
                            "yes" if self.vendor_id else False
                        ),
                        "qc_check_id": self.qc_check_id.id or False,
                        "line_ids": [
                            (
                                0,
                                0,
                                {
                                    "product_id": line.product_id.id,
                                    "product_uom_qty": line.product_uom_qty,
                                    "uom_id": line.uom_id.id,
                                    "lot_id": line.lot_id.id or False,
                                    "origin_location_id": (
                                        line.source_location_id
                                        or self.source_location_id
                                    ).id,
                                },
                            )
                            for line in group_lines
                        ],
                    }
                )
                ncr.message_post(
                    body=self.env._(
                        "Opened from %(origin)s with %(count)d batch(es). "
                        "Stock stays on the shelf until Submit segregates "
                        "it to %(loc)s.",
                        origin=ncr.picking_id.display_name
                        or ncr.production_id.display_name
                        or self.env._("standalone"),
                        count=len(ncr.line_ids),
                        loc=ncr_location.display_name,
                    ),
                    subtype_xmlid="mail.mt_note",
                )
                ncrs |= ncr
        except AccessError:
            raise UserError(
                self.env._(
                    "Inventory access is required to open an NCR. "
                    "Ask your administrator for stock rights."
                )
            )
        except (UserError, ValidationError):
            raise
        except Exception:
            raise UserError(self.env._("Could not create the NCR."))
        if len(ncrs) == 1:
            return {
                "type": "ir.actions.act_window",
                "name": self.env._("NCR %s", ncrs.name),
                "res_model": "matiamobility.ncr",
                "res_id": ncrs.id,
                "view_mode": "form",
            }
        source = (
            ncrs[0].picking_id.display_name
            or ncrs[0].production_id.display_name
            or self.env._("standalone")
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("NCRs from %(origin)s", origin=source),
            "res_model": "matiamobility.ncr",
            "view_mode": "list,form",
            "domain": [("id", "in", ncrs.ids)],
        }

    def _resolve_ncr_location(self):
        """Find (or create) the warehouse NCR location.

        15 mirror: direct child of the warehouse view root
        (``WHTR/NCR Alani`` / ``WHUS/NCR Storage``). A legacy ``Stock/NCR``
        is moved in place, never duplicated.

        :return: stock.location record.
        """
        return resolve_ncr_location(self.env, self.warehouse_id, create=True)

    def _check_lines(self, company, lines):
        """Validate tracking rules and depot coverage per line.

        Zero-quantity rows never reach here (the confirm skips them);
        every line below carries a suspect quantity. The ceiling is the
        depot total (reserved included): asking for more than physically
        sits on the shelf is rejected here. Free-stock shortages are
        NOT handled here — nothing moves at creation, so reservations
        are freed later, atomically with segregation at Submit. Each
        batch is checked against its own shelf (the wizard header
        source is only the fallback for older rows).

        :param company: res.company of the warehouse.
        :param lines: wizard lines with a nonzero quantity.
        :raises UserError: on tracking violations or quantities no depot
            could ever cover.
        """
        # Rows sharing product/lot/shelf draw on one depot pool:
        # aggregate before comparing, or two halves pass alone.
        pooled_needed = {}
        for line in lines:
            pooled_source = line.source_location_id or self.source_location_id
            pooled_key = (
                line.product_id.id,
                line.lot_id.id or False,
                pooled_source.id if pooled_source else False,
            )
            pooled_needed[pooled_key] = pooled_needed.get(
                pooled_key, 0.0
            ) + line.uom_id._compute_quantity(
                line.product_uom_qty, line.product_id.uom_id
            )
        pooled_total = {}
        for line in lines:
            source = line.source_location_id or self.source_location_id
            if not line.source_location_id:
                raise UserError(
                    self.env._(
                        "Source location is missing for %(product)s; "
                        "reopen the wizard.",
                        product=line.product_id.display_name,
                    )
                )
            if source.company_id not in (False, company):
                raise UserError(
                    self.env._(
                        "Source location %(loc)s belongs to another company.",
                        loc=source.display_name,
                    )
                )
            tracking = line.product_id.tracking
            if tracking in ("lot", "serial") and not line.lot_id:
                raise UserError(
                    self.env._(
                        "Lot/serial is required for tracked product %(product)s.",
                        product=line.product_id.display_name,
                    )
                )
            if tracking == "serial" and line.product_uom_qty != 1:
                raise UserError(
                    self.env._(
                        "Serial tracked product %(product)s must move one unit at a time.",
                        product=line.product_id.display_name,
                    )
                )
            if line.product_uom_qty <= 0:
                raise UserError(
                    self.env._(
                        "Quantity must be positive for %(product)s.",
                        product=line.product_id.display_name,
                    )
                )
            # Odoo 19 has no uom.category: same reference unit = convertible.
            if not line.uom_id._has_common_reference(
                line.product_id.uom_id
            ):
                raise UserError(
                    self.env._(
                        "Unit %(uom)s is not compatible with product %(product)s.",
                        uom=line.uom_id.display_name,
                        product=line.product_id.display_name,
                    )
                )
            if line.lot_id and line.lot_id.product_id != line.product_id:
                raise UserError(
                    self.env._(
                        "Lot %(lot)s does not belong to product %(product)s.",
                        lot=line.lot_id.display_name,
                        product=line.product_id.display_name,
                    )
                )
            if line.lot_prefilled and not line.lot_id:
                raise UserError(
                    self.env._(
                        "Lot is prefilled from the manufacturing order "
                        "line; reopen the wizard to correct it."
                    )
                )
            pool_key = (
                line.product_id.id,
                line.lot_id.id or False,
                source.id,
            )
            if pool_key not in pooled_total:
                pooled_total[pool_key] = onhand_qty_at(
                    self.env,
                    line.product_id,
                    source,
                    line.lot_id,
                )
            total = pooled_total[pool_key]
            needed = pooled_needed[pool_key]
            if total < needed:
                raise UserError(
                    self.env._(
                        "Only %(total)s in depot for %(product)s in %(loc)s "
                        "(transfer %(transfer)s); %(needed)s requested.",
                        total=total,
                        product=line.product_id.display_name,
                        loc=source.display_name,
                        transfer=line.full_qty,
                        needed=needed,
                    )
                )
