# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Split wizard: distribute a submitted parent NCR into child NCRs.

One child per product and decision (conditional acceptance,
scrap, vendor return, rework): every parent batch must be distributed
exactly — no short, no excess. Children inherit description,
containment, and evaluation from the parent and start submitted; each
closes with its own single decision. The parent records decision
"split" and closes only after all children are closed.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare

from ..models.ncr_scrap_salvage import (
    available_salvage_products,
    salvage_ceiling_qty,
)
from ..ncr_stock import stock_spare_location_ids

_SPLIT_ORDER = (
    "return_stock",
    "scrap",
    "vendor_return",
    "rework",
)

_SPLIT_QTY_FIELDS = (
    "qty_return_stock",
    "qty_scrap",
    "qty_vendor_return",
    "qty_rework",
)


class NcrSplitWizardLine(models.TransientModel):
    """One parent batch with per-decision split quantities."""

    _name = "matiamobility.ncr.split.wizard.line"
    _description = "NCR Split Wizard Line"

    wizard_id = fields.Many2one(
        string="NCR Split",
        comodel_name="matiamobility.ncr.split.wizard",
        required=True,
        ondelete="cascade",
    )
    source_line_id = fields.Many2one(
        string="Source Batch",
        comodel_name="matiamobility.ncr.line",
        readonly=True,
        help="Parent batch this row distributes.",
    )
    product_id = fields.Many2one(
        string="Product",
        comodel_name="product.product",
        related="source_line_id.product_id",
        readonly=True,
    )
    lot_id = fields.Many2one(
        string="Lot/Serial",
        comodel_name="stock.lot",
        related="source_line_id.lot_id",
        readonly=True,
    )
    uom_id = fields.Many2one(
        string="Unit",
        comodel_name="uom.uom",
        related="source_line_id.uom_id",
        readonly=True,
    )
    line_qty = fields.Float(
        string="Batch Quantity",
        related="source_line_id.product_uom_qty",
        readonly=True,
    )
    qty_return_stock = fields.Float(
        string="Conditional Acceptance",
        default=0.0,
        help="Quantity of this batch accepted conditionally.",
    )
    qty_scrap = fields.Float(
        string="Scrap",
        default=0.0,
        help="Quantity of this batch going to scrap.",
    )
    qty_vendor_return = fields.Float(
        string="Return to Vendor",
        default=0.0,
        help="Quantity of this batch returning to the vendor.",
    )
    qty_rework = fields.Float(
        string="Repair",
        default=0.0,
        help="Quantity of this batch going to repair.",
    )

    def _clamp_split_qty(self, field_name):
        """Trim the edited cell so the row never exceeds its batch.

        Only the edited decision cell is corrected; the source batch,
        product, lot, and unit are never touched here (an intermediate
        value must never empty the row). A shortfall stays allowed:
        the confirm guard still rejects it. Negative input is left
        alone for the same confirm guard. Rows without a source link
        are skipped: the confirm resolves them by the fixed 1:1 order.

        :param field_name: edited decision quantity field name.
        :return: onchange warning dict, or None when nothing trimmed.
        """
        for rec in self:
            source = rec.source_line_id
            if not source.exists():
                continue
            quantities = [rec[fname] or 0.0 for fname in _SPLIT_QTY_FIELDS]
            if any(qty < 0 for qty in quantities):
                continue
            batch = rec.line_qty or 0.0
            rounding = rec.uom_id.rounding or 0.01
            if (
                float_compare(
                    sum(quantities), batch, precision_rounding=rounding
                )
                <= 0
            ):
                continue
            entered = rec[field_name] or 0.0
            others = sum(quantities) - entered
            kept = max(batch - others, 0.0)
            rec[field_name] = kept
            return {
                "warning": {
                    "title": self.env._("Split quantity trimmed"),
                    "message": self.env._(
                        "Batch %(product)s holds %(batch)s; you entered "
                        "%(entered)s, so this cell was reduced to %(kept)s.",
                        product=rec.product_id.display_name,
                        batch=batch,
                        entered=entered,
                        kept=kept,
                    ),
                }
            }
        return None

    @api.onchange("qty_return_stock")
    def _onchange_qty_return_stock(self):
        """Trim conditional acceptance so the row never exceeds its batch.

        :return: onchange warning dict, or None when nothing trimmed.
        """
        return self._clamp_split_qty("qty_return_stock")

    @api.onchange("qty_scrap")
    def _onchange_qty_scrap(self):
        """Trim scrap so the row never exceeds its batch.

        :return: onchange warning dict, or None when nothing trimmed.
        """
        return self._clamp_split_qty("qty_scrap")

    @api.onchange("qty_vendor_return")
    def _onchange_qty_vendor_return(self):
        """Trim vendor return so the row never exceeds its batch.

        :return: onchange warning dict, or None when nothing trimmed.
        """
        return self._clamp_split_qty("qty_vendor_return")

    @api.onchange("qty_rework")
    def _onchange_qty_rework(self):
        """Trim rework so the row never exceeds its batch.

        :return: onchange warning dict, or None when nothing trimmed.
        """
        return self._clamp_split_qty("qty_rework")


class NcrSplitSalvageWizardLine(models.TransientModel):
    """One recovered part collected for the split's scrap slice."""

    _name = "matiamobility.ncr.split.wizard.salvage.line"
    _description = "NCR Split Recovered Part"
    _order = "id"

    wizard_id = fields.Many2one(
        string="Split Wizard",
        comodel_name="matiamobility.ncr.split.wizard",
        required=True,
        ondelete="cascade",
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

    @api.depends(
        "wizard_id.ncr_id.line_ids.product_id", "wizard_id.ncr_id.company_id"
    )
    def _compute_available_products(self):
        """List the BOM components recoverable from this NCR.

        :return: None (writes computed fields).
        """
        for line in self:
            line.available_product_ids = available_salvage_products(
                self.env, line.wizard_id.ncr_id
            )

    @api.depends("wizard_id.ncr_id.warehouse_id")
    def _compute_available_dest_locations(self):
        """List the Stock/Spare shelves recovery may return to.

        :return: None (writes computed fields).
        """
        cache = {}
        for line in self:
            scope_ids = stock_spare_location_ids(
                self.env,
                line.wizard_id.ncr_id.warehouse_id,
                _scope_cache=cache,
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
            suggestion = self.wizard_id.ncr_id._salvage_lot_suggestion(
                self.product_id
            )
            self.lot_id = suggestion or False


class NcrSplitWizard(models.TransientModel):
    """Distribute every parent batch across decisions.

    Children are split per product and decision: a legacy
    multi-product parent yields one single-product child per
    (product, decision) pair, so every new NCR keeps the
    one-product rule.

    Rows are fixed 1:1 with the parent batches (see default_get);
    the view forbids adding or removing rows, so the user never
    picks a source. The browser does not send the hidden source
    carrier back when it saves a new row, so create/write link every
    empty row to its parent batch in that fixed order; the server
    also attributes rows positionally at confirm and still rejects an
    explicitly foreign source (RPC bypass stays closed).
    """

    _name = "matiamobility.ncr.split.wizard"
    _description = "NCR Split by Decision"

    ncr_id = fields.Many2one(
        string="NCR",
        comodel_name="matiamobility.ncr",
        required=True,
        readonly=True,
        help="Parent NCR being split.",
    )
    line_ids = fields.One2many(
        string="Batches by Decision",
        comodel_name="matiamobility.ncr.split.wizard.line",
        inverse_name="wizard_id",
        help="One row per parent batch; each row must add up exactly.",
    )
    salvage_line_ids = fields.One2many(
        string="Recovered Parts",
        comodel_name="matiamobility.ncr.split.wizard.salvage.line",
        inverse_name="wizard_id",
        help="Usable BOM components recovered from the scrap slice; "
        "at confirm they are copied onto the matching scrap child "
        "NCR and return to stock when its scrap validates.",
    )
    decision_note = fields.Text(
        string="Split Rationale",
        help="Optional note recorded as the split rationale.",
    )
    vendor_id = fields.Many2one(
        string="Vendor",
        comodel_name="res.partner",
        domain="[('is_company', '=', True)]",
        help="Vendor receiving the vendor-return share. Asked here "
        "because the submitted parent locks its description; saved "
        "onto the parent with the split.",
    )
    x_has_vendor_return = fields.Boolean(
        string="Has Vendor Return",
        compute="_compute_x_has_vendor_return",
        store=False,
        help="Whether any row distributes quantity to vendor return.",
    )

    @api.depends("line_ids.qty_vendor_return")
    def _compute_x_has_vendor_return(self):
        """Flag whether any row sends quantity to vendor return.

        Drives the wizard vendor field visibility; the confirm guard
        reads the same row quantities server-side.

        :return: None (writes computed fields).
        """
        for rec in self:
            rec.x_has_vendor_return = any(
                (line.qty_vendor_return or 0.0) > 0.0
                for line in rec.line_ids
            )

    x_has_scrap_qty = fields.Boolean(
        string="Has Scrap Quantity",
        compute="_compute_x_has_scrap_qty",
        store=False,
        help="Whether any row distributes quantity to scrap.",
    )

    @api.depends("line_ids.qty_scrap")
    def _compute_x_has_scrap_qty(self):
        """Flag whether any row sends quantity to scrap.

        Drives the wizard recovered-parts list visibility; the
        confirm guard reads the same row quantities server-side.

        :return: None (writes computed fields).
        """
        for rec in self:
            rec.x_has_scrap_qty = any(
                (line.qty_scrap or 0.0) > 0.0 for line in rec.line_ids
            )

    @api.model
    def default_get(self, fields_list):
        """Prefill one zeroed row per parent batch.

        ``fields_list`` is deliberately ignored: the rows are the whole
        point of the dialog. The ORM only calls this for fields missing
        from the incoming values, and the values win in that merge, so a
        client save never has its own rows overwritten.

        :param fields_list: fields to compute defaults for.
        :return: defaults dict.
        """
        defaults = super().default_get(fields_list)
        parent = self.env["matiamobility.ncr"].browse(
            defaults.get("ncr_id")
            or self.env.context.get("default_ncr_id")
        )
        if parent.exists():
            defaults["ncr_id"] = parent.id
            defaults["line_ids"] = [
                (0, 0, {"source_line_id": line.id})
                for line in parent.line_ids
            ]
            if parent.vendor_id:
                defaults["vendor_id"] = parent.vendor_id.id
        return defaults

    @api.model_create_multi
    def create(self, vals_list):
        """Create the wizard and pin every row to its parent batch.

        The browser keeps the hidden source carrier out of the save it
        sends for a new row, so a saved row arrives without its source
        and reads back with no product, no lot, and a zero batch
        quantity. Rows mirror the parent batches 1:1, so the source is
        linked positionally right after creation; the confirm keeps its
        own positional attribution and its foreign-source rejection.

        :param vals_list: create values (one dict per wizard).
        :return: created wizard recordset.
        """
        wizards = super().create(vals_list)
        wizards._link_row_sources()
        return wizards

    def write(self, vals):
        """Re-link empty row sources after a row write.

        A later save may send new rows again (or clear a source over
        RPC); linking here keeps the row identity of the saved data
        instead of only in the dialog.

        :param vals: write values.
        :return: True on success.
        """
        result = super().write(vals)
        if "line_ids" in vals:
            self._link_row_sources()
        return result

    def _link_row_sources(self):
        """Link every empty row source to the parent batch in its position.

        Only an empty source is filled; an explicit source is left as
        sent so the confirm guard can still reject a foreign batch. A
        row count mismatch is left alone for the same guard to report.

        :return: None (writes the row sources).
        """
        for wizard in self:
            rows = wizard.line_ids
            if not rows or all(row.source_line_id for row in rows):
                continue
            parent_lines = wizard.ncr_id.line_ids
            if not parent_lines or len(rows) != len(parent_lines):
                continue
            for row, source in zip(rows, parent_lines):
                if not row.source_line_id:
                    row.source_line_id = source.id

    def _split_quantities(self, wizard_line):
        """Return the four decision quantities of a wizard row.

        :param wizard_line: split wizard line.
        :return: dict decision -> quantity.
        """
        return {
            "return_stock": wizard_line.qty_return_stock,
            "scrap": wizard_line.qty_scrap,
            "vendor_return": wizard_line.qty_vendor_return,
            "rework": wizard_line.qty_rework,
        }

    def action_confirm_split(self):
        """Create one child per used decision and decide the parent.

        The parent is usually already decided (the decision step runs
        first without auto-popup); a still-submitted legacy pick is
        decided here together with the split, in one transaction.

        :return: action opening the decided parent.
        :raises UserError: on missing rights, wrong state, or any
            quantity mismatch.
        """
        self.ensure_one()
        if not self.env.user._is_ncr_manager_or_admin():
            raise UserError(
                self.env._("Only the NCR Manager group can split an NCR.")
            )
        parent = self.ncr_id
        # Serialize concurrent confirms on the parent row: without the
        # lock two submits could both pass the child check below and
        # create duplicate child sets doubling the split quantity.
        self.env.cr.execute(
            "SELECT id FROM matiamobility_ncr WHERE id = %s FOR UPDATE",
            (parent.id,),
        )
        parent.invalidate_recordset()
        if parent.parent_id:
            raise UserError(self.env._("A child NCR cannot be split again."))
        if parent._split_child_ids():
            raise UserError(
                self.env._("NCR %(ncr)s is already split.", ncr=parent.name)
            )
        if parent.state not in ("submitted", "decided"):
            raise UserError(
                self.env._(
                    "Only a submitted or decided NCR can be split "
                    "(current: %(state)s).",
                    state=dict(
                        parent._fields["state"]._description_selection(
                            self.env
                        )
                    ).get(parent.state, parent.state),
                )
            )
        if parent.state == "decided" and parent.decision != "split":
            raise UserError(
                self.env._(
                    "Only an NCR decided as Split can be split; "
                    "%(ncr)s is already decided otherwise.",
                    ncr=parent.name,
                )
            )
        parent._check_split_ready()
        if not parent.line_ids:
            raise UserError(
                self.env._("Before splitting, add at least one affected batch.")
            )
        if not self.line_ids:
            raise UserError(
                self.env._("Before splitting, add at least one affected batch.")
            )
        distribution = {}
        # Rows are fixed 1:1 with the parent batches (default_get, no
        # add/delete in the view), so each row is attributed to the
        # parent batch in the same position. The browser does not
        # round-trip the source link of a new row, so an empty source
        # is normal here and resolves positionally; an explicitly sent
        # source that does not match is still rejected.
        parent_lines = parent.line_ids
        if len(self.line_ids) != len(parent_lines):
            raise UserError(
                self.env._(
                    "Split rows do not match the batches of %(ncr)s; close "
                    "the wizard and open it again.",
                    ncr=parent.name,
                )
            )
        for wizard_line, expected in zip(self.line_ids, parent_lines):
            source = wizard_line.source_line_id
            if source.exists():
                if source.id != expected.id or source.ncr_id.id != parent.id:
                    raise UserError(
                        self.env._(
                            "Split rows must come from %(ncr)s.",
                            ncr=parent.name,
                        )
                    )
            else:
                source = expected
            quantities = self._split_quantities(wizard_line)
            if any(qty < 0 for qty in quantities.values()):
                raise UserError(
                    self.env._(
                        "Split quantities of %(product)s cannot be negative.",
                        product=source.product_id.display_name,
                    )
                )
            rounding = source.uom_id.rounding or 0.01
            if (
                float_compare(
                    sum(quantities.values()),
                    source.product_uom_qty,
                    precision_rounding=rounding,
                )
                != 0
            ):
                raise UserError(
                    self.env._(
                        "Split of %(product)s adds up to %(total)s but the "
                        "batch has %(qty)s.",
                        product=source.product_id.display_name,
                        total=sum(quantities.values()),
                        qty=source.product_uom_qty,
                    )
                )
            for code, qty in quantities.items():
                if qty:
                    # One child per product and decision: a legacy
                    # multi-product parent still yields single-product
                    # children, so the one-product rule holds for every
                    # new NCR without exception.
                    distribution.setdefault(
                        (source.product_id.id, code), []
                    ).append((source, qty))
        if not parent.track_stock and any(
            code in ("return_stock", "vendor_return")
            for (_product_id, code), rows in distribution.items()
            for _source, qty in rows
            if qty
        ):
            # Stock-free batches have no shelf stock to return: such
            # slices could never execute or close. Scrap/repair
            # slices stay available for follow-up dispositions.
            raise UserError(
                self.env._(
                    "Stock-free NCR %(ncr)s cannot split into return "
                    "to stock or vendor return quantities.",
                    ncr=parent.name,
                )
            )
        vendor_total = sum(
            qty
            for (_product_id, code), rows in distribution.items()
            for _source, qty in rows
            if code == "vendor_return"
        )
        vendor_effective = self.env["res.partner"]
        if vendor_total:
            # The submitted parent locks its description (vendor lives
            # there), so a vendorless parent would deadlock this split.
            # The wizard collects the vendor instead and the parent
            # write below saves it in split context.
            vendor_effective = self.vendor_id or parent.vendor_id
            if not vendor_effective:
                raise UserError(
                    self.env._(
                        "Vendor return is distributed, but no Vendor is "
                        "set; select the Vendor in the wizard before "
                        "splitting."
                    )
                )
            parent._check_vendor_return_eligible()
        if self.salvage_line_ids.filtered("product_id") and not any(
            (line.qty_scrap or 0.0) > 0.0 for line in self.line_ids
        ):
            # Recovered parts ride on the scrap slice only: without
            # one there is no scrap child to carry them, and copying
            # them anywhere else would invent stock from a repair or
            # return disposition.
            raise UserError(
                self.env._(
                    "Recovered parts need a scrap distribution: set a "
                    "Scrap quantity above zero or remove the recovered "
                    "parts of %(ncr)s.",
                    ncr=parent.name,
                )
            )
        # Post-repair split: batches returning to stock must carry
        # their repaired lot (rotation) into the children, or they
        # would return under the original lot and lose the repair
        # traceability. Rotate once here when a returning batch has
        # finished jobs without a stamped repaired lot yet; batches
        # without repair history are untouched by the rotation.
        return_source_ids = {
            source.id
            for (pid, code), rows in distribution.items()
            if code == "return_stock"
            for source, qty in rows
        }
        if return_source_ids:
            pending = parent.rework_job_ids.filtered(
                lambda job: job.state == "done"
                and job.ncr_line_id.id in return_source_ids
                and not job.repaired_lot_id
            )
            if pending:
                parent._rotate_repair_lots()
        lot_by_source = {}
        for parent_line in parent.line_ids:
            repaired = self.env["matiamobility.ncr.rework"].search(
                [
                    ("ncr_line_id", "=", parent_line.id),
                    ("state", "=", "done"),
                    ("repaired_lot_id", "!=", False),
                ],
                order="id desc",
                limit=1,
            ).repaired_lot_id
            lot_by_source[parent_line.id] = repaired or parent_line.lot_id
        splitter = self.env.user
        today = fields.Date.context_today(self)
        was_submitted = parent.state == "submitted"
        child_names = []
        scrap_children = self.env["matiamobility.ncr"].browse()
        index = parent._next_split_index()
        ncr_model = self.env["matiamobility.ncr"].with_context(
            ncr_split=True, ncr_split_wizard=True
        )
        for product_id in sorted(
            {pid for (pid, _code) in distribution}
        ):
            for code in _SPLIT_ORDER:
                rows = distribution.get((product_id, code))
                if not rows:
                    continue
                child_name = "%s-%d" % (parent.name, index)
                index += 1
                if code == "vendor_return":
                    child_vendor_id = vendor_effective.id
                    child_supplier_related = "yes"
                else:
                    child_vendor_id = parent.vendor_id.id or False
                    child_supplier_related = parent.supplier_related
                child = ncr_model.create(
                {
                    "name": child_name,
                    "parent_id": parent.id,
                    "state": "submitted",
                    "company_id": parent.company_id.id,
                    "warehouse_id": parent.warehouse_id.id,
                    "ncr_location_id": parent.ncr_location_id.id,
                    "source_location_id": parent.source_location_id.id,
                    "source_type": parent.source_type,
                    "picking_id": parent.picking_id.id or False,
                    "receipt_picking_id": parent.receipt_picking_id.id or False,
                    "production_id": parent.production_id.id or False,
                    "qc_check_id": parent.qc_check_id.id or False,
                    "vendor_id": child_vendor_id,
                    "supplier_related": child_supplier_related,
                    "requirement_category_ids": [
                        (6, 0, parent.requirement_category_ids.ids)
                    ],
                    "plan_id": parent.plan_id.id or False,
                    "plan_version": parent.plan_version or 0,
                    "reporter_id": parent.reporter_id.id,
                    "report_date": parent.report_date,
                    "detected_at_location": parent.detected_at_location,
                    "defect_description": parent.defect_description,
                    "corrective_proposal": parent.corrective_proposal,
                    "corrective_proposal_preset": parent.corrective_proposal_preset
                    or False,
                    # Legacy Major values predate the 2-option Severity;
                    # major-grade faults stay critical, everything else maps
                    # to non-critical, so child creation never trips the
                    # selection validation on migrated parents either.
                    "severity": (
                        "critical"
                        if parent.severity in ("critical", "major")
                        else "non_critical"
                    ),
                    "track_stock": parent.track_stock,
                    "segregated": bool(
                        parent.track_stock and parent.segregated
                    ),
                    "containment_actions": [
                        (6, 0, parent.containment_actions.ids)
                    ],
                    "containment_actions_note": parent.containment_actions_note,
                    "notify_channel": parent.notify_channel,
                    "distributed_affected": parent.distributed_affected,
                    "distributed_impact": parent.distributed_impact,
                    "customer_notification_required": parent.customer_notification_required,
                    "customer_notify_date": parent.customer_notify_date,
                    "advisory_required": parent.advisory_required,
                    "advisory_ref": parent.advisory_ref,
                    "advisory_no_reason": parent.advisory_no_reason,
                    "risk_assessment": parent.risk_assessment,
                    "capa_required": parent.capa_required,
                    "capa_ref": parent.capa_ref,
                    "supplier_notified": parent.supplier_notified,
                    "supplier_notify_date": parent.supplier_notify_date,
                    "external_party_note": parent.external_party_note,
                    "decision": code,
                    "return_type": parent.return_type or False,
                    "rework_instructions": parent.rework_instructions or False,
                    "rework_adverse_effect": (
                        parent.rework_adverse_effect or False
                    ),
                    "submitted_by": splitter.id,
                    "submit_date": today,
                    "line_ids": [
                        (
                            0,
                            0,
                            {
                                "product_id": source.product_id.id,
                                "product_uom_qty": qty,
                                "uom_id": source.uom_id.id,
                                "lot_id": (
                                    lot_by_source.get(source.id).id
                                    if lot_by_source.get(source.id)
                                    else False
                                ),
                                "origin_location_id": source.origin_location_id.id,
                            },
                        )
                        for source, qty in rows
                    ],
                }
            )
                child_names.append(child.name)
                if code == "scrap":
                    scrap_children |= child
        # Recovered parts copy onto the scrap child whose BOM yields
        # them (product matching): the first child in creation order
        # whose remaining BOM ceiling covers the quantity takes the
        # line; the salvage create re-validates server-side, and a
        # line fitting no scrap child aborts the whole split.
        for salvage in self.salvage_line_ids.filtered("product_id"):
            target = self.env["matiamobility.ncr"].browse()
            for child in scrap_children:
                ceiling = salvage_ceiling_qty(
                    self.env, child, salvage.product_id, salvage.uom_id
                )
                if ceiling is None:
                    continue
                taken = sum(
                    other.uom_id._compute_quantity(
                        other.product_uom_qty, salvage.uom_id
                    )
                    for other in child.salvage_line_ids
                    if other.product_id.id == salvage.product_id.id
                )
                rounding = salvage.uom_id.rounding or 0.01
                if (
                    float_compare(
                        taken + (salvage.product_uom_qty or 0.0),
                        ceiling,
                        precision_rounding=rounding,
                    )
                    <= 0
                ):
                    target = child
                    break
            if not target:
                raise UserError(
                    self.env._(
                        "Recovered part %(product)s fits no scrap "
                        "child of %(ncr)s: it is no BOM component of "
                        "a scrapped batch, or its quantity exceeds "
                        "the scrap slice.",
                        product=salvage.product_id.display_name,
                        ncr=parent.name,
                    )
                )
            self.env["matiamobility.ncr.salvage.line"].create(
                {
                    "ncr_id": target.id,
                    "product_id": salvage.product_id.id,
                    "lot_id": salvage.lot_id.id or False,
                    "product_uom_qty": salvage.product_uom_qty,
                    "uom_id": salvage.uom_id.id or False,
                    "dest_location_id": (
                        salvage.dest_location_id.id or False
                    ),
                }
            )
        note = self.env._("Split into %(count)d child NCR(s): %(names)s.",
                 count=len(child_names), names=", ".join(child_names))
        if self.decision_note:
            note = "%s\n%s" % (note, self.decision_note)
        decide_vals = {"decision_note": note}
        if parent.state == "submitted":
            # Legacy pick decided here together with the split. A parent
            # decided by the decision step already carries its state,
            # decision, and stamps; rewriting them would trip the
            # transition guard, so only the note (and the vendor healing
            # below) is written in that case.
            decide_vals.update(
                {
                    "state": "decided",
                    "decision": "split",
                    "decider_id": splitter.id,
                    "decide_date": today,
                }
            )
        if vendor_total and vendor_effective.id != parent.vendor_id.id:
            # The wizard vendor heals the vendorless parent in the same
            # transaction; the split context opens only these two
            # phase-1 fields (see _check_phase_lock), everything else
            # stays locked.
            decide_vals["vendor_id"] = vendor_effective.id
            decide_vals["supplier_related"] = "yes"
        parent.with_context(ncr_button="decide", ncr_split=True).write(
            decide_vals
        )
        if was_submitted:
            # The legacy pick decides here without action_decide, so the
            # history line is recorded explicitly. An already-decided
            # parent already carries its split line from the decision
            # step; only the live note gains the child names.
            parent._record_decision_history()
        return {
            "type": "ir.actions.act_window",
            "name": parent.name,
            "res_model": "matiamobility.ncr",
            "res_id": parent.id,
            "view_mode": "form",
        }
