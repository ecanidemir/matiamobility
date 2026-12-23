# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""NCR lines: one product/quantity/lot entry per segregated batch.

One NCR holds exactly one product; several lines split that product's
lots (e.g. two serials of one transfer). A second, different product
can never join the same NCR — the guards below reject it server-side,
so the rule cannot be bypassed via RPC or imports. Several NCRs may
reference the same product/lot — each line carries its own quantity
and closing documents, so decisions stay independent.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from . import product_pdf as pdf_helper
from ..ncr_stock import (
    available_qty_at,
    free_lot_ids_at,
    is_trusted_migration,
    onhand_qty_at,
    stocked_location_ids,
    stocked_lot_ids,
    user_visible_lot_ids,
)
from ..qc_location import resolve_qc_location


class NcrLine(models.Model):
    """One segregated product batch inside an NCR."""

    _name = "matiamobility.ncr.line"
    _description = "NCR Line"
    _order = "id"
    _rec_names_search = [
        "ncr_id.name",
        "product_id.default_code",
        "product_id.name",
        "lot_id.name",
    ]

    @api.depends(
        "ncr_id.name",
        "product_id.display_name",
        "product_id.default_code",
        "lot_id.name",
        "product_uom_qty",
    )
    @api.depends_context("lang")
    def _compute_display_name(self):
        """Show NCR name, product, lot and quantity instead of model,id.

        Without this the rework form renders the batch as
        ``matiamobility.ncr.line,332``. Format follows the requested
        pattern, e.g. ``WHUS/NCR/26-00015 -- E1BTRN03 / MK0298 x1``;
        parts that are missing are simply omitted, so no new
        user-visible term needs translation.

        :return: None (writes computed field).
        """
        for line in self:
            ncr_name = line.ncr_id.name or ""
            product = line.product_id
            if product:
                product_label = (
                    product.default_code or product.display_name or ""
                )
            else:
                product_label = ""
            lot_label = line.lot_id.name or ""
            try:
                qty_label = "%g" % (line.product_uom_qty or 0.0)
            except (TypeError, ValueError):
                qty_label = ""
            # Build "NCR -- product / lot xqty" from the available parts.
            label = ""
            if ncr_name and ncr_name != "New" and product_label:
                label = "%s -- %s" % (ncr_name, product_label)
            elif product_label:
                label = product_label
            elif ncr_name and ncr_name != "New":
                label = ncr_name
            if lot_label and label:
                label = "%s / %s" % (label, lot_label)
            elif lot_label:
                label = lot_label
            if qty_label and label:
                label = "%s x%s" % (label, qty_label)
            if not label:
                label = "#%s" % (line.id or "?")
            line.display_name = label

    ncr_id = fields.Many2one(
        string="NCR",
        comodel_name="matiamobility.ncr",
        required=True,
        ondelete="cascade",
    )
    company_id = fields.Many2one(
        string="Company",
        comodel_name="res.company",
        related="ncr_id.company_id",
        store=True,
        readonly=True,
    )
    product_id = fields.Many2one(
        string="Product",
        comodel_name="product.product",
        required=True,
        check_company=True,
    )
    has_product_pdf = fields.Boolean(
        string="Has Product PDF",
        compute="_compute_has_product_pdf",
        store=False,
        help="Whether the <Internal Reference>.pdf document is attached "
        "to this batch's product. The drawing icon opens that file.",
    )
    product_uom_qty = fields.Float(
        string="Quantity",
        required=True,
        digits="Product Unit",
        help="Segregated quantity in the line unit.",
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
        check_company=True,
        help="Required for lot/serial tracked products.",
    )
    available_lot_ids = fields.Many2many(
        string="Available Lots",
        comodel_name="stock.lot",
        compute="_compute_available_lots",
        store=False,
        help="Lots of this product stocked at the picked source location "
        "(Stock/Spare scope); with no source picked yet, lots from every "
        "stocked location are listed. The current lot stays selectable.",
    )
    available_location_ids = fields.Many2many(
        string="Available Locations",
        comodel_name="stock.location",
        compute="_compute_available_locations",
        store=False,
        help="Stock and Spare locations holding on-hand stock of this "
        "product; the source location can only be picked from here. "
        "The current source stays selectable.",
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
    origin_location_id = fields.Many2one(
        string="Source Location",
        comodel_name="stock.location",
        required=True,
        domain="[('id', 'in', available_location_ids)]",
        help="Source location, picked from the locations holding this "
        "product in Stock or Spare. Only stocked locations are listed.",
    )
    segregate_move_id = fields.Many2one(
        string="Segregation Move",
        comodel_name="stock.move",
        readonly=True,
        help="Internal move that placed this batch into the NCR location.",
    )
    closing_move_id = fields.Many2one(
        string="Decision Move",
        comodel_name="stock.move",
        readonly=True,
        help="Move created when the decision is recorded and completed at closing.",
    )
    scrap_id = fields.Many2one(
        string="Scrap Order",
        comodel_name="stock.scrap",
        readonly=True,
        help="Scrap order created at decision; the warehouse validates it "
        "in Inventory, and closing only verifies it is done.",
    )
    scrap_state = fields.Selection(
        string="Scrap Status",
        related="scrap_id.state",
        readonly=True,
        help="Status of this batch's scrap order (draft until the "
        "warehouse validates it in Inventory).",
    )
    closing_move_state = fields.Selection(
        string="Decision Move Status",
        related="closing_move_id.state",
        readonly=True,
        help="Status of this batch's decision move (done once the "
        "decision transfer is validated in Inventory).",
    )

    _qty_positive = models.Constraint(
        "CHECK(product_uom_qty > 0)",
        # pylint: disable-next=prefer-env-translation
        _("Line quantity must be positive."),
    )

    def _qc_location(self):
        """QC quarantine location of this line's warehouse (may be empty).

        Receipt-fail batches sit in quarantine before any release, so
        their source is that location — outside the Stock/Spare scope
        the pickers normally offer. Callers compare the line origin
        against this record instead of the stock scope.

        :return: ``stock.location`` recordset (empty when unresolved).
        """
        self.ensure_one()
        warehouse = self.ncr_id.warehouse_id
        if not warehouse or not warehouse.exists():
            return self.env["stock.location"].browse()
        return resolve_qc_location(self.env, warehouse, create=False)

    @api.depends(
        "product_id", "ncr_id.warehouse_id", "origin_location_id", "lot_id"
    )
    def _compute_available_lots(self):
        """List lots selectable for this batch (source location first).

        Once the source location is picked, only lots stocked there are
        offered; before that, lots from every stocked location are
        listed. The current lot is kept only when the user can read it
        (cross-company lots drop out instead of crashing the form);
        sudo-found ids are filtered through a user-scope search that
        never raises. The field must stay in
        the view arch (even invisible): the web client only computes
        fields present in the arch spec, otherwise the dropdown sees an
        empty list.

        :return: None (writes computed fields).
        """
        scope_cache = {}
        for line in self:
            warehouse_id = line.ncr_id.warehouse_id.id
            warehouse = self.env["stock.warehouse"].browse(warehouse_id)
            if not warehouse.exists():
                warehouse = (
                    self.env["matiamobility.ncr"]
                    ._default_warehouse_for_company(self.env.company)
                )
            qc_location = line._qc_location()
            if (
                qc_location
                and line.origin_location_id.id == qc_location.id
            ):
                sudo_ids = free_lot_ids_at(
                    self.env, line.product_id, line.origin_location_id
                )
            else:
                sudo_ids = stocked_lot_ids(
                    self.env,
                    warehouse,
                    line.product_id,
                    line.origin_location_id,
                    _scope_cache=scope_cache,
                )
            visible_ids = user_visible_lot_ids(
                self.env, sudo_ids, line.lot_id
            )
            line.available_lot_ids = self.env["stock.lot"].browse(visible_ids)

    @api.depends("product_id", "ncr_id.warehouse_id", "origin_location_id")
    def _compute_available_locations(self):
        """List source locations selectable for this batch.

        Only Stock/Spare locations holding on-hand stock of the picked
        product are offered. The current source is always kept, so
        reviewing older records never loses the stored value. The field
        must stay in the view arch (even invisible), same rule as the
        lot list above.

        :return: None (writes computed fields).
        """
        scope_cache = {}
        for line in self:
            warehouse_id = line.ncr_id.warehouse_id.id
            warehouse = self.env["stock.warehouse"].browse(warehouse_id)
            if not warehouse.exists():
                warehouse = (
                    self.env["matiamobility.ncr"]
                    ._default_warehouse_for_company(self.env.company)
                )
            avail = stocked_location_ids(
                self.env, warehouse, line.product_id, _scope_cache=scope_cache
            )
            own = (
                line.origin_location_id.id
                if line.origin_location_id
                else False
            )
            ids = set(avail)
            if own:
                ids.add(own)
            line.available_location_ids = self.env["stock.location"].browse(
                sorted(ids)
            )

    @api.depends("product_id", "origin_location_id", "lot_id")
    def _compute_available_qty(self):
        """Show the free quantity at the picked source (lot-aware).

        Read-only guide next to the batch quantity; the hard guard that
        rejects over-quantity batches (:meth:`_check_availability`)
        uses the same rule, so the number shown is the number enforced.

        :return: None (writes computed fields).
        """
        for line in self:
            line.available_qty = available_qty_at(
                self.env, line.product_id, line.origin_location_id, line.lot_id
            )

    @api.depends("product_id")
    def _compute_has_product_pdf(self):
        """Flag batches whose product holds the convention-named PDF.

        Same pick rule as the product form button
        (``<default_code>.pdf`` exact, then case-insensitive single;
        codeless products open only with an unambiguous single PDF).
        Shared helper keeps the rule single-source inside QC without
        importing ``matiamobility_inventory``. Batched in one search,
        non-stored.

        :return: None (writes computed fields).
        """
        templates = self.mapped("product_id.product_tmpl_id")
        pdf_map = pdf_helper.compute_pdf_map(self.env, templates)
        for line in self:
            template = line.product_id.product_tmpl_id
            line.has_product_pdf = (
                bool(template) and pdf_map.get(template.id) is not None
            )

    def action_open_product_pdf(self):
        """Open this batch's product PDF directly in a popup.

        Same rule as the compute; the button is visible only when such
        a PDF exists, the error below serves direct RPC callers. The
        popup renders the PDF itself inline (readonly preview), not
        the ``product.document`` edit form.

        @return: ``ir.actions.act_window`` dict.
        """
        self.ensure_one()
        return pdf_helper.open_product_pdf_action(
            self.env,
            self.product_id.product_tmpl_id,
            self.product_id.display_name,
        )

    @api.onchange("product_id")
    def _onchange_product_id(self):
        """Default the unit, then narrow source and lot to the product.

        The unit follows the product (the user cannot pick one). The
        lot is cleared (it belonged to the previous product). The
        source is auto-filled when exactly one stocked location holds
        the product, cleared when the current source holds none of it,
        and left alone otherwise.

        :return: None (updates the form values).
        """
        for line in self:
            if line.product_id:
                line.uom_id = line.product_id.uom_id
                line.lot_id = False
                warehouse_id = line.ncr_id.warehouse_id.id
                warehouse = self.env["stock.warehouse"].browse(warehouse_id)
                if not warehouse.exists():
                    warehouse = (
                        self.env["matiamobility.ncr"]
                        ._default_warehouse_for_company(self.env.company)
                    )
                qc_location = line._qc_location()
                if (
                    qc_location
                    and line.origin_location_id.id == qc_location.id
                ):
                    # Quarantine-source batch: the goods physically sit
                    # in QC, outside the Stock/Spare picker scope; the
                    # scope rules below must never clear that source.
                    continue
                in_scope = stocked_location_ids(
                    self.env, warehouse, line.product_id
                )
                if len(in_scope) == 1:
                    line.origin_location_id = in_scope[0]
                elif line.origin_location_id.id not in in_scope:
                    line.origin_location_id = False

    @api.onchange("origin_location_id")
    def _onchange_origin_location_id(self):
        """Drop the lot when the new source does not stock it.

        Switching the source while keeping a lot from the previous
        shelf would fail at confirm; clearing it keeps the form honest.

        :return: None (updates the form values).
        """
        for line in self:
            if line.lot_id and line.origin_location_id and line.product_id:
                warehouse_id = line.ncr_id.warehouse_id.id
                warehouse = self.env["stock.warehouse"].browse(warehouse_id)
                if not warehouse.exists():
                    warehouse = (
                        self.env["matiamobility.ncr"]
                        ._default_warehouse_for_company(self.env.company)
                    )
                qc_location = line._qc_location()
                if (
                    qc_location
                    and line.origin_location_id.id == qc_location.id
                ):
                    stocked = free_lot_ids_at(
                        self.env, line.product_id, line.origin_location_id
                    )
                else:
                    stocked = stocked_lot_ids(
                        self.env,
                        warehouse,
                        line.product_id,
                        line.origin_location_id,
                    )
                if line.lot_id.id not in stocked:
                    line.lot_id = False

    @api.onchange("product_uom_qty", "origin_location_id", "lot_id")
    def _onchange_qty_warn(self):
        """Warn while typing when the quantity exceeds the source stock.

        Non-blocking: the draft still saves, and the server guard
        (:meth:`_check_availability`) rejects the excess at submit.

        :return: warning dict, or None when the quantity fits.
        """
        for line in self:
            if (
                not line.product_id
                or not line.origin_location_id
                or not line.product_uom_qty
            ):
                continue
            available = available_qty_at(
                self.env, line.product_id, line.origin_location_id, line.lot_id
            )
            unit = line.uom_id or line.product_id.uom_id
            needed = unit._compute_quantity(
                line.product_uom_qty, line.product_id.uom_id
            )
            if available < needed:
                return {
                    "warning": {
                        "title": self.env._("Insufficient stock"),
                        "message": self.env._(
                            "Only %(avail)s of %(product)s is on hand in "
                            "%(loc)s; lower the quantity or pick another "
                            "source.",
                            avail=available,
                            product=line.product_id.display_name,
                            loc=line.origin_location_id.display_name,
                        ),
                    }
                }
        return None

    # Closing writes only these (manager, during the close action).
    _CLOSING_DOC_FIELDS = frozenset({"closing_move_id", "scrap_id"})

    def _is_closing_docs_write(self, vals):
        """Allow execution documents on lines during decide/close.

        Ready execution documents are stamped at decision and completed
        at closing, so the plain draft-only rule would block them: the
        decision transfer is created confirmed (ready in Inventory)
        while scrap orders stay draft until validated there. Narrowly
        scoped: execution context + closing document fields only + NCR
        Manager or administrator.

        :param vals: values being written.
        :return: True when this is the manager-or-admin execution stamp.
        """
        return (
            self.env.context.get("ncr_execution")
            and set(vals) <= self._CLOSING_DOC_FIELDS
            and self.env.user._is_ncr_manager_or_admin()
        )

    def _is_split_create(self):
        """Allow the split wizard (manager or administrator) to build child lines.

        Children are born submitted with their description already locked,
        so the plain draft-only rule would block their creation.
        Narrowly scoped: split context plus NCR Manager. Forged
        contexts cannot add lines to a submitted parent: the
        creation path below additionally requires a submitted child
        NCR (``parent_id`` set).

        :return: True when a manager-or-administrator builds lines under
            the split context.
        """
        return (
            self.env.context.get("ncr_split")
            and self.env.user._is_ncr_manager_or_admin()
        )

    @api.model_create_multi
    def create(self, vals_list):
        """Block line creation on non-draft NCRs (RPC bypass guard).

        Plain manual entries also fill the unit from the product and
        verify on-hand availability; button, split, removed-part, and
        migration flows carry their own checks and skip both.

        :param vals_list: list of value dicts.
        :raises UserError: when the parent NCR is not a draft.
        :return: created recordset.
        """
        if is_trusted_migration(self.env):
            return super().create(vals_list)
        # Execution stamps are system-written only: a preseeded stamp
        # could claim another NCR's document at closing. The split
        # flow may carry the segregation stamp, but only for managers
        # (same rule as the write guard).
        split_ok = self.env.context.get(
            "ncr_split"
        ) and self.env.user._is_ncr_manager_or_admin()
        if any(vals.get("segregate_move_id") for vals in vals_list) and not (
            self.env.su or split_ok
        ):
            raise UserError(
                self.env._(
                    "Segregation moves are stamped automatically on "
                    "submit; they cannot be set by hand."
                )
            )
        if any(
            vals.get("scrap_id") or vals.get("closing_move_id")
            for vals in vals_list
        ) and not self.env.su:
            raise UserError(
                self.env._(
                    "Execution stamps are set automatically at the "
                    "decision step; they cannot be set by hand."
                )
            )
        self._check_single_product_create(vals_list)
        if self._is_split_create():
            # Split children are born submitted with a locked description;
            # the manager-only wizard verified everything already. A
            # forged split context on a submitted parent is rejected:
            # split lines belong to children (parent link set) only.
            for vals in vals_list:
                parent = self.env["matiamobility.ncr"].browse(
                    vals.get("ncr_id")
                )
                if (
                    not parent.exists()
                    or parent.state != "submitted"
                    or not parent.parent_id
                    or not (
                        parent.parent_id.decision == "split"
                        or self.env.context.get("ncr_split_wizard")
                    )
                ):
                    raise UserError(
                        self.env._(
                            "Split lines can only be created on a submitted "
                            "child NCR."
                        )
                    )
            return super().create(vals_list)
        plain = not any(
            self.env.context.get(flag)
            for flag in ("ncr_part", "ncr_from_button")
        )
        # Serialize against submit/decide (same lock as write): a
        # line created in the same moment as a submit must not land
        # unsegregated on the now-submitted parent.
        parent_ids = sorted(
            {vals["ncr_id"] for vals in vals_list if vals.get("ncr_id")}
        )
        if parent_ids:
            placeholders = ", ".join(["%s"] * len(parent_ids))
            self.env.cr.execute(
                "SELECT id FROM matiamobility_ncr WHERE id IN (%s) "
                "ORDER BY id FOR UPDATE" % placeholders,
                parent_ids,
            )
            self.env["matiamobility.ncr"].browse(
                parent_ids
            ).invalidate_recordset(["state"])
        for vals in vals_list:
            parent = self.env["matiamobility.ncr"].browse(
                vals.get("ncr_id")
            )
            if parent.state != "draft":
                raise UserError(
                    self.env._(
                        "Lines of %(ncr)s can only change in draft.",
                        ncr=parent.display_name,
                    )
                )
            if plain and not vals.get("uom_id") and vals.get("product_id"):
                product = self.env["product.product"].browse(
                    vals.get("product_id")
                )
                if product.exists():
                    vals["uom_id"] = product.uom_id.id
        created = super().create(vals_list)
        # Availability is re-verified on every tracked creation: the
        # ncr_part/ncr_from_button contexts skip only the unit fill
        # above, never the stock proof (they are forgeable over RPC).
        # Stock-free removed-part children carry no shelf stock.
        for line in created:
            if line.ncr_id.track_stock:
                line._check_availability(onhand_only=True)
        created.mapped("ncr_id")._sync_source_location()
        created.mapped("ncr_id")._sync_plan()
        return created

    def write(self, vals):
        """Block line edits on non-draft NCRs.

        Plain draft edits re-verify availability and re-derive the
        header source and plan; execution writes (closing documents)
        skip both.

        :param vals: values to write.
        :raises UserError: when the parent NCR is not a draft.
        :return: True.
        """
        if is_trusted_migration(self.env):
            return super().write(vals)
        # Serialize against submit/decide: lock the parent row(s)
        # first, then let the state guards below re-read fresh state.
        parent_ids = sorted(set(self.mapped("ncr_id").ids))
        if parent_ids:
            placeholders = ", ".join(["%s"] * len(parent_ids))
            self.env.cr.execute(
                "SELECT id FROM matiamobility_ncr WHERE id IN (%s) "
                "ORDER BY id FOR UPDATE" % placeholders,
                parent_ids,
            )
            self.mapped("ncr_id").invalidate_recordset(["state"])
        if "segregate_move_id" in vals and not self.env.su:
            # Only the internal sudo stamp in _segregate_stock may set
            # or clear the proof; hand-stamping a foreign (or another
            # NCR's legitimate) done move would fake segregation.
            raise UserError(
                self.env._(
                    "Segregation moves are stamped automatically on "
                    "submit; they cannot be set by hand."
                )
            )
        if "ncr_id" in vals:
            # Batch lines never change parent by hand: re-parenting into
            # a submitted NCR would smuggle an unsegregated batch past
            # every submit check of the target.
            raise UserError(
                self.env._(
                    "Batch lines cannot move to another NCR by hand."
                )
            )
        for line in self:
            if line.ncr_id.state == "draft":
                continue
            if (
                line.ncr_id.state in ("submitted", "decided")
                and self._is_closing_docs_write(vals)
            ):
                line._check_closing_docs_link(vals)
                continue
            raise UserError(
                self.env._("Lines can only change while the NCR is a draft.")
            )
        if "product_id" in vals or "ncr_id" in vals:
            self._check_single_product_write(vals)
        # A corrected batch on a segregated draft leaves the excess
        # quarantined units behind unless they go back now: return
        # the reduction (or the whole old batch on identity change)
        # to the old origin before the line values move, so no stock
        # is orphaned in the shared NCR location.
        identity_keys = {
            "product_id",
            "uom_id",
            "lot_id",
            "origin_location_id",
        }
        returned_by_key = {}
        pool_credit = {}
        if set(vals) & (identity_keys | {"product_uom_qty"}):
            for line in self.filtered(
                lambda ln: ln.ncr_id.state == "draft"
                and ln.ncr_id.track_stock
                and ln.ncr_id.segregated
            ):
                ncr = line.ncr_id
                if set(vals) & identity_keys:
                    excess_qty = line.product_uom_qty
                    excess_uom = line.uom_id
                elif line.uom_id.compare(
                    vals["product_uom_qty"], line.product_uom_qty
                ) >= 0:
                    continue
                else:
                    excess_qty = (
                        line.product_uom_qty - vals["product_uom_qty"]
                    )
                    excess_uom = line.uom_id
                dest = line.origin_location_id
                if not dest or dest == ncr.ncr_location_id:
                    continue
                # Only units attributable to this line may go back:
                # a stamped line by its move quantity, an unstamped
                # one by the pool left after every other live line's
                # claim (a never-segregated new line must not pull
                # a sibling line's quarantined stock).
                if line.segregate_move_id:
                    attributable = line.segregate_move_id.product_uom._compute_quantity(
                        line.segregate_move_id.quantity, excess_uom
                    )
                else:
                    quant_domain = [
                        ("product_id", "=", line.product_id.id),
                        ("location_id", "=", ncr.ncr_location_id.id),
                    ]
                    if line.lot_id:
                        quant_domain.append(("lot_id", "=", line.lot_id.id))
                    onhand = sum(
                        quant.quantity
                        for quant in self.env["stock.quant"].search(
                            quant_domain
                        )
                    )
                    sibling_claim = sum(
                        other.uom_id._compute_quantity(
                            other.product_uom_qty,
                            line.product_id.uom_id,
                        )
                        for other in ncr.line_ids.filtered(
                            lambda ln: ln != line
                            and ln.product_id == line.product_id
                            and ln.lot_id == line.lot_id
                        )
                    )
                    others = self.env["matiamobility.ncr.line"].search(
                        [
                            ("product_id", "=", line.product_id.id),
                            ("lot_id", "=", line.lot_id.id or False),
                            ("ncr_id", "!=", ncr.id),
                            ("ncr_id.track_stock", "=", True),
                            (
                                "ncr_id.ncr_location_id",
                                "=",
                                ncr.ncr_location_id.id,
                            ),
                            "|",
                            ("ncr_id.state", "in", ("submitted", "decided")),
                            "&",
                            ("ncr_id.state", "=", "draft"),
                            ("ncr_id.segregated", "=", True),
                        ]
                    ).filtered(
                        lambda ln: not ln.ncr_id._split_child_ids()
                    )
                    other_claim = sum(
                        other.uom_id._compute_quantity(
                            other.product_uom_qty,
                            line.product_id.uom_id,
                        )
                        for other in others
                    )
                    # Lines reduced earlier in this same bulk write
                    # already returned their excess: credit it back
                    # so the stale sibling quantities do not starve
                    # this line's return.
                    returned_key = (
                        line.product_id.id,
                        line.lot_id.id or False,
                    )
                    sibling_claim = max(
                        sibling_claim
                        - returned_by_key.get(returned_key, 0.0),
                        0.0,
                    )
                    attributable_product = max(
                        onhand - sibling_claim - other_claim, 0.0
                    )
                    attributable = (
                        line.product_id.uom_id._compute_quantity(
                            attributable_product, excess_uom
                        )
                    )
                excess_qty = min(excess_qty, attributable)
                if not line.segregate_move_id and not (
                    set(vals) & identity_keys
                ):
                    # Unstamped (partial-gap) line: the quarantined
                    # remainder attributable to it stays credited
                    # toward the draft ceiling after the return, so
                    # a quantity cut is not re-demanded at origin.
                    pool_credit[line.id] = max(
                        attributable - excess_qty, 0.0
                    )
                if excess_qty > 0:
                    ncr._make_internal_move(
                        line.product_id,
                        excess_qty,
                        excess_uom,
                        line.lot_id,
                        ncr.ncr_location_id,
                        dest,
                        ncr.name,
                        origin_returned_move=line.segregate_move_id,
                    )
                    returned_key = (
                        line.product_id.id,
                        line.lot_id.id or False,
                    )
                    returned_by_key[returned_key] = (
                        returned_by_key.get(returned_key, 0.0)
                        + excess_uom._compute_quantity(
                            excess_qty, line.product_id.uom_id
                        )
                    )
        res = super().write(vals)
        # A corrected batch (quantity/product/lot/unit/location) no
        # longer matches the stamped segregation move: drop the stamp
        # (system sudo write) so resubmit re-derives the segregation
        # from the quarantine pool instead of failing exact equality.
        # Growing the quantity beyond the stamped move also clears
        # the stamp: resubmit re-derives the segregation from the
        # quarantine pool (already-there accounting segregates only
        # the delta) instead of dead-ending on exact equality with a
        # misleading "changed by hand" message.
        stamp_credit = {}
        if set(vals) & {
            "product_id",
            "product_uom_qty",
            "uom_id",
            "lot_id",
            "origin_location_id",
        }:
            identity_changed = bool(
                set(vals)
                & {"product_id", "uom_id", "lot_id", "origin_location_id"}
            )
            to_clear = self.env["matiamobility.ncr.line"]
            for line in self.filtered(
                lambda ln: ln.segregate_move_id
                and ln.ncr_id.state == "draft"
            ):
                move = line.segregate_move_id
                move_qty = move.product_uom._compute_quantity(
                    move.quantity, line.uom_id
                )
                # The stamped quantity already sits at the NCR
                # location (e.g. after Back to Draft): credit it in
                # the draft ceiling below, so correcting the batch
                # does not demand it again at the origin shelf.
                # Identity changes (product/lot/unit/origin) void the
                # credit: the stamped stock belongs to the old batch.
                if not identity_changed:
                    stamp_credit[line.id] = move_qty
                if identity_changed:
                    to_clear |= line
                    continue
                if line.uom_id.compare(
                    vals["product_uom_qty"], move_qty
                ) != 0:
                    to_clear |= line
            if to_clear:
                to_clear.sudo().write({"segregate_move_id": False})
        stamp_credit.update(pool_credit)
        # Availability is always re-verified on draft edits, whatever
        # the context claims: split children are submitted (never
        # draft), execution writes touch closing documents only, and
        # button/part flows carry their own checks. A forged context
        # therefore cannot smuggle an over-quantity batch past this
        # point (the decide gate re-checks NCR-location stock anyway).
        if all(line.ncr_id.state == "draft" for line in self):
            if set(vals) & {
                "product_id",
                "product_uom_qty",
                "uom_id",
                "lot_id",
                "origin_location_id",
            }:
                for line in self:
                    credit = stamp_credit.get(line.id, 0.0)
                    # Siblings whose stamps this same write cleared
                    # lose their in-check stamp credit below; pass
                    # it in explicitly so sequential increases on
                    # one shelf are not falsely rejected.
                    own_unit = line.uom_id or line.product_id.uom_id
                    for sibling in self.filtered(
                        lambda ln: ln != line
                        and ln.product_id == line.product_id
                        and (ln.lot_id.id or False)
                        == (line.lot_id.id or False)
                        and ln.origin_location_id
                        == line.origin_location_id
                        and ln.id in stamp_credit
                        and (
                            ln.id in to_clear.ids
                            or not ln.segregate_move_id
                        )
                    ):
                        credit += sibling.uom_id._compute_quantity(
                            stamp_credit[sibling.id], own_unit
                        )
                    line._check_availability(
                        onhand_only=True,
                        credit=credit,
                    )
            self.mapped("ncr_id")._sync_source_location()
            self.mapped("ncr_id")._sync_plan()
        return res

    @api.model
    def _check_single_product_create(self, vals_list):
        """Reject batches that would mix products in one NCR.

        One NCR holds exactly one product; lot/serial splits of that
        product stay as separate lines. Runs on every creation path
        except the legacy migration (closed history keeps its shape).

        :param vals_list: line value dicts about to be created.
        :raises UserError: when a target NCR would hold two products.
        """
        by_ncr = {}
        for vals in vals_list:
            if not vals.get("ncr_id") or not vals.get("product_id"):
                continue
            by_ncr.setdefault(vals["ncr_id"], set()).add(
                vals["product_id"]
            )
        for ncr_id, new_products in by_ncr.items():
            parent = self.env["matiamobility.ncr"].browse(ncr_id)
            if not parent.exists():
                continue
            distinct = set(
                parent.line_ids.mapped("product_id").ids
            ) | new_products
            if len(distinct) > 1:
                self._raise_mixed_product(distinct)

    def _check_single_product_write(self, vals):
        """Reject edits that would mix products in one NCR.

        Covers both a product change on the line and a re-parenting
        (``ncr_id``) onto lines of another product. Runs only from
        :meth:`write` when one of those two fields changes.

        :param vals: values being written.
        :raises UserError: when the target NCR would hold two products.
        """
        new_product = vals.get("product_id")
        new_ncr = vals.get("ncr_id")
        for line in self:
            target = (
                self.env["matiamobility.ncr"].browse(new_ncr)
                if new_ncr
                else line.ncr_id
            )
            if not target.exists():
                continue
            siblings = target.line_ids.filtered(
                lambda other: other.id != line.id
            )
            distinct = set(siblings.mapped("product_id").ids)
            product_id = new_product or line.product_id.id
            if product_id:
                distinct.add(product_id)
            if len(distinct) > 1:
                self._raise_mixed_product(distinct)

    @api.model
    def _raise_mixed_product(self, product_ids):
        """Raise the single-product violation in plain language.

        :param product_ids: distinct product ids that would share one NCR.
        :raises UserError: always.
        """
        names = (
            self.env["product.product"]
            .browse(sorted(product_ids))
            .mapped("display_name")
        )
        raise UserError(
            self.env._(
                "One NCR holds a single product: %(product)s does not "
                "match %(first)s.",
                product=names[-1],
                first=", ".join(names[:-1]),
            )
        )

    def unlink(self):
        """Re-derive the header source and plan after batch removal.

        Delete protection itself lives in :meth:`_unlink_if_parent_live`
        (draft or cancelled only); the sync only runs for draft parents
        in a plain context.

        :return: True.
        """
        parents = self.mapped("ncr_id")
        res = super().unlink()
        parents._sync_source_location()
        parents._sync_plan()
        return res

    def _check_closing_docs_link(self, vals):
        """Verify an execution write links this batch's own documents.

        The manager execution context alone could otherwise stamp an
        unrelated move or scrap order onto the batch. The linked
        document must carry this batch's product out of this NCR's
        location, and its lot must match the segregated batch lot
        (move lines for moves, the lot field for scraps). A lot-less
        (untracked) batch needs ownership too: its lot-less move must
        satisfy the segregate-lineage link
        (``origin_returned_move_id`` == this line's segregation move)
        or carry this NCR's name as origin, and its lot-less scrap
        must carry this NCR's name as origin — otherwise a foreign
        same-product document passes as this batch's own.

        :param vals: values being written.
        :raises UserError: when the linked document belongs elsewhere.
        """
        self.ensure_one()
        if vals.get("closing_move_id"):
            move = self.env["stock.move"].browse(vals["closing_move_id"])
            if (
                not move.exists()
                or move.product_id != self.product_id
                or move.location_id != self.ncr_id.ncr_location_id
            ):
                raise UserError(
                    self.env._(
                        "The decision move does not belong to this batch."
                    )
                )
            if not self._closing_move_lot_ok(move):
                if not (self.lot_id.id or False):
                    raise UserError(
                        self.env._(
                            "The decision move does not belong to this batch."
                        )
                    )
                raise UserError(
                    self.env._(
                        "The decision move lot does not match this batch."
                    )
                )
        if vals.get("scrap_id"):
            scrap = self.env["stock.scrap"].browse(vals["scrap_id"])
            if (
                not scrap.exists()
                or scrap.product_id != self.product_id
                or scrap.location_id != self.ncr_id.ncr_location_id
            ):
                raise UserError(
                    self.env._(
                        "The scrap order does not belong to this batch."
                    )
                )
            if (self.lot_id.id or False) != (scrap.lot_id.id or False):
                raise UserError(
                    self.env._(
                        "The scrap order lot does not match this batch."
                    )
                )
            if not (self.lot_id.id or False) and not (
                scrap.lot_id.id or False
            ):
                if (scrap.origin or "") != self.ncr_id.name:
                    raise UserError(
                        self.env._(
                            "The scrap order does not belong to this batch."
                        )
                    )

    def _closing_move_ownership_ok(self, move):
        """Check the move belongs to this batch's NCR (lot-less batches).

        Lot-less (untracked) batches share the empty lot, so the lot
        check alone cannot tell them apart. Ownership is the
        segregate-lineage link (``origin_returned_move_id`` == this
        line's segregation move) or the NCR name as move origin (all
        decision transfers are created with ``origin`` == NCR name).

        :param move: stock.move record being stamped.
        :return: True when lineage or origin ties it to this batch.
        """
        self.ensure_one()
        segregate_move = self.segregate_move_id
        if segregate_move and move.origin_returned_move_id.id == (
            segregate_move.id
        ):
            return True
        try:
            if move.origin and move.origin == self.ncr_id.name:
                return True
        except Exception:
            pass
        return False

    def _closing_move_lot_ok(self, move):
        """Check the closing move carries this batch's lot.

        The lot lives on the move lines (a move header carries no
        lot). A tracked batch passes on a lot match; any other shape
        falls back to ownership. A lot-less (untracked) batch passes
        only with ownership — the segregate-lineage link or the NCR
        name as move origin — so a foreign same-product lot-less move
        can never pass as this batch's own document.

        :param move: stock.move record being stamped.
        :return: True when the lot matches or ownership ties it.
        """
        self.ensure_one()
        move_lot_ids = set(
            move.move_line_ids.mapped("lot_id").ids
        ) - {False}
        batch_lot_id = self.lot_id.id or False
        if batch_lot_id:
            if batch_lot_id in move_lot_ids:
                return True
        elif not move_lot_ids:
            return self._closing_move_ownership_ok(move)
        return self._closing_move_ownership_ok(move)

    def _check_availability(self, onhand_only=False, credit=0.0):
        """Verify the batch quantity exists at the origin location.

        Draft ceiling by default: total on-hand (reserved stock still
        counts, since submit frees reservations before segregating),
        lot-aware when a lot is set. Free-stock proof stays for the
        segregation moment itself. Sudo-read: availability is already
        visible through the product/lot dropdowns, so this adds no
        new data exposure.

        :param onhand_only: check the physical ceiling instead of
            free stock (draft create/edit).
        :param credit: quantity (line unit) already segregated for
            this batch at the NCR location; credited toward the
            ceiling (Back-to-Draft corrections).
        :raises UserError: when the origin cannot cover the quantity.
        """
        self.ensure_one()
        if not self.origin_location_id or not self.product_id:
            return
        measure = onhand_qty_at if onhand_only else available_qty_at
        available = measure(
            self.env, self.product_id, self.origin_location_id, self.lot_id
        )
        unit = self.uom_id or self.product_id.uom_id
        needed = unit._compute_quantity(
            self.product_uom_qty, self.product_id.uom_id
        )
        if credit:
            available += unit._compute_quantity(
                credit, self.product_id.uom_id
            )
        if onhand_only:
            # Batch lines sharing product/lot/origin draw on one
            # shelf: aggregate them (plus their stamped credits)
            # instead of re-testing the whole shelf per line.
            siblings = self.ncr_id.line_ids.filtered(
                lambda ln: ln.product_id == self.product_id
                and (ln.lot_id.id or False)
                == (self.lot_id.id or False)
                and ln.origin_location_id == self.origin_location_id
                and ln.id != self.id
            )
            for sibling in siblings:
                sibling_unit = sibling.uom_id or sibling.product_id.uom_id
                needed += sibling_unit._compute_quantity(
                    sibling.product_uom_qty, self.product_id.uom_id
                )
                stamp = sibling.segregate_move_id
                if stamp:
                    stamp_qty = stamp.product_uom._compute_quantity(
                        stamp.quantity, self.product_id.uom_id
                    )
                    available += stamp_qty
        if available < needed:
            raise UserError(
                self.env._(
                    "Only %(avail)s available for %(product)s in %(loc)s.",
                    avail=available,
                    product=self.product_id.display_name,
                    loc=self.origin_location_id.display_name,
                )
            )

    @api.ondelete(at_uninstall=False)
    def _unlink_if_parent_live(self):
        """Block line deletion once the parent NCR left draft.

        :raises UserError: when the parent NCR is not a draft.
        """
        if is_trusted_migration(self.env):
            return
        if any(line.ncr_id.state != "draft" for line in self):
            raise UserError(
                self.env._("Lines can only be deleted while the NCR is a draft.")
            )

    @api.constrains("product_id", "uom_id")
    def _check_uom(self):
        """Reject units that cannot convert into the product unit.

        Odoo 19 has no ``uom.category``; convertibility means sharing a
        reference unit (``uom.uom._has_common_reference``).

        :raises ValidationError: when the unit cannot convert.
        """
        for line in self:
            if not line.product_id or not line.uom_id:
                continue
            product_uom = line.product_id.uom_id
            if not line.uom_id._has_common_reference(product_uom):
                raise ValidationError(
                    self.env._(
                        "Unit %(uom)s is not compatible with product %(product)s.",
                        uom=line.uom_id.display_name,
                        product=line.product_id.display_name,
                    )
                )

    @api.constrains("product_id", "lot_id", "product_uom_qty")
    def _check_tracking(self):
        """Enforce lot/serial rules before any stock move is built.

        :raises ValidationError: when a tracked product lacks a lot, or a
            serial quantity differs from one.
        """
        for line in self:
            tracking = line.product_id.tracking
            if tracking in ("lot", "serial") and not line.lot_id:
                raise ValidationError(
                    self.env._(
                        "Lot/serial is required for tracked product %(product)s.",
                        product=line.product_id.display_name,
                    )
                )
            if tracking == "serial" and line.product_uom_qty != 1:
                raise ValidationError(
                    self.env._(
                        "Serial tracked product %(product)s must move one unit at a time.",
                        product=line.product_id.display_name,
                    )
                )
