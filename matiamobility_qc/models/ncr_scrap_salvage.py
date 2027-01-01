# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Recovered parts of a scrap decision: usable BOM components.

When a repair swaps a component, the donor body taken out of a unit
being scrapped can re-enter usable stock instead of vanishing with
the scrap. One salvage line names such a component, its recovered
quantity, and its destination shelf. The lines live on the scrap
NCR (a split disposition child included); validating the scrap order
returns them to stock. No repair job is opened: the units are gone,
only their reusable components come back.

Every line is validated server-side: the parent must ride the scrap
flow, the product must be a first-level BOM component of an NCR batch
product, the total recovered quantity per product may not exceed the
BOM ceiling of the NCR quantities, and the destination must sit in
the warehouse Stock/Spare scope. Once a linked scrap is done the
lines are locked; the execution stamp is the only exempt write.
"""

import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare

from ..ncr_stock import is_trusted_migration, stock_spare_location_ids
from .ncr_rework import bom_allowed_products, resolve_job_bom

_logger = logging.getLogger(__name__)


def salvage_ceiling_qty(env, ncr, product, uom):
    """Return how much of a component the NCR quantities can yield.

    The ceiling sums, over every NCR batch whose product BOM holds the
    component, the batch quantity scaled by the BOM row quantity per
    BOM unit (the BOM ``product_qty`` denominator included). Quantities
    convert into the requested unit. Returns None when the product is
    no BOM component of any batch product (no BOM, or not in it).

    :param env: Odoo environment.
    :param ncr: ``matiamobility.ncr`` record (single).
    :param product: candidate recovered ``product.product``.
    :param uom: ``uom.uom`` the ceiling is expressed in.
    :return: ceiling quantity in ``uom``, or None when not a component.
    """
    if not ncr or not product or not product.exists() or not uom:
        return None
    total = 0.0
    found = False
    seen_batch_products = set()
    for line in ncr.line_ids:
        batch_product = line.product_id
        if not batch_product or batch_product.id in seen_batch_products:
            continue
        seen_batch_products.add(batch_product.id)
        bom = resolve_job_bom(env, batch_product, ncr.company_id)
        if not bom or product.id not in bom_allowed_products(bom).ids:
            continue
        found = True
        if not bom.product_qty:
            continue
        batch_qty = sum(
            other.uom_id._compute_quantity(
                other.product_uom_qty, bom.product_uom_id
            )
            for other in ncr.line_ids
            if other.product_id.id == batch_product.id
        )
        ratio = batch_qty / bom.product_qty
        for bom_line in bom.bom_line_ids.sudo():
            if bom_line.product_id.id != product.id:
                continue
            expected = bom_line.product_qty * ratio
            total += bom_line.product_uom_id._compute_quantity(
                expected, uom
            )
    if not found:
        return None
    return total


def available_salvage_products(env, ncr):
    """List the BOM components recoverable from an NCR's batches.

    Every distinct batch product on the NCR resolves its first-level
    BOM (the same resolution the ceiling check uses); the recoverable
    set is the union of those BOMs' component products. A batch
    product without a BOM contributes nothing, so a BOM-less NCR
    yields an empty recordset.

    :param env: Odoo environment.
    :param ncr: ``matiamobility.ncr`` record (possibly empty).
    :return: ``product.product`` recordset of recoverable components.
    """
    found = env["product.product"].browse()
    if not ncr or not ncr.exists():
        return found
    seen = set()
    for batch in ncr.line_ids:
        if batch.product_id.id in seen:
            continue
        seen.add(batch.product_id.id)
        bom = resolve_job_bom(env, batch.product_id, ncr.company_id)
        if bom:
            found |= bom_allowed_products(bom)
    return found


def _check_serial_qty(env, product, qty, uom):
    """Raise unless a serial-tracked quantity is exactly one unit.

    Shared by the create/write check and the execution re-check so
    the two sites can never diverge. The quantity converts to the
    product unit without rounding, then compares against one with
    a tolerance at least as wide as the stored field's rounding
    step (``product_uom_qty`` stores at the "Product Unit"
    precision): a dozen-entered 0.0833 is accepted before storage
    (0.9996 units) and, stored as 0.08 dozen, still accepted at
    execution (0.96 units; the execution then moves exactly 1.0).
    In product-unit entries the tolerance stays 0.01.

    :param env: Odoo environment.
    :param product: serial-tracked ``product.product``.
    :param qty: quantity in ``uom``.
    :param uom: ``uom.uom`` of the quantity.
    :raises UserError: when the quantity is not one product unit.
    """
    qty_product_uom = uom._compute_quantity(qty, product.uom_id, round=False)
    digits = env["decimal.precision"].precision_get("Product Unit")
    storage_step = uom._compute_quantity(
        10 ** (-digits), product.uom_id, round=False
    )
    tolerance = max(0.01, storage_step)
    if float_compare(qty_product_uom, 1.0, precision_rounding=tolerance) != 0:
        raise UserError(
            env._(
                "Serial tracked product %(product)s must be "
                "recovered one unit at a time; use one "
                "recovered-parts line per serial number.",
                product=product.display_name,
            )
        )


def check_salvage_assignment(
    env, ncr, product, qty, uom, dest, taken=0.0, lot=None
):
    """Raise unless one recovered-parts assignment is admissible.

    :param env: Odoo environment.
    :param ncr: ``matiamobility.ncr`` receiving the line.
    :param product: recovered ``product.product``.
    :param qty: quantity of this assignment in ``uom``.
    :param uom: ``uom.uom`` of the quantity.
    :param dest: destination ``stock.location``.
    :param taken: quantity already assigned to the same product on
        this NCR, in ``uom`` (the caller converts).
    :param lot: ``stock.lot`` the part returns under, or an empty
        recordset/None. Required (and matching the product) for
        lot/serial tracked products; forbidden for untracked ones.
    :raises UserError: on a non-scrap flow, a non-positive quantity,
        a missing or mismatched lot on a tracked product (or a lot
        on an untracked one), a serial quantity other than one, a
        non-BOM product, an exceeded BOM ceiling, or a destination
        outside the warehouse Stock/Spare scope.
    """
    if (
        not ncr
        or ncr.decision != "scrap"
        or ncr.state not in ("submitted", "decided")
    ):
        raise UserError(
            env._(
                "Recovered parts can only be recorded on a scrap "
                "decision of %(ncr)s.",
                ncr=ncr.name if ncr else "-",
            )
        )
    if not product or not product.exists():
        raise UserError(env._("Recovered part product is required."))
    if not qty or qty <= 0:
        raise UserError(
            env._(
                "Recovered quantity of %(product)s must be positive.",
                product=product.display_name,
            )
        )
    if not uom or not uom._has_common_reference(product.uom_id):
        raise UserError(
            env._(
                "Unit %(uom)s is not compatible with product %(product)s.",
                uom=uom.display_name if uom else "-",
                product=product.display_name,
            )
        )
    lot = lot or env["stock.lot"].browse()
    if product.tracking in ("lot", "serial"):
        if not lot or not lot.exists():
            raise UserError(
                env._(
                    "Lot or serial number is required to recover "
                    "tracked product %(product)s.",
                    product=product.display_name,
                )
            )
        if lot.product_id != product:
            raise UserError(
                env._(
                    "Lot %(lot)s does not belong to recovered "
                    "product %(product)s.",
                    lot=lot.display_name,
                    product=product.display_name,
                )
            )
        if product.tracking == "serial":
            _check_serial_qty(env, product, qty, uom)
    elif lot:
        raise UserError(
            env._(
                "Product %(product)s is not lot or serial tracked "
                "and cannot carry a lot; recovered parts of "
                "untracked products return without a lot or "
                "serial number.",
                product=product.display_name,
            )
        )
    ceiling = salvage_ceiling_qty(env, ncr, product, uom)
    if ceiling is None:
        raise UserError(
            env._(
                "Product %(product)s is not a component in the bill of "
                "materials of %(ncr)s; only BOM components can be "
                "recovered from a scrap decision.",
                product=product.display_name,
                ncr=ncr.name,
            )
        )
    rounding = uom.rounding or 0.01
    if float_compare(taken + qty, ceiling, precision_rounding=rounding) > 0:
        raise UserError(
            env._(
                "Recovered quantity of %(product)s exceeds what the "
                "scrapped quantity of %(ncr)s can yield (%(ceiling)s).",
                product=product.display_name,
                ncr=ncr.name,
                ceiling=ceiling,
            )
        )
    scope_ids = stock_spare_location_ids(env, ncr.warehouse_id)
    if not dest or not dest.exists() or dest.id not in scope_ids:
        raise UserError(
            env._(
                "Recovered parts of %(ncr)s can only return to a Stock "
                "or Spare location of %(warehouse)s.",
                ncr=ncr.name,
                warehouse=ncr.warehouse_id.display_name,
            )
        )


def _scrap_done(ncr):
    """Whether any scrap order linked to the NCR is already done.

    :param ncr: ``matiamobility.ncr`` record.
    :return: True when a linked scrap validates (lines locked).
    """
    return any(
        scrap.state == "done"
        for scrap in ncr.line_ids.mapped("scrap_id")
    )


def inventory_location(env, company):
    """Find (or create) the inventory-adjustment location.

    The core ``stock.stock_location_inventory`` external id only
    exists when demo data loaded it, so a fresh ``--without-demo``
    database has no such record. Resolution never relies on the
    xmlid: an ``usage='inventory'`` location of the company (then
    a company-shared one) is reused, and when none exists one is
    created for the company.

    :param env: Odoo environment.
    :param company: ``res.company`` the location belongs to.
    :return: ``stock.location`` with ``usage='inventory'``.
    """
    locations = env["stock.location"].sudo()
    company_id = company.id if company else False
    for domain_company in (company_id, False):
        location = locations.search(
            [("usage", "=", "inventory"), ("company_id", "=", domain_company)],
            limit=1,
        )
        if location:
            return location
        if not domain_company:
            break
    try:
        with env.cr.savepoint():
            return locations.create(
                {
                    "name": "Inventory adjustment",
                    "usage": "inventory",
                    "company_id": company_id or False,
                }
            )
    except Exception:
        # A concurrent create won the race; share its location.
        return locations.search(
            [
                ("usage", "=", "inventory"),
                ("company_id", "=", company_id or False),
            ],
            limit=1,
        )


class NcrScrapSalvage(models.Model):
    """Scrap decisions carry their recovered BOM components here."""

    _inherit = "matiamobility.ncr"

    salvage_line_ids = fields.One2many(
        string="Recovered Parts",
        comodel_name="matiamobility.ncr.salvage.line",
        inverse_name="ncr_id",
        help="Usable components recovered from the scrapped units; "
        "they return to stock when the scrap order validates.",
    )
    x_salvage_locked = fields.Boolean(
        string="Recovered Parts Locked",
        compute="_compute_x_salvage_locked",
        store=False,
        readonly=True,
        help="Whether a linked scrap order is already validated; "
        "the recovered parts can no longer change then.",
    )

    @api.depends("line_ids.scrap_id.state", "salvage_line_ids.move_id")
    def _compute_x_salvage_locked(self):
        """Flag NCRs whose recovered parts are frozen by a done scrap.

        :return: None (writes computed field).
        """
        for ncr in self:
            ncr.x_salvage_locked = _scrap_done(ncr) or bool(
                ncr.salvage_line_ids.filtered("move_id")
            )

    def _sync_salvage_lines(self, salvage_vals):
        """Replace the recovered-parts lines with the given values.

        Old lines are removed first (none has executed before its
        scrap validates), then every dict creates a server-validated
        line, so an invalid entry rolls the whole decision back.

        :param salvage_vals: list of line value dicts (possibly empty).
        :return: created ``matiamobility.ncr.salvage.line`` recordset.
        """
        self.ensure_one()
        self.salvage_line_ids.unlink()
        if not salvage_vals:
            return self.env["matiamobility.ncr.salvage.line"].browse()
        return self.env["matiamobility.ncr.salvage.line"].create(
            [
                dict(vals, ncr_id=self.id)
                for vals in salvage_vals
            ]
        )

    def _clear_salvage_lines(self):
        """Drop every recovered-parts line (non-scrap decisions).

        A done linked scrap freezes the lines: clearing is then a
        no-op (the unlink guard would raise), so plain decision
        writes and the decide/redecide hooks can call this blindly.

        :return: True.
        """
        self.ensure_one()
        if self.salvage_line_ids and not _scrap_done(self):
            self.salvage_line_ids.unlink()
        return True

    def _salvage_lot_suggestion(self, product):
        """Suggest the removed lot known for a recovered product.

        Looks at this NCR's rework jobs: consumption lines whose
        removed product is ``product`` and whose removed lot is set.
        Returns that lot only when every such line names the same
        single lot; with none or several distinct lots it returns
        empty and the user picks. The repaired unit's own lot is
        never suggested: a consumed/removed component lot is not
        the parent unit lot.

        :param product: candidate recovered ``product.product``.
        :return: ``stock.lot`` recordset (one record or empty).
        """
        if not self:
            return self.env["stock.lot"].browse()
        self.ensure_one()
        if not product or not product.exists() or product.tracking == "none":
            return self.env["stock.lot"].browse()
        lot_ids = set(
            self.env["matiamobility.ncr.rework.line"]
            .search(
                [
                    ("job_id.ncr_id", "=", self.id),
                    ("removed_product_id", "=", product.id),
                    ("removed_lot_id", "!=", False),
                    ("removed_lot_id.product_id", "=", product.id),
                ]
            )
            .mapped("removed_lot_id")
            .ids
        )
        if len(lot_ids) == 1:
            return self.env["stock.lot"].browse(next(iter(lot_ids)))
        return self.env["stock.lot"].browse()

    def _execute_salvage_lines(self):
        """Return every not-yet-executed recovered part to stock.

        The NCR row is locked first (``FOR UPDATE``, same pattern as
        the decide buttons): a concurrent validation cannot execute
        the same lines twice between the move check and the stamp.
        One inventory-adjustment quant plus one internal move per
        line, each inside its own savepoint, so a failed line rolls
        back its quant instead of committing phantom stock while the
        other lines still execute; failures are logged and swallowed
        per line so a salvage problem never breaks the scrap
        validation that triggered this. Lines carrying a move are
        skipped (idempotent re-runs).

        :return: executed ``stock.move`` recordset.
        """
        self.ensure_one()
        self.env.cr.execute(
            "SELECT id FROM matiamobility_ncr "
            "WHERE id = %s FOR UPDATE",
            (self.id,),
        )
        self.salvage_line_ids.invalidate_recordset(["move_id"])
        executed = self.env["stock.move"].browse()
        for line in self.salvage_line_ids.filtered(
            lambda rec: not rec.move_id
        ):
            try:
                with self.env.cr.savepoint():
                    move = line._execute()
            except Exception:
                _logger.warning(
                    "Recovered part execution skipped for %s (%s)",
                    self.name,
                    line.product_id.display_name,
                    exc_info=True,
                )
                continue
            if move:
                executed |= move
        return executed


class NcrScrapSalvageLine(models.Model):
    """One usable component recovered from a scrap decision."""

    _name = "matiamobility.ncr.salvage.line"
    _description = "NCR Recovered Part"
    _order = "id"

    ncr_id = fields.Many2one(
        string="NCR",
        comodel_name="matiamobility.ncr",
        required=True,
        ondelete="cascade",
        help="Scrap NCR this recovered part belongs to.",
    )
    company_id = fields.Many2one(
        string="Company",
        comodel_name="res.company",
        related="ncr_id.company_id",
        store=True,
        readonly=True,
    )
    product_id = fields.Many2one(
        string="Recovered Product",
        comodel_name="product.product",
        required=True,
        check_company=True,
        domain="[('id', 'in', available_product_ids)]",
        help="BOM component recovered from the scrapped units.",
    )
    lot_id = fields.Many2one(
        string="Lot/Serial",
        comodel_name="stock.lot",
        domain="[('product_id', '=', product_id)]",
        check_company=True,
        help="Lot or serial of the recovered part; required for "
        "tracked products.",
    )
    tracking = fields.Selection(
        related="product_id.tracking",
        readonly=True,
    )
    available_product_ids = fields.Many2many(
        string="Available Recovered Products",
        comodel_name="product.product",
        compute="_compute_available_products",
        compute_sudo=True,
        store=False,
        help="BOM components of the NCR batch products that can be "
        "recovered; the recovered product can only be picked here.",
    )
    product_uom_qty = fields.Float(
        string="Recovered Quantity",
        required=True,
        digits="Product Unit",
        help="Quantity recovered into stock in the line unit.",
    )
    uom_id = fields.Many2one(
        string="Unit",
        comodel_name="uom.uom",
        required=True,
        help="Unit of the recovered quantity.",
    )
    dest_location_id = fields.Many2one(
        string="Destination Location",
        comodel_name="stock.location",
        required=True,
        domain="[('id', 'in', available_dest_location_ids)]",
        help="Stock or Spare shelf the recovered part returns to.",
    )
    available_dest_location_ids = fields.Many2many(
        string="Available Destination Locations",
        comodel_name="stock.location",
        compute="_compute_available_dest_locations",
        store=False,
        help="Stock and Spare locations of the NCR warehouse; the "
        "recovered part can only return to one of them.",
    )
    move_id = fields.Many2one(
        string="Recovery Move",
        comodel_name="stock.move",
        readonly=True,
        help="Internal move executed when the scrap validated.",
    )

    _qty_positive = models.Constraint(
        "CHECK(product_uom_qty > 0)",
        # pylint: disable-next=prefer-env-translation
        _("Recovered quantity must be positive."),
    )

    @api.depends("ncr_id.line_ids.product_id", "ncr_id.company_id")
    def _compute_available_products(self):
        """List the BOM components recoverable from this NCR.

        :return: None (writes computed fields).
        """
        for line in self:
            line.available_product_ids = available_salvage_products(
                self.env, line.ncr_id
            )

    @api.depends("ncr_id.warehouse_id")
    def _compute_available_dest_locations(self):
        """List the Stock/Spare shelves recovery may return to.

        :return: None (writes computed fields).
        """
        cache = {}
        for line in self:
            scope_ids = stock_spare_location_ids(
                self.env, line.ncr_id.warehouse_id, _scope_cache=cache
            )
            own = line.dest_location_id.id or False
            ids = set(scope_ids)
            if own:
                ids.add(own)
            line.available_dest_location_ids = (
                self.env["stock.location"].browse(sorted(ids))
            )

    @api.onchange("product_id")
    def _onchange_product_id(self):
        """Follow the product's unit and suggest its removed lot.

        :return: None.
        """
        if self.product_id:
            self.uom_id = self.product_id.uom_id
            suggestion = self.ncr_id._salvage_lot_suggestion(
                self.product_id
            )
            self.lot_id = suggestion or False

    def _check_editable(self, ncrs):
        """Block recovered-parts changes on locked scrap decisions.

        Managers only (the decide flows run as managers); a done
        linked scrap freezes the lines. Only the trusted migration
        is exempt: the execution stamp never passes through here
        (the sudo stamp branch in ``write`` returns earlier), so no
        forgeable context flag can unlock a locked parent.

        :param ncrs: parent NCR recordset being edited.
        :raises UserError: on a non-manager, or a done linked scrap.
        """
        if is_trusted_migration(self.env):
            return
        if not self.env.user._is_ncr_manager_or_admin():
            raise UserError(
                self.env._(
                    "Only the NCR Manager group can change recovered "
                    "parts."
                )
            )
        for ncr in ncrs:
            if _scrap_done(ncr):
                raise UserError(
                    self.env._(
                        "Recovered parts of %(ncr)s are locked: its "
                        "scrap order is already validated.",
                        ncr=ncr.name,
                    )
                )

    def _serial_lot_taken(self, ncr, lot, exclude_ids=()):
        """Whether a serial number is already recovered on an NCR.

        Serial-tracked recovery is one line per serial number: the
        same lot may never appear on two salvage lines of one NCR
        (lot-tracked products may split one lot across lines).

        :param ncr: parent NCR.
        :param lot: ``stock.lot`` in question.
        :param exclude_ids: line ids to leave out (write targets
            or the executing line).
        :return: True when another line already carries the lot.
        """
        if not ncr or not lot:
            return False
        return bool(
            ncr.salvage_line_ids.filtered(
                lambda rec: rec.lot_id.id == lot.id
                and rec.id not in exclude_ids
            )
        )

    def _raise_serial_lot_duplicate(self, ncr, product, lot):
        """Reject carrying one serial number on two salvage lines.

        :param ncr: parent NCR.
        :param product: recovered serial ``product.product``.
        :param lot: duplicated ``stock.lot``.
        :raises UserError: always.
        """
        raise UserError(
            self.env._(
                "Serial number %(lot)s of %(product)s is already "
                "recovered on %(ncr)s; use one recovered-parts "
                "line per serial number.",
                lot=lot.display_name,
                product=product.display_name,
                ncr=ncr.name if ncr else "-",
            )
        )

    def _taken_qty(self, ncr, product, uom, exclude_ids=()):
        """Sum already assigned quantities of one product on an NCR.

        :param ncr: parent NCR.
        :param product: recovered product.
        :param uom: unit the total is expressed in.
        :param exclude_ids: line ids to leave out (the edited line).
        :return: assigned quantity in ``uom``.
        """
        total = 0.0
        others = ncr.salvage_line_ids.filtered(
            lambda rec: rec.product_id.id == product.id
            and rec.id not in exclude_ids
        )
        for other in others:
            total += other.uom_id._compute_quantity(
                other.product_uom_qty, uom
            )
        return total

    @api.model_create_multi
    def create(self, vals_list):
        """Create recovered parts only on an open scrap decision.

        :param vals_list: list of value dicts.
        :raises UserError: on locked parents, non-manager callers, or
            any assignment :func:`check_salvage_assignment` rejects.
        :return: created recordset.
        """
        if is_trusted_migration(self.env):
            return super().create(vals_list)
        if any(vals.get("move_id") for vals in vals_list):
            # Mirror of the write guard: the recovery move stamp is
            # only ever set by the scrap-validation execution itself.
            raise UserError(
                self.env._(
                    "The recovery move is stamped automatically "
                    "when the scrap validates; it cannot be set "
                    "by hand."
                )
            )
        ncrs = self.env["matiamobility.ncr"].browse(
            {vals.get("ncr_id") for vals in vals_list if vals.get("ncr_id")}
        )
        self._check_editable(ncrs)
        grouped = {}
        seen_serial_keys = set()
        for vals in vals_list:
            ncr = self.env["matiamobility.ncr"].browse(vals.get("ncr_id"))
            product = self.env["product.product"].browse(
                vals.get("product_id")
            )
            uom = (
                self.env["uom.uom"].browse(vals.get("uom_id"))
                if vals.get("uom_id")
                else product.uom_id
            )
            if not vals.get("uom_id") and product:
                vals["uom_id"] = product.uom_id.id
            dest = self.env["stock.location"].browse(
                vals.get("dest_location_id")
            )
            lot = self.env["stock.lot"].browse(vals.get("lot_id") or False)
            # Serial uniqueness runs before the assignment check so
            # a duplicated serial reports its specific error instead
            # of the (also exceeded) BOM ceiling.
            if product.tracking == "serial" and lot:
                serial_key = (ncr.id, lot.id)
                if serial_key in seen_serial_keys or (
                    self._serial_lot_taken(ncr, lot)
                ):
                    self._raise_serial_lot_duplicate(ncr, product, lot)
                seen_serial_keys.add(serial_key)
            if not product.exists():
                # Raises the flow/product error in one place.
                check_salvage_assignment(
                    self.env,
                    ncr,
                    product,
                    vals.get("product_uom_qty") or 0.0,
                    uom,
                    dest,
                    lot=lot,
                )
            # Running batch total per (NCR, product), kept in the
            # product unit so mixed entry units still add up.
            key = (ncr.id, product.id)
            taken_product_uom = grouped.get(key, 0.0)
            if key not in grouped:
                taken_product_uom = self._taken_qty(
                    ncr, product, product.uom_id
                )
            taken = product.uom_id._compute_quantity(
                taken_product_uom, uom
            )
            check_salvage_assignment(
                self.env,
                ncr,
                product,
                vals.get("product_uom_qty") or 0.0,
                uom,
                dest,
                taken=taken,
                lot=lot,
            )
            grouped[key] = taken_product_uom + uom._compute_quantity(
                vals.get("product_uom_qty") or 0.0, product.uom_id
            )
        return super().create(vals_list)

    def write(self, vals):
        """Validate recovered parts; stamps only via execution.

        :param vals: values to write.
        :raises UserError: on locked parents, forged stamps, or any
            assignment :func:`check_salvage_assignment` rejects.
        :return: True.
        """
        if is_trusted_migration(self.env):
            return super().write(vals)
        if "move_id" in vals:
            if not (
                self.env.su
                and self.env.context.get("ncr_salvage_execute")
                and set(vals) == {"move_id"}
            ):
                raise UserError(
                    self.env._(
                        "The recovery move is stamped automatically "
                        "when the scrap validates; it cannot be set "
                        "by hand."
                    )
                )
            return super().write(vals)
        self._check_editable(self.mapped("ncr_id"))
        # Grouped ceiling check (same pattern as create): a bulk
        # write edits every target line at once, so each line must
        # be checked against the other targets' NEW values, not
        # their current ones -- otherwise A=1,B=1 written to qty=2
        # would pass individually against a ceiling of 3 and land
        # at 4 total.
        grouped = {}
        seen_serial_keys = set()
        for line in self:
            ncr = (
                self.env["matiamobility.ncr"].browse(vals["ncr_id"])
                if "ncr_id" in vals
                else line.ncr_id
            )
            product = (
                self.env["product.product"].browse(vals["product_id"])
                if "product_id" in vals
                else line.product_id
            )
            uom = (
                self.env["uom.uom"].browse(vals["uom_id"])
                if "uom_id" in vals
                else line.uom_id
            )
            dest = (
                self.env["stock.location"].browse(
                    vals["dest_location_id"]
                )
                if "dest_location_id" in vals
                else line.dest_location_id
            )
            lot = (
                self.env["stock.lot"].browse(vals["lot_id"] or False)
                if "lot_id" in vals
                else line.lot_id
            )
            qty = vals.get("product_uom_qty", line.product_uom_qty)
            key = (ncr.id, product.id)
            if key not in grouped:
                # Quantity of lines outside this write target, in
                # the product unit (running total kept there, like
                # create, so mixed entry units still add up).
                grouped[key] = self._taken_qty(
                    ncr, product, product.uom_id, exclude_ids=self.ids
                )
            taken = product.uom_id._compute_quantity(grouped[key], uom)
            # Serial uniqueness before the assignment check: the
            # specific duplicate error must win over the ceiling.
            if product.tracking == "serial" and lot:
                serial_key = (ncr.id, lot.id)
                if serial_key in seen_serial_keys or (
                    self._serial_lot_taken(
                        ncr, lot, exclude_ids=self.ids
                    )
                ):
                    self._raise_serial_lot_duplicate(ncr, product, lot)
                seen_serial_keys.add(serial_key)
            check_salvage_assignment(
                self.env, ncr, product, qty, uom, dest, taken=taken, lot=lot
            )
            grouped[key] += uom._compute_quantity(qty, product.uom_id)
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_guard(self):
        """Block deleting recovered parts of a validated scrap.

        :raises UserError: when a linked scrap is done.
        """
        if is_trusted_migration(self.env):
            return
        self._check_editable(self.mapped("ncr_id"))

    def _execute(self):
        """Return this recovered part to its destination shelf.

        An inventory-adjustment quant makes the quantity on hand at
        the inventory location, then one internal move carries it to
        the destination and is stamped on the line. Already executed
        lines return their existing move.

        :return: executed ``stock.move`` (existing when already done).
        """
        self.ensure_one()
        if self.move_id.exists() and self.move_id.state == "done":
            return self.move_id
        line = self.sudo().with_context(ncr_salvage_execute=True)
        ncr = line.ncr_id
        # Cheap re-check at execution time: the product may have
        # become tracked (or the destination archived) since the
        # line was saved. Raising here lands inside the per-line
        # savepoint of _execute_salvage_lines, so no phantom quant
        # is committed for this line.
        if line.product_id.tracking in ("lot", "serial"):
            if not line.lot_id or not line.lot_id.exists():
                raise UserError(
                    self.env._(
                        "Lot or serial number is required to recover "
                        "tracked product %(product)s.",
                        product=line.product_id.display_name,
                    )
                )
            if line.lot_id.product_id != line.product_id:
                raise UserError(
                    self.env._(
                        "Lot %(lot)s does not belong to recovered "
                        "product %(product)s.",
                        lot=line.lot_id.display_name,
                        product=line.product_id.display_name,
                    )
                )
        elif line.lot_id:
            raise UserError(
                self.env._(
                    "Product %(product)s is not lot or serial tracked "
                    "and cannot carry a lot; recovered parts of "
                    "untracked products return without a lot or "
                    "serial number.",
                    product=line.product_id.display_name,
                )
            )
        if line.product_id.tracking == "serial":
            _check_serial_qty(
                self.env, line.product_id, line.product_uom_qty, line.uom_id
            )
            if line._serial_lot_taken(
                ncr, line.lot_id, exclude_ids=(line.id,)
            ):
                line._raise_serial_lot_duplicate(
                    ncr, line.product_id, line.lot_id
                )
        if not line.dest_location_id.exists():
            raise UserError(
                self.env._(
                    "Recovered part destination of %(ncr)s no longer "
                    "exists.",
                    ncr=ncr.name,
                )
            )
        inventory = inventory_location(self.env, line.company_id)
        if line.product_id.tracking == "serial":
            # Accepted as exactly one serial above (within the
            # storage-step tolerance); the stored dozen quantity
            # would convert to 0.96 units, so stock exactly 1.0.
            qty_product_uom = 1.0
        else:
            qty_product_uom = line.uom_id._compute_quantity(
                line.product_uom_qty, line.product_id.uom_id
            )
        self.env["stock.quant"].sudo()._update_available_quantity(
            line.product_id,
            inventory,
            qty_product_uom,
            lot_id=line.lot_id or False,
        )
        # Serial moves carry exactly one unit in the product unit:
        # a dozen-entered 0.9996-unit line lands as 1.0, matching
        # the rounded quant above (core rejects fractional serial
        # move-line quantities). Other trackings keep the entry unit.
        if line.product_id.tracking == "serial":
            move_qty = 1.0
            move_uom = line.product_id.uom_id
        else:
            move_qty = line.product_uom_qty
            move_uom = line.uom_id
        move = self.env["stock.move"].sudo().create(
            {
                "product_id": line.product_id.id,
                "product_uom_qty": move_qty,
                "quantity": move_qty,
                "product_uom": move_uom.id,
                "picking_id": False,
                "location_id": inventory.id,
                "location_dest_id": line.dest_location_id.id,
                "company_id": line.company_id.id,
                "origin": ncr.name,
                "picked": True,
                "move_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": line.product_id.id,
                            "product_uom_id": move_uom.id,
                            "lot_id": line.lot_id.id or False,
                            "quantity": move_qty,
                            "location_id": inventory.id,
                            "location_dest_id": (
                                line.dest_location_id.id
                            ),
                        },
                    )
                ],
            }
        )
        # Standalone moves get no core ``reference``; pin the NCR name
        # with a write so the stamp sticks (see rework consumption).
        move.write({"reference": ncr.name})
        move._action_done()
        line.write({"move_id": move.id})
        ncr.message_post(
            body=self.env._(
                "Recovered part %(product)s (%(qty)s %(uom)s) returned "
                "to %(dest)s when the scrap of %(ncr)s validated.",
                product=line.product_id.display_name,
                qty=line.product_uom_qty,
                uom=line.uom_id.name,
                dest=line.dest_location_id.display_name,
                ncr=ncr.name,
            ),
            subtype_xmlid="mail.mt_note",
        )
        return move
