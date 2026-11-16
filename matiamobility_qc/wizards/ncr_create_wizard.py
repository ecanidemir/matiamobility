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
    onhand_qty_at,
    stock_spare_location_ids,
    stocked_lot_ids,
    stocked_product_ids,
)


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
    lot_id = fields.Many2one(
        string="Lot/Serial",
        comodel_name="stock.lot",
        domain="[('product_id', '=', product_id)]",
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
        "product_id", "wizard_id.warehouse_id",
        "wizard_id.source_location_id", "lot_id",
    )
    def _compute_available_lots(self):
        """List lots selectable for this batch (wizard source first).

        Same rule as the NCR batch rows, so manual wizard rows and form
        rows always agree. Batches prefilled from a transfer or MO keep
        their lot even when it is not on free stock. The field must stay
        in the view arch (even invisible): the web client only computes
        fields present in the arch spec, otherwise the dropdown sees an
        empty list.

        :return: None (writes computed fields).
        """
        for line in self:
            warehouse = line.wizard_id.warehouse_id
            avail = stocked_lot_ids(
                self.env,
                warehouse,
                line.product_id,
                line.wizard_id.source_location_id,
            )
            own = line.lot_id.id if line.lot_id else False
            ids = set(avail)
            if own:
                ids.add(own)
            line.available_lot_ids = self.env["stock.lot"].browse(sorted(ids))

    @api.depends("product_id", "wizard_id.source_location_id", "lot_id")
    def _compute_available_qty(self):
        """Show the free quantity at the wizard source (lot-aware).

        Same rule as the NCR batch rows (:func:`available_qty_at`), so
        the number shown is the number the confirm guard enforces.
        The field must be in the view arch to recompute on lot/source
        change, same rule as the lot list above.

        :return: None (writes computed fields).
        """
        for line in self:
            source = line.wizard_id.source_location_id
            line.available_qty = available_qty_at(
                self.env, line.product_id, source, line.lot_id
            )

    @api.depends("product_id", "wizard_id.source_location_id", "lot_id")
    def _compute_onhand_qty(self):
        """Show the depot total at the wizard source (lot-aware).

        Same scope as the free quantity above, but including reserved
        stock, so the user sees "free / depot / transfer" side by side.
        The field must be in the view arch to recompute on lot/source
        change, same rule as the lot list above.

        :return: None (writes computed fields).
        """
        for line in self:
            source = line.wizard_id.source_location_id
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
        fail at confirm ("lot does not belong to product").

        :return: None (updates the transient line only).
        """
        for line in self:
            if line.product_id:
                line.uom_id = line.product_id.uom_id
                line.lot_id = False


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
        string="Source Manufacturing Order",
        comodel_name="mrp.production",
        readonly=True,
    )
    mo_scope = fields.Selection(
        string="Manufacturing Order Content",
        selection=[
            ("finished", "Finished Product (Receipt)"),
            ("component", "Components (Consumption)"),
        ],
        default="finished",
        help="Which manufacturing order lines to load.",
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
        string="Batches to Segregate",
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
            self._default_from_production(defaults, scope="finished")
        else:
            self._default_standalone(defaults)
        if explicit_lines:
            defaults["line_ids"] = explicit_lines
        return defaults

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
                        },
                    )
                )
        if lines:
            defaults["line_ids"] = lines

    def _default_from_production(self, defaults, scope):
        """Prefill from the manufacturing order (finished or components).

        Quantities start at zero; the user types only the suspect
        quantity per batch (product and unit come prefilled). The source
        follows the actual move line shelves, same rule as transfers.

        :param defaults: defaults dict being built (updated in place).
        :param scope: 'finished' or 'component'.
        """
        production = self.env["mrp.production"].browse(
            defaults.get("production_id")
            or self.env.context.get("default_production_id")
        )
        if not production.exists():
            return
        defaults["production_id"] = production.id
        defaults["warehouse_id"] = production.picking_type_id.warehouse_id.id
        if scope == "component":
            moves = production.move_raw_ids
            fallback = production.location_src_id.id
            line_locs = moves.move_line_ids.mapped("location_id")
            if not line_locs:
                line_locs = moves.mapped("location_id")
        else:
            moves = production.move_finished_ids
            fallback = production.location_dest_id.id
            line_locs = moves.move_line_ids.mapped("location_dest_id")
            if not line_locs:
                line_locs = moves.mapped("location_dest_id")
        defaults["source_location_id"] = (
            self._most_common_location_id(line_locs) or fallback
        )
        lines = []
        for move in moves:
            lines.append(
                (
                    0,
                    0,
                    {
                        "product_id": move.product_id.id,
                        "product_uom_qty": 0.0,
                        "full_qty": move.product_uom_qty,
                        "uom_id": move.product_uom.id,
                    },
                )
            )
        if lines:
            defaults["line_ids"] = lines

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

    def action_load_finished(self):
        """Reload wizard lines from the MO finished product.

        :return: action reopening this wizard.
        """
        self.ensure_one()
        defaults = {}
        self._default_from_production(defaults, scope="finished")
        self.mo_scope = "finished"
        if defaults.get("source_location_id"):
            self.source_location_id = defaults["source_location_id"]
        self.line_ids = [(5, 0, 0)] + defaults.get("line_ids", [])
        return self._reopen()

    def action_load_components(self):
        """Reload wizard lines from the MO components.

        :return: action reopening this wizard.
        """
        self.ensure_one()
        defaults = {}
        self._default_from_production(defaults, scope="component")
        self.mo_scope = "component"
        if defaults.get("source_location_id"):
            self.source_location_id = defaults["source_location_id"]
        self.line_ids = [(5, 0, 0)] + defaults.get("line_ids", [])
        return self._reopen()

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
        """Validate, segregate to the NCR location, and create the NCRs.

        One NCR holds exactly one product: when the batches below carry
        several products, one draft NCR is opened per product (each with
        its own segregation moves), so nobody has to split them by hand.
        A single product keeps the previous behaviour (the NCR form opens
        directly); several products open the NCR list filtered to the new
        records. Rows left at zero are skipped silently.

        :return: action opening the created NCR(s).
        :raises UserError: on missing data, insufficient stock, or missing
            inventory rights.
        """
        self.ensure_one()
        # Zero-quantity rows are skipped silently: prefill starts every
        # row at zero and the user types (or Fill All restores) only the
        # suspect quantity. Negative rows are kept so the guards below
        # still reject them.
        active_lines = self.line_ids.filtered(
            lambda line: line.product_uom_qty != 0
        )
        if not active_lines:
            raise UserError(
                _(
                    "Enter a quantity for at least one batch before confirming."
                )
            )
        company = self.warehouse_id.company_id
        if self.source_location_id.company_id not in (False, company):
            raise UserError(
                _(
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
        # Button flow: the wizard — opened from a transfer, MO, or check —
        # is the only path allowed to set a linked source (see NCR create).
        ncr_model = self.env["matiamobility.ncr"].with_context(
            ncr_from_button=True
        )
        ncrs = self.env["matiamobility.ncr"].browse()
        try:
            ncr_location = self._resolve_ncr_location()
            freed = self._check_lines(company, active_lines)
            for product_id in sorted(groups):
                group_lines = groups[product_id]
                ncr = ncr_model.create(
                    {
                        "company_id": company.id,
                        "warehouse_id": self.warehouse_id.id,
                        "ncr_location_id": ncr_location.id,
                        "source_location_id": self.source_location_id.id,
                        "source_type": self.source_type,
                        "picking_id": self.picking_id.id or False,
                        "production_id": self.production_id.id or False,
                        "vendor_id": self.vendor_id.id or False,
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
                                    "origin_location_id": self.source_location_id.id,
                                },
                            )
                            for line in group_lines
                        ],
                    }
                )
                for wizard_line, ncr_line in zip(group_lines, ncr.line_ids):
                    move = ncr._make_internal_move(
                        wizard_line.product_id,
                        wizard_line.product_uom_qty,
                        wizard_line.uom_id,
                        wizard_line.lot_id,
                        self.source_location_id,
                        ncr_location,
                        ncr.name,
                    )
                    ncr_line.segregate_move_id = move.id
                ncr.segregated = True
                ncr.message_post(
                    body=_(
                        "Opened from %(source)s; %(count)d batch(es) segregated to %(loc)s.",
                        source=ncr.picking_id.display_name
                        or ncr.production_id.display_name
                        or _("standalone"),
                        count=len(ncr.line_ids),
                        loc=ncr_location.display_name,
                    )
                )
                freed_names = []
                for wizard_line in group_lines:
                    freed_names.extend(freed.get(wizard_line.id, []))
                if freed_names:
                    ncr.message_post(
                        body=_(
                            "Reservations freed automatically to cover the NCR quantity: %(docs)s.",
                            docs=", ".join(sorted(set(freed_names))),
                        )
                    )
                ncrs |= ncr
        except AccessError:
            raise UserError(
                _(
                    "Inventory access is required to open an NCR. "
                    "Ask your administrator for stock rights."
                )
            )
        except (UserError, ValidationError):
            raise
        except Exception as exc:
            raise UserError(
                _("Could not create the NCR: %(error)s.", error=exc)
            )
        if len(ncrs) == 1:
            return {
                "type": "ir.actions.act_window",
                "name": _("NCR %s", ncrs.name),
                "res_model": "matiamobility.ncr",
                "res_id": ncrs.id,
                "view_mode": "form",
            }
        source = (
            ncrs[0].picking_id.display_name
            or ncrs[0].production_id.display_name
            or _("standalone")
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("NCRs from %(source)s", source=source),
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
        """Validate tracking rules and stock coverage per line.

        Zero-quantity rows never reach here (the confirm skips them);
        every line below carries a suspect quantity. The ceiling is the
        depot total (reserved included): asking for more than physically
        sits on the shelf is rejected. When the free quantity falls
        short, reservations covering the gap are freed automatically
        (same transaction, rolled back if anything below fails).

        :param company: res.company of the warehouse.
        :param lines: wizard lines with a nonzero quantity.
        :return: dict mapping wizard line id to freed reservation names.
        :raises UserError: on tracking violations or insufficient stock.
        """
        freed = {}
        for line in lines:
            tracking = line.product_id.tracking
            if tracking in ("lot", "serial") and not line.lot_id:
                raise UserError(
                    _(
                        "Lot/serial is required for tracked product %(product)s.",
                        product=line.product_id.display_name,
                    )
                )
            if tracking == "serial" and line.product_uom_qty != 1:
                raise UserError(
                    _(
                        "Serial tracked product %(product)s must move one unit at a time.",
                        product=line.product_id.display_name,
                    )
                )
            if line.product_uom_qty <= 0:
                raise UserError(
                    _(
                        "Quantity must be positive for %(product)s.",
                        product=line.product_id.display_name,
                    )
                )
            # Odoo 19 has no uom.category: same reference unit = convertible.
            if not line.uom_id._has_common_reference(
                line.product_id.uom_id
            ):
                raise UserError(
                    _(
                        "Unit %(uom)s is not compatible with product %(product)s.",
                        uom=line.uom_id.display_name,
                        product=line.product_id.display_name,
                    )
                )
            if line.lot_id and line.lot_id.product_id != line.product_id:
                raise UserError(
                    _(
                        "Lot %(lot)s does not belong to product %(product)s.",
                        lot=line.lot_id.display_name,
                        product=line.product_id.display_name,
                    )
                )
            domain = [
                ("product_id", "=", line.product_id.id),
                ("location_id", "=", self.source_location_id.id),
            ]
            if line.lot_id:
                domain.append(("lot_id", "=", line.lot_id.id))
            needed = line.uom_id._compute_quantity(
                line.product_uom_qty, line.product_id.uom_id
            )
            total = onhand_qty_at(
                self.env,
                line.product_id,
                self.source_location_id,
                line.lot_id,
            )
            if total < needed:
                raise UserError(
                    _(
                        "Only %(total)s in depot for %(product)s in %(loc)s "
                        "(transfer %(transfer)s); %(needed)s requested.",
                        total=total,
                        product=line.product_id.display_name,
                        loc=self.source_location_id.display_name,
                        transfer=line.full_qty,
                        needed=line.product_uom_qty,
                    )
                )
            free = available_qty_at(
                self.env,
                line.product_id,
                self.source_location_id,
                line.lot_id,
            )
            if free < needed:
                freed[line.id] = self._auto_unreserve(line, needed)
        return freed

    def _auto_unreserve(self, line, needed):
        """Free reservations at the source until the line is covered.

        Unreserves whole assigned moves holding this product at the
        source location (oldest first, lot-aware), until the free
        quantity covers the requested amount. Moves that reserve other
        lots of a tracked product are left alone.

        :param line: wizard line being confirmed.
        :param needed: quantity needed in the product unit.
        :return: list of freed reservation display names.
        :raises UserError: when reservations cannot cover the gap.
        """
        freed_names = []
        source = self.source_location_id
        for _attempt in range(50):
            free = available_qty_at(
                self.env, line.product_id, source, line.lot_id
            )
            if free >= needed:
                return freed_names
            candidates = self.env["stock.move"].search(
                [
                    ("state", "in", ("assigned", "partially_available")),
                    ("product_id", "=", line.product_id.id),
                    ("move_line_ids.location_id", "=", source.id),
                ],
                order="id",
                limit=50,
            )
            moved = False
            for move in candidates:
                reserving = move.move_line_ids.filtered(
                    lambda ml, src=source, ln=line: ml.location_id.id
                    == src.id
                    and ml.product_id.id == ln.product_id.id
                    and (
                        not ln.lot_id
                        or (
                            ml.lot_id
                            and ml.lot_id.id == ln.lot_id.id
                        )
                    )
                    and ml.quantity > 0
                )
                if not reserving:
                    continue
                move._do_unreserve()
                name = move.picking_id.display_name or "#%s" % move.id
                if name not in freed_names:
                    freed_names.append(name)
                moved = True
                break
            if not moved:
                raise UserError(
                    _(
                        "Only %(free)s free for %(product)s in %(loc)s "
                        "and no further reservation can be freed.",
                        free=free,
                        product=line.product_id.display_name,
                        loc=source.display_name,
                    )
                )
        raise UserError(
            _(
                "Only %(free)s free for %(product)s in %(loc)s; "
                "too many reservations to free at once.",
                free=available_qty_at(
                    self.env, line.product_id, source, line.lot_id
                ),
                product=line.product_id.display_name,
                loc=source.display_name,
            )
        )
