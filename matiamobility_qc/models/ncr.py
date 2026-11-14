# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""NCR header: lifecycle, ISO 13485 evaluation, disposition, closing moves.

Flow: draft → submitted → decided → closed (plus draft → cancelled).
Reporters file and submit; only the NCR Manager group evaluates, decides,
and closes. Every transition and every required field is enforced
server-side, so UI/view rules cannot be bypassed via RPC.
"""

import logging

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

_logger = logging.getLogger(__name__)


class Ncr(models.Model):
    """Nonconforming product report (ISO 13485 §8.3)."""

    _name = "matiamobility.ncr"
    _description = "Nonconforming Product Report"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    # -- Identification (Tab A) -------------------------------------------
    name = fields.Char(
        string="NCR Number",
        default=lambda self: _("New"),
        copy=False,
        readonly=True,
        required=True,
        tracking=True,
    )
    state = fields.Selection(
        string="Status",
        selection=[
            ("draft", "Draft"),
            ("submitted", "Under Review"),
            ("decided", "Decided"),
            ("closed", "Closed"),
            ("cancelled", "Cancelled"),
        ],
        default="draft",
        required=True,
        tracking=True,
    )
    decision = fields.Selection(
        string="Disposition",
        selection=[
            ("return_stock", "Return to Stock"),
            ("conditional_accept", "Conditional Acceptance"),
            ("scrap", "Scrap"),
            ("vendor_return", "Return to Vendor"),
            ("rework", "Rework"),
        ],
        tracking=True,
        help="Manager's disposition. Set during evaluation.",
    )
    company_id = fields.Many2one(
        string="Company",
        comodel_name="res.company",
        required=True,
        default=lambda self: self.env.company,
    )
    warehouse_id = fields.Many2one(
        string="Warehouse",
        comodel_name="stock.warehouse",
        required=True,
        help="Warehouse whose NCR location holds the segregated quantity.",
    )
    ncr_location_id = fields.Many2one(
        string="NCR Location",
        comodel_name="stock.location",
        required=True,
        readonly=True,
        help="Per-warehouse segregation location (auto-resolved).",
    )
    source_location_id = fields.Many2one(
        string="Source Location",
        comodel_name="stock.location",
        required=True,
        help="Location the quantity was segregated from.",
    )
    source_type = fields.Selection(
        string="Source",
        selection=[
            ("picking", "Transfer"),
            ("production", "Manufacturing Order"),
            ("standalone", "Standalone"),
        ],
        required=True,
        default="standalone",
    )
    picking_id = fields.Many2one(
        string="Source Transfer",
        comodel_name="stock.picking",
        readonly=True,
        help="Transfer the NCR was opened from, if any.",
    )
    production_id = fields.Many2one(
        string="Source Manufacturing Order",
        comodel_name="mrp.production",
        readonly=True,
        help="Manufacturing order the NCR was opened from, if any.",
    )
    vendor_id = fields.Many2one(
        string="Vendor",
        comodel_name="res.partner",
        domain="[('supplier_rank', '>', 0)]",
        help="Responsible vendor (incoming source or vendor-return target).",
    )
    qc_check_id = fields.Many2one(
        string="Source QC Check",
        comodel_name="matiamobility.qc.check",
        readonly=True,
        help="Inspection check this NCR was opened from, if any.",
    )
    reporter_id = fields.Many2one(
        string="Reported By",
        comodel_name="res.users",
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
    )
    report_date = fields.Date(
        string="Report Date",
        required=True,
        default=fields.Date.context_today,
    )
    detected_at_location = fields.Selection(
        string="Detected At",
        selection=[
            ("incoming", "Incoming Inspection"),
            ("in_process", "In-Process"),
            ("final", "Final Inspection"),
            ("warehouse", "Warehouse"),
            ("field", "Field / Customer"),
        ],
        required=True,
        default="warehouse",
        help="Process stage where the nonconformity was found.",
    )
    spec_not_met = fields.Char(
        string="Requirement Not Met",
        help="Drawing, paragraph, or specification that was not met.",
    )
    defect_description = fields.Html(
        string="Nonconformity Description",
        sanitize=True,
        help="Objective description of the deviation plus the reporter's proposal.",
    )
    corrective_proposal = fields.Text(
        string="Reporter Proposal",
        help="Reporter's suggested handling (non-binding).",
    )
    line_ids = fields.One2many(
        string="Affected Batches",
        comodel_name="matiamobility.ncr.line",
        inverse_name="ncr_id",
    )

    # -- Containment (Tab B) ----------------------------------------------
    segregated = fields.Boolean(
        string="Segregated",
        default=False,
        readonly=True,
        help="Quantity moved to the NCR location (system set).",
    )
    containment_actions = fields.Text(
        string="Containment Actions",
        help="What was done to prevent further distribution or use.",
    )
    distributed_affected = fields.Boolean(
        string="Distributed Product Affected",
        default=False,
        help="Tick when the same batch may already be delivered.",
    )
    distributed_impact = fields.Text(
        string="Distribution Impact",
        help="Affected customers, batches, and quantities (mandatory when distributed).",
    )

    # -- Evaluation (Tab C, manager, mandatory before decision) -----------
    severity = fields.Selection(
        string="Severity",
        selection=[
            ("critical", "Critical"),
            ("major", "Major"),
            ("minor", "Minor"),
        ],
        tracking=True,
    )
    risk_assessment = fields.Text(
        string="Risk Assessment",
        help="Impact on safety, performance, and compliance (ISO 14971 reference).",
    )
    risk_level = fields.Selection(
        string="Risk Level",
        selection=[
            ("low", "Low"),
            ("medium", "Medium"),
            ("high", "High"),
        ],
    )
    scope_note = fields.Text(
        string="Scope",
        help="Affected batches/quantities incl. parent/child BOM where-used.",
    )
    investigation_required = fields.Boolean(
        string="Investigation Required",
        default=False,
    )
    investigation_note = fields.Text(string="Investigation Notes")
    supplier_notified = fields.Boolean(
        string="External Party Notified",
        default=False,
    )
    supplier_notify_date = fields.Date(string="Notification Date")
    external_party_note = fields.Text(
        string="External Party Notes",
        help="Responsible supplier/person and notification record.",
    )
    capa_required = fields.Boolean(
        string="CAPA Candidate",
        default=False,
        help="Critical, recurring, field-affecting, or systemic supplier issue.",
    )
    capa_ref = fields.Char(
        string="CAPA Reference",
        help="CAPA number/link (CAPA tracked outside this module for now).",
    )
    capa_rationale = fields.Text(string="CAPA Rationale")
    customer_notification_required = fields.Boolean(
        string="Customer Notification Required",
        default=False,
    )
    regulatory_reporting = fields.Boolean(
        string="Regulatory Reporting",
        default=False,
    )
    regulatory_ref = fields.Char(string="Regulatory Reference")

    # -- Decision (Tab D, manager) ------------------------------------------
    decision_note = fields.Text(
        string="Disposition Rationale",
        help="Justification of the disposition (mandatory).",
    )
    decider_id = fields.Many2one(
        string="Decided By",
        comodel_name="res.users",
        readonly=True,
    )
    decide_date = fields.Date(string="Decision Date", readonly=True)
    concession_justification = fields.Text(string="Concession Justification")
    concession_approved_by = fields.Many2one(
        string="Concession Approved By",
        comodel_name="res.users",
    )
    customer_regulatory_ok = fields.Boolean(
        string="No Customer/Regulatory Objection",
        default=False,
        help="Confirmed that no customer or regulatory rule forbids concession.",
    )
    rework_instructions = fields.Text(string="Rework Instructions")
    rework_adverse_effect = fields.Text(
        string="Rework Adverse-Effect Assessment",
        help="Potential adverse effect of the rework on the product.",
    )
    rework_verification = fields.Text(
        string="Re-Verification",
        help="Acceptance criteria and result after rework (mandatory at closing).",
    )
    rework_verified_by = fields.Many2one(
        string="Re-Verified By",
        comodel_name="res.users",
    )
    rework_verify_date = fields.Date(string="Re-Verification Date")
    linked_mo_id = fields.Many2one(
        string="Linked Manufacturing Order",
        comodel_name="mrp.production",
        help="Optional traceability link when rework runs through a new MO.",
    )

    # -- Closure + trace (Tab E) --------------------------------------------
    return_picking_id = fields.Many2one(
        string="Vendor Return Transfer",
        comodel_name="stock.picking",
        readonly=True,
    )
    close_date = fields.Date(string="Closing Date", readonly=True)
    closed_by = fields.Many2one(
        string="Closed By",
        comodel_name="res.users",
        readonly=True,
    )
    days_open = fields.Integer(
        string="Days Open",
        compute="_compute_days",
        help="Days since reporting (management review metric).",
    )
    days_to_decide = fields.Integer(
        string="Days to Decide",
        compute="_compute_days",
        help="Days from reporting to decision (management review metric).",
    )

    # -- Legacy 15 migration --------------------------------------------------
    legacy_id = fields.Integer(
        string="Legacy ID",
        readonly=True,
        copy=False,
        help="Odoo 15 transfer id (migrated records only).",
    )
    legacy_html = fields.Html(
        string="Legacy Record",
        readonly=True,
        sanitize=False,
        help="Original Odoo 15 note, kept verbatim for audit.",
    )
    legacy_note_parsed = fields.Boolean(
        string="Legacy Parsed",
        readonly=True,
        default=False,
    )

    active = fields.Boolean(string="Active", default=True)

    _name_unique = models.Constraint(
        "UNIQUE(name)",
        _("NCR number must be unique."),
    )

    # -- Per-warehouse numbering (Odoo 15 layout) -----------------------------
    # TR (IST warehouse / TR company) takes the WHTR series, US (SLC
    # warehouse / US company) the WHUS series. The legacy single "NCR/…"
    # series stays installed for history but is no longer consumed.
    _NCR_SEQ_TR = "matiamobility.ncr.tr"
    _NCR_SEQ_US = "matiamobility.ncr.us"
    _NCR_US_WAREHOUSE_CODE = "WHUS"
    _NCR_US_COUNTRY_CODE = "US"

    @api.model
    def _ncr_sequence_code(self, vals):
        """Return the NCR sequence code for new values (warehouse-first).

        :param vals: create values (``warehouse_id`` and/or ``company_id``).
        :return: sequence code, TR series by default.
        """
        warehouse = self.env["stock.warehouse"].browse(
            vals.get("warehouse_id") or 0
        )
        if warehouse.exists():
            if warehouse.code == self._NCR_US_WAREHOUSE_CODE:
                return self._NCR_SEQ_US
            return self._NCR_SEQ_TR
        company = self.env["res.company"].browse(
            vals.get("company_id") or 0
        )
        if not company.exists():
            company = self.env.company
        country = company.partner_id.country_id.code or ""
        _logger.warning(
            "NCR created without warehouse (company %s); using %s series.",
            company.display_name,
            "US" if country == self._NCR_US_COUNTRY_CODE else "TR",
        )
        if country == self._NCR_US_COUNTRY_CODE:
            return self._NCR_SEQ_US
        return self._NCR_SEQ_TR

    # -- Create / sequence ----------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        """Assign the NCR sequence on creation; new records start as draft.

        The state machine lives in :meth:`write`; direct creation with a
        non-draft state is only allowed for the legacy migration (context
        flag ``ncr_migration``), which rebuilds history without stock moves.

        :param vals_list: list of value dicts.
        :raises UserError: when a non-draft state is set without the
            migration flag.
        :return: created recordset.
        """
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    self._ncr_sequence_code(vals)
                ) or _("New")
            if vals.get("state", "draft") != "draft" and not self.env.context.get(
                "ncr_migration"
            ):
                raise UserError(
                    _("New NCRs always start as draft; use the buttons.")
                )
        return super().create(vals_list)

    def copy(self, default=None):
        """Block duplication of quality records.

        Cloning would copy the number, the state, and stock-move links into
        a stockless ghost record.

        :param default: unused.
        :raises UserError: always.
        """
        raise UserError(
            _("NCRs cannot be duplicated; open a new one instead.")
        )

    # -- Delete protection ------------------------------------------------------
    @api.ondelete(at_uninstall=False)
    def _unlink_except_live(self):
        """Allow deletion of untouched drafts and reversed cancellations.

        A draft whose quantity was already segregated must go through
        Cancel first (reverse move); otherwise stock stays orphaned in
        the NCR location.

        :raises UserError: when a record under review/closed, or a
            segregated draft, is deleted.
        """
        if any(rec.state not in ("draft", "cancelled") for rec in self):
            raise UserError(
                _("Only draft or cancelled NCRs can be deleted.")
            )
        if any(rec.state == "draft" and rec.segregated for rec in self):
            raise UserError(
                _("Cancel the draft first so the quantity moves back.")
            )

    # -- Transition guard ---------------------------------------------------------
    _TRANSITIONS = {
        "draft": ("submitted", "cancelled"),
        "submitted": ("decided", "draft"),
        "decided": ("closed",),
        "closed": (),
        "cancelled": (),
    }

    def _state_label(self, state_key):
        """Return the translated selection label for a state key.

        :param state_key: state selection key (e.g. ``'draft'``).
        :return: translated human-readable label for ``state_key``.
        """
        labels = dict(self._fields["state"]._description_selection(self.env))
        return labels.get(state_key, state_key)

    def write(self, vals):
        """Enforce the state machine, required fields, and group rights.

        Skipped entirely when the ``ncr_migration`` context flag is set
        (data migrations run group-less, so the manager check would fail).

        :param vals: values to write.
        :raises UserError: on illegal transition, missing data, or
            insufficient rights.
        :return: True.
        """
        if self.env.context.get("ncr_migration"):
            return super().write(vals)
        manager_group = "matiamobility_qc.group_ncr_manager"
        is_manager = self.env.user.has_group(manager_group)
        target = vals.get("state")
        if target:
            for rec in self:
                allowed = rec._TRANSITIONS.get(rec.state, ())
                if target not in allowed:
                    raise UserError(
                        _(
                            "Illegal transition %(src)s → %(dst)s on %(ncr)s.",
                            src=rec._state_label(rec.state),
                            dst=rec._state_label(target),
                            ncr=rec.name,
                        )
                    )
                if target in ("decided", "closed", "cancelled") and self.env.context.get(
                    "ncr_button"
                ) not in ("decide", "close", "cancel"):
                    raise UserError(
                        _(
                            "Status %(target)s can only be set by its button on %(ncr)s.",
                            target=rec._state_label(target),
                            ncr=rec.name,
                        )
                    )
                if target in ("decided", "closed", "draft") and rec.state in (
                    "submitted",
                    "decided",
                ):
                    if not is_manager:
                        raise UserError(
                            _(
                                "Only the NCR Manager group can move %(ncr)s forward.",
                                ncr=rec.name,
                            )
                        )
                if not is_manager:
                    if target != "cancelled" and rec.state != "draft":
                        raise UserError(
                            _(
                                "Only the NCR Manager group can change %(ncr)s now.",
                                ncr=rec.name,
                            )
                        )
                    if target == "cancelled" and rec.reporter_id != self.env.user:
                        raise UserError(
                            _(
                                "Only the reporter or a manager can cancel %(ncr)s.",
                                ncr=rec.name,
                            )
                        )
                rec._check_state_requirements(target, vals)
        else:
            for rec in self:
                if not is_manager and rec.state != "draft":
                    raise UserError(
                        _(
                            "Only the NCR Manager group can edit %(ncr)s in status %(state)s.",
                            ncr=rec.name,
                            state=rec._state_label(rec.state),
                        )
                    )
                if (
                    not is_manager
                    and rec.state == "draft"
                    and rec.reporter_id != self.env.user
                ):
                    raise UserError(
                        _(
                            "Only the reporter or a manager can edit draft %(ncr)s.",
                            ncr=rec.name,
                        )
                    )
        return super().write(vals)

    def _check_state_requirements(self, target, vals):
        """Validate required data for the target state.

        Unspecified fields fall back to the record's current values, so
        partial writes are checked against the full picture.

        :param target: destination state key.
        :param vals: new values being written.
        :raises UserError: listing the first missing item.
        """
        self.ensure_one()

        def val(field):
            """Resolve a field from new values or the stored record."""
            if field in vals:
                return vals[field]
            current = self[field]
            if isinstance(current, models.Model):
                if field == "line_ids":
                    return current
                return current.id or False
            return current

        def need(field, label):
            if not val(field):
                raise UserError(
                    _("Before %(target)s, fill in: %(label)s.",
                      target=self._state_label(target), label=label)
                )

        if target == "submitted":
            if not val("line_ids"):
                raise UserError(
                    _("Before submitting, add at least one affected batch.")
                )
            need("defect_description", _("Nonconformity Description"))
            need("spec_not_met", _("Requirement Not Met"))
            need("severity", _("Severity"))
        elif target == "decided":
            need("decision", _("Disposition"))
            need("decision_note", _("Disposition Rationale"))
            need("risk_assessment", _("Risk Assessment"))
            need("risk_level", _("Risk Level"))
            need("scope_note", _("Scope"))
            if val("distributed_affected"):
                need("distributed_impact", _("Distribution Impact"))
            if val("customer_notification_required") and not val(
                "distributed_affected"
            ):
                raise UserError(
                    _(
                        "Customer notification requires distributed product to be flagged."
                    )
                )
            if val("investigation_required"):
                need("investigation_note", _("Investigation Notes"))
            if val("regulatory_reporting"):
                need("regulatory_ref", _("Regulatory Reference"))
            if val("capa_required"):
                need("capa_rationale", _("CAPA Rationale"))
            decision = val("decision")
            if decision == "conditional_accept":
                need("concession_justification", _("Concession Justification"))
                need("concession_approved_by", _("Concession Approved By"))
                if not val("customer_regulatory_ok"):
                    raise UserError(
                        _(
                            "Concession requires confirming no customer/regulatory objection."
                        )
                    )
            if decision == "rework":
                need("rework_instructions", _("Rework Instructions"))
                need(
                    "rework_adverse_effect",
                    _("Rework Adverse-Effect Assessment"),
                )
            if decision == "vendor_return" and not val("vendor_id"):
                raise UserError(
                    _("Vendor return requires a vendor to be set.")
                )
        elif target == "closed":
            if val("decision") == "rework":
                need("rework_verification", _("Re-Verification"))
                need("rework_verified_by", _("Re-Verified By"))
                need("rework_verify_date", _("Re-Verification Date"))

    # -- Metrics --------------------------------------------------------------------
    @api.depends("report_date", "decide_date")
    def _compute_days(self):
        """Compute open/decision lead times (non-stored, no deploy risk).

        :return: None (writes computed fields).
        """
        today = fields.Date.context_today(self)
        for rec in self:
            start = rec.report_date or today
            rec.days_open = (today - start).days
            end = rec.decide_date or today
            rec.days_to_decide = (end - start).days

    # -- Buttons -----------------------------------------------------------------------
    def action_submit(self):
        """Submit the draft for manager evaluation + notify managers.

        :return: True.
        """
        self.ensure_one()
        self.write({"state": "submitted"})
        managers = self.env.ref(
            "matiamobility_qc.group_ncr_manager"
        ).users
        for user in managers:
            try:
                self.activity_schedule(
                    "mail.mail_activity_data_todo",
                    user_id=user.id,
                    summary=_("NCR awaiting decision: %s", self.name),
                    note=_(
                        "Evaluate the nonconformity and record a disposition."
                    ),
                )
            except Exception:
                continue
        return True

    def action_back_to_draft(self):
        """Send the report back to the reporter (manager only).

        :return: True.
        """
        self.ensure_one()
        self.write({"state": "draft"})
        self.message_post(body=_("Sent back to draft for correction."))
        return True

    def action_decide(self):
        """Record the disposition and move to decided (manager only).

        :return: True.
        """
        self.ensure_one()
        self.with_context(ncr_button="decide").write(
            {
                "state": "decided",
                "decider_id": self.env.user.id,
                "decide_date": fields.Date.context_today(self),
            }
        )
        try:
            self.activity_feedback(["mail.mail_activity_data_todo"])
        except Exception:
            pass
        return True

    def action_close(self):
        """Execute the disposition stock move(s) and close the NCR.

        :return: True.
        :raises UserError: when any stock operation fails.
        """
        self.ensure_one()
        self._check_ncr_stock()
        try:
            if self.decision in (
                "return_stock",
                "conditional_accept",
                "rework",
            ):
                self._close_return_to_stock()
            elif self.decision == "scrap":
                self._close_scrap()
            elif self.decision == "vendor_return":
                self._close_vendor_return()
            else:
                raise UserError(_("No disposition set; cannot close."))
        except (UserError, ValidationError):
            raise
        except AccessError:
            raise UserError(
                _(
                    "Inventory access is required to close %(ncr)s. "
                    "Ask your administrator for stock rights.",
                    ncr=self.name,
                )
            )
        except Exception as exc:
            raise UserError(
                _("Closing %(ncr)s failed: %(error)s",
                  ncr=self.name, error=exc)
            )
        self.with_context(ncr_button="close").write(
            {
                "state": "closed",
                "close_date": fields.Date.context_today(self),
                "closed_by": self.env.user.id,
            }
        )
        return True

    def action_cancel(self):
        """Cancel a draft and move the quantity back to source.

        :return: True.
        """
        self.ensure_one()
        self._check_ncr_stock()
        try:
            for line in self.line_ids:
                self._make_internal_move(
                    line.product_id,
                    line.product_uom_qty,
                    line.uom_id,
                    line.lot_id,
                    self.ncr_location_id,
                    line.origin_location_id,
                    _("Cancel %s", self.name),
                )
        except AccessError:
            raise UserError(
                _(
                    "Inventory access is required to cancel %(ncr)s.",
                    ncr=self.name,
                )
            )
        self.with_context(ncr_button="cancel").write({"state": "cancelled"})
        self.message_post(body=_("Cancelled; quantity moved back to source."))
        return True

    # -- Closing implementations (private helpers are underscore-prefixed) -----
    def _check_ncr_stock(self):
        """Verify every line is still fully in the NCR location.

        Someone may have moved stock out manually since segregation.

        :raises UserError: listing the first short line in plain language.
        """
        quant_model = self.env["stock.quant"]
        for line in self.line_ids:
            domain = [
                ("product_id", "=", line.product_id.id),
                ("location_id", "=", self.ncr_location_id.id),
            ]
            if line.lot_id:
                domain.append(("lot_id", "=", line.lot_id.id))
            available = sum(
                quant.quantity - quant.reserved_quantity
                for quant in quant_model.search(domain)
            )
            needed = line.uom_id._compute_quantity(
                line.product_uom_qty, line.product_id.uom_id
            )
            if available < needed:
                raise UserError(
                    _(
                        "NCR location holds only %(avail)s of %(product)s; "
                        "fix it manually before closing %(ncr)s.",
                        avail=available,
                        product=line.product_id.display_name,
                        ncr=self.name,
                    )
                )

    def _close_return_to_stock(self):
        """Move every line from the NCR location back to its source."""
        self.ensure_one()
        for line in self.line_ids:
            move = self._make_internal_move(
                line.product_id,
                line.product_uom_qty,
                line.uom_id,
                line.lot_id,
                self.ncr_location_id,
                line.origin_location_id,
                self.name,
            )
            line.closing_move_id = move.id

    def _close_scrap(self):
        """Scrap every line from the NCR location.

        :raises UserError: when Odoo asks for manual completion.
        """
        self.ensure_one()
        scrap_model = self.env["stock.scrap"]
        for line in self.line_ids:
            scrap = scrap_model.create(
                {
                    "product_id": line.product_id.id,
                    "product_uom_id": line.uom_id.id,
                    "scrap_qty": line.product_uom_qty,
                    "lot_id": line.lot_id.id or False,
                    "location_id": self.ncr_location_id.id,
                    "origin": self.name,
                    "company_id": self.company_id.id,
                }
            )
            result = scrap.action_validate()
            if isinstance(result, dict):
                raise UserError(
                    _(
                        "Not enough quantity in %(loc)s for %(product)s; "
                        "complete the scrap manually.",
                        loc=self.ncr_location_id.display_name,
                        product=line.product_id.display_name,
                    )
                )
            line.scrap_id = scrap.id

    def _close_vendor_return(self):
        """Create and validate the vendor return transfer (outgoing).

        :raises UserError: when no outgoing operation type exists or the
            transfer needs manual completion.
        """
        self.ensure_one()
        picking_type = self.env["stock.picking.type"].search(
            [
                ("code", "=", "outgoing"),
                ("warehouse_id", "=", self.warehouse_id.id),
            ],
            limit=1,
        )
        if not picking_type:
            raise UserError(
                _(
                    "No outgoing operation type in warehouse %(wh)s.",
                    wh=self.warehouse_id.display_name,
                )
            )
        vendor = self.vendor_id
        dest = vendor.property_stock_supplier if vendor else False
        if not dest:
            dest = self.env["stock.location"].search(
                [
                    ("usage", "=", "supplier"),
                    "|",
                    ("company_id", "=", False),
                    ("company_id", "=", self.company_id.id),
                ],
                limit=1,
            )
        if not dest:
            raise UserError(
                _(
                    "No vendor location found; set a vendor with a "
                    "vendor location first."
                )
            )
        moves = []
        for line in self.line_ids:
            moves.append(
                (
                    0,
                    0,
                    {
                        "product_id": line.product_id.id,
                        "product_uom_qty": line.product_uom_qty,
                        "product_uom": line.uom_id.id,
                        "location_id": self.ncr_location_id.id,
                        "location_dest_id": dest.id,
                        "company_id": self.company_id.id,
                        "origin": self.name,
                        "move_line_ids": [
                            (
                                0,
                                0,
                                {
                                    "product_id": line.product_id.id,
                                    "product_uom_id": line.uom_id.id,
                                    "quantity": line.product_uom_qty,
                                    "location_id": self.ncr_location_id.id,
                                    "location_dest_id": dest.id,
                                    "lot_id": line.lot_id.id or False,
                                },
                            )
                        ],
                    },
                )
            )
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": picking_type.id,
                "partner_id": vendor.id if vendor else False,
                "location_id": self.ncr_location_id.id,
                "location_dest_id": dest.id,
                "origin": self.name,
                "company_id": self.company_id.id,
                "move_ids": moves,
            }
        )
        picking.action_confirm()
        picking.action_assign()
        for move in picking.move_ids:
            for move_line in move.move_line_ids:
                move_line.quantity = move.product_uom_qty
        result = picking.button_validate()
        if isinstance(result, dict):
            raise UserError(
                _(
                    "Return transfer %(picking)s needs manual completion in Inventory.",
                    picking=picking.name,
                )
            )
        self.return_picking_id = picking.id

    def _make_internal_move(
        self, product, qty, uom, lot, source, dest, origin
    ):
        """Create and complete one internal move (mirrors stock.scrap core).

        :param product: product.product record.
        :param qty: quantity in ``uom``.
        :param uom: uom.uom record.
        :param lot: stock.lot record or empty recordset.
        :param source: source stock.location.
        :param dest: destination stock.location.
        :param origin: origin reference (NCR number).
        :return: created stock.move.
        """
        move = self.env["stock.move"].create(
            {
                "product_id": product.id,
                "product_uom_qty": qty,
                "quantity": qty,
                "product_uom": uom.id,
                "location_id": source.id,
                "location_dest_id": dest.id,
                "company_id": self.company_id.id,
                "origin": origin,
                "picked": True,
                "move_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "product_uom_id": uom.id,
                            "quantity": qty,
                            "location_id": source.id,
                            "location_dest_id": dest.id,
                            "lot_id": lot.id or False,
                        },
                    )
                ],
            }
        )
        move._action_done()
        return move


# Migration-year (2026) sequence seeds: TR starts at 1 (no WHTR/26-*
# migrated), US continues after the 14 migrated WHUS/26-00001..00014.
_NCR_SEQ_SEEDS_2026 = {
    "matiamobility.ncr.tr": 1,
    "matiamobility.ncr.us": 15,
}
_NCR_SEED_YEAR = 2026


def ensure_ncr_sequence_ranges(env):
    """Create the migration-year date ranges for the warehouse NCR sequences.

    Runs on install and upgrade (post-init hook); creation-only, so later
    upgrades never rewind a consumed counter (rewriting ``number_next``
    via ``noupdate="0"`` data would restart the underlying postgres
    sequence and recycle consumed numbers). Later years are auto-created
    by Odoo starting at 1, which is correct for yearly series.

    :param env: migration environment.
    """
    seq_model = env["ir.sequence"]
    range_model = env["ir.sequence.date_range"]
    year_start = "%d-01-01" % _NCR_SEED_YEAR
    year_end = "%d-12-31" % _NCR_SEED_YEAR
    for code, seed in _NCR_SEQ_SEEDS_2026.items():
        seq = seq_model.search([("code", "=", code)], limit=1)
        if not seq:
            _logger.error("NCR sequence %s missing; skipping range seed.", code)
            continue
        exists = range_model.search(
            [
                ("sequence_id", "=", seq.id),
                ("date_from", "=", year_start),
                ("date_to", "=", year_end),
            ],
            limit=1,
        )
        if exists:
            continue
        range_model.create(
            {
                "sequence_id": seq.id,
                "date_from": year_start,
                "date_to": year_end,
                "number_next": seed,
            }
        )
