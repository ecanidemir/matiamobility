# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""NCR header: lifecycle, ISO 13485 evaluation, decision, closing moves.

Phased flow with no return: draft (Description, reporter) → submitted
(Containment, manager) → decided (Evaluation & Decision, manager) →
closed (manager). Approving a phase LOCKS it: after submit the
description cannot change, after the decision containment cannot
change, after closing nothing can change — not even for managers.
A correction needs a new NCR, so history stays intact. Each approval
stamps who/when (submitted/decided/closed). Every transition and every
required field is enforced server-side, so UI/view rules cannot be
bypassed via RPC. Migrated history is exempt only through the trusted
migration token (``ncr_migration`` plus superuser or system admin);
a bare context flag grants nothing.
"""

import logging
import re
from html import escape

from psycopg2 import IntegrityError

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import float_compare

from ..ncr_location import resolve_ncr_location
from ..ncr_stock import (
    available_qty_at,
    free_reservations,
    is_trusted_migration,
    stocked_product_ids,
)
from .ncr_rework import resolve_job_bom

_logger = logging.getLogger(__name__)


def _next_suffix(suffix):
    """Step one repair letter forward (pure).

    ``""`` takes ``A``, ``A`` takes ``B``, ..., ``Z`` takes ``AA`` and
    so on (bijective base-26), so a lot repaired again becomes the next
    letter instead of gaining another one.

    :param suffix: current trailing repair letters (may be empty).
    :return: next suffix string.
    """
    if not suffix:
        return "A"
    chars = list(suffix)
    pos = len(chars) - 1
    while pos >= 0:
        if chars[pos] != "Z":
            chars[pos] = chr(ord(chars[pos]) + 1)
            return "".join(chars)
        chars[pos] = "A"
        pos -= 1
    return "A" * (len(chars) + 1)


class Ncr(models.Model):
    """Nonconforming product report (ISO 13485 §8.3)."""

    _name = "matiamobility.ncr"
    _description = "Nonconforming Product Report"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    # -- Identification (Phase 1: Description) ------------------------------------
    name = fields.Char(
        string="NCR Number",
        # pylint: disable-next=prefer-env-translation
        default=lambda self: _("New"),
        copy=False,
        readonly=True,
        required=True,
        tracking=True,
        help="Unique NCR number, assigned automatically from the warehouse series.",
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
        help="Lifecycle stage: draft, under review, decided, closed, or cancelled.",
    )
    decision = fields.Selection(
        string="Decision Result",
        selection=[
            ("return_stock", "Conditional Acceptance"),
            ("scrap", "Scrap"),
            ("vendor_return", "Return to Vendor"),
            ("rework", "Repair"),
            ("split", "Split into Child NCRs"),
        ],
        tracking=True,
        help="Manager's decision. Set during evaluation.",
    )
    return_type = fields.Selection(
        string="Return Type",
        selection=[
            ("return", "Return"),
            ("exchange", "Return for Exchange"),
        ],
        help="Vendor return mode: a plain return, or a return whose "
        "replacement is expected separately. Recorded at decision; "
        "the receipt Return wizard executes it (Return / Return for "
        "Exchange).",
    )
    company_id = fields.Many2one(
        string="Company",
        comodel_name="res.company",
        required=True,
        default=lambda self: self.env.company,
        help="Company that owns the nonconforming quantity.",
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
            ("standalone", "Manual Entry"),
        ],
        required=True,
        default="standalone",
        help="Where the nonconforming quantity came from.",
    )
    picking_id = fields.Many2one(
        string="Source Transfer",
        comodel_name="stock.picking",
        readonly=True,
        help="Transfer the NCR was opened from, if any.",
    )
    production_id = fields.Many2one(
        string="Source MO",
        comodel_name="mrp.production",
        readonly=True,
        help="Manufacturing order the NCR was opened from, if any.",
    )
    receipt_picking_id = fields.Many2one(
        string="Vendor Return Receipt",
        comodel_name="stock.picking",
        help="Incoming receipt running the vendor return through its "
        "standard Return flow. Free choice by the manager; the source "
        "transfer counts when it is a done incoming receipt.",
    )
    vendor_id = fields.Many2one(
        string="Vendor",
        comodel_name="res.partner",
        domain="[('is_company', '=', True)]",
        help="Responsible vendor (incoming source or vendor-return target).",
    )
    supplier_related = fields.Selection(
        string="Supplier Related",
        selection=[("yes", "Yes"), ("no", "No")],
        help="Choose Yes when the fault comes from a supplier; the vendor "
        "below becomes mandatory and the NCR counts toward the vendor "
        "scorecard. Choose No for internal, warehouse, or unknown causes; "
        "the vendor must stay empty. An explicit answer is required before "
        "submitting.",
    )
    qc_check_id = fields.Many2one(
        string="Source QC Check",
        comodel_name="matiamobility.qc.check",
        readonly=True,
        help="Inspection check this NCR was opened from, if any.",
    )
    available_product_ids = fields.Many2many(
        string="Available Products",
        comodel_name="product.product",
        compute="_compute_available_products",
        store=False,
        help="Products with on-hand stock in this warehouse's Stock and "
        "Spare locations. The batch product can only be picked from here.",
    )
    reporter_id = fields.Many2one(
        string="Reported By",
        comodel_name="res.users",
        readonly=True,
        help="User responsible for this NCR: whoever submits the draft "
        "claims it (empty in draft means the pool owns it). Only the "
        "reporter or a manager can edit the draft.",
    )
    report_date = fields.Date(
        string="Report Date",
        help="Submit day of this NCR (stamped automatically on submit).",
    )
    detected_at_location = fields.Selection(
        string="Detection Stage",
        selection=[
            ("incoming", "Incoming Inspection"),
            ("in_process", "In-Process"),
            ("final", "Final Inspection"),
            ("warehouse", "Warehouse"),
            ("field", "Customer Site (Field)"),
        ],
        required=True,
        default="warehouse",
        help="Process stage where the nonconformity was found.",
    )
    requirement_category_ids = fields.Many2many(
        string="Nonconformity Categories",
        comodel_name="matiamobility.ncr.requirement.category",
        relation="matiamobility_ncr_requirement_rel",
        column1="ncr_id",
        column2="category_id",
        domain="[('active', '=', True)]",
        help="What kind of nonconformity this is (one or more). The "
        "frozen inspection plan reference below names the active plan "
        "revision, if the product has one.",
    )
    plan_id = fields.Many2one(
        string="Inspection Plan",
        comodel_name="matiamobility.qc.plan",
        domain="[('id', 'in', available_plan_ids)]",
        help="Inspection plan covering the failed requirement, if the "
        "product has one. Assigned automatically with its revision; "
        "cannot be picked or changed by hand.",
    )
    plan_version = fields.Integer(
        string="Plan Revision",
        help="Frozen plan revision copied at assignment; the plan may "
        "evolve, this stays.",
    )
    available_plan_ids = fields.Many2many(
        string="Available Plans",
        comodel_name="matiamobility.qc.plan",
        compute="_compute_available_plans",
        store=False,
        help="Active inspection plan of the batch product; empty when "
        "the product has no active plan.",
    )
    x_is_ncr_manager = fields.Boolean(
        string="NCR Manager",
        compute="_compute_x_is_ncr_manager",
        compute_sudo=True,
        store=False,
        help="Whether the current user is an NCR Manager. Technical view "
        "aid for role-based edit rights; never stored.",
    )
    x_splittable = fields.Boolean(
        string="Splittable",
        compute="_compute_x_splittable",
        store=False,
        help="Whether this NCR holds more than one unit in total and can "
        "be split by decision. Technical view aid; never stored.",
    )
    x_is_split_child = fields.Boolean(
        string="Split Child",
        compute="_compute_x_is_split_child",
        store=False,
        help="Whether this NCR is a child of a split decision (closing "
        "it is mandatory; cancelling it would strand the parent). "
        "Technical view aid; never stored.",
    )
    x_is_owner_or_manager = fields.Boolean(
        string="Reporter Owner or Manager",
        compute="_compute_x_is_owner_or_manager",
        store=False,
        help="Whether the current user owns this draft or manages it; "
        "the Submit button hides for everyone else.",
    )
    x_product_label = fields.Char(
        string="Product",
        compute="_compute_x_product_label",
        store=False,
        help="Single product of this NCR as code and name; lots stay on "
        "the batch lines.",
    )
    x_next_step = fields.Selection(
        string="Next Step",
        selection=[
            ("draft_submit", "Reporter: Submit for review (1. Report)"),
            ("submitted_decide", "Manager: Record decision (2. Decide)"),
            ("submitted_split", "Manager: Split into child NCRs (header)"),
            ("rework_jobs", "Technician: Finish repair jobs (4. Repair)"),
            ("rework_fail", "Manager: Record new decision (4. Repair)"),
            ("exec_pending", "Warehouse: Complete documents in Inventory"),
            ("children_pending", "Manager: Close child NCRs"),
            ("ready_close", "Manager: Close (5. Close)"),
        ],
        compute="_compute_x_next_step",
        store=False,
        readonly=True,
        help="Next action, who does it, and in which tab. "
        "View aid only; never stored.",
    )
    x_next_step_actors = fields.Char(
        string="Can be done by",
        compute="_compute_x_next_step",
        store=False,
        readonly=True,
        help="Names of the users who can do the current step. "
        "View aid only; never stored.",
    )
    x_impact_progress = fields.Char(
        string="Impact Progress",
        compute="_compute_x_impact_progress",
        store=False,
        readonly=True,
        help="How many of the six close-required impact items are "
        "answered; empty when complete. View aid only.",
    )
    execution_status = fields.Selection(
        string="Execution Status",
        selection=[
            ("awaiting_repair", "Awaiting Repair"),
            ("in_repair", "In Repair"),
            ("awaiting_verification", "Awaiting Verification"),
            ("awaiting_decision", "Awaiting Decision"),
            ("ready_to_close", "Ready to Close"),
            ("awaiting_transfer", "Awaiting Transfer"),
            ("transferred", "Transferred"),
            ("awaiting_return", "Awaiting Return"),
            ("returned", "Returned"),
            ("awaiting_scrap", "Awaiting Scrap"),
            ("scrapped", "Scrapped"),
            ("awaiting_children", "Awaiting Children"),
            ("children_closed", "Children Closed"),
            ("in_execution", "In Execution"),
        ],
        compute="_compute_execution_status",
        store=True,
        readonly=True,
        help="Read-only execution badge (visibility only). Decided NCRs "
        "show where the work stands per decision: repair jobs, the "
        "decision transfer, the vendor return, scrap orders, or child "
        "NCRs. Empty outside decided; receipt-based vendor returns "
        "refresh when the receipt return is validated.",
    )
    last_reminder_date = fields.Date(
        string="Last Status Reminder",
        readonly=True,
        copy=False,
        help="Last date the stale-status reminder mail was sent "
        "(internal bookkeeping for the daily reminder cron).",
    )
    defect_description = fields.Text(
        string="Nonconformity Description",
        help="Objective description of the deviation plus the reporter's proposal. "
        "Guide: What / Where found / When / How found: ... "
        "Fill in the template or delete it.",
    )
    corrective_proposal = fields.Text(
        string="Reporter Suggestion",
        help="Reporter's suggested handling (non-binding). Pick the type "
        "above, then write why it fits in this note.",
    )
    corrective_proposal_preset = fields.Selection(
        string="Reporter Suggestion Type",
        selection=[
            ("scrap", "Scrap"),
            ("rework", "Repair"),
            ("return_vendor", "Vendor Return"),
            ("return_stock", "Conditional Acceptance"),
            ("investigate", "Investigation"),
        ],
        help="What kind of handling the reporter suggests. The choice never "
        "fills the note below; write the reason in Reporter Suggestion.",
    )
    line_ids = fields.One2many(
        string="Affected Products",
        comodel_name="matiamobility.ncr.line",
        inverse_name="ncr_id",
        required=True,
        help="One line per affected product, quantity, and lot.",
    )
    attachment_ids = fields.Many2many(
        string="Evidence Files",
        comodel_name="ir.attachment",
        compute="_compute_attachments",
        help="Photos and files on this NCR, newest first. Add with the "
        "Add Photo button or the chatter attachment button.",
    )

    # -- Containment (Phase 2) ----------------------------------------------------
    segregated = fields.Boolean(
        string="Segregated",
        default=False,
        readonly=True,
        help="Quantity moved to the NCR location (system set).",
    )
    track_stock = fields.Boolean(
        string="Track Stock",
        default=True,
        help="Untick only for removed-part follow-ups: the part has no "
        "separate stock (tracked inside the parent unit), so decision "
        "and closing skip stock moves. Set only automatically.",
    )
    containment_actions = fields.Many2many(
        string="Containment Actions",
        comodel_name="matiamobility.ncr.containment.action",
        relation="matiamobility_ncr_containment_rel",
        column1="ncr_id",
        column2="action_id",
        domain="[('active', '=', True)]",
        help="What was done to prevent further distribution or use "
        "(10 Labelling and Quarantine, 20 Segregation, 30 Shipment Hold, "
        "40 Vendor Return, 50 Sorting).",
    )
    containment_actions_note = fields.Text(
        string="Containment Details",
        help="Details kept from the previous free-text field; new records use the tags above.",
    )
    distributed_affected = fields.Selection(
        string="Delivered Product Affected",
        selection=[("yes", "Yes"), ("no", "No")],
        help="Answer Yes when the same batch may already be delivered; "
        "the impact and advisory details below become mandatory. "
        "Required before closing.",
    )
    distributed_impact = fields.Text(
        string="Delivery Impact",
        help="Affected customers, batches, and quantities (mandatory when delivered product is affected).",
    )

    # -- Evaluation (Phase 3, manager, mandatory before decision) ----------------
    severity = fields.Selection(
        string="Severity",
        selection=[
            ("critical", "Critical"),
            ("non_critical", "Non-Critical"),
        ],
        tracking=True,
        help="How serious the nonconformity is: critical or non-critical. "
        "Pre-existing Major rows were migrated to critical and Minor rows "
        "to non-critical (upgrade 19.0.1.3.159).",
    )
    risk_assessment = fields.Text(
        string="Risk Assessment",
        help="Impact on safety, performance, and compliance (ISO 14971 reference). "
        "Guide: Impact: ... / Likelihood: ... / Rationale: ... "
        "Fill in the template or delete it.",
    )
    supplier_notified = fields.Selection(
        string="Vendor / External Party Notified",
        selection=[("yes", "Yes"), ("no", "No")],
        help="Answer Yes when the vendor or another external party is "
        "told; the notification date and note below become mandatory. "
        "Required before closing.",
    )
    supplier_notify_date = fields.Date(
        string="External Party Notification Date",
        help="Date the external party was notified.",
    )
    notify_channel = fields.Selection(
        string="Notification Channel",
        selection=[
            ("email", "Email"),
            ("phone", "Phone"),
            ("visit", "Visit"),
            ("meeting", "Meeting"),
            ("letter", "Formal Letter"),
        ],
        help="How the external party was notified.",
    )
    external_party_note = fields.Text(
        string="External Party Notification Notes",
        help="Who was notified, when, and how (email, phone, or visit).",
    )
    # CAPA lives partly outside this module: the candidate flag and its
    # reference are decided here (reference mandatory when flagged);
    # the rationale stays dormant history and the follow-up itself is
    # tracked outside. Both decided fields lock with Evaluation.
    capa_required = fields.Selection(
        string="Corrective Action Candidate (CAPA)",
        selection=[("yes", "Yes"), ("no", "No")],
        help="Answer Yes when a corrective action may be needed "
        "(critical, recurring, field-affecting, or systemic supplier "
        "issue); the reference below becomes mandatory. "
        "Required before closing.",
    )
    capa_ref = fields.Char(
        string="Corrective Action Reference (CAPA)",
        help="Corrective action number/link (mandatory when a corrective "
        "action is flagged; tracked outside this module).",
    )
    capa_rationale = fields.Text(string="Corrective Action Rationale (CAPA)")
    customer_notification_required = fields.Selection(
        string="Customer Notification Required",
        selection=[("yes", "Yes"), ("no", "No")],
        help="Answer Yes when the customer must be told about this "
        "nonconformity; the notification date below becomes mandatory. "
        "Needs delivered product to be flagged. "
        "Required before closing.",
    )
    customer_notify_date = fields.Date(
        string="Customer Notification Date",
        help="Date the customer was notified. "
        "Mandatory when customer notification is required.",
    )
    advisory_required = fields.Selection(
        string="Advisory Notice Required",
        selection=[("yes", "Yes"), ("no", "No")],
        help="Answer Yes when an advisory notice is needed because "
        "delivered product may be affected; the reference below becomes "
        "mandatory. Answering No needs its rationale. "
        "Required before closing.",
    )
    advisory_ref = fields.Text(
        string="Advisory Notice Reference",
        help="Notice number, date, and owner of the advisory notice "
        "(Part 806 evaluation).",
    )
    advisory_no_reason = fields.Text(
        string="No Advisory Notice Rationale",
        help="Why no advisory notice is needed although delivered product "
        "may be affected (mandatory when no advisory notice is issued).",
    )
    submitted_by = fields.Many2one(
        string="Submitted By",
        comodel_name="res.users",
        readonly=True,
        help="User who submitted the description for review. Set automatically.",
    )
    submit_date = fields.Date(
        string="Submission Date",
        readonly=True,
        help="Date the description was submitted. "
        "Submitting locks the description phase.",
    )

    # -- Decision (Phase 3, manager) ------------------------------------------------
    decision_note = fields.Text(
        string="Decision Justification",
        help="Justification of the decision (mandatory). "
        "Guide: Facts / Options considered / Why this decision: ... "
        "Fill in the template or delete it.",
    )
    decider_id = fields.Many2one(
        string="Decided By",
        comodel_name="res.users",
        readonly=True,
        help="Manager who recorded the decision. Set automatically.",
    )
    decide_date = fields.Date(
        string="Decision Date",
        readonly=True,
        help="Date the decision was recorded. Set automatically.",
    )
    rework_instructions = fields.Text(
        string="Repair Instructions",
        help="Step-by-step repair instructions for the shop floor. "
        "Guide: Step 1 / Step 2 / Verify: ... "
        "Fill in the template or delete it.",
    )
    rework_adverse_effect = fields.Text(
        string="Evaluation of any Adverse Effect",
        help="Potential adverse effects of the repair on safety, "
        "performance, or compliance (ISO 13485 §8.3.4). Describe the "
        "effect here.",
    )
    rework_verification = fields.Text(
        string="Re-Verification Findings",
        help="Acceptance criteria and result after repair (mandatory at closing). "
        "Guide: Criterion / Measured / Result: ... "
        "Fill in the template or delete it.",
    )
    rework_verdict = fields.Selection(
        string="Re-Verification Verdict",
        selection=[
            ("pass", "Pass"),
            ("conditional", "Conditional Pass"),
            ("fail", "Fail"),
        ],
        help="Outcome of the re-verification. Pass and fail both send "
        "the NCR back for a new decision (scrap, return, or another "
        "repair round); the verdict is only the round's note, not the "
        "decision. Conditional Pass is legacy (recorded by the "
        "concession wizard before it was unlisted).",
    )
    rework_round = fields.Integer(
        string="Repair Round",
        default=1,
        readonly=True,
        help="How many repair rounds ran on this NCR. Increments with "
        "every new round after a failed verification.",
    )
    rework_verified_by = fields.Many2one(
        string="Re-Verified By",
        comodel_name="res.users",
        help="Person who verified the repair (recorded at finish).",
    )
    rework_verify_date = fields.Date(
        string="Re-Verification Date",
        help="Date the repair was verified.",
    )
    linked_mo_id = fields.Many2one(
        string="Linked Manufacturing Order",
        comodel_name="mrp.production",
        help="Manufacturing order, if the repair runs through one. "
        "Optional traceability link; the repair job is the work record.",
    )

    # -- Split NCRs (one child per decision) ---------------------------------
    # A parent split at decision time keeps evaluation history; each child
    # carries a slice of the quantity with its own single decision and
    # closes independently (same phased locks). The parent closes only
    # after all children are closed and quantities reconcile exactly.
    parent_id = fields.Many2one(
        string="Parent NCR",
        comodel_name="matiamobility.ncr",
        readonly=True,
        ondelete="restrict",
        help="Parent NCR this record was split from (one decision each).",
    )
    child_ids = fields.One2many(
        string="Child NCRs",
        comodel_name="matiamobility.ncr",
        inverse_name="parent_id",
        help="Decision splits of this NCR, one child per decision.",
    )
    rework_job_ids = fields.One2many(
        string="Repair Jobs",
        comodel_name="matiamobility.ncr.rework",
        inverse_name="ncr_id",
        help="Repair jobs of this NCR, one per batch and round.",
    )
    decision_history_ids = fields.One2many(
        string="Decision History",
        comodel_name="matiamobility.ncr.decision.history",
        inverse_name="ncr_id",
        copy=False,
        help="Recorded decisions of this NCR, oldest first. Written "
        "automatically when each decision is recorded; never edited "
        "by hand.",
    )

    # -- Closure + trace (Phase 4) --------------------------------------------------
    return_picking_id = fields.Many2one(
        string="Decision Transfer",
        comodel_name="stock.picking",
        readonly=True,
        help="Confirmed transfer created at decision; the warehouse validates "
        "it in Inventory and closing only verifies it is done.",
    )
    return_picking_state = fields.Selection(
        string="Transfer Status",
        related="return_picking_id.state",
        readonly=True,
        help="Status of the decision transfer (done once the warehouse "
        "validates it in Inventory).",
    )
    x_document_line_ids = fields.Many2many(
        string="Decision Documents",
        comodel_name="matiamobility.ncr.line",
        compute="_compute_x_document_lines",
        store=False,
        readonly=True,
        help="Read-only copy of the batches for the traceability tab: "
        "every batch with its segregation move, decision move and scrap "
        "order, so the document chain can be followed from one screen.",
    )
    x_close_checklist = fields.Html(
        string="Close Checklist",
        compute="_compute_x_close_checklist",
        store=False,
        readonly=True,
        help="Why this NCR can or cannot close: one row per close "
        "requirement. A missing row repeats the closing check's own "
        "message; when every row is done the NCR is ready to close. "
        "View aid only; never stored.",
    )
    x_receipt_return_ids = fields.Many2many(
        string="Vendor Return Documents",
        comodel_name="stock.picking",
        compute="_compute_x_receipt_returns",
        store=False,
        readonly=True,
        help="Returns created on the source receipt for a receipt-based "
        "vendor return; the warehouse completes them with the receipt's "
        "standard Return flow.",
    )
    x_rework_job_ids = fields.Many2many(
        string="Repair Jobs",
        comodel_name="matiamobility.ncr.rework",
        compute="_compute_x_rework_job_ids",
        store=False,
        readonly=True,
        help="Read-only copy of the repair jobs for the traceability tab; "
        "the job form stays the work record.",
    )
    x_child_ncr_ids = fields.Many2many(
        string="Child NCRs",
        comodel_name="matiamobility.ncr",
        compute="_compute_x_child_ncr_ids",
        store=False,
        readonly=True,
        help="Read-only copy of the child NCRs for the traceability tab.",
    )
    x_batch_count = fields.Integer(
        string="Batches",
        compute="_compute_x_batch_count",
        store=False,
        readonly=True,
        help="Number of batches (lines). The per-batch document table only "
        "appears when a split makes a single link per document type "
        "ambiguous.",
    )
    x_batch_summary = fields.Text(
        string="Batch Summary",
        compute="_compute_x_batch_summary",
        store=False,
        readonly=True,
        help="One line per batch: product, quantity, lot and source "
        "location (data only, not translated).",
    )
    x_segregation_move_id = fields.Many2one(
        string="Segregation Move",
        comodel_name="stock.move",
        compute="_compute_x_document_links",
        store=False,
        readonly=True,
        help="Segregation move of the single batch, as a direct link. "
        "With several batches the table below lists one row per batch.",
    )
    x_decision_move_id = fields.Many2one(
        string="Decision Move",
        comodel_name="stock.move",
        compute="_compute_x_document_links",
        store=False,
        readonly=True,
        help="Decision move of the single batch, as a direct link. With "
        "several batches the table below lists one row per batch.",
    )
    x_scrap_order_id = fields.Many2one(
        string="Scrap Order",
        comodel_name="stock.scrap",
        compute="_compute_x_document_links",
        store=False,
        readonly=True,
        help="Scrap order of the single batch, as a direct link. With "
        "several batches the table below lists one row per batch.",
    )
    x_purchase_order_id = fields.Many2one(
        string="Purchase Order",
        comodel_name="purchase.order",
        compute="_compute_x_purchase_order",
        store=False,
        readonly=True,
        help="Purchase order behind the linked receipt, when known. The "
        "receipt link above always reaches the same documents.",
    )
    x_receipt_return_id = fields.Many2one(
        string="Vendor Return Document",
        comodel_name="stock.picking",
        compute="_compute_x_receipt_returns",
        store=False,
        readonly=True,
        help="Return created on the source receipt (receipt-based vendor "
        "return), as a direct link.",
    )
    return_picking_count = fields.Integer(
        string="Decision Transfer",
        compute="_compute_return_picking_count",
        help="Linked decision transfer (1), or the receipt's return "
        "count for receipt-based vendor returns.",
    )
    linked_count = fields.Integer(
        string="Linked Records",
        compute="_compute_linked_count",
        help="Repair jobs, decision transfers and scrap orders linked "
        "to this NCR.",
    )
    close_date = fields.Date(
        string="Closing Date",
        readonly=True,
        help="Date the NCR was closed. Set automatically.",
    )
    closed_by = fields.Many2one(
        string="Closed By",
        comodel_name="res.users",
        readonly=True,
        help="Manager who closed the NCR. Set automatically.",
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
        string="Legacy Record ID",
        readonly=True,
        copy=False,
        help="Odoo 15 transfer id (migrated records only).",
    )
    legacy_html = fields.Html(
        string="Legacy Record (Original Note)",
        readonly=True,
        sanitize=True,
        help="Original Odoo 15 note, kept verbatim for audit.",
    )
    legacy_note_parsed = fields.Boolean(
        string="Legacy Note Cleaned",
        readonly=True,
        default=False,
        help="Legacy note table was cleaned into the description field.",
    )

    active = fields.Boolean(string="Active", default=True)

    _name_unique = models.Constraint(
        "UNIQUE(name)",
        # pylint: disable-next=prefer-env-translation
        _("NCR number must be unique."),
    )

    # -- Per-warehouse numbering (Odoo 15 layout) -----------------------------
    # TR (IST warehouse / TR company) takes the WHTR series, US (SLC
    # warehouse / US company) the WHUS series. The legacy single "NCR/…"
    # series stays installed for history but is no longer consumed.
    _NCR_SEQ_TR = "matiamobility.ncr.tr"
    _NCR_SEQ_US = "matiamobility.ncr.us"
    _NCR_US_WAREHOUSE_CODE = "WHUS"
    _NCR_TR_WAREHOUSE_CODE = "WHTR"
    _NCR_US_COUNTRY_CODE = "US"

    @api.model
    def _default_warehouse_for_company(self, company):
        """Resolve the NCR warehouse for a company (TR to WHTR, US to WHUS).

        The form no longer asks for company/warehouse; they are derived
        from the user's active company. Single-warehouse companies resolve
        directly; multi-warehouse ones match the country code.

        :param company: res.company record.
        :return: stock.warehouse record (may be empty).
        """
        warehouses = self.env["stock.warehouse"].search(
            [("company_id", "=", company.id)]
        )
        if len(warehouses) <= 1:
            return warehouses
        code = {
            "TR": self._NCR_TR_WAREHOUSE_CODE,
            "US": self._NCR_US_WAREHOUSE_CODE,
        }.get((company.partner_id.country_id.code or "").upper())
        if code:
            match = warehouses.filtered(lambda w: w.code == code)
            if match:
                return match[:1]
        return warehouses[:1]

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

    @api.depends("warehouse_id", "company_id")
    def _compute_available_products(self):
        """List products selectable for new batches (Stock/Spare on-hand).

        One quant read per form (never per row). A new unsaved
        form has no warehouse yet, so it falls back to the active
        company's default warehouse, exactly like creation does.

        :return: None (writes computed fields).
        """
        for rec in self:
            warehouse = rec.warehouse_id
            if not warehouse.exists():
                warehouse = self._default_warehouse_for_company(
                    rec.company_id or self.env.company
                )
            rec.available_product_ids = (
                self.env["product.product"]
                .browse(stocked_product_ids(self.env, warehouse))
            )

    @api.depends("line_ids.product_id.product_tmpl_id")
    def _compute_available_plans(self):
        """List the active inspection plan of the batch product.

        Empty when there is no batch yet or the product has no active
        plan, so the form can hide the plan fields. History stays on
        the stored ``plan_id``/``plan_version`` pair, not in this
        list, which is why an inactive plan is never unioned back in
        (union would keep the fields visible after the plan is gone).

        :return: None (writes computed fields).
        """
        plan_model = self.env["matiamobility.qc.plan"]
        for rec in self:
            templates = rec.line_ids.product_id.product_tmpl_id
            if len(set(templates.ids)) != 1:
                rec.available_plan_ids = plan_model.browse()
                continue
            rec.available_plan_ids = plan_model.search(
                [
                    ("product_tmpl_id", "=", templates.id),
                    ("active", "=", True),
                ]
            )

    def _sync_plan(self):
        """Auto-assign the active plan and freeze its revision.

        Runs after batch lines settle (NCR create, batch create/write/
        unlink) in draft only. A single batch product with one active
        plan pins that plan plus its revision; any other shape (no
        lines, or no active plan) clears a stale value so a product
        change never keeps the previous product's plan. Split
        children keep the copied parent values (submitted, skipped);
        the trusted migration never syncs.

        :return: None.
        """
        if is_trusted_migration(self.env):
            return
        if self.env.context.get("ncr_split"):
            return
        plan_model = self.env["matiamobility.qc.plan"]
        for rec in self:
            if rec.state != "draft":
                continue
            templates = rec.line_ids.product_id.product_tmpl_id
            if len(set(templates.ids)) != 1:
                if rec.plan_id or rec.plan_version:
                    rec.with_context(ncr_sync_plan=True).write(
                        {"plan_id": False, "plan_version": 0}
                    )
                continue
            plan = plan_model.search(
                [
                    ("product_tmpl_id", "=", templates.id),
                    ("active", "=", True),
                ],
                limit=1,
            )
            if plan:
                if (
                    rec.plan_id.id != plan.id
                    or rec.plan_version != plan.version
                ):
                    rec.with_context(ncr_sync_plan=True).write(
                        {
                            "plan_id": plan.id,
                            "plan_version": plan.version,
                        }
                    )
            elif rec.plan_id or rec.plan_version:
                rec.with_context(ncr_sync_plan=True).write(
                    {"plan_id": False, "plan_version": 0}
                )

    @api.depends_context("uid")
    def _compute_x_is_ncr_manager(self):
        """Flag whether the current user may act as an NCR Manager.

        The form shows locked phases read-only to reporters while managers
        (and system administrators) keep editing the active phase; server
        guards stay authoritative.

        :return: None (writes computed fields).
        """
        is_manager_or_admin = self.env.user._is_ncr_manager_or_admin()
        for rec in self:
            rec.x_is_ncr_manager = is_manager_or_admin

    @api.depends("parent_id", "parent_id.decision", "parent_id.child_ids")
    def _compute_x_is_split_child(self):
        """Flag split-decision children (cancellable=no).

        :return: None (writes computed fields).
        """
        for rec in self:
            rec.x_is_split_child = bool(
                rec.parent_id
                and rec.parent_id.decision == "split"
                and rec in rec.parent_id._split_child_ids()
            )

    @api.depends("reporter_id", "track_stock")
    def _compute_x_is_owner_or_manager(self):
        """Flag drafts the current user may submit.

        Tracked drafts also need stock rights: submit segregates
        stock, so a reporter without them would only hit the
        inventory access error.

        :return: None (writes computed fields).
        """
        user = self.env.user
        stock_ok = bool(
            user.id == 1
            or user.has_group("stock.group_stock_user")
            or user.has_group("stock.group_stock_manager")
            or user.has_group("base.group_system")
        )
        for rec in self:
            rec.x_is_owner_or_manager = bool(
                (
                    not rec.reporter_id
                    or rec.reporter_id.id == user.id
                    or user._is_ncr_manager_or_admin()
                )
                and (stock_ok or not rec.track_stock)
            )

    @api.depends(
        "line_ids.product_uom_qty",
        "child_ids",
        "rework_job_ids.consumption_ids.child_ncr_id",
    )
    def _compute_x_splittable(self):
        """Flag whether the NCR holds more than one unit in total.

        Splitting a single unit across decisions is meaningless, so
        the split button stays hidden then. The plain sum is a coarse
        gate on purpose (view and server use the same number); the exact
        per-line reconciliation stays in the split wizard and the
        decision checks.

        :return: None (writes computed fields).
        """
        for rec in self:
            if not rec.line_ids or rec._split_child_ids():
                # Already split (removed-part follow-ups excluded):
                # the split button must not reappear.
                rec.x_splittable = False
                continue
            ref_uom = rec.line_ids[0].product_id.uom_id
            total = sum(
                line.uom_id._compute_quantity(
                    line.product_uom_qty, ref_uom
                )
                for line in rec.line_ids
            )
            rec.x_splittable = total > 1

    @api.depends(
        "line_ids.product_id",
        "line_ids.product_id.default_code",
        "line_ids.product_id.name",
        "line_ids.product_id.display_name",
    )
    def _compute_x_product_label(self):
        """Show the NCR's single product as code and name in the list.

        One NCR holds exactly one product (lot splits share it), so the
        first batch line decides the label. Format is ``CODE - Name``
        when both exist (e.g. ``E1BTRN03 - 12V Battery``); a bare code
        or name is shown when only one exists; empty NCRs show nothing.
        Display-only view aid, never stored, so no search or sort.

        :return: None (writes computed fields).
        """
        for rec in self:
            product = rec.line_ids[:1].product_id
            if not product:
                rec.x_product_label = False
                continue
            code = product.default_code or ""
            name = product.name or product.display_name or ""
            if code and name:
                if code in name:
                    label = name
                else:
                    label = "%s - %s" % (code, name)
            else:
                label = code or name or False
            rec.x_product_label = label

    @api.depends(
        "state",
        "decision",
        "rework_job_ids.state",
        "rework_verification",
        "rework_verified_by",
        "rework_verify_date",
        "rework_verdict",
        "return_picking_id",
        "return_picking_id.state",
        "line_ids.scrap_id",
        "line_ids.scrap_id.state",
        "child_ids",
        "child_ids.state",
        "picking_id",
        "receipt_picking_id",
        "picking_id.return_ids",
        "picking_id.return_ids.state",
        "receipt_picking_id.return_ids",
        "receipt_picking_id.return_ids.state",
    )
    def _compute_execution_status(self):
        """Derive the read-only execution badge (visibility only).

        No state, transition, or gate changes: every decided NCR shows
        where its decision stands. Repair keeps its four job states;
        transfers, vendor returns, scraps, and child NCRs show a
        pending/done pair each. Receipt-based vendor returns refresh
        when the receipt return is validated (see stock.picking
        ``_action_done``). Empty outside decided.

        :return: None (writes computed field).
        """
        for rec in self:
            if rec.state != "decided" or not rec.decision:
                rec.execution_status = False
                continue
            if rec.decision == "rework":
                jobs = rec.rework_job_ids
                if any(
                    job.state in ("open", "in_progress") for job in jobs
                ):
                    rec.execution_status = "in_repair"
                    continue
                if (
                    rec.rework_verdict in ("pass", "conditional")
                    and rec.rework_verification
                    and rec.rework_verified_by
                    and rec.rework_verify_date
                ):
                    # A finished round never closes the NCR by itself:
                    # the verdict is the round's note, the disposition
                    # always comes from a new decision (Record New
                    # Decision). The badge says so; the next-step hint
                    # (rework_fail) opens the button.
                    rec.execution_status = "awaiting_decision"
                    continue
                if jobs:
                    rec.execution_status = "awaiting_verification"
                    continue
                rec.execution_status = "awaiting_repair"
                continue
            if rec.decision in ("return_stock", "vendor_return"):
                if rec.return_picking_id or not rec._use_receipt_return():
                    transferred = False
                    picking = rec.return_picking_id
                    if picking and picking.state == "done":
                        # Badge only: a done transfer counts only
                        # when its quantities cover every batch
                        # (primary plus origin supplementaries).
                        required = {}
                        for line in rec.line_ids:
                            lot = rec._decision_lot_for_line(line)
                            needed = line.product_uom_qty
                            if line.uom_id != line.product_id.uom_id:
                                needed = line.uom_id._compute_quantity(
                                    needed, line.product_id.uom_id
                                )
                            key = (
                                line.product_id.id,
                                lot.id if lot else False,
                            )
                            required[key] = required.get(key, 0.0) + needed
                        done_by_key = {}

                        def _add_badge_done(pick):
                            for move in pick.move_ids:
                                if (
                                    move.location_dest_id.id
                                    not in rec._allowed_dest_ids()
                                ):
                                    continue
                                for move_line in move.move_line_ids:
                                    qty = move_line.quantity or 0.0
                                    if (
                                        move.product_uom
                                        != move.product_id.uom_id
                                    ):
                                        qty = (
                                            move.product_uom._compute_quantity(
                                                qty, move.product_id.uom_id
                                            )
                                        )
                                    key = (
                                        move.product_id.id,
                                        move_line.lot_id.id or False,
                                    )
                                    done_by_key[key] = (
                                        done_by_key.get(key, 0.0) + qty
                                    )

                        _add_badge_done(picking)
                        supplementary = rec.env["stock.picking"].search(
                            [
                                ("origin", "=", rec.name),
                                ("state", "=", "done"),
                                ("company_id", "=", rec.company_id.id),
                                (
                                    "location_id",
                                    "=",
                                    rec.ncr_location_id.id,
                                ),
                                ("id", "!=", picking.id),
                            ]
                        )
                        if supplementary:
                            claimed = rec.env[
                                "matiamobility.ncr"
                            ].search(
                                [
                                    (
                                        "return_picking_id",
                                        "in",
                                        supplementary.ids,
                                    ),
                                    ("id", "!=", rec.id),
                                ]
                            ).mapped("return_picking_id").ids
                            for extra_pick in supplementary:
                                if extra_pick.id not in claimed:
                                    _add_badge_done(extra_pick)
                        transferred = all(
                            done_by_key.get(key, 0.0) >= qty
                            for key, qty in required.items()
                        )
                    rec.execution_status = (
                        "transferred"
                        if transferred
                        else "awaiting_transfer"
                    )
                    continue
                rec.execution_status = (
                    "returned"
                    if rec._receipt_return_shortfall() is None
                    else "awaiting_return"
                )
                continue
            if rec.decision == "scrap":
                scraps = rec.line_ids.mapped("scrap_id")
                covered = bool(scraps) and all(
                    scrap.state == "done" for scrap in scraps
                )
                if covered:
                    # Badge only: require the full quantity per batch
                    # (primary plus origin-matched supplementaries)
                    # before promising "scrapped"; the close gate
                    # remains the authoritative check. Mirrors the
                    # gate's pool: lot/location/company-filtered,
                    # consumed sequentially across lines.
                    extras_remaining = {}
                    for line in rec.line_ids:
                        scrap = line.scrap_id
                        done_qty = scrap.scrap_qty
                        if scrap.product_uom_id != line.uom_id:
                            done_qty = (
                                scrap.product_uom_id._compute_quantity(
                                    done_qty, line.uom_id
                                )
                            )
                        if done_qty < line.product_uom_qty:
                            expected_lots = rec._repaired_lot_ids(line)
                            domain = [
                                ("origin", "=", rec.name),
                                ("state", "=", "done"),
                                ("product_id", "=", line.product_id.id),
                                (
                                    "location_id",
                                    "=",
                                    rec.ncr_location_id.id,
                                ),
                                ("company_id", "=", rec.company_id.id),
                                (
                                    "id",
                                    "not in",
                                    rec.line_ids.mapped("scrap_id").ids,
                                ),
                            ]
                            if expected_lots:
                                domain.append(
                                    ("lot_id", "in", expected_lots)
                                )
                            else:
                                domain.append(("lot_id", "=", False))
                            extras = rec.env["stock.scrap"].search(domain)
                            claimed_ids = rec.env[
                                "matiamobility.ncr.line"
                            ].search(
                                [
                                    ("scrap_id", "in", extras.ids),
                                    ("ncr_id", "!=", rec.id),
                                ]
                            ).mapped("scrap_id").ids
                            for extra in extras:
                                if extra.id in claimed_ids:
                                    continue
                                remaining = extras_remaining.get(
                                    extra.id, extra.scrap_qty
                                )
                                if remaining <= 0:
                                    continue
                                qty = remaining
                                if extra.product_uom_id != line.uom_id:
                                    qty = (
                                        extra.product_uom_id._compute_quantity(
                                            qty, line.uom_id
                                        )
                                    )
                                shortfall = (
                                    line.product_uom_qty - done_qty
                                )
                                if shortfall <= 0:
                                    break
                                take = min(qty, shortfall)
                                done_qty += take
                                spent = (
                                    take
                                    if extra.product_uom_id == line.uom_id
                                    else line.uom_id._compute_quantity(
                                        take, extra.product_uom_id
                                    )
                                )
                                extras_remaining[extra.id] = (
                                    remaining - spent
                                )
                        if done_qty < line.product_uom_qty:
                            covered = False
                            break
                rec.execution_status = (
                    "scrapped" if covered else "awaiting_scrap"
                )
                continue
            if rec.decision == "split":
                split_children = rec._split_child_ids()
                if split_children and all(
                    child.state == "closed" for child in split_children
                ):
                    rec.execution_status = "children_closed"
                else:
                    rec.execution_status = "awaiting_children"
                continue
            rec.execution_status = "in_execution"

    @api.model
    def _x_next_step_group_names(self, xml_id, exclude_ids=frozenset()):
        """Comma-joined display names of a group's active users (sudo read).

        System administrators (``base.group_system``) are always excluded
        via ``exclude_ids``: the banner shows the responsible people,
        never ``Administrator``. Sorted alphabetically; group membership
        is read live on every compute (staleness between reads is
        acceptable for a view aid).

        :param xml_id: group external id.
        :param exclude_ids: user ids to exclude (e.g. admins).
        :return: names joined with ", ", empty when the group is missing.
        """
        try:
            group = self.env.ref(xml_id)
        except ValueError:
            return ""
        users = group.sudo().user_ids.filtered(
            lambda user: user.active and user.id not in exclude_ids
        )
        return ", ".join(sorted(users.mapped("display_name")))

    @api.depends(
        "risk_assessment",
        "distributed_affected",
        "customer_notification_required",
        "advisory_required",
        "supplier_notified",
        "capa_required",
        "distributed_impact",
        "advisory_ref",
        "advisory_no_reason",
        "customer_notify_date",
        "supplier_notify_date",
        "external_party_note",
        "capa_ref",
    )
    def _compute_x_impact_progress(self):
        """Name every still-missing close-required impact item (view aid).

        Mirrors the server close gate, including the detail fields
        each Yes answer pulls in, so the hint only clears when closing
        really can pass the impact check. Empty when complete.

        :return: None (writes computed fields).
        """
        # Static env._() per label on purpose: dynamic _(label) relies
        # on runtime lookup of a variable string, which only works
        # while a code: occurrence for the same msgid happens to
        # exist elsewhere; literals here keep every label translatable
        # on its own (2026-12-30 impact-label audit).
        labels = {
            "risk_assessment": self.env._("Risk Assessment"),
            "distributed_affected": self.env._(
                "Delivered Product Affected"
            ),
            "customer_notification_required": self.env._(
                "Customer Notification Required"
            ),
            "advisory_required": self.env._("Advisory Notice Required"),
            "supplier_notified": self.env._(
                "Vendor / External Party Notified"
            ),
            "capa_required": self.env._(
                "Corrective Action Candidate (CAPA)"
            ),
            "distributed_impact": self.env._("Delivery Impact"),
            "advisory_ref": self.env._("Advisory Notice Reference"),
            "advisory_no_reason": self.env._(
                "No Advisory Notice Rationale"
            ),
            "customer_notify_date": self.env._(
                "Customer Notification Date"
            ),
            "supplier_notify_date": self.env._(
                "External Party Notification Date"
            ),
            "external_party_note": self.env._(
                "External Party Notification Notes"
            ),
            "capa_ref": self.env._(
                "Corrective Action Reference (CAPA)"
            ),
        }
        yesno = (
            "distributed_affected",
            "customer_notification_required",
            "advisory_required",
            "supplier_notified",
            "capa_required",
        )
        for rec in self:
            missing = []

            def need(field):
                value = rec[field]
                text = isinstance(value, str)
                if (text and rec._is_empty_text(value)) or (
                    not text and not value
                ):
                    missing.append(labels[field])

            if rec._is_empty_text(rec.risk_assessment):
                missing.append(labels["risk_assessment"])
            for name in yesno:
                if rec[name] not in ("yes", "no"):
                    missing.append(labels[name])
            if rec.distributed_affected == "yes":
                need("distributed_impact")
                if rec.advisory_required == "yes":
                    need("advisory_ref")
                else:
                    need("advisory_no_reason")
            if rec.customer_notification_required == "yes":
                if rec.distributed_affected != "yes":
                    if labels["distributed_affected"] not in missing:
                        missing.append(labels["distributed_affected"])
                else:
                    need("customer_notify_date")
            if rec.supplier_notified == "yes":
                need("supplier_notify_date")
                need("external_party_note")
            if rec.capa_required == "yes":
                need("capa_ref")
            rec.x_impact_progress = (
                False
                if not missing
                else self.env._(
                    "Impact incomplete: %(missing)s",
                    missing=", ".join(missing),
                )
            )

    @api.depends(
        "state",
        "decision",
        "track_stock",
        "reporter_id",
        "reporter_id.active",
        "rework_verdict",
        "rework_verification",
        "rework_verified_by",
        "rework_verify_date",
        "rework_round",
        "rework_job_ids",
        "rework_job_ids.state",
        "rework_job_ids.operator_id",
        "rework_job_ids.operator_id.active",
        "execution_status",
        "child_ids",
        "child_ids.state",
    )
    def _compute_x_next_step(self):
        """Derive the single next-step hint plus who can do it (visibility only).

        Same resolver drives the banner and the header buttons: Close
        shows only on ``ready_close``, while Record New Decision shows
        only on ``rework_fail``. A finished repair resolves to
        ``rework_fail`` whatever the verdict (pass, conditional, or
        fail): the verdict is the round's note, the disposition always
        comes from a new decision, so a repair NCR never reaches
        ``ready_close``. Actor names are read live (reporter, job operators, group
        members via sudo, active users only, system administrators
        excluded); an empty actor set falls back to the step's
        translated role label. No state, transition, or gate changes;
        server guards stay authoritative.

        :return: None (writes computed fields).
        """
        try:
            admin_ids = set(
                self.env.ref("base.group_system").sudo().user_ids.ids
            )
        except ValueError:
            admin_ids = set()
        managers = self._x_next_step_group_names(
            "matiamobility_qc.group_ncr_manager", admin_ids
        )
        warehouse = self._x_next_step_group_names(
            "stock.group_stock_manager", admin_ids
        )
        if len(warehouse.split(", ")) > 15:
            # Meaninglessly large: fall back to managers; the step label
            # already says the work happens in Inventory.
            warehouse = managers
        labels = dict(
            self._fields["x_next_step"]._description_selection(self.env)
        )
        for rec in self:
            if rec.state == "draft":
                key = "draft_submit"
            elif rec.state == "submitted":
                if rec.decision == "split" and not rec._split_child_ids():
                    key = "submitted_split"
                else:
                    key = "submitted_decide"
            elif rec.state != "decided" or not rec.decision:
                key = False
            elif rec.decision == "rework":
                # Search the current round instead of trusting the
                # cached o2m membership: a round reset followed by job
                # creation inside one re-decide transaction can leave
                # the recordset cache one step behind.
                round_jobs = self.env["matiamobility.ncr.rework"].search(
                    [
                        ("ncr_id", "=", rec.id),
                        ("round", "=", rec.rework_round),
                    ]
                )
                jobs_open = any(
                    job.state in ("open", "in_progress")
                    for job in round_jobs
                )
                done_with_verdict = any(
                    job.state == "done" and job.verify_verdict
                    for job in round_jobs
                )
                if jobs_open or not round_jobs:
                    key = "rework_jobs"
                elif rec.rework_verdict in ("fail", "pass", "conditional"):
                    # Every finished round (pass included) needs a new
                    # decision: scrap, return to stock, vendor return,
                    # or another repair round. Pass never closes the
                    # NCR by itself (WHTR/NCR/26-00089: pass resolved
                    # to ready_close with no transfer and no button).
                    key = "rework_fail"
                elif done_with_verdict:
                    # Mirror verdict empty despite finished jobs with
                    # verdicts (should not happen); stay safe.
                    key = "rework_fail"
                else:
                    # Legacy: jobs finished before the verdict moved to
                    # the finish wizard, or a fully cancelled round.
                    # The new decision records the outcome rationale.
                    key = "rework_fail"
            elif rec.decision == "split":
                split_children = rec._split_child_ids()
                if rec.execution_status == "children_closed" or (
                    split_children
                    and all(
                        child.state == "closed" for child in split_children
                    )
                ):
                    key = "ready_close"
                elif not split_children:
                    # Freshly decided, split not done yet: the header
                    # button does the split (same banner as the legacy
                    # submitted pick, no new label needed).
                    key = "submitted_split"
                else:
                    key = "children_pending"
            elif not rec.track_stock:
                key = "ready_close"
            elif (
                rec.decision in ("return_stock", "vendor_return")
                and rec.return_picking_id
                and rec.return_picking_id.state == "done"
            ):
                # Done but partial: Close stays reachable so the
                # attempt recreates the top-up transfer (badge still
                # reads awaiting_transfer until coverage completes).
                key = "ready_close"
            elif (
                rec.decision in ("return_stock", "vendor_return")
                and not (
                    rec._use_receipt_return() and not rec.return_picking_id
                )
                and (
                    not rec.return_picking_id
                    or rec.return_picking_id.state == "cancel"
                )
            ):
                # Missing/cancelled decision transfer: Close recreates
                # a fresh document and opens it for the warehouse.
                key = "ready_close"
            elif rec.decision == "scrap" and rec.line_ids and any(
                not line.scrap_id or line.scrap_id.state == "cancel"
                for line in rec.line_ids
            ):
                # Missing/cancelled scrap order: Close recreates it.
                key = "ready_close"
            elif rec.execution_status in (
                "transferred",
                "returned",
                "scrapped",
                "ready_to_close",
            ):
                key = "ready_close"
            else:
                key = "exec_pending"
            rec.x_next_step = key
            if not key:
                rec.x_next_step_actors = ""
                continue
            role = (labels.get(key) or "").split(":")[0].strip()
            if key == "draft_submit":
                reporter = rec.reporter_id
                if (
                    reporter
                    and reporter.active
                    and reporter.id not in admin_ids
                    and reporter.display_name
                ):
                    rec.x_next_step_actors = reporter.display_name
                elif not reporter:
                    # Pool draft: any reporter may submit it.
                    rec.x_next_step_actors = self.env._(
                        "Any reporter (unclaimed draft)"
                    )
                else:
                    rec.x_next_step_actors = managers or role
            elif key == "rework_jobs":
                operators = (
                    rec.rework_job_ids.filtered(
                        lambda job: job.round == rec.rework_round
                        and job.state in ("open", "in_progress")
                        and job.operator_id
                    )
                    .mapped("operator_id")
                    .filtered(
                        lambda user: user.active
                        and user.id not in admin_ids
                    )
                )
                rec.x_next_step_actors = ", ".join(
                    sorted(set(operators.mapped("display_name")))
                ) or managers or role
            elif key == "exec_pending":
                rec.x_next_step_actors = warehouse or role
            else:
                rec.x_next_step_actors = managers or role

    @api.depends("line_ids")
    def _compute_x_document_lines(self):
        """Expose the batches read-only for the traceability tab.

        The same ``line_ids`` field already renders on the Description
        page; a non-stored copy keeps the Closure list independent (no
        duplicate-widget binding) while always showing current data.

        :return: None (writes the computed field).
        """
        for rec in self:
            rec.x_document_line_ids = rec.line_ids

    @api.depends(
        "state",
        "decision",
        "decision_note",
        "track_stock",
        "risk_assessment",
        "distributed_affected",
        "distributed_impact",
        "customer_notification_required",
        "customer_notify_date",
        "advisory_required",
        "advisory_ref",
        "advisory_no_reason",
        "supplier_notified",
        "supplier_notify_date",
        "notify_channel",
        "external_party_note",
        "capa_required",
        "capa_ref",
        "decider_id",
        "return_picking_id",
        "return_picking_id.state",
        "picking_id",
        "receipt_picking_id",
        "line_ids",
        "line_ids.product_id",
        "line_ids.uom_id",
        "line_ids.product_uom_qty",
        "line_ids.lot_id",
        "line_ids.closing_move_id",
        "line_ids.closing_move_id.quantity",
        "line_ids.closing_move_id.product_uom",
        "line_ids.scrap_id",
        "line_ids.scrap_id.state",
        "line_ids.scrap_id.scrap_qty",
        "line_ids.scrap_id.product_uom_id",
        "rework_verification",
        "rework_verified_by",
        "rework_verify_date",
        "rework_verdict",
        "rework_round",
        "rework_job_ids",
        "rework_job_ids.state",
        "child_ids",
        "child_ids.state",
        "child_ids.line_ids",
        "child_ids.line_ids.product_id",
        "child_ids.line_ids.uom_id",
        "child_ids.line_ids.lot_id",
        "child_ids.line_ids.product_uom_qty",
    )
    def _compute_x_close_checklist(self):
        """Build the read-only close checklist (one row per requirement).

        Each row reuses the closing checks themselves: the existing
        ``_check_*`` helpers run inside a ``UserError`` guard, so a
        missing row repeats the gate's own message and a done row only
        states the requirement. The gates stay authoritative; this
        field never moves stock and never changes state.

        :return: None (writes the computed field).
        """
        for rec in self:
            rec.x_close_checklist = rec._close_checklist_html()

    def _close_checklist_row(self, check, done_label):
        """Run one closing check and format its checklist row.

        :param check: zero-argument callable running an existing
            ``_check_*`` helper on this record.
        :param done_label: text shown when the check passes.
        :return: ``(done, text)`` with the gate's own message when the
            check fails.
        """
        self.ensure_one()
        try:
            check()
        except UserError as exc:
            return (False, str(exc))
        return (True, done_label)

    def _close_checklist_concession_row(self):
        """Format the concession checklist row via the shared gate.

        The ``val`` resolver mirrors :meth:`_check_state_requirements`
        with empty ``vals`` (stored values on a saved record), so the
        message matches the close gate exactly.

        :return: ``(done, text)`` for the concession requirement.
        """
        self.ensure_one()
        rec = self

        def val(field):
            value = rec[field]
            if isinstance(value, models.Model):
                if rec._fields[field].type == "many2one":
                    return value.id or False
                return value
            return value

        return self._close_checklist_row(
            lambda: self._check_concession(val, "closed"),
            self.env._("Conditional Acceptance"),
        )

    def _close_checklist_impact_row(self):
        """Format the Impact tab checklist row via the shared gate.

        The ``val`` resolver mirrors :meth:`_check_impact_complete`
        with empty ``vals`` (stored values on a saved record), so the
        message matches the close gate exactly.

        :return: ``(done, text)`` for the Impact requirement.
        """
        self.ensure_one()
        rec = self

        def val(field):
            value = rec[field]
            if isinstance(value, models.Model):
                if rec._fields[field].type == "many2one":
                    return value.id or False
                return value
            return value

        return self._close_checklist_row(
            lambda: self._check_impact_complete(val, "closed"),
            self.env._("Impact & Notifications"),
        )

    def _current_round_failed_job(self):
        """Return a failed done job of the current round, if any.

        Shared by the closed gate (:meth:`_check_state_requirements`)
        and its checklist mirror
        (:meth:`_close_checklist_rework_row`): a failed done job of the
        current round blocks a pass/conditional close, even when the
        NCR verdict reads pass. Scoping is the current round only, so
        a new round after re-decision starts clean.

        :return: failed done job record (limit 1, may be empty).
        """
        self.ensure_one()
        return self.env["matiamobility.ncr.rework"].search(
            [
                ("ncr_id", "=", self.id),
                ("round", "=", self.rework_round),
                ("state", "=", "done"),
                ("verify_verdict", "=", "fail"),
            ],
            limit=1,
        )

    def _current_round_open_jobs(self, line):
        """Return open jobs of the current round for one batch line.

        Shared by the closed gate and its checklist mirror: every
        current-round job must be done before closing.

        :param line: ``matiamobility.ncr.line`` record (single).
        :return: open job recordset for this line and round (may be empty).
        """
        self.ensure_one()
        return self.env["matiamobility.ncr.rework"].search(
            [
                ("ncr_id", "=", self.id),
                ("ncr_line_id", "=", line.id),
                ("round", "=", self.rework_round),
                ("state", "!=", "done"),
            ]
        )

    def _close_checklist_rework_row(self):
        """Format the rework-verification checklist row.

        The verdict and concession conditions are mirrored here with
        the gate's own messages, in gate order; the failed-job and
        open-job lookups are shared with the closed gate via
        :meth:`_current_round_failed_job` and
        :meth:`_current_round_open_jobs`. Reads use stored values,
        which equal ``val()`` with empty ``vals`` on a saved record.
        The conditional concession itself reuses
        :meth:`_check_concession`.

        :return: ``(done, text)`` for the rework-verification
            requirement (first blocker, or the translated verdict when
            done).
        """
        self.ensure_one()
        target = self._state_label("closed")

        def need_msg(label):
            # pylint: disable-next=prefer-env-translation
            return _(
                "Before %(target)s, fill in: %(label)s.",
                target=target,
                label=label,
            )

        # Plain truthiness on purpose: the gate's need() checks the
        # stored text as-is (unlike the description gate, which skips
        # visually empty HTML).
        if not self.rework_verification:
            return (False, need_msg(self.env._("Re-Verification Findings")))
        if not self.rework_verified_by:
            return (False, need_msg(self.env._("Re-Verified By")))
        if not self.rework_verify_date:
            return (False, need_msg(self.env._("Re-Verification Date")))
        if not self.rework_verdict:
            return (False, need_msg(self.env._("Re-Verification Verdict")))
        # The verifier is whoever finished the job (recorded at finish
        # time); no manager or independence rule applies anymore.
        if self.rework_verdict == "conditional":
            row = self._close_checklist_concession_row()
            if not row[0]:
                return row
        elif self.rework_verdict != "pass":
            return (
                False,
                self.env._(
                    "Re-verification did not pass: record a new "
                    "decision for %(ncr)s.",
                    ncr=self.name,
                ),
            )
        # Mirror of the close-gate invariant (qc-deep-10 N1): a failed
        # done job of the current round keeps the row blocked even when
        # the NCR verdict reads pass.
        if self._current_round_failed_job():
            return (
                False,
                self.env._(
                    "Re-verification did not pass: record a new "
                    "decision for %(ncr)s.",
                    ncr=self.name,
                ),
            )
        for line in self.line_ids:
            round_jobs = self._current_round_open_jobs(line)
            if round_jobs:
                return (
                    False,
                    self.env._(
                        "Finish the repair jobs of round %(round)d "
                        "first: %(jobs)s.",
                        round=self.rework_round,
                        jobs=", ".join(round_jobs.mapped("name")),
                    ),
                )
        # A repair decision never closes the NCR by itself (gate and
        # button agree): the verdict is the round's note, the
        # disposition always comes from a new decision. The row names
        # the button so message + button stay together.
        return (
            False,
            self.env._(
                "Record a new decision for %(ncr)s first "
                "(Record New Decision), then close.",
                ncr=self.name,
            ),
        )

    def _close_checklist_html(self):
        """Render the close checklist as read-only HTML.

        Rows follow the closed gate (:meth:`_check_state_requirements`
        with ``target="closed"``, plus :meth:`action_close`): decision
        recorded; decision transfer done (or receipt-return coverage,
        the same branch the gate takes); scrap done; rework
        verification; concession where the gate requires it; children
        closed with quantities reconciled. Stock-free NCRs skip every
        stock check at closing, so they get a standing row instead of
        a transfer/scrap row.

        :return: ``<ul>`` rows with a ``Ready to Close`` line when
            every row is done.
        """
        self.ensure_one()
        rows = []
        if not self.decision:
            rows.append(
                (
                    False,
                    self.env._(
                        "Before %(target)s, fill in: %(label)s.",
                        target=self._state_label("closed"),
                        label=self.env._("Decision Result"),
                    ),
                )
            )
            # Nothing else applies without a decision.
        else:
            rows.append((True, self.env._("Decision Result")))
            if self.decision == "split":
                rows.append(
                    self._close_checklist_row(
                        self._check_close_split, self.env._("Child NCRs")
                    )
                )
            elif not self.track_stock:
                # No stock gate below: stock-free follow-ups skip every
                # stock check at closing (closed gate), so the
                # checklist states that instead of a transfer/scrap
                # row.
                rows.append(
                    (True, self.env._("No stock moves required (stock-free)."))
                )
                if self.decision == "rework":
                    rows.append(self._close_checklist_rework_row())
                    if self.rework_verdict == "conditional":
                        rows.append(
                            self._close_checklist_concession_row()
                        )
            else:
                if self.decision in (
                    "return_stock",
                    "vendor_return",
                ):
                    if self._is_receipt_return_flow():
                        transfer_label = self.env._("Vendor Return Documents")
                    else:
                        transfer_label = self.env._("Decision Transfer")
                    rows.append(
                        self._close_checklist_row(
                            self._check_close_execution, transfer_label
                        )
                    )
                elif self.decision == "scrap":
                    rows.append(
                        self._close_checklist_row(
                            self._check_close_scrap, self.env._("Scrap Order")
                        )
                    )
                # No transfer row for a repair decision: no execution
                # transfer belongs to it, the rework row below carries
                # the single guidance (record a new decision first).
                if self.decision == "return_stock":
                    rows.append(self._close_checklist_concession_row())
                elif self.decision == "rework":
                    rows.append(self._close_checklist_rework_row())
                    if self.rework_verdict == "conditional":
                        rows.append(
                            self._close_checklist_concession_row()
                        )
        rows.append(self._close_checklist_impact_row())
        items = "".join(
            "<li>%s %s</li>" % ("✓" if done else "✗", escape(text))
            for done, text in rows
        )
        result = "<ul>%s</ul>" % items
        if all(done for done, _text in rows):
            result += "<p><strong>%s</strong></p>" % escape(
                self.env._("Ready to Close")
            )
        return result

    def _mirror_rework_verification(self, finished_job):
        """Mirror the round's job verifications onto this NCR.

        Called with the ``ncr_finish`` context right after a job
        finishes: the findings join the NCR verification text, the
        verifier and date follow the finisher, and the NCR verdict
        follows the rule — fail if any finished job of the round
        failed, pass once no round job is open anymore, empty while
        work is still in progress.

        :param finished_job: the job that just finished.
        :return: None (writes the mirror fields).
        :raises UserError: when the job is not done, or the caller is
            neither its operator nor a manager.
        """
        self.ensure_one()
        if finished_job.state != "done":
            raise UserError(
                self.env._(
                    "Only a finished job can mirror its verification "
                    "on %(ncr)s.",
                    ncr=self.name,
                )
            )
        if not (
            self.env.user._is_ncr_manager_or_admin()
            or finished_job.operator_id == self.env.user
        ):
            raise UserError(
                self.env._(
                    "Only the technician or a manager can finish %(job)s.",
                    job=finished_job.name,
                )
            )
        round_jobs = self.rework_job_ids.filtered(
            lambda job: job.round == self.rework_round
        )
        done = round_jobs.filtered(
            lambda job: job.state == "done" and job.verify_verdict
        )
        open_jobs = round_jobs.filtered(
            lambda job: job.state in ("open", "in_progress")
        )
        cancelled_jobs = round_jobs.filtered(
            lambda job: job.state == "cancelled"
        )
        notes = [
            "%s: %s" % (job.name, job.verify_note)
            for job in done
            if not self._is_empty_text(job.verify_note)
        ]
        if any(job.verify_verdict == "fail" for job in done):
            verdict = "fail"
        elif done and not open_jobs and not cancelled_jobs:
            # A cancelled job never verified its batch: its units must
            # not ride a pass verdict back to stock unseen.
            verdict = "pass"
        else:
            verdict = False
        self.write(
            {
                "rework_verification": "\n".join(notes) or False,
                "rework_verified_by": self.env.user.id,
                "rework_verify_date": fields.Date.context_today(self),
                "rework_verdict": verdict,
            }
        )

    @api.depends("picking_id", "receipt_picking_id", "decision")
    def _compute_x_receipt_returns(self):
        """List the receipt's returns for a receipt-based vendor return.

        The warehouse completes the return on the effective receipt;
        these are the documents the closing verifies, so the
        traceability tab shows them as links.

        :return: None (writes the computed field).
        """
        for rec in self:
            receipt = rec._effective_return_receipt() if rec.id else False
            if not receipt or rec.decision != "vendor_return":
                rec.x_receipt_return_ids = False
                rec.x_receipt_return_id = False
                continue
            returns = receipt.sudo().return_ids.filtered(
                lambda picking: picking.state != "cancel"
            )
            rec.x_receipt_return_ids = returns
            rec.x_receipt_return_id = returns[:1]

    @api.depends("rework_job_ids")
    def _compute_x_rework_job_ids(self):
        """Expose the repair jobs read-only for the traceability tab.

        :return: None (writes the computed field).
        """
        for rec in self:
            rec.x_rework_job_ids = rec.rework_job_ids

    @api.depends("child_ids")
    def _compute_x_child_ncr_ids(self):
        """Expose the child NCRs read-only for the traceability tab.

        :return: None (writes the computed field).
        """
        for rec in self:
            rec.x_child_ncr_ids = rec.child_ids

    @api.depends("line_ids")
    def _compute_x_batch_count(self):
        """Count the batches so the fallback table stays hidden when one
        row is enough.

        :return: None (writes the computed field).
        """
        for rec in self:
            rec.x_batch_count = len(rec.line_ids)

    @api.depends(
        "line_ids.product_id",
        "line_ids.product_id.default_code",
        "line_ids.product_uom_qty",
        "line_ids.uom_id",
        "line_ids.lot_id",
        "line_ids.origin_location_id",
    )
    def _compute_x_batch_summary(self):
        """One text line per batch (product, quantity, lot, shelf).

        Data only (codes, numbers, lot names), so nothing here needs a
        translation.

        :return: None (writes the computed field).
        """
        for rec in self:
            parts = []
            for line in rec.line_ids:
                label = (
                    line.product_id.default_code
                    or line.product_id.display_name
                )
                text = "%s x %g %s" % (
                    label,
                    line.product_uom_qty,
                    line.uom_id.name or "",
                )
                if line.lot_id:
                    text += " (%s)" % line.lot_id.name
                if line.origin_location_id:
                    text += " - %s" % line.origin_location_id.display_name
                parts.append(text.strip())
            rec.x_batch_summary = "\n".join(parts) or False

    @api.depends(
        "line_ids.segregate_move_id",
        "line_ids.closing_move_id",
        "line_ids.scrap_id",
    )
    def _compute_x_document_links(self):
        """Expose each document type as a direct link for a single batch.

        With one batch the tab shows plain links (the usual case, since
        an NCR holds one product). With several batches the handful of
        documents is no longer one per type, so the caller hides these
        links and the compact per-batch table takes over.

        :return: None (writes the computed fields).
        """
        for rec in self:
            single = len(rec.line_ids) == 1
            line = rec.line_ids[:1]
            rec.x_segregation_move_id = (
                line.segregate_move_id if single else False
            )
            rec.x_decision_move_id = (
                line.closing_move_id if single else False
            )
            rec.x_scrap_order_id = line.scrap_id if single else False

    @api.depends("picking_id", "receipt_picking_id")
    def _compute_x_purchase_order(self):
        """Reach the receipt's purchase order, when there is one.

        :return: None (writes the computed field).
        """
        for rec in self:
            receipt = rec._effective_return_receipt() if rec.id else False
            if not receipt or not self.env.user.has_group(
                "purchase.group_purchase_user"
            ):
                # Reading a purchase order needs purchase rights; a
                # reporter without them must still open the NCR.
                rec.x_purchase_order_id = False
                continue
            orders = (
                receipt.sudo().move_ids.purchase_line_id.order_id
            )
            rec.x_purchase_order_id = orders[:1]

    @api.model
    def _derive_source_location_id(self, warehouse, line_cmds):
        """Derive the header source location from the batch lines.

        First batch line's origin wins; with no lines yet it falls back
        to the warehouse stock location (same default the standalone
        wizard uses). The header is only the transfer header default and
        the legacy fallback — every move carries its own line origin.

        :param warehouse: ``stock.warehouse`` record (single).
        :param line_cmds: ``line_ids`` x2many commands (may be empty).
        :return: location id (or False when nothing resolves).
        """
        for cmd in line_cmds or []:
            if cmd[0] in (0, 1) and isinstance(cmd[2], dict):
                origin = cmd[2].get("origin_location_id")
                if origin:
                    return origin
        if warehouse and warehouse.exists() and warehouse.lot_stock_id:
            return warehouse.lot_stock_id.id
        return False

    def _sync_source_location(self):
        """Re-derive the header source location from the current lines.

        Called after batch line changes in draft (plain context only;
        button, split, removed-part, and trusted migration flows set the
        header explicitly and skip this. Closed phases never reach here:
        lines are immutable outside draft.

        :return: None.
        """
        if is_trusted_migration(self.env):
            return
        if any(
            self.env.context.get(flag)
            for flag in (
                "ncr_split",
                "ncr_part",
                "ncr_from_button",
            )
        ):
            return
        for rec in self:
            if rec.state != "draft":
                continue
            origins = rec.line_ids.mapped("origin_location_id")
            if origins:
                target = origins[:1].id
            elif (
                rec.warehouse_id
                and rec.warehouse_id.exists()
                and rec.warehouse_id.lot_stock_id
            ):
                target = rec.warehouse_id.lot_stock_id.id
            else:
                continue
            if rec.source_location_id.id != target:
                rec.with_context(ncr_sync_source=True).write(
                    {"source_location_id": target}
                )

    @staticmethod
    def _create_val_is_set(value):
        """Check whether a create value actually sets its field.

        Blank forms submit falsy defaults (``False`` booleans,
        ``[(6, 0, [])]`` empty x2many commands); only a real value
        counts as touching the field, so an untouched draft create
        never trips the phase guards below.

        :param value: single create-dict value.
        :return: True when the value carries content.
        """
        if value is False or value is None:
            return False
        if isinstance(value, str):
            return bool(value.strip())
        if isinstance(value, (int, float)):
            return bool(value)
        if isinstance(value, models.Model):
            return bool(value)
        if isinstance(value, (list, tuple)):
            for cmd in value:
                if not isinstance(cmd, (list, tuple)) or not cmd:
                    continue
                op = cmd[0]
                if op == 6:
                    if len(cmd) > 2 and cmd[2]:
                        return True
                elif op in (0, 1, 4):
                    if len(cmd) > 2:
                        if isinstance(cmd[2], dict):
                            if cmd[2]:
                                return True
                        elif cmd[2]:
                            return True
                    else:
                        return True
            return False
        return bool(value)

    @api.model
    def _check_create_lines_single_product(self, line_cmds):
        """Reject multi-product batches before the sequence is consumed.

        The line-level guard would catch the mix as well, but only
        after the NCR number is already consumed (``next_by_code`` is
        non-transactional). Checking the ``(0, 0, {...})`` commands
        first keeps failed attempts from burning numbers.

        :param line_cmds: ``line_ids`` x2many commands (may be empty).
        :raises UserError: when the commands carry two products.
        """
        products = set()
        for cmd in line_cmds or []:
            if (
                cmd[0] == 0
                and isinstance(cmd[2], dict)
                and cmd[2].get("product_id")
            ):
                products.add(cmd[2]["product_id"])
        if len(products) > 1:
            names = (
                self.env["product.product"]
                .browse(sorted(products))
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

    # -- Create / sequence ----------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        """Assign the NCR sequence on creation; new records start as draft.

        The state machine lives in :meth:`write`; direct creation with a
        non-draft state is only allowed for the trusted migration
        (superuser or system admin plus the ``ncr_migration`` flag) and
        for split children (manager split wizard), which rebuild history
        without stock moves.

        :param vals_list: list of value dicts.
        :raises UserError: when a non-draft state is set without a
            trusted path, or when no batch line is given.
        :return: created recordset.
        """
        trusted_migration = is_trusted_migration(self.env)
        for vals in vals_list:
            if not trusted_migration and not (
                self.env.context.get("ncr_split")
                and self.env.user._is_ncr_manager_or_admin()
            ):
                # The plan is assigned automatically after the batches
                # settle (see _sync_plan); a picked plan in the call is
                # dropped, so no NCR can open with a hand-picked plan.
                vals.pop("plan_id", None)
                vals.pop("plan_version", None)
            if not trusted_migration:
                # The decision transfer is created at the decision step;
                # a preseeded link would skip its creation entirely.
                vals.pop("return_picking_id", None)
                # Segregation is stamped by the submit move, never by
                # hand (split children carry it under split context
                # from a manager-driven split only).
                if not (
                    self.env.context.get("ncr_split")
                    and self.env.user._is_ncr_manager_or_admin()
                ):
                    vals.pop("segregated", None)
            if not trusted_migration:
                self._check_create_lines_single_product(
                    vals.get("line_ids")
                )
                if not self._create_val_is_set(vals.get("line_ids")):
                    raise UserError(
                        self.env._(
                            "Add at least one batch line under Affected "
                            "Products before saving."
                        )
                    )
            company = self.env["res.company"].browse(
                vals.get("company_id") or 0
            )
            if not company.exists():
                company = self.env.company
                vals["company_id"] = company.id
            if not vals.get("warehouse_id"):
                warehouse = self._default_warehouse_for_company(company)
                if not warehouse.exists():
                    raise UserError(
                        self.env._(
                            "No warehouse found for company %(company)s; "
                            "create one before opening an NCR.",
                            company=company.display_name,
                        )
                    )
                vals["warehouse_id"] = warehouse.id
            else:
                warehouse = self.env["stock.warehouse"].browse(
                    vals.get("warehouse_id")
                )
            if warehouse.exists() and warehouse.company_id != company:
                raise UserError(
                    self.env._(
                        "Warehouse %(wh)s does not belong to company "
                        "%(company)s.",
                        wh=warehouse.display_name,
                        company=company.display_name,
                    )
                )
            if warehouse.exists():
                # The NCR location is system-resolved, never user
                # choice: a preseeded value must be the resolved one.
                resolved_location = resolve_ncr_location(
                    self.env, warehouse
                )
                if vals.get("ncr_location_id") != resolved_location.id:
                    vals["ncr_location_id"] = resolved_location.id
            if not vals.get("ncr_location_id"):
                # The NCR location is system-resolved (never typed by the
                # user and no longer shown on the form), so a missing value
                # here means warehouse setup trouble, not user input: say
                # exactly that instead of a generic database error.
                raise UserError(
                    self.env._(
                        "The NCR location could not be resolved for this "
                        "warehouse; ask your administrator to check the "
                        "warehouse locations.",
                    )
                )
            if vals.get("name", self.env._("New")) == self.env._("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    self._ncr_sequence_code(vals)
                ) or self.env._("New")
            migration = trusted_migration
            split_child = (
                self.env.context.get("ncr_split") and vals.get("parent_id")
            )
            if split_child:
                split_parent = self.env["matiamobility.ncr"].browse(
                    vals.get("parent_id")
                )
                if (
                    not split_parent.exists()
                    or split_parent.state not in ("submitted", "decided")
                    or split_parent.parent_id
                    or not self.env.user._is_ncr_manager_or_admin()
                    or not (
                        split_parent.decision == "split"
                        or self.env.context.get("ncr_split_wizard")
                    )
                ):
                    split_child = False
                elif vals.get("state") not in (None, "submitted"):
                    raise UserError(
                        self.env._(
                            "Split children are born submitted; the "
                            "state cannot be preseeded."
                        )
                    )
            if self.env.context.get("ncr_part") and not migration:
                # Removed-part follow-ups are stock-free by design
                # (the finish gate rejects tracked children): a
                # tracked create under this context is rejected
                # outright instead of opening a child finish cannot
                # accept.
                if vals.get("track_stock") is not False:
                    raise UserError(
                        self.env._(
                            "Stock-free NCRs can only be created from "
                            "a removed part."
                        )
                    )
                # The removed-part follow-up is bound to its line: a
                # forged context must still prove the lineage.
                lineage_msg = self.env._(
                    "Stock-free NCRs can only be created from a removed part."
                )
                line_id = self.env.context.get("ncr_part_line_id")
                lineage = (
                    self.env["matiamobility.ncr.rework.line"].browse(line_id)
                    if line_id
                    else self.env["matiamobility.ncr.rework.line"].browse()
                )
                if not lineage.exists() or lineage.removed_mode != "ncr":
                    raise UserError(lineage_msg)
                if vals.get("parent_id") != lineage.job_id.ncr_id.id:
                    raise UserError(lineage_msg)
                if (
                    lineage.job_id.ncr_id.company_id
                    and lineage.job_id.ncr_id.company_id.id != company.id
                ):
                    raise UserError(
                        self.env._(
                            "The removed-part NCR must stay in the company "
                            "of %(ncr)s.",
                            ncr=lineage.job_id.ncr_id.name,
                        )
                    )
                # Content and uniqueness: the removed part of this
                # line, on its still-open job, exactly once. Stock-free
                # follow-ups must match the removed part exactly;
                # tracked follow-ups must at least carry that product.
                # The lineage stamp is written by direct UPDATE in the
                # create post-hook, so drop any cached read first.
                lineage.invalidate_recordset(["child_ncr_id"])
                if (
                    lineage.job_id.state not in ("open", "in_progress")
                    or not lineage.product_uom_qty
                    or lineage.child_ncr_id
                ):
                    raise UserError(lineage_msg)
                line_commands = vals.get("line_ids") or []
                if not lineage.removed_product_id or len(line_commands) != 1:
                    raise UserError(lineage_msg)
                command = line_commands[0]
                payload = (
                    command[2]
                    if len(command) > 2 and isinstance(command[2], dict)
                    else {}
                )
                if payload.get("product_id") != lineage.removed_product_id.id:
                    raise UserError(lineage_msg)
                if vals.get("track_stock") is False:
                    expected = {
                        "uom_id": lineage.removed_uom_id.id or False,
                        "lot_id": lineage.removed_lot_id.id or False,
                    }
                    if any(
                        payload.get(field) != value
                        for field, value in expected.items()
                    ):
                        raise UserError(lineage_msg)
                    if lineage.removed_uom_id.compare(
                        payload.get("product_uom_qty") or 0.0,
                        lineage.removed_product_uom_qty,
                    ) != 0:
                        raise UserError(lineage_msg)
            elif (
                vals.get("track_stock") is False
                and not migration
                and not split_child
            ):
                raise UserError(
                    self.env._(
                        "Stock-free NCRs can only be created from a removed part."
                    )
                )
            if vals.get("state", "draft") != "draft" and not (
                migration or split_child
            ):
                raise UserError(
                    self.env._("New NCRs always start as draft; use the buttons.")
                )
            if not (
                migration or split_child or self.env.context.get("ncr_part")
            ):
                if vals.get("parent_id"):
                    raise UserError(
                        self.env._(
                            "Child NCRs can only be created by splitting "
                            "their parent."
                        )
                    )
                if self.env.context.get("ncr_from_button"):
                    # The button flow links the source document, so the
                    # link must belong to the NCR company; otherwise a
                    # forged context could attach a foreign transfer or
                    # order to this NCR.
                    if vals.get("picking_id"):
                        picking = self.env["stock.picking"].browse(
                            vals["picking_id"]
                        )
                        if (
                            picking.exists()
                            and picking.company_id
                            and picking.company_id.id != company.id
                        ):
                            raise UserError(
                                self.env._(
                                    "The source transfer belongs to another "
                                    "company."
                                )
                            )
                    if vals.get("production_id"):
                        production = self.env["mrp.production"].browse(
                            vals["production_id"]
                        )
                        if (
                            production.exists()
                            and production.company_id
                            and production.company_id.id != company.id
                        ):
                            raise UserError(
                                self.env._(
                                    "The source manufacturing order belongs "
                                    "to another company."
                                )
                            )
                if not any(
                    self.env.context.get(flag)
                    for flag in ("ncr_part", "ncr_from_button")
                ):
                    # Manual NCR: the source (transfer/MO) is the origin
                    # of the segregated stock move, so a hand-picked link
                    # risks attaching the NCR to the wrong document.
                    # Only the wizard opened from a transfer, MO, or check
                    # button may set a linked source; the form keeps the
                    # field read-only for the same reason.
                    if vals.get("source_type", "standalone") != "standalone":
                        raise UserError(
                            self.env._(
                                "The source is set automatically when the "
                                "NCR is opened from a transfer or "
                                "manufacturing order; it cannot be set or "
                                "changed by hand."
                            )
                        )
                    if vals.get("picking_id") or vals.get("production_id"):
                        raise UserError(
                            self.env._(
                                "The source is set automatically when the "
                                "NCR is opened from a transfer or "
                                "manufacturing order; it cannot be set or "
                                "changed by hand."
                            )
                        )
                    # The header location is derived, never chosen: first
                    # batch line's origin, warehouse stock when empty.
                    vals["source_location_id"] = self._derive_source_location_id(
                        warehouse, vals.get("line_ids")
                    )
                    if not vals.get("source_location_id"):
                        # Same rule as the NCR location above: name the exact
                        # problem (no batch line to derive from and no
                        # warehouse stock fallback) instead of a generic
                        # database error.
                        raise UserError(
                            self.env._(
                                "The source location could not be derived: "
                                "add a batch line with a source location "
                                "first, or ask your administrator to check "
                                "the stock location of warehouse "
                                "%(warehouse)s.",
                                warehouse=warehouse.display_name
                                if warehouse.exists()
                                else company.display_name,
                            )
                        )
                if (
                    vals.get("vendor_id")
                    and "supplier_related" in vals
                    and vals["supplier_related"] != "yes"
                ):
                    raise UserError(
                        self.env._(
                            "The vendor can only be set for supplier-related "
                            "faults; choose Yes for Supplier Related first."
                        )
                    )
            # Presence alone is not a touch: blank forms submit
            # falsy defaults (blank selections, empty x2many
            # commands). Only a real value trips the phase guard,
            # so an untouched draft create always passes. Applies to
            # removed-part follow-ups too (no preseeded decision).
            if not (migration or split_child):
                late = {
                    field
                    for field in (
                        self._PHASE2_FIELDS
                        | self._IMPACT_FIELDS
                        | self._PHASE3_FIELDS
                        | self._STAMP_FIELDS
                    )
                    if field in vals
                    and self._create_val_is_set(vals[field])
                }
                if late:
                    raise UserError(
                        self.env._(
                            "Description is still open: containment, "
                            "impact, and evaluation can only be recorded "
                            "after submitting."
                        )
                    )
        records = super().create(vals_list)
        if self.env.context.get("ncr_part"):
            # Bind the lineage line to its one follow-up (also blocks
            # repeat creates for the same line: the guard above sees
            # child_ncr_id set from the second attempt on).
            lineage = self.env["matiamobility.ncr.rework.line"].browse(
                self.env.context.get("ncr_part_line_id")
            )
            lineage.invalidate_recordset(["child_ncr_id"])
            if lineage.exists() and not lineage.child_ncr_id and records:
                # Direct update: the stamp must land in the same
                # transaction regardless of env/cache boundaries. The
                # IS NULL guard plus rowcount make concurrent stamps
                # fail closed: the loser rolls back its duplicate
                # follow-up instead of silently overwriting the link.
                self.env.cr.execute(
                    "UPDATE matiamobility_ncr_rework_line "
                    "SET child_ncr_id = %s "
                    "WHERE id = %s AND child_ncr_id IS NULL",
                    (records[:1].id, lineage.id),
                )
                if not self.env.cr.rowcount:
                    raise UserError(
                        self.env._(
                            "The removed part already has a follow-up "
                            "NCR; record the decision again."
                        )
                    )
        if not trusted_migration and not self.env.context.get("ncr_split"):
            for record in records:
                record._sync_plan()
        return records

    def copy(self, default=None):
        """Block duplication of quality records.

        Cloning would copy the number, the state, and stock-move links into
        a stockless ghost record.

        :param default: unused.
        :raises UserError: always.
        """
        raise UserError(
            self.env._("NCRs cannot be duplicated; open a new one instead.")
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
                self.env._("Only draft or cancelled NCRs can be deleted.")
            )
        if any(rec.state == "draft" and rec.segregated for rec in self):
            raise UserError(
                self.env._("Cancel the draft first so the quantity moves back.")
            )

    # -- Phased locks (no return) -------------------------------------------------
    # Description locks at submit; containment locks at decision;
    # evaluation/decision lock at closing — except the rework verification
    # trio, which the closer fills while the record is decided. Closed and
    # cancelled records are fully immutable (archive flag excepted).
    # Every rule below applies to managers too; only the trusted migration
    # token (superuser or system admin plus ``ncr_migration``) bypasses them.
    _PHASE1_FIELDS = frozenset(
        {
            "requirement_category_ids",
            "plan_id",
            "plan_version",
            "defect_description",
            "corrective_proposal",
            "corrective_proposal_preset",
            "line_ids",
            "severity",
            "detected_at_location",
            "report_date",
            "reporter_id",
            "company_id",
            "warehouse_id",
            "source_location_id",
            "ncr_location_id",
            "source_type",
            "picking_id",
            "receipt_picking_id",
            "production_id",
            "qc_check_id",
            "vendor_id",
            "supplier_related",
            "segregated",
            "track_stock",
        }
    )
    _PHASE2_FIELDS = frozenset(
        {
            "containment_actions",
            "containment_actions_note",
        }
    )
    # The Impact tab is completed after the decision, so it owns its
    # own phase set: editable while submitted and decided, locked with
    # everything else once closed. Containment above stays
    # decision-locked (the Segregate phase).
    _IMPACT_FIELDS = frozenset(
        {
            "risk_assessment",
            "notify_channel",
            "distributed_affected",
            "distributed_impact",
            "customer_notification_required",
            "customer_notify_date",
            "advisory_required",
            "advisory_ref",
            "advisory_no_reason",
            "supplier_notified",
            "supplier_notify_date",
            "external_party_note",
            "capa_required",
            "capa_ref",
        }
    )
    _PHASE3_FIELDS = frozenset(
        {
            "decision",
            "decision_note",
            "return_type",
            "rework_instructions",
            "rework_adverse_effect",
            "rework_round",
        }
    )
    # The description fields a manager may still correct while the
    # record is open (submitted or decided): a wrong supplier answer,
    # its vendor, the severity, or the source transfer forgotten when a
    # manual NCR was opened (the vendor return reads it when it is a
    # done incoming receipt). Nothing else in the description follows.
    _MANAGER_FIX_FIELDS = frozenset(
        {"severity", "supplier_related", "vendor_id", "picking_id"}
    )
    # Mirrored from the jobs at finish time (plus the legacy verify
    # wizard); locked once closed.
    _VERIFY_FIELDS = frozenset(
        {
            "rework_verification",
            "rework_verified_by",
            "rework_verify_date",
            "rework_verdict",
        }
    )
    # Status stamps: set only by their own button, never by hand.
    _SUBMIT_STAMP = frozenset({"submitted_by", "submit_date"})
    _DECIDE_STAMP = frozenset({"decider_id", "decide_date"})
    _CLOSE_STAMP = frozenset({"closed_by", "close_date"})
    _STAMP_FIELDS = _SUBMIT_STAMP | _DECIDE_STAMP | _CLOSE_STAMP

    # -- Transition guard ---------------------------------------------------------
    _TRANSITIONS = {
        "draft": ("submitted", "cancelled"),
        "submitted": ("decided", "cancelled", "draft"),
        "decided": ("closed",),
        "closed": (),
        "cancelled": (),
    }
    _BUTTON_FOR = {
        "submitted": "submit",
        "decided": "decide",
        "closed": "close",
        "cancelled": "cancel",
        "draft": "back_to_draft",
    }

    # -- Re-decision (new decision on a decided rework NCR) --------------------
    # A decided repair NCR receives a new decision after every repair
    # round: scrap, return to stock, vendor return, or another repair
    # round. The NCR stays decided; the decision, its rationale, and the stamps move
    # while history (consumed parts, labor, finished jobs, old stamps in
    # chatter) stays. Split is not a re-decision target (children already
    # carry their own decisions). All writes below run under the
    # ``ncr_redecide`` context and are re-verified in :meth:`write`, so a
    # forged context with invalid content is rejected the same way.
    _REDECIDE_TARGETS = (
        "return_stock",
        "scrap",
        "vendor_return",
        "rework",
        "split",
    )
    # Fields the re-decision flow may write on a decided rework NCR
    # (manager only; stamps are verified against the actor in write()).
    _REDECIDE_WRITABLE = frozenset(
        {
            "decision",
            "decision_note",
            "return_type",
            "rework_instructions",
            "rework_adverse_effect",
            "vendor_id",
            "supplier_related",
            "receipt_picking_id",
            "decider_id",
            "decide_date",
        }
    )

    def _is_redecide_write(self, vals):
        """Whether this write is the re-decision on rework.

        Narrow carve-out for the re-decision flow only: decided state,
        current decision repair, manager-or-admin caller, explicit
        re-decision
        context, and nothing outside the re-decision field set. Content
        itself is verified by :meth:`_check_redecide_requirements` in
        :meth:`write`, so a forged context cannot smuggle other fields
        or skip the gates.

        :param vals: values being written.
        :return: True when the re-decision carve-out applies.
        """
        return (
            self.env.context.get("ncr_redecide")
            and "decision" in vals
            and self.state == "decided"
            and self.decision == "rework"
            and self.env.user._is_ncr_manager_or_admin()
            and set(vals) <= self._REDECIDE_WRITABLE
        )

    def _state_label(self, state_key):
        """Return the translated selection label for a state key.

        :param state_key: state selection key (e.g. ``'draft'``).
        :return: translated human-readable label for ``state_key``.
        """
        labels = dict(self._fields["state"]._description_selection(self.env))
        return labels.get(state_key, state_key)

    def _check_phase_lock(self, vals, target):
        """Block edits to already-approved phases (managers included).

        :param vals: values being written.
        :param target: destination state key, or None for a plain edit.
        :raises UserError: when a locked phase (or a not-yet-open phase,
            or a hand-set status stamp) is touched.
        """
        self.ensure_one()
        changed = set(vals)
        if self._STAMP_FIELDS & changed:
            allowed = {
                "submitted": self._SUBMIT_STAMP,
                "decided": self._DECIDE_STAMP,
                "closed": self._CLOSE_STAMP,
            }.get(target, frozenset())
            if self._is_redecide_write(vals):
                # The re-decision restamps the decision itself (actor and
                # date are verified against the caller in write()).
                allowed = allowed | self._DECIDE_STAMP
            if (
                target == "draft"
                and self.state == "submitted"
                and set(vals) <= {"state", "submitted_by", "submit_date"}
                and vals.get("state") == "draft"
                and not vals.get("submitted_by")
                and not vals.get("submit_date")
                and self.env.context.get("ncr_button") == "back_to_draft"
                and self.env.user._is_ncr_manager_or_admin()
            ):
                # Back-to-draft clears the submit stamps so the draft
                # starts unstamped; content stays for correction.
                allowed = allowed | self._SUBMIT_STAMP
            if not (set(vals) & self._STAMP_FIELDS) <= allowed:
                raise UserError(
                    self.env._(
                        "Status stamps of %(ncr)s are set by the buttons, "
                        "not by hand.",
                        ncr=self.name,
                    )
                )
        # Rework-round reset runs on a decided rework NCR via its own
        # button; it touches phase-3 fields by design, so the exact reset
        # shape is exempt from the decided lock below (the same exact
        # check in write() still verifies manager and state). Any other
        # shape under this context is rejected here: verification fields
        # are outside the phase sets, so a keyless partial would
        # otherwise slip past the locks below.
        if self.env.context.get("ncr_rework_round") and self.state == "decided":
            reset_fields = {
                "rework_round",
                "rework_verification",
                "rework_verified_by",
                "rework_verify_date",
                "rework_verdict",
            }
            if changed == reset_fields and vals.get("rework_round") == (
                self.rework_round + 1
            ):
                return
            raise UserError(
                self.env._(
                    "Repair rounds can only be started by the repair "
                    "round button."
                )
            )
        # Receipt-based vendor returns move stock back to source at
        # decision time (decision execution); the flag follows the
        # stock, so it is exempt the same way.
        if (
            self.env.context.get("ncr_execution")
            and self.state == "decided"
            and changed <= {"segregated"}
        ):
            return
        if self.state == "draft":
            if changed & (
                self._PHASE2_FIELDS | self._IMPACT_FIELDS | self._PHASE3_FIELDS
            ):
                raise UserError(
                    self.env._(
                        "Description is still open: containment, impact, "
                        "and evaluation can only be recorded after "
                        "submitting."
                    )
                )
        elif self.state == "submitted":
            phase1_changed = changed & self._PHASE1_FIELDS
            if (
                self.env.context.get("ncr_split")
                and target == "decided"
                and self.env.user._is_ncr_manager_or_admin()
            ):
                # The split wizard heals a vendorless parent in the same
                # transaction (vendor asked in the wizard, saved with the
                # split); only these two fields open, everything else in
                # phase 1 stays locked.
                phase1_changed -= {"vendor_id", "supplier_related"}
            if phase1_changed <= {
                "vendor_id",
                "supplier_related",
                "severity",
                "picking_id",
                "receipt_picking_id",
            } and (
                not phase1_changed
                or (
                    target is None
                    and self.env.user._is_ncr_manager_or_admin()
                )
            ):
                # Narrow manager correction: a reporter may submit with the
                # supplier question, the severity, or the receipt link
                # wrong; the manager fixes only those fields on the
                # submitted record (plain edit, no transition).
                # Anything beyond them stays locked; vendor consistency is
                # still enforced by _check_supplier_vendor on every write.
                phase1_changed -= {
                    "vendor_id",
                    "supplier_related",
                    "severity",
                    "picking_id",
                    "receipt_picking_id",
                }
            if phase1_changed:
                raise UserError(
                    self.env._(
                        "Description of %(ncr)s is locked after submitting; "
                        "it cannot change. Open a new NCR if a correction "
                        "is needed.",
                        ncr=self.name,
                    )
                )
        elif self.state == "decided":
            if self._is_redecide_write(vals):
                # The re-decision flow owns these fields (manager,
                # decided rework NCR, explicit context). Content is
                # verified by _check_redecide_requirements in write().
                return
            if (
                self.env.user._is_ncr_manager_or_admin()
                and changed <= self._MANAGER_FIX_FIELDS
            ):
                # A decided record is still open: the manager keeps
                # fixing the wrong supplier answer, the vendor, the
                # severity, or a forgotten source transfer exactly as on
                # a submitted record (the same narrow set). Closed and
                # cancelled records stay immutable in write(); vendor
                # consistency is still enforced by _check_supplier_vendor
                # on every write.
                return
            if (
                self.env.user._is_ncr_manager_or_admin()
                and changed <= self._IMPACT_FIELDS
            ):
                # The Impact tab is completed after the decision: the
                # manager answers the Yes/No questions, the risk
                # assessment, and the Yes-details while the record is
                # decided (submitted already allowed them). Closed and
                # cancelled records stay immutable in write().
                return
            if (
                self.env.context.get("ncr_concession")
                and self.env.user._is_ncr_manager_or_admin()
                and changed
                <= {
                    "decision_note",
                    "rework_verdict",
                }
            ):
                # The concession wizard records the rationale (the single
                # decision note) and the Conditional Pass together;
                # content is re-verified by _check_concession_write.
                return
            if (
                self.env.context.get("ncr_split")
                and self.env.user._is_ncr_manager_or_admin()
                and changed
                <= {"decision_note", "vendor_id", "supplier_related"}
            ):
                # The split wizard finalizes an already-decided split
                # parent: the children-list note, plus the vendor healing
                # for a vendor slice (the submitted parent locks its
                # description, so a vendorless parent heals here). State
                # stamps were written by the decision step and stay
                # untouched; the split confirm re-checks readiness.
                return
            if changed & self._PHASE1_FIELDS:
                raise UserError(
                    self.env._(
                        "Description of %(ncr)s is locked after submitting; "
                        "it cannot change. Open a new NCR if a correction "
                        "is needed.",
                        ncr=self.name,
                    )
                )
            if changed & self._PHASE2_FIELDS:
                raise UserError(
                    self.env._(
                        "Containment of %(ncr)s is locked after the decision; "
                        "it cannot change. Open a new NCR if a correction "
                        "is needed.",
                        ncr=self.name,
                    )
                )
            if changed & self._PHASE3_FIELDS:
                # The decided record is locked: the only decided-phase
                # PHASE3 writes are the legacy concession carve-out above
                # (rationale plus verdict together) and the re-decision
                # carve-out. Everything else waits for a new decision
                # or a new NCR.
                raise UserError(
                    self.env._(
                        "Decision of %(ncr)s is locked; it cannot change. "
                        "Open a new NCR if a correction is needed.",
                        ncr=self.name,
                    )
                )

    def _check_supplier_vendor(self, vals):
        """Keep the vendor consistent with the supplier answer.

        The vendor may only be set on supplier-related faults, the answer
        may not be switched to No while a vendor is set, and answering
        Yes without a vendor is rejected so a correction cannot leave a
        vendorless supplier fault behind. Runs on every write (draft and
        submitted alike); the phase lock decides separately who may touch
        description fields at all.

        :param vals: values being written.
        :raises UserError: on a vendor without a Yes answer, on switching
            to No while a vendor is set, or on answering Yes without a
            vendor.
        """
        self.ensure_one()
        if vals.get("vendor_id"):
            related = vals.get("supplier_related", self.supplier_related)
            if related != "yes":
                raise UserError(
                    self.env._(
                        "The vendor can only be set for supplier-related "
                        "faults; choose Yes for Supplier Related first."
                    )
                )
        if "supplier_related" in vals and vals["supplier_related"] != "yes":
            if vals.get("vendor_id", self.vendor_id.id):
                raise UserError(
                    self.env._(
                        "Clear the vendor before answering No for Supplier "
                        "Related."
                    )
                )
        if "supplier_related" in vals or "vendor_id" in vals:
            related = vals.get("supplier_related", self.supplier_related)
            vendor = vals.get("vendor_id", self.vendor_id.id)
            if related == "yes" and not vendor:
                raise UserError(
                    self.env._(
                        "Answering Yes for Supplier Related needs a vendor; "
                        "select the vendor in the same save."
                    )
                )

    def _check_finish_mirror(self, vals):
        """Re-validate finish mirror content (RPC fallback).

        The button path already validated, but a forged context with
        invalid content must fail the same way. The actor is re-checked
        here too: only the round technician or a manager may mirror,
        mirroring the finish gate.

        :param vals: mirror values being written.
        :raises UserError: on an invalid verdict, missing content, or
            a non-operator reporter.
        """
        self.ensure_one()
        if not self.env.user._is_ncr_manager_or_admin():
            operators = self.rework_job_ids.filtered(
                lambda job: job.round == self.rework_round
            ).mapped("operator_id")
            if self.env.user not in operators:
                raise UserError(
                    self.env._(
                        "Only the technician or a manager can finish %(job)s.",
                        job=self.name,
                    )
                )
        verdict = vals.get("rework_verdict", self.rework_verdict)
        if verdict and verdict not in ("pass", "fail"):
            raise UserError(
                self.env._("Invalid verification verdict on %(ncr)s.", ncr=self.name)
            )
        if verdict == "pass":
            # Same rule as the button mirror: a pass needs every
            # current-round job done, none failed, none cancelled.
            # A forged mirror context must not launder a cancelled or
            # failed round into a passing verdict.
            round_jobs = self.rework_job_ids.filtered(
                lambda job: job.round == self.rework_round
            )
            if (
                round_jobs.filtered(
                    lambda job: job.state in ("open", "in_progress")
                    or job.state == "cancelled"
                    or job.verify_verdict == "fail"
                )
            ):
                raise UserError(
                    self.env._(
                        "A pass verdict needs every repair job of the "
                        "current round finished without failure or "
                        "cancellation on %(ncr)s.",
                        ncr=self.name,
                    )
                )
        if verdict:
            verifier_id = vals.get("rework_verified_by")
            if isinstance(verifier_id, models.Model):
                verifier_id = verifier_id.id or False
            elif verifier_id is None:
                verifier = self.rework_verified_by
                verifier_id = verifier.id if verifier else False
            verify_date = vals.get(
                "rework_verify_date", self.rework_verify_date
            )
            forged_mirror = (
                "rework_verified_by" in vals
                and verifier_id != self.env.user.id
            ) or (
                "rework_verify_date" in vals
                and str(verify_date or "")[:10]
                != str(fields.Date.context_today(self))
            )
            if (
                forged_mirror
                or self._is_empty_text(
                    vals.get("rework_verification", self.rework_verification)
                )
                or not verifier_id
                or not verify_date
            ):
                raise UserError(
                    self.env._(
                        "Finish verification of %(ncr)s needs findings, "
                        "verifier, and date with the verdict.",
                        ncr=self.name,
                    )
                )

    def _check_concession_write(self, vals):
        """Re-validate concession-wizard content (RPC fallback).

        The button path already validated, but a forged context with
        invalid content must fail the same way. The single rationale is
        the decision note: the manager recording the concession authors
        it there, together with the Conditional Pass.

        :param vals: concession values being written.
        :raises UserError: on missing rights, wrong state, or missing
            concession content.
        """
        self.ensure_one()
        if not self.env.user._is_ncr_manager_or_admin():
            raise UserError(
                self.env._(
                    "Only the NCR Manager group can record the "
                    "concession on %(ncr)s.",
                    ncr=self.name,
                )
            )
        if self.state != "decided" or self.decision != "rework":
            raise UserError(
                self.env._(
                    "A concession needs a decided repair NCR "
                    "(current: %(state)s).",
                    state=self._state_label(self.state),
                )
            )
        if vals.get("rework_verdict") != "conditional":
            raise UserError(
                self.env._(
                    "A concession always records a Conditional Pass "
                    "on %(ncr)s.",
                    ncr=self.name,
                )
            )
        if self._is_empty_text(vals.get("decision_note")):
            raise UserError(
                self.env._(
                    "Before recording the concession, fill in: %(label)s.",
                    label=self.env._("Decision Justification"),
                )
            )
        # Wizard preconditions, re-verified for forged contexts: the
        # round must be finished (no open jobs) and already passing —
        # a concession downgrades a pass to Conditional Pass, it never
        # invents one for a failed or unfinished round.
        open_jobs = self.rework_job_ids.filtered(
            lambda job: job.state in ("open", "in_progress")
        )
        if open_jobs:
            raise UserError(
                self.env._(
                    "Finish or cancel the open repair jobs first: %(jobs)s.",
                    jobs=", ".join(open_jobs.mapped("name")),
                )
            )
        if self.rework_verdict != "pass":
            verdict_label = dict(
                self._fields["rework_verdict"]._description_selection(
                    self.env
                )
            ).get(self.rework_verdict, self.rework_verdict or "-")
            raise UserError(
                self.env._(
                    "A concession needs a passing verification first "
                    "(current: %(verdict)s).",
                    verdict=verdict_label,
                )
            )

    @api.constrains("plan_id", "line_ids")
    def _check_plan_template(self):
        """Keep the plan on the batch product's template.

        The auto-sync always writes a matching pair, so a mismatch
        means a forged write slipped past the sync (the hand-write
        guard above normally stops it first).

        :raises ValidationError: when the plan covers another template.
        """
        for rec in self:
            if not rec.plan_id or not rec.line_ids:
                continue
            templates = rec.line_ids.product_id.product_tmpl_id
            if (
                len(set(templates.ids)) != 1
                or templates.id != rec.plan_id.product_tmpl_id.id
            ):
                raise ValidationError(
                    self.env._(
                        "The inspection plan does not cover the NCR product."
                    )
                )

    def _check_transition_stamps(self, target, vals):
        """Verify status stamps are the actor's own (buttons only).

        Each button writes its own user and today's date together with
        the state; a hand-written state (e.g. a forged button context
        over RPC) can neither credit someone else nor backdate.

        :param target: destination state key.
        :param vals: values being written.
        :raises UserError: when a stamp names another user or another day.
        """
        self.ensure_one()
        stamp_user = {
            "submitted": "submitted_by",
            "decided": "decider_id",
            "closed": "closed_by",
        }[target]
        stamp_date = {
            "submitted": "submit_date",
            "decided": "decide_date",
            "closed": "close_date",
        }[target]
        if vals.get(stamp_user, self[stamp_user].id) != self.env.user.id:
            raise UserError(
                self.env._(
                    "Status %(target)s can only be set by its button on %(ncr)s.",
                    target=self._state_label(target),
                    ncr=self.name,
                )
            )
        today = fields.Date.context_today(self)
        if str(vals.get(stamp_date, self[stamp_date] or today)) != str(today):
            raise UserError(
                self.env._(
                    "Status %(target)s can only be set by its button on %(ncr)s.",
                    target=self._state_label(target),
                    ncr=self.name,
                )
            )

    def write(self, vals):
        """Enforce the phased flow, required fields, and group rights.

        Only the trusted migration token (superuser or system admin plus
        the ``ncr_migration`` flag) skips these guards; a bare context
        flag from RPC grants nothing. Every internal flow (buttons,
        split, removed-part follow-ups, source sync, execution stamps,
        rework rounds) is re-verified here by group, state, and content,
        so forging the context cannot skip a gate.

        :param vals: values to write.
        :raises UserError: on illegal transition, locked-phase edit,
            missing data, or insufficient rights.
        :return: True.
        """
        if "track_stock" in vals:
            # The flag is set at create and frozen after: migration may
            # create stock-free records, never flip the flag by hand.
            raise UserError(
                self.env._("Stock tracking cannot be changed by hand.")
            )
        if is_trusted_migration(self.env):
            return super().write(vals)
        if set(vals) & {"parent_id", "child_ids"}:
            # The context alone is forgeable over RPC: splitting also
            # requires a manager, an open phase, and a same-company
            # parent link.
            parent = self.env["matiamobility.ncr"].browse(
                vals.get("parent_id")
            )
            allowed = (
                self.env.context.get("ncr_split")
                and self.env.user._is_ncr_manager_or_admin()
                and all(
                    rec.state in ("submitted", "decided") for rec in self
                )
                and all(
                    not parent
                    or not parent.company_id
                    or parent.company_id in self.env.user.company_ids
                    for rec in self
                )
            )
            if not allowed:
                raise UserError(
                    self.env._(
                        "NCR links can only be created by splitting "
                        "their parent."
                    )
                )
        if "name" in vals:
            raise UserError(
                self.env._(
                    "NCR numbers are assigned automatically; "
                    "they cannot be changed by hand."
                )
            )
        if set(vals) & {"legacy_id", "legacy_html", "legacy_note_parsed"}:
            raise UserError(
                self.env._(
                    "Legacy migration fields cannot be changed by hand."
                )
            )
        if (
            self.env.su
            and self.env.context.get("ncr_segregate")
            and set(vals) == {"segregated"}
        ):
            # System segregate stamp: _segregate_stock already built
            # and verified the moves, so only the proof flag is
            # elevated. Sudo alone does not imply manager rights
            # (superuser carries no groups), hence this narrow
            # bypass; user input still uses the normal guards.
            return super().write(vals)
        if "ncr_location_id" in vals:
            # System-resolved like the plan: only the resolved value
            # for each record's warehouse may be written.
            for rec in self:
                resolved = resolve_ncr_location(
                    self.env, rec.warehouse_id
                )
                if vals.get("ncr_location_id") != resolved.id:
                    raise UserError(
                        self.env._(
                            "The NCR location is assigned automatically "
                            "and cannot be changed."
                        )
                    )
        if set(vals) & {"plan_id", "plan_version"}:
            if not self.env.context.get("ncr_sync_plan"):
                raise UserError(
                    self.env._(
                        "The inspection plan is assigned automatically "
                        "and cannot be changed."
                    )
                )
            # The context alone proves nothing: a sync write must
            # carry exactly what _sync_plan derives for the record.
            for rec in self:
                templates = rec.line_ids.product_id.product_tmpl_id
                if len(set(templates.ids)) != 1:
                    expected_plan, expected_version = False, 0
                else:
                    active = self.env["matiamobility.qc.plan"].search(
                        [
                            ("product_tmpl_id", "=", templates.id),
                            ("active", "=", True),
                        ],
                        limit=1,
                    )
                    expected_plan = active.id or False
                    expected_version = active.version or 0
                if (
                    vals.get("plan_id", expected_plan) != expected_plan
                    or vals.get("plan_version", expected_version)
                    != expected_version
                ):
                    raise UserError(
                        self.env._(
                            "The inspection plan is assigned automatically "
                            "and cannot be changed."
                        )
                    )
        if "return_picking_id" in vals:
            if not (
                self.env.context.get("ncr_execution")
                and self.env.user._is_ncr_manager_or_admin()
            ):
                raise UserError(
                    self.env._(
                        "The decision transfer is created automatically; "
                        "it cannot be changed by hand."
                    )
                )
            picking = (
                self.env["stock.picking"].browse(vals["return_picking_id"])
                if vals.get("return_picking_id")
                else self.env["stock.picking"].browse()
            )
            for rec in self:
                if not vals.get("return_picking_id"):
                    # Clearing the stamp (re-decide away, cancelled
                    # picking rescue) is already gated by the
                    # context+manager check above; no content to verify.
                    continue
                receipt = rec._effective_return_receipt()
                if (
                    not picking.exists()
                    or picking.company_id.id != rec.company_id.id
                    or (
                        picking.origin != rec.name
                        and picking.return_id.id != receipt.id
                    )
                ):
                    raise UserError(
                        self.env._(
                            "The decision transfer is created automatically; "
                            "it cannot be changed by hand."
                        )
                    )
        if "rework_round" in vals:
            if not (
                self.env.context.get("ncr_rework_round")
                and self.env.user._is_ncr_manager_or_admin()
            ):
                raise UserError(
                    self.env._(
                        "Repair rounds can only be started by the repair "
                        "round button."
                    )
                )
            # The exemption is the round reset only: the exact reset
            # field set with the round advancing by exactly one. A
            # forged jump (or a partial write keeping a stale pass
            # verdict into the new round) is rejected here.
            reset_fields = {
                "rework_round",
                "rework_verification",
                "rework_verified_by",
                "rework_verify_date",
                "rework_verdict",
            }
            for rec in self:
                if (
                    set(vals) != reset_fields
                    or vals["rework_round"] != rec.rework_round + 1
                ):
                    raise UserError(
                        self.env._(
                            "Repair rounds can only be started by the repair "
                            "round button."
                        )
                    )
        if "segregated" in vals:
            for rec in self:
                new_val = vals["segregated"]
                if rec.segregated and not new_val:
                    receipt = rec._effective_return_receipt()
                    if (
                        self.env.context.get("ncr_execution")
                        and rec.state == "decided"
                        and rec.decision == "vendor_return"
                        and receipt.exists()
                        and receipt.state == "done"
                        and receipt.picking_type_id.code == "incoming"
                    ):
                        # Decision execution moved the quantity back to
                        # source (receipt-based vendor return); the flag
                        # follows the stock. The bare context never
                        # suffices: the return receipt must really exist.
                        continue
                    raise UserError(
                        self.env._(
                            "Segregation of %(ncr)s cannot be unticked by "
                            "hand; cancel the NCR to move the quantity back.",
                            ncr=rec.name,
                        )
                    )
                if not rec.segregated and new_val:
                    # Only the narrow sudo stamp inside _segregate_stock
                    # (handled above) may set the flag. A forged
                    # ncr_segregate context on a plain draft write must
                    # not pass: the context alone proves nothing.
                    raise UserError(
                        self.env._(
                            "Segregation of %(ncr)s happens automatically "
                            "on submit; it cannot be changed by hand.",
                            ncr=rec.name,
                        )
                    )
        if set(vals) & {"source_type", "picking_id", "production_id"}:
            # The source follows the document the NCR was opened from. A
            # standalone NCR may still receive a transfer link while it is
            # open: the reporter in draft, the manager afterwards (a
            # transfer is easily forgotten when the NCR is typed in by
            # hand, and the vendor return needs it to run the receipt).
            if not (
                "source_type" not in vals
                and "production_id" not in vals
                and set(vals) - {"picking_id"}
                <= {"vendor_id", "supplier_related", "severity"}
                and all(
                    rec.source_type == "standalone"
                    and not rec.production_id
                    and not rec.qc_check_id
                    and (
                        rec.state == "draft"
                        or (
                            rec.state in ("submitted", "decided")
                            and self.env.user._is_ncr_manager_or_admin()
                        )
                    )
                    for rec in self
                )
            ):
                raise UserError(
                    self.env._(
                        "The source is set automatically when the NCR is opened "
                        "from a transfer or manufacturing order; it cannot be "
                        "set or changed by hand."
                    )
                )
        if "source_location_id" in vals:
            if not self.env.context.get("ncr_sync_source"):
                raise UserError(
                    self.env._(
                        "The source location is derived from the affected "
                        "batches; it cannot be changed by hand."
                    )
                )
            for rec in self:
                if rec.state != "draft":
                    raise UserError(
                        self.env._(
                            "The source location is derived from the affected "
                            "batches; it cannot be changed by hand."
                        )
                    )
                allowed = set(
                    rec.line_ids.mapped("origin_location_id").ids
                )
                if (
                    rec.warehouse_id
                    and rec.warehouse_id.exists()
                    and rec.warehouse_id.lot_stock_id
                ):
                    allowed.add(rec.warehouse_id.lot_stock_id.id)
                if vals["source_location_id"] not in allowed:
                    raise UserError(
                        self.env._(
                            "The source location is derived from the affected "
                            "batches; it cannot be changed by hand."
                        )
                    )
        if set(vals) & {"company_id", "warehouse_id"}:
            raise UserError(
                self.env._(
                    "Company and warehouse are set automatically from your "
                    "active company; they cannot be changed by hand."
                )
            )
        is_manager_or_admin = self.env.user._is_ncr_manager_or_admin()
        target = vals.get("state")
        for rec in self:
            if "line_ids" in vals and rec._count_lines_after(
                vals["line_ids"]
            ) == 0:
                raise UserError(
                    self.env._(
                        "Add at least one batch line under Affected "
                        "Products before saving."
                    )
                )
            if rec.state in ("closed", "cancelled"):
                if set(vals) == {"active"} and is_manager_or_admin:
                    continue
                raise UserError(
                    self.env._(
                        "Closed %(ncr)s cannot change. Open a new NCR if a "
                        "correction is needed.",
                        ncr=rec.name,
                    )
                )
            if self.env.context.get("ncr_finish") and set(vals) <= set(
                self._VERIFY_FIELDS
            ):
                # The finish mirrors the job verification: the
                # finisher (not necessarily a manager) writes the
                # findings, the verifier, the date, and the pass/fail
                # verdict. Content is re-verified here so a forged
                # context with invalid content fails the same way.
                if rec.state != "decided" or rec.decision != "rework":
                    raise UserError(
                        self.env._(
                            "Only the NCR Manager group can edit %(ncr)s in status %(state)s.",
                            ncr=rec.name,
                            state=rec._state_label(rec.state),
                        )
                    )
                rec._check_finish_mirror(vals)
                continue
            rec._check_supplier_vendor(vals)
            rec._check_phase_lock(vals, target)
            if self.env.context.get("ncr_concession"):
                # Concession content fallback (RPC): the button path
                # already validated, but a forged context with invalid
                # content must fail here too.
                rec._check_concession_write(vals)
            if self.env.context.get("ncr_redecide") and "decision" in vals:
                # Re-decision content fallback (RPC): the button path
                # already validated, but a forged context with invalid
                # content must fail here too. Stamps must name the
                # caller and today, like the phase buttons.
                if (
                    vals.get("decider_id", rec.decider_id.id)
                    != self.env.user.id
                ):
                    raise UserError(
                        self.env._(
                            "The new decision of %(ncr)s can only be "
                            "recorded by its button.",
                            ncr=rec.name,
                        )
                    )
                today = fields.Date.context_today(self)
                if str(
                    vals.get("decide_date", rec.decide_date or today)
                ) != str(today):
                    raise UserError(
                        self.env._(
                            "The new decision of %(ncr)s can only be "
                            "recorded by its button.",
                            ncr=rec.name,
                        )
                    )
                rec._check_redecide_requirements(vals["decision"], vals)
            if target:
                stamps = {
                    "submitted": self._SUBMIT_STAMP,
                    "decided": self._DECIDE_STAMP,
                    "closed": self._CLOSE_STAMP,
                }.get(target)
                if stamps and not (stamps <= set(vals)):
                    raise UserError(
                        self.env._(
                            "Status %(target)s can only be set by its button on %(ncr)s.",
                            target=rec._state_label(target),
                            ncr=rec.name,
                        )
                    )
                if stamps:
                    rec._check_transition_stamps(target, vals)
                allowed = rec._TRANSITIONS.get(rec.state, ())
                if target not in allowed:
                    raise UserError(
                        self.env._(
                            "Illegal transition %(src)s → %(dst)s on %(ncr)s.",
                            src=rec._state_label(rec.state),
                            dst=rec._state_label(target),
                            ncr=rec.name,
                        )
                    )
                if (
                    self.env.context.get("ncr_button")
                    != rec._BUTTON_FOR[target]
                ):
                    raise UserError(
                        self.env._(
                            "Status %(target)s can only be set by its button on %(ncr)s.",
                            target=rec._state_label(target),
                            ncr=rec.name,
                        )
                    )
                if target == "draft":
                    if not self.env.user._is_ncr_manager_or_admin():
                        raise UserError(
                            self.env._(
                                "Only a quality manager can send "
                                "%(ncr)s back to draft.",
                                ncr=rec.name,
                            )
                        )
                if target in ("decided", "closed") and not is_manager_or_admin:
                    raise UserError(
                        self.env._(
                            "Only the NCR Manager group can move %(ncr)s forward.",
                            ncr=rec.name,
                        )
                    )
                if not is_manager_or_admin:
                    if rec.state != "draft":
                        raise UserError(
                            self.env._(
                                "Only the NCR Manager group can change %(ncr)s now.",
                                ncr=rec.name,
                            )
                        )
                    if not self._is_pool_or_owner_write(rec, vals, target):
                        raise UserError(
                            self.env._(
                                "Only the reporter or a manager can change draft %(ncr)s.",
                                ncr=rec.name,
                            )
                        )
                rec._check_state_requirements(target, vals)
            elif not is_manager_or_admin:
                if rec.state != "draft":
                    raise UserError(
                        self.env._(
                            "Only the NCR Manager group can edit %(ncr)s in status %(state)s.",
                            ncr=rec.name,
                            state=rec._state_label(rec.state),
                        )
                    )
                if not self._is_pool_or_owner_write(rec, vals, None):
                    raise UserError(
                        self.env._(
                            "Only the reporter or a manager can edit draft %(ncr)s.",
                            ncr=rec.name,
                        )
                    )
        result = super().write(vals)
        if vals.get("decision") not in (None, "scrap"):
            # Leaving the scrap decision by a plain write drops the
            # recovered parts (they ride the scrap flow only); the
            # decide/redecide hooks clear again, which is a no-op.
            # _clear_salvage_lines skips records whose linked scrap
            # is already done (lines locked), so this stays safe.
            for rec in self:
                if rec.salvage_line_ids:
                    rec._clear_salvage_lines()
        return result

    def _is_pool_or_owner_write(self, rec, vals, target):
        """Whether a non-manager may write this draft.

        Unclaimed drafts (empty reporter) belong to the pool: any
        reporter may fill them in. A claimed draft belongs to its
        reporter alone (managers bypass this check entirely).

        :param rec: NCR record (single).
        :param vals: values being written.
        :param target: destination state key, or None for a plain edit.
        :return: True when the write is the pool fill or the owner
            (or the submit-time self-claim).
        """
        if not rec.reporter_id:
            if "reporter_id" not in vals:
                return True
            return vals["reporter_id"] in (False, self.env.user.id)
        if rec.reporter_id == self.env.user:
            return True
        return False

    @staticmethod
    def _is_empty_text(value):
        """Check whether a Text value has no visible content.

        Stored values may still carry legacy HTML wrappers (a lone
        ``<p>`` pair or a skipped legacy table), so tags are stripped
        before the blank check; otherwise a visually empty record
        would pass the gates.

        :param value: stored Text value (may be False).
        :return: True when there is no visible text.
        """
        if not value:
            return True
        text = re.sub(r"<[^>]+>", "", str(value))
        text = text.replace("\xa0", " ").replace("&nbsp;", " ")
        return not text.strip()

    def _has_m2m_value(self, field, vals):
        """Check an x2many field for content (commands or stored).

        Submit writes carry only state plus stamps, so the check
        normally falls back to the stored recordset. Command lists
        (``[(6, 0, ids)]`` and friends) are resolved too, so a
        ``[(6, 0, [])]`` clear-all is not mistaken for content.

        :param field: x2many field name.
        :param vals: new values being written.
        :return: True when at least one linked record remains.
        """
        if field not in vals:
            return bool(self[field])
        new_value = vals[field]
        if isinstance(new_value, models.Model):
            return bool(new_value)
        if isinstance(new_value, (list, tuple)):
            for cmd in new_value:
                if not isinstance(cmd, (list, tuple)) or not cmd:
                    continue
                op = cmd[0]
                if op == 6:
                    return bool(cmd[2]) if len(cmd) > 2 else False
                if op == 5:
                    return False
                if op in (0, 1, 4):
                    return True
            return bool(self[field])
        return bool(new_value)

    def _count_lines_after(self, line_cmds):
        """Count batch lines after applying x2many commands.

        Clearing commands can empty the batches (``(5,)`` clear-all or
        unlinking the last line), so the write guard resolves the
        commands against the stored lines instead of trusting mere
        presence of the field in vals.

        :param line_cmds: ``line_ids`` command list from write vals.
        :return: resulting line count.
        """
        self.ensure_one()
        remaining = set(self.line_ids.ids)
        added = 0
        for cmd in line_cmds or []:
            if not isinstance(cmd, (list, tuple)) or not cmd:
                continue
            op = cmd[0]
            if op == 5:
                remaining = set()
                added = 0
            elif op == 6:
                remaining = set(cmd[2] or []) if len(cmd) > 2 else set()
                added = 0
            elif op == 0:
                added += 1
            elif op == 4:
                if len(cmd) > 1:
                    remaining.add(cmd[1])
            elif op in (2, 3):
                if len(cmd) > 1:
                    remaining.discard(cmd[1])
        return len(remaining) + added

    def _check_concession(self, val, target):
        """Require the concession record (the decision rationale).

        Shared by the concession-bearing decisions (return to stock
        concession) and by a rework NCR closing on a conditional pass.
        The manager recording the decision is the approver (their stamp
        is already on the decision), so only the recorded content is
        enforced: the single rationale lives in the decision note.

        :param val: field resolver (new values with stored fallback).
        :param target: destination state key (for the error message).
        :raises UserError: on the first missing item.
        """
        def need(field, label):
            if not val(field):
                raise UserError(
                    # pylint: disable-next=prefer-env-translation
                    _("Before %(target)s, fill in: %(label)s.",
                      target=self._state_label(target), label=label)
                )

        need("decision_note", self.env._("Decision Justification"))

    def _check_impact_complete(self, val, target):
        """Require the completed Impact tab before closing.

        Every Yes/No question must be answered (Yes and No both count
        as decisions; only blank blocks), the risk assessment must be
        recorded, and each Yes answer pulls its own detail fields in.
        Shared by the closed gate and its checklist mirror, so the
        checklist row repeats the gate's own message.

        :param val: field resolver (new values with stored fallback).
        :param target: destination state key (for the error message).
        :raises UserError: on the first missing item.
        """

        def need_yesno(field, label):
            if val(field) not in ("yes", "no"):
                raise UserError(
                    # pylint: disable-next=prefer-env-translation
                    _(
                        "Before %(target)s, fill in: %(label)s.",
                        target=self._state_label(target),
                        label=label,
                    )
                )

        def need(field, label):
            if not val(field):
                raise UserError(
                    # pylint: disable-next=prefer-env-translation
                    _(
                        "Before %(target)s, fill in: %(label)s.",
                        target=self._state_label(target),
                        label=label,
                    )
                )

        if self._is_empty_text(val("risk_assessment")):
            raise UserError(
                self.env._(
                    "Before %(target)s, fill in: %(label)s.",
                    target=self._state_label(target),
                    label=self.env._("Risk Assessment"),
                )
            )
        need_yesno(
            "distributed_affected", self.env._("Delivered Product Affected")
        )
        need_yesno(
            "customer_notification_required",
            self.env._("Customer Notification Required"),
        )
        need_yesno("advisory_required", self.env._("Advisory Notice Required"))
        need_yesno(
            "supplier_notified", self.env._("Vendor / External Party Notified")
        )
        need_yesno(
            "capa_required", self.env._("Corrective Action Candidate (CAPA)")
        )
        if val("distributed_affected") == "yes":
            need("distributed_impact", self.env._("Delivery Impact"))
            if val("advisory_required") == "yes":
                need("advisory_ref", self.env._("Advisory Notice Reference"))
            else:
                need(
                    "advisory_no_reason",
                    self.env._("No Advisory Notice Rationale"),
                )
        if val("customer_notification_required") == "yes":
            if val("distributed_affected") != "yes":
                raise UserError(
                    self.env._(
                        "Customer notification requires delivered product to be flagged."
                    )
                )
            need(
                "customer_notify_date", self.env._("Customer Notification Date")
            )
        if val("supplier_notified") == "yes":
            need(
                "supplier_notify_date",
                self.env._("External Party Notification Date"),
            )
            need(
                "external_party_note",
                self.env._("External Party Notification Notes"),
            )
        if val("capa_required") == "yes":
            need("capa_ref", self.env._("Corrective Action Reference (CAPA)"))

    def _check_state_requirements(self, target, vals):
        """Validate required data for the target state.

        Unspecified fields fall back to the record's current values, so
        partial writes are checked against the full picture. Every item
        below is also view/model required, so the form blocks Save with
        the core red marks first (Inspection Plan pattern); these guards
        are the RPC fallback and name one missing item each — there is
        no bulk list message.

        :param target: destination state key.
        :param vals: new values being written.
        :raises UserError: naming the first missing item.
        """
        self.ensure_one()

        def val(field):
            """Resolve a field from new values or the stored record.

            Many2one resolves to its id (``False`` when empty), exactly
            as before; x2many resolves to the recordset so multi-record
            links (e.g. several child NCRs) stay truthy instead of
            raising ``Expected singleton``.

            :param field: field name to resolve.
            :return: new value, record id, recordset, or scalar.
            """
            if field in vals:
                return vals[field]
            current = self[field]
            if isinstance(current, models.Model):
                if self._fields[field].type == "many2one":
                    return current.id or False
                return current
            return current

        def val_id(field):
            """Resolve a Many2one field to its id (new value or stored)."""
            value = val(field)
            if isinstance(value, models.Model):
                return value.id or False
            return value

        def need(field, label):
            if not val(field):
                raise UserError(
                    # pylint: disable-next=prefer-env-translation
                    _("Before %(target)s, fill in: %(label)s.",
                      target=self._state_label(target), label=label)
                )

        if target == "submitted":
            if not val("line_ids"):
                raise UserError(
                    self.env._("Before %(target)s, fill in: %(label)s.",
                      target=self._state_label(target),
                      label=self.env._("Affected Products"))
                )
            for idx, line in enumerate(self.line_ids, start=1):
                if not line.product_id:
                    raise UserError(
                        self.env._("Before %(target)s, fill in: %(label)s.",
                          target=self._state_label(target),
                          label=self.env._("Batch %(n)d: Product", n=idx))
                    )
                if not line.product_uom_qty:
                    raise UserError(
                        self.env._("Before %(target)s, fill in: %(label)s.",
                          target=self._state_label(target),
                          label=self.env._("Batch %(n)d: Quantity", n=idx))
                    )
                if not line.origin_location_id:
                    raise UserError(
                        self.env._("Before %(target)s, fill in: %(label)s.",
                          target=self._state_label(target),
                          label=self.env._("Batch %(n)d: Source Location", n=idx))
                    )
                tracking = line.product_id.tracking
                if tracking in ("lot", "serial") and not line.lot_id:
                    raise UserError(
                        self.env._("Before %(target)s, fill in: %(label)s.",
                          target=self._state_label(target),
                          label=self.env._("Batch %(n)d: Lot/Serial", n=idx))
                    )
            if len(self.line_ids.mapped("product_id")) > 1:
                raise UserError(
                    self.env._("Before %(target)s, fill in: %(label)s.",
                      target=self._state_label(target),
                      label=self.env._("Single product per NCR"))
                )
            if self._is_empty_text(val("defect_description")):
                raise UserError(
                    self.env._("Before %(target)s, fill in: %(label)s.",
                      target=self._state_label(target),
                      label=self.env._("Nonconformity Description"))
                )
            if not self._has_m2m_value(
                "requirement_category_ids", vals
            ):
                raise UserError(
                    self.env._("Before %(target)s, fill in: %(label)s.",
                      target=self._state_label(target),
                      label=self.env._("Nonconformity Categories"))
                )
            if not val("severity"):
                raise UserError(
                    self.env._("Before %(target)s, fill in: %(label)s.",
                      target=self._state_label(target),
                      label=self.env._("Severity"))
                )
            if not val("corrective_proposal_preset"):
                raise UserError(
                    self.env._("Before %(target)s, fill in: %(label)s.",
                      target=self._state_label(target),
                      label=self.env._("Reporter Suggestion Type"))
                )
            templates = self.line_ids.product_id.product_tmpl_id
            if len(set(templates.ids)) == 1 and self.env[
                "matiamobility.qc.plan"
            ].search_count(
                [
                    ("product_tmpl_id", "=", templates.id),
                    ("active", "=", True),
                ]
            ):
                if not val_id("plan_id"):
                    raise UserError(
                        self.env._("Before %(target)s, fill in: %(label)s.",
                          target=self._state_label(target),
                          label=self.env._("Inspection Plan"))
                    )
            supplier = val("supplier_related")
            if supplier == "yes":
                if not val_id("vendor_id"):
                    raise UserError(
                        self.env._("Before %(target)s, fill in: %(label)s.",
                          target=self._state_label(target),
                          label=self.env._("Vendor"))
                    )
            elif supplier == "no":
                if val("vendor_id"):
                    raise UserError(
                        self.env._(
                            "A vendor is set but the fault is answered No "
                            "for Supplier Related; clear the vendor or "
                            "answer Yes."
                        )
                    )
            else:
                raise UserError(
                    self.env._("Before %(target)s, fill in: %(label)s.",
                      target=self._state_label(target),
                      label=self.env._("Supplier Related"))
                )
            try:
                self._check_submitted_segregation()
            except AccessError:
                raise UserError(
                    self.env._(
                        "Inventory access is required to segregate %(ncr)s. "
                        "Ask your administrator for stock rights.",
                        ncr=self.name,
                    )
                )
        elif target == "decided":
            need("decision", self.env._("Decision Result"))
            need("decision_note", self.env._("Decision Justification"))
            # Impact lives on its own tab and is completed after the
            # decision; the close gate requires every answer plus the
            # risk assessment, so deciding never asks for them.
            if (
                val("track_stock")
                and not self._has_m2m_value(
                    "containment_actions", vals
                )
                and not val("segregated")
            ):
                raise UserError(
                    self.env._(
                        "Before deciding, record containment: add at least "
                        "one containment action or confirm segregation."
                    )
                )
            if val("track_stock"):
                self._check_ncr_stock()
            # CAPA reference is decided here (see field note); the
            # follow-up itself stays outside this module.
            decision = val("decision")
            if self._split_child_ids() and decision != "split":
                raise UserError(
                    self.env._(
                        "NCR %(ncr)s already has child NCRs; its decision "
                        "must stay Split.",
                        ncr=self.name,
                    )
                )
            if decision == "split":
                if self.parent_id:
                    raise UserError(
                        self.env._("A child NCR cannot be split again.")
                    )
                need("decision_note", self.env._("Decision Justification"))
                self._check_split_ready()
                # Children are NOT required here: the split itself runs
                # afterwards through the header button, so a freshly
                # decided parent never has children yet. Coverage is
                # enforced at closing by _check_close_split instead, and
                # the split wizard re-checks readiness at confirm time.
            elif decision == "return_stock":
                self._check_concession(val, target)
            if decision == "rework":
                need("rework_instructions", self.env._("Repair Instructions"))
                need(
                    "rework_adverse_effect",
                    self.env._("Evaluation of any Adverse Effect"),
                )
            if decision in ("return_stock", "vendor_return") and not val(
                "track_stock"
            ):
                raise UserError(
                    self.env._(
                        "Stock-free NCRs (removed part) can only be scrapped "
                        "or repaired; no stock moves exist.",
                    )
                )
            if decision == "vendor_return" and not val("vendor_id"):
                raise UserError(
                    self.env._("Vendor return requires a vendor to be set.")
                )
            if decision == "vendor_return":
                need("return_type", self.env._("Return Type"))
            if decision == "vendor_return":
                self._check_vendor_return_eligible(vals)
        elif target == "closed":
            need("decision", self.env._("Decision Result"))
            decision = val("decision")
            if decision == "split":
                self._check_close_split()
            elif val("track_stock"):
                if decision in (
                    "return_stock",
                    "vendor_return",
                ):
                    if decision == "return_stock":
                        # The decision rationale is the concession record:
                        # enforced at decide, re-verified at close so a
                        # re-decided return to stock without a rationale
                        # can never close.
                        self._check_concession(val, target)
                    self._check_close_execution()
                elif decision == "scrap":
                    self._check_close_scrap()
                elif decision == "rework":
                    # A repair decision never closes the NCR by itself
                    # (no execution transfer belongs to it); the round
                    # verdict below routes to a new decision instead.
                    # The message names the button so the checklist row
                    # and the gate agree: message + button together.
                    raise UserError(
                        self.env._(
                            "Record a new decision for %(ncr)s first "
                            "(Record New Decision), then close.",
                            ncr=self.name,
                        )
                    )
                else:
                    raise UserError(self.env._("No decision set; cannot close."))
            if val("decision") == "rework":
                need("rework_verification", self.env._("Re-Verification Findings"))
                need("rework_verified_by", self.env._("Re-Verified By"))
                need("rework_verify_date", self.env._("Re-Verification Date"))
                need("rework_verdict", self.env._("Re-Verification Verdict"))
                # The verdict is recorded by whoever finishes the job
                # (re-examination at finish time); no manager or
                # independence rule applies anymore.
                if val("rework_verdict") == "conditional":
                    self._check_concession(val, target)
                elif val("rework_verdict") != "pass":
                    raise UserError(
                        self.env._(
                            "Re-verification did not pass: record a new "
                            "decision for %(ncr)s.",
                            ncr=self.name,
                        )
                    )
                # Close-gate invariant (qc-deep-10 N1): a failed done job
                # of the current round blocks a pass/conditional close,
                # even when the NCR verdict was forged to pass via the
                # write fallback. Re-open requires a new decision/round.
                if self._current_round_failed_job():
                    raise UserError(
                        self.env._(
                            "Re-verification did not pass: record a new "
                            "decision for %(ncr)s.",
                            ncr=self.name,
                        )
                    )
                for line in self.line_ids:
                    round_jobs = self._current_round_open_jobs(line)
                    if round_jobs:
                        raise UserError(
                            self.env._(
                                "Finish the repair jobs of round %(round)d "
                                "first: %(jobs)s.",
                                round=self.rework_round,
                                jobs=", ".join(round_jobs.mapped("name")),
                            )
                        )
                # A repair decision never closes the NCR by itself, not
                # even stock-free or with a passing round: the verdict is
                # the round's note, the disposition always comes from a
                # new decision (Record New Decision). The message names
                # the button so the checklist row and the gate agree.
                raise UserError(
                    self.env._(
                        "Record a new decision for %(ncr)s first "
                        "(Record New Decision), then close.",
                        ncr=self.name,
                    )
                )
            # The Impact tab is completed after the decision: every
            # Yes/No question must be answered (Yes and No both count
            # as decisions) and the risk assessment must be recorded,
            # with details following the Yes answers. Checked last so
            # document and verification failures keep their own
            # messages.
            self._check_impact_complete(val, target)
        elif target == "cancelled":
            self._check_cancel_reversal()

    # -- Split NCRs ---------------------------------------------------------------
    @staticmethod
    def _split_key(product_id, uom_id, lot_id):
        """Group split lines by product/unit/lot for reconciliation."""
        return (product_id, uom_id, lot_id or False)

    def _check_split_quantities(self):
        """Verify children cover every parent line exactly (no more, no less).

        :raises UserError: on the first quantity or coverage mismatch.
        """
        self.ensure_one()
        # Post-repair splits rotate lots: children carry the repaired
        # lot, the parent lines still carry the original. Map repaired
        # lots back to their source batch lot for coverage.
        repaired_to_source = {}
        for job in self.rework_job_ids.filtered(
            lambda job: job.state == "done" and job.repaired_lot_id
        ):
            if job.ncr_line_id.lot_id:
                repaired_to_source[job.repaired_lot_id.id] = (
                    job.ncr_line_id.lot_id.id
                )
        parent_totals = {}
        parent_uom = {}
        for line in self.line_ids:
            key = self._split_key(
                line.product_id.id, line.uom_id.id, line.lot_id.id
            )
            parent_totals[key] = parent_totals.get(key, 0.0) + line.product_uom_qty
            parent_uom[key] = line.uom_id
        child_totals = {}
        for child in self._split_child_ids():
            for line in child.line_ids:
                key = self._split_key(
                    line.product_id.id,
                    line.uom_id.id,
                    repaired_to_source.get(line.lot_id.id, line.lot_id.id),
                )
                child_totals[key] = child_totals.get(key, 0.0) + line.product_uom_qty
        for key, parent_qty in parent_totals.items():
            rounding = parent_uom[key].rounding or 0.01
            if float_compare(
                child_totals.get(key, 0.0), parent_qty,
                precision_rounding=rounding,
            ) != 0:
                sample = self.line_ids.filtered(
                    lambda ln, k=key: self._split_key(
                        ln.product_id.id, ln.uom_id.id, ln.lot_id.id
                    ) == k
                )[:1]
                raise UserError(
                    self.env._(
                        "Split of %(ncr)s does not add up for %(product)s: "
                        "parent %(parent_qty)s, children %(child_qty)s.",
                        ncr=self.name,
                        product=sample.product_id.display_name,
                        parent_qty=parent_qty,
                        child_qty=child_totals.get(key, 0.0),
                    )
                )
        for key in child_totals:
            if key not in parent_totals:
                sample = self._split_child_ids().line_ids.filtered(
                    lambda ln, k=key: self._split_key(
                        ln.product_id.id, ln.uom_id.id, ln.lot_id.id
                    ) == k
                )[:1]
                raise UserError(
                    self.env._(
                        "Child NCRs of %(ncr)s hold %(product)s, which is "
                        "not in the parent.",
                        ncr=self.name,
                        product=sample.product_id.display_name,
                    )
                )

    def _check_splittable_qty(self):
        """Reject splitting when the NCR holds one unit or less in total.

        A single unit cannot be distributed across decisions, so the
        split wizard must not open for it either (the button hides this
        case, but the wizard stays reachable by RPC).

        :raises UserError: when the batch total is one unit or less.
        """
        self.ensure_one()
        if not self.line_ids:
            return
        ref_uom = self.line_ids[0].product_id.uom_id
        total = sum(
            line.uom_id._compute_quantity(line.product_uom_qty, ref_uom)
            for line in self.line_ids
        )
        if total <= 1:
            raise UserError(
                self.env._(
                    "NCR %(ncr)s holds only %(qty)s in total; splitting "
                    "needs more than one unit.",
                    ncr=self.name,
                    qty=total,
                )
            )

    def _check_split_ready(self):
        """Ensure description and containment are complete (the same
        gates the decision would require, minus the decision).

        Splitting copies them into the children, so they must be final
        before the split. The parent's Impact answers ride along with
        the same copy, and each record's own close gate validates the
        inherited values, so Impact is not part of the split readiness.
        Containment needs at least one tag or a confirmed segregation,
        mirroring the decide gate.

        :raises UserError: listing the missing fields.
        """
        self.ensure_one()
        self._check_splittable_qty()
        missing = []
        for fname, label in [
            ("defect_description", self.env._("Nonconformity Description")),
            ("requirement_category_ids", self.env._("Nonconformity Categories")),
            ("severity", self.env._("Severity")),
        ]:
            if fname == "defect_description":
                # Stored Text may still carry a legacy HTML wrapper
                # (a lone <p> pair or a skipped table): plain truthiness
                # would pass a visually empty description.
                if self._is_empty_text(self[fname]):
                    missing.append(label)
            elif not self[fname]:
                missing.append(label)
        if (
            self.track_stock
            and not self.containment_actions
            and not self.segregated
        ):
            missing.append(self.env._("Containment Actions"))
        if missing:
            raise UserError(
                self.env._("Before splitting, fill in: %(fields)s.",
                  fields=", ".join(missing))
            )

    def _next_split_index(self):
        """Return the next child number (parent name + ``-N``).

        :return: one plus the highest used child suffix.
        """
        self.ensure_one()
        prefix = "%s-" % self.name
        top = 0
        for child in self.child_ids:
            if child.name.startswith(prefix):
                try:
                    top = max(top, int(child.name[len(prefix):]))
                except ValueError:
                    continue
        return top + 1

    def action_open_evidence(self):
        """Open the one-click evidence upload wizard.

        Allowed in every open phase (evidence supports, not changes, the
        record); closed and cancelled records stay immutable.

        :return: wizard window action.
        """
        self.ensure_one()
        if self.state in ("closed", "cancelled"):
            raise UserError(
                self.env._(
                    "Evidence cannot be added to a %(state)s NCR.",
                    state=self._state_label(self.state),
                )
            )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Add Photo to %s", self.name),
            "res_model": "matiamobility.ncr.evidence.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_ncr_id": self.id},
        }

    def action_open_split(self):
        """Open the split wizard (manager, split-decided parent without children).

        The decision is recorded first (decided, no auto-popup); the
        actual split runs afterwards through the header button, so both
        a still-submitted legacy pick and a freshly decided parent may
        open the wizard.

        :return: wizard window action.
        """
        self.ensure_one()
        if not self.env.user._is_ncr_manager_or_admin():
            raise UserError(
                self.env._(
                    "Only an NCR Manager can split %(ncr)s.", ncr=self.name
                )
            )
        if self.parent_id:
            raise UserError(self.env._("A child NCR cannot be split again."))
        if self._split_child_ids():
            raise UserError(
                self.env._("NCR %(ncr)s is already split.", ncr=self.name)
            )
        if self.state not in ("submitted", "decided"):
            raise UserError(
                self.env._(
                    "Only a submitted or decided NCR can be split "
                    "(current: %(state)s).",
                    state=self._state_label(self.state),
                )
            )
        if self.state == "decided" and self.decision != "split":
            raise UserError(
                self.env._(
                    "Only an NCR decided as Split can be split; "
                    "%(ncr)s is already decided otherwise.",
                    ncr=self.name,
                )
            )
        self._check_splittable_qty()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Split %s by Decision", self.name),
            "res_model": "matiamobility.ncr.split.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_ncr_id": self.id},
        }

    def _check_close_split(self):
        """Verify a split parent may close: children done, quantities match.

        The children already moved their own quantities at their closings.

        :raises UserError: when a child is still open or quantities drifted.
        """
        self.ensure_one()
        open_children = self._split_child_ids().filtered(
            lambda child: child.state != "closed"
        )
        if open_children:
            raise UserError(
                self.env._(
                    "Close all child NCRs first: %(children)s.",
                    children=", ".join(open_children.mapped("name")),
                )
            )
        self._check_split_quantities()

    @api.onchange("advisory_required")
    def _onchange_advisory_required(self):
        """Clear the no-advisory rationale when an advisory is required.

        Yes/No are mutually exclusive branches; stale text on the hidden
        branch would contradict the recorded decision.

        :return: None.
        """
        if self.advisory_required == "yes":
            self.advisory_no_reason = False

    @api.onchange("picking_id")
    def _onchange_picking_id(self):
        """Prefill vendor and supplier answer from a linked receipt.

        Mirrors the transfer wizard prefill: a linked incoming receipt
        with a vendor means the fault came with the goods. Only fills
        blanks, never overwrites a hand-picked vendor or answer.

        :return: None.
        """
        for rec in self:
            picking = rec.picking_id
            if (
                picking.exists()
                and picking.picking_type_id.code == "incoming"
                and picking.partner_id
            ):
                if not rec.vendor_id:
                    rec.vendor_id = picking.partner_id
                if not rec.supplier_related:
                    rec.supplier_related = "yes"

    @api.onchange("receipt_picking_id")
    def _onchange_receipt_picking_id(self):
        """Prefill vendor and supplier answer from the return receipt.

        Same rule as the source transfer: a linked incoming receipt
        with a vendor means the fault came with the goods. Only fills
        blanks, never overwrites a hand-picked vendor or answer.

        :return: None.
        """
        for rec in self:
            picking = rec.receipt_picking_id
            if (
                picking.exists()
                and picking.picking_type_id.code == "incoming"
                and picking.partner_id
            ):
                if not rec.vendor_id:
                    rec.vendor_id = picking.partner_id
                if not rec.supplier_related:
                    rec.supplier_related = "yes"

    # -- Metrics --------------------------------------------------------------------
    def _compute_attachments(self):
        """List every file attached to this NCR (chatter uploads included).

        Non-stored: recomputed on each read, so the inline gallery is
        always current. New (unsaved) records show nothing.

        :return: None (writes computed fields).
        """
        attach_model = self.env["ir.attachment"]
        for rec in self:
            if not isinstance(rec.id, int):
                rec.attachment_ids = False
                continue
            rec.attachment_ids = attach_model.search(
                [
                    ("res_model", "=", "matiamobility.ncr"),
                    ("res_id", "=", rec.id),
                ],
                order="create_date desc, id desc",
            )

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
        """Submit the draft for manager evaluation + notify per settings.

        Submitting stamps who/when and LOCKS the description phase:
        it cannot change afterwards, not even by a manager. Tracked
        stock moves to the NCR location automatically first (same
        transaction): if the shelf cannot cover a batch, submit stops
        and names the short line. The inspection plan is synced just
        before (a plan opened after the batches were added still
        pins); if the product has an active plan it must be set.
        Whoever submits claims the draft: an empty reporter (the pool
        owns unclaimed drafts) becomes the submitter. Recipients come
        from Quality / Settings / Notification Rules.

        :return: True.
        """
        self.ensure_one()
        self._lock_for_button()
        self._sync_plan()
        if self.track_stock:
            try:
                for line in self.line_ids:
                    if line.segregate_move_id.exists():
                        # A pre-stamped link is proof only when verified:
                        # without this, an all-linked draft skips
                        # _segregate_stock entirely and a forged foreign
                        # move would submit unsegregated.
                        self._check_segregate_link(line)
            except AccessError:
                raise UserError(
                    self.env._(
                        "Inventory access is required to segregate %(ncr)s. "
                        "Ask your administrator for stock rights.",
                        ncr=self.name,
                    )
                )
        if self.track_stock and any(
            not line.segregate_move_id.exists() for line in self.line_ids
        ):
            # Presence of the segregation moves — not the flag — proves
            # the stock moved: a forged flag without moves still
            # segregates here instead of submitting unsegregated.
            try:
                self.with_context(ncr_segregate=True)._segregate_stock()
            except AccessError:
                raise UserError(
                    self.env._(
                        "Inventory access is required to segregate %(ncr)s. "
                        "Ask your administrator for stock rights.",
                        ncr=self.name,
                    )
                )
        today = fields.Date.context_today(self)
        # An existing reporter/report date is authorship and stays;
        # only an unclaimed (pool) draft is claimed by the submitter.
        submit_vals = {
            "state": "submitted",
            "submitted_by": self.env.user.id,
            "submit_date": today,
        }
        if not self.reporter_id:
            submit_vals["reporter_id"] = self.env.user.id
        if not self.report_date:
            submit_vals["report_date"] = today
        self.with_context(ncr_button="submit").write(submit_vals)
        self._notify_stage("submit")
        return True

    def action_back_to_draft(self):
        """Send a submitted NCR back to draft (quality manager or admin).

        Wrongly opened records re-enter the editable draft phase: the
        submit stamps are cleared while every entered field stays for
        correction. Segregated stock intentionally stays in the NCR
        location (no moves here, unlike cancel): already-segregated
        lines are skipped on resubmit via their ``segregate_move_id``,
        new or edited lines segregate normally. Only ``submitted``
        records qualify; decided/closed/cancelled records never return.

        :return: True.
        :raises UserError: when the record is not submitted, or the
            caller is not a system administrator.
        """
        self.ensure_one()
        self._lock_for_button()
        if self.state != "submitted":
            raise UserError(
                self.env._(
                    "Only records under review can be sent back to draft "
                    "(current: %(state)s).",
                    state=self._state_label(self.state),
                )
            )
        if not self.env.user._is_ncr_manager_or_admin():
            raise UserError(
                self.env._(
                    "Only a quality manager can send %(ncr)s back "
                    "to draft.",
                    ncr=self.name,
                )
            )
        self.with_context(ncr_button="back_to_draft").write(
            {
                "state": "draft",
                "submitted_by": False,
                "submit_date": False,
            }
        )
        self.message_post(
            body=self.env._(
                "Sent back to draft by %(user)s for correction; "
                "segregated stock stays in the NCR location.",
                user=self.env.user.display_name,
            ),
            subtype_xmlid="mail.mt_note",
        )
        self._notify_stage("back_to_draft")
        return True

    def _batch_summary(self):
        """One-line summary of the batches (quantities and products).

        Data only (quantities, product and lot names), so no translation
        is needed for the parts themselves.

        :return: e.g. ``"3.0 x [M3M2LN14] Part, 2.0 x [M3M2LN20] Part (LOT1)"``.
        """
        self.ensure_one()
        parts = []
        for line in self.line_ids:
            part = "%s x %s" % (
                line.product_uom_qty,
                line.product_id.display_name,
            )
            if line.lot_id:
                part = "%s (%s)" % (part, line.lot_id.display_name)
            parts.append(part)
        return ", ".join(parts)

    def _post_source_note(self, body):
        """Mirror a stock note on the linked transfer or MO chatter.

        The segregation moves are standalone (never part of the source
        picking), so without this the source document shows no trace of
        what the NCR took or returned.

        :param body: already-translated message body.
        """
        self.ensure_one()
        if self.picking_id:
            self.picking_id.message_post(body=body, subtype_xmlid="mail.mt_note")
        receipt = self._effective_return_receipt()
        if receipt.exists() and receipt.id != self.picking_id.id:
            receipt.message_post(body=body, subtype_xmlid="mail.mt_note")
        if self.production_id:
            self.production_id.message_post(body=body, subtype_xmlid="mail.mt_note")

    @api.depends(
        "return_picking_id",
        "picking_id",
        "picking_id.return_ids",
        "receipt_picking_id",
        "receipt_picking_id.return_ids",
        "state",
    )
    def _compute_return_picking_count(self):
        """Count the linked execution transfer for the stat button.

        Direct decisions link one transfer; receipt-based vendor
        returns count the effective receipt's standard returns instead.

        :return: None (writes computed fields).
        """
        for rec in self:
            if rec.return_picking_id:
                rec.return_picking_count = 1
                continue
            receipt = rec._effective_return_receipt() if rec.id else False
            if receipt and rec.state in ("decided", "closed"):
                rec.return_picking_count = self.env[
                    "stock.picking"
                ].search_count(
                    [("return_id", "=", receipt.id)]
                )
            else:
                rec.return_picking_count = 0

    @api.depends(
        "rework_job_ids",
        "line_ids.scrap_id",
        "return_picking_id",
        "return_picking_count",
        "picking_id",
        "receipt_picking_id",
        "receipt_picking_id.return_ids",
        "receipt_picking_id.return_ids.state",
        "state",
    )
    def _compute_linked_count(self):
        """Count linked repair jobs, transfers and scrap orders.

        :return: None (writes computed fields).
        """
        wizard_model = self.env["matiamobility.ncr.linked.wizard"]
        for rec in self:
            rec.linked_count = len(wizard_model._linked_rows(rec))

    def action_open_linked_records(self):
        """Open the linked-records wizard (jobs, transfers, scraps).

        The wizard (and its lines) is created server-side first:
        rows that only exist as unsaved client defaults count as new
        x2many records, and core refuses to run their buttons
        ("Please save your changes first").

        :return: wizard window action for the created record.
        """
        self.ensure_one()
        wizard_model = self.env["matiamobility.ncr.linked.wizard"]
        wizard = wizard_model.create(
            {
                "ncr_id": self.id,
                "line_ids": [
                    (0, 0, row) for row in wizard_model._linked_rows(self)
                ],
            }
        )
        return {
            "name": self.env._("Linked Records"),
            "type": "ir.actions.act_window",
            "res_model": "matiamobility.ncr.linked.wizard",
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }

    def _check_segregate_link(self, line):
        """Verify a stamped segregation move really segregated this batch.

        A pre-stamped link is proof only when it is this batch's own
        segregation: a done move carrying this product from this source
        to this NCR location. A hand-stamped foreign move never skips
        the segregation, the same rule as the forged-flag guard.

        :param line: batch line carrying the stamped move.
        :raises UserError: when the stamped move does not match.
        """
        if is_trusted_migration(self.env):
            # Imported history may carry moves whose origin predates
            # the NCR naming; the trusted channel vouches for them.
            return
        move = line.segregate_move_id
        claimed_elsewhere = self.env["matiamobility.ncr.line"].search(
            [
                ("segregate_move_id", "=", move.id),
                ("id", "!=", line.id),
            ],
            limit=1,
        )
        if (
            not move.exists()
            or move.state != "done"
            or move.origin != self.name
            or claimed_elsewhere
            or move.product_id.id != line.product_id.id
            or move.location_id.id != line.origin_location_id.id
            or move.location_dest_id.id != self.ncr_location_id.id
            or line.uom_id.compare(
                move.product_uom._compute_quantity(
                    move.quantity, line.uom_id
                ),
                line.product_uom_qty,
            )
            != 0
        ):
            raise UserError(
                self.env._(
                    "Segregation of %(ncr)s happens automatically "
                    "on submit; it cannot be changed by hand.",
                    ncr=self.name,
                )
            )
        if line.lot_id and move.move_line_ids.mapped("lot_id").ids != [
            line.lot_id.id
        ]:
            raise UserError(
                self.env._(
                    "Segregation of %(ncr)s happens automatically "
                    "on submit; it cannot be changed by hand.",
                    ncr=self.name,
                )
            )

    def _check_submitted_segregation(self):
        """Prove every tracked batch is quarantined (submit gate).

        Runs inside the submitted transition, so a direct write
        cannot submit unsegregated stock: stamped lines must verify
        against their move, and unstamped lines must be covered by
        the NCR-location pool after other live NCRs' claims.

        :raises UserError: when a batch is not proven quarantined.
        """
        self.ensure_one()
        if not self.track_stock or is_trusted_migration(self.env):
            return
        claimed = {}
        quant_model = self.env["stock.quant"]
        for line in self.line_ids:
            needed = line.uom_id._compute_quantity(
                line.product_uom_qty, line.product_id.uom_id
            )
            key = (line.product_id.id, line.lot_id.id or False)
            if line.segregate_move_id.exists():
                self._check_segregate_link(line)
                claimed[key] = claimed.get(key, 0.0) + needed
                continue
            domain = [
                ("product_id", "=", line.product_id.id),
                ("location_id", "=", self.ncr_location_id.id),
            ]
            if line.lot_id:
                domain.append(("lot_id", "=", line.lot_id.id))
            onhand = sum(
                quant.quantity for quant in quant_model.search(domain)
            )
            others = self.env["matiamobility.ncr.line"].search(
                [
                    ("product_id", "=", line.product_id.id),
                    ("lot_id", "=", line.lot_id.id or False),
                    ("ncr_id", "!=", self.id),
                    ("ncr_id.track_stock", "=", True),
                    (
                        "ncr_id.ncr_location_id",
                        "=",
                        self.ncr_location_id.id,
                    ),
                    "|",
                    ("ncr_id.state", "in", ("submitted", "decided")),
                    "&",
                    ("ncr_id.state", "=", "draft"),
                    ("ncr_id.segregated", "=", True),
                ]
            )
            others = others.filtered(
                lambda ln: not (
                    ln.ncr_id.decision == "split"
                    and ln.ncr_id._split_child_ids()
                )
            )
            other_claim = sum(
                other.uom_id._compute_quantity(
                    other.product_uom_qty, line.product_id.uom_id
                )
                for other in others
            )
            effective = (
                onhand - claimed.get(key, 0.0) - other_claim
            )
            if effective < needed:
                raise UserError(
                    self.env._(
                        "Segregation of %(ncr)s happens automatically "
                        "on submit; it cannot be changed by hand.",
                        ncr=self.name,
                    )
                )
            claimed[key] = claimed.get(key, 0.0) + needed

    def _segregate_stock(self):
        """Move the batch quantities to the NCR location (submit step).

        Runs inside :meth:`action_submit` for tracked, not-yet-segregated
        NCRs (every entry point funnels here: the wizard creates plain
        drafts, so this is the single segregation moment). Availability
        is re-checked per line with the same free-stock rule as the
        batch guard; when reservations cover the gap they are freed
        automatically first, so submit never promises what the shelf
        cannot cover. A line the NCR location already holds (migration
        setup and manual inventory counts) is proof of segregation and
        is skipped: quarantine is never opened to re-pull it.
        Everything runs in the submit transaction: a later
        requirements failure rolls the moves back.

        The ``segregated`` flag and the ``segregate_move_id`` stamps are
        the system's own proof, so they are written with elevated
        rights (cf. :meth:`_record_decision_history`): a stranger's
        submit claim would otherwise die on the draft-edit guard before
        reaching its allowed claiming write. User input still flows
        through the normal guards — the submit write itself stays
        unprivileged — and a stamped link is verified, never trusted
        (see :meth:`_check_segregate_link`).

        :raises UserError: when a batch is short on source stock, when
            inventory rights are missing, or when a stamped link is
            forged.
        """
        self.ensure_one()
        if not self.line_ids:
            raise UserError(
                self.env._("Before %(target)s, fill in: %(label)s.",
                  target=self._state_label("submitted"),
                  label=self.env._("Affected Products"))
            )
        try:
            freed_all = []
            already_there = []
            # Quantities already accounted for by earlier lines of this
            # same NCR (per product/lot, product unit): the NCR-location
            # on-hand pool must not be counted twice for two batches.
            claimed = {}
            quant_model = self.env["stock.quant"]
            for line in self.line_ids:
                needed = line.uom_id._compute_quantity(
                    line.product_uom_qty, line.product_id.uom_id
                )
                claim_key = (line.product_id.id, line.lot_id.id or False)
                if line.segregate_move_id.exists():
                    # Already segregated (migration history or a retried
                    # submit): never move the same batch twice. The link
                    # is verified, not trusted: a hand-stamped foreign
                    # move is rejected instead of skipping segregation.
                    self._check_segregate_link(line)
                    claimed[claim_key] = claimed.get(claim_key, 0.0) + needed
                    continue
                ncr_domain = [
                    ("product_id", "=", line.product_id.id),
                    ("location_id", "=", self.ncr_location_id.id),
                ]
                if line.lot_id:
                    ncr_domain.append(("lot_id", "=", line.lot_id.id))
                ncr_onhand = sum(
                    quant.quantity
                    for quant in quant_model.search(ncr_domain)
                )
                # Other live NCRs sharing this quarantine pool already
                # own their batches in it: their demand is not ours to
                # claim as "already there" (sequential double-count).
                others = self.env["matiamobility.ncr.line"].search(
                    [
                        ("product_id", "=", line.product_id.id),
                        ("lot_id", "=", line.lot_id.id or False),
                        ("ncr_id", "!=", self.id),
                        ("ncr_id.track_stock", "=", True),
                        (
                            "ncr_id.ncr_location_id",
                            "=",
                            self.ncr_location_id.id,
                        ),
                        "|",
                        ("ncr_id.state", "in", ("submitted", "decided")),
                        "&",
                        ("ncr_id.state", "=", "draft"),
                        ("ncr_id.segregated", "=", True),
                    ]
                )
                # Split parents hold no stock themselves (children do);
                # a preseeded child of a not-yet-split parent does not
                # exempt the parent's own claim.
                others = others.filtered(
                    lambda ln: not (
                        ln.ncr_id.decision == "split"
                        and ln.ncr_id._split_child_ids()
                    )
                )
                other_claim = sum(
                    other.uom_id._compute_quantity(
                        other.product_uom_qty, line.product_id.uom_id
                    )
                    for other in others
                )
                effective = (
                    ncr_onhand - claimed.get(claim_key, 0.0) - other_claim
                )
                if effective >= needed:
                    # Quarantined already (setup counts, no segregation
                    # move on record): keep it there, pull nothing.
                    part = "%s x %s" % (
                        line.product_uom_qty,
                        line.product_id.display_name,
                    )
                    if line.lot_id:
                        part = "%s (%s)" % (
                            part,
                            line.lot_id.display_name,
                        )
                    already_there.append(part)
                    claimed[claim_key] = claimed.get(claim_key, 0.0) + needed
                    continue
                gap = needed - max(effective, 0.0)
                available = available_qty_at(
                    self.env,
                    line.product_id,
                    line.origin_location_id,
                    line.lot_id,
                )
                if available < gap:
                    freed_all.extend(
                        free_reservations(
                            self.env,
                            line.product_id,
                            gap,
                            line.origin_location_id,
                            line.lot_id,
                        )
                    )
                    available = available_qty_at(
                        self.env,
                        line.product_id,
                        line.origin_location_id,
                        line.lot_id,
                    )
                if available < gap:
                    raise UserError(
                        self.env._(
                            "Only %(avail)s of %(product)s is on hand in "
                            "%(loc)s; lower the quantity or pick another "
                            "source.",
                            avail=available,
                            product=line.product_id.display_name,
                            loc=line.origin_location_id.display_name,
                        )
                    )
                move_qty = line.product_id.uom_id._compute_quantity(
                    gap, line.uom_id
                )
                move = self._make_internal_move(
                    line.product_id,
                    move_qty,
                    line.uom_id,
                    line.lot_id,
                    line.origin_location_id,
                    self.ncr_location_id,
                    self.name,
                )
                claimed[claim_key] = claimed.get(claim_key, 0.0) + needed
                # System stamps: the move above was just built from this
                # line (product, source, destination), so only the
                # system's own proof is elevated. User input keeps
                # flowing through the normal guards: the submit write
                # below stays unprivileged. A partial-gap move (the
                # rest was already quarantined) is not stamped: its
                # quantity alone would fail the exact link proof on a
                # later resubmit, while the claimed accounting above
                # re-derives the split from on-hand every time.
                if line.product_id.uom_id.compare(gap, needed) == 0:
                    line.sudo().write({"segregate_move_id": move.id})
            self.sudo().write({"segregated": True})
            body = self.env._(
                "Segregated %(count)d batch(es) to %(loc)s.",
                count=len(self.line_ids),
                loc=self.ncr_location_id.display_name,
            )
            if freed_all:
                body = "%s %s" % (
                    body,
                    self.env._(
                        "Reservations freed automatically to cover the "
                        "NCR quantity: %(docs)s.",
                        docs=", ".join(sorted(set(freed_all))),
                    ),
                )
            if already_there:
                body = "%s %s" % (
                    body,
                    self.env._(
                        "Already in %(loc)s, not moved again: %(lines)s.",
                        loc=self.ncr_location_id.display_name,
                        lines=", ".join(already_there),
                    ),
                )
            self.message_post(body=body, subtype_xmlid="mail.mt_note")
            self._post_source_note(
                self.env._(
                    "NCR %(ncr)s segregated %(lines)s to %(loc)s.",
                    ncr=self.name,
                    lines=self._batch_summary(),
                    loc=self.ncr_location_id.display_name,
                )
            )
        except AccessError:
            raise UserError(
                self.env._(
                    "Inventory access is required to segregate %(ncr)s. "
                    "Ask your administrator for stock rights.",
                    ncr=self.name,
                )
            )
        except (UserError, ValidationError):
            raise
        except Exception as exc:
            raise UserError(
                self.env._(
                    "Could not segregate %(ncr)s: %(error)s.",
                    ncr=self.name,
                    error=exc,
                )
            )

    def _record_decision_history(self):
        """Append one immutable snapshot line for the current decision.

        Called once per recorded decision: the initial
        :meth:`action_decide`, every :meth:`action_redecide`, and the
        legacy submitted-split path in the split wizard (which decides
        without ``action_decide``). The split pick belongs to the
        parent NCR: children carry their own later decisions on their
        own lines. The live decision fields are already written when
        this runs, so it only mirrors them with the round at decision
        time (a repair re-decision already incremented the round; a
        split line carries the parent round). Access rights deny
        history creation to everyone, so this writes with elevated
        rights; the model guard still rejects forged contexts.

        :return: created history record (empty when no decision set).
        """
        self.ensure_one()
        if not self.decision:
            return self.env["matiamobility.ncr.decision.history"].browse()
        last = self.env["matiamobility.ncr.decision.history"].search(
            [("ncr_id", "=", self.id)],
            order="sequence desc, id desc",
            limit=1,
        )
        return self.env["matiamobility.ncr.decision.history"].sudo().with_context(
            ncr_decision_history=True
        ).create(
            {
                "ncr_id": self.id,
                "sequence": (last.sequence or 0) + 1,
                "decision": self.decision,
                "decision_note": self.decision_note or False,
                "decider_id": self.decider_id.id or False,
                "decide_date": self.decide_date or False,
                "rework_round": self.rework_round or 1,
                "return_type": self.return_type or False,
            }
        )

    @api.model
    def _backfill_decision_history(self):
        """Copy the current decision of decided NCRs into history.

        One line per decided or closed NCR without any line yet (the
        live fields mirror the latest decision, so they are the
        backfill source; 26-00089 included). Idempotent: reruns find
        the line and change nothing. The migration calls this; tests
        call it directly. Access rights deny history creation to
        everyone, so the lines are written with elevated rights.

        :return: number of lines created.
        """
        history_model = self.env["matiamobility.ncr.decision.history"]
        ncrs = self.with_context(active_test=False).search(
            [
                ("decision", "!=", False),
                ("state", "in", ["decided", "closed"]),
            ]
        )
        created = 0
        for ncr in ncrs:
            if history_model.search(
                [("ncr_id", "=", ncr.id)], limit=1
            ):
                continue
            history_model.sudo().with_context(
                ncr_decision_history=True
            ).create(
                {
                    "ncr_id": ncr.id,
                    "sequence": 1,
                    "decision": ncr.decision,
                    "decision_note": ncr.decision_note or False,
                    "decider_id": ncr.decider_id.id or False,
                    "decide_date": ncr.decide_date or False,
                    "rework_round": ncr.rework_round or 1,
                    "return_type": ncr.return_type or False,
                }
            )
            created += 1
        _logger.info("decision history backfill: %d lines", created)
        return created

    def _lock_for_button(self):
        """Serialize concurrent decide/redecide/close on this row.

        Same pattern as the repair finish: lock the NCR row, then
        re-read state/decision so a second click re-checks against
        the committed outcome instead of duplicating documents.

        :return: None.
        """
        self.ensure_one()
        self.env.cr.execute(
            "SELECT state, decision FROM matiamobility_ncr "
            "WHERE id = %s FOR UPDATE",
            (self.id,),
        )
        self.invalidate_recordset(["state", "decision"])

    def action_decide(self, options=None):
        """Record the decision and move to decided (manager only).

        Locks containment and evaluation, and creates the ready
        execution documents (confirmed transfer, draft scraps, rework
        jobs) so no decision stays unexecuted. A receipt-based vendor return moves
        stock back to source and leaves a note on the receipt chatter;
        the warehouse completes the standard Return there (the decider
        is often not the returner, so no wizard is forced open).

        :param options: decision inputs; a ``salvage_line_ids`` entry
            (recovered-parts value dicts) replaces the scrap salvage
            lines after the decision documents are prepared. Without
            the key, lines saved earlier (wizard Save) stay. Any
            non-scrap decision clears saved salvage lines.
        :return: True.
        """
        self.ensure_one()
        old_status = self.execution_status
        # Suppress per-write execution notifications inside this
        # transaction (transient statuses); the final status fires
        # once below, next to the decide stage mail.
        self = self.with_context(ncr_exec_notify_suppress=True)
        self._lock_for_button()
        self._check_ncr_stock()
        self.with_context(ncr_button="decide").write(
            {
                "state": "decided",
                "decider_id": self.env.user.id,
                "decide_date": fields.Date.context_today(self),
            }
        )
        self._record_decision_history()
        self.with_context(ncr_execution=True)._prepare_decision_moves()
        options = dict(options or {})
        if self.decision == "scrap":
            if "salvage_line_ids" in options:
                self._sync_salvage_lines(options["salvage_line_ids"])
        else:
            self._clear_salvage_lines()
        try:
            self.activity_feedback(["mail.mail_activity_data_todo"])
        except Exception:
            _logger.warning(
                "Decision to-do feedback skipped for %s", self.name,
                exc_info=True,
            )
        self._notify_stage("decide")
        self.with_context(ncr_exec_notify_suppress=False)._notify_exec_change(
            old_status, self.execution_status
        )
        return True

    def _split_child_ids(self):
        """Children created by splitting (not removed-part follow-ups).

        Removed-part follow-ups also carry ``parent_id``, but each is
        tracked on its rework line (``child_ncr_id``); only the
        remaining children force the Split decision. Without this
        distinction a rework NCR with a removed part could never
        record a new decision.

        @return: split child NCRs (maybe empty).
        """
        self.ensure_one()
        followups = self.rework_job_ids.mapped(
            "consumption_ids.child_ncr_id"
        )
        return self.child_ids.filtered(
            lambda child: child.id not in followups.ids
        )

    def action_open_redecide(self):
        """Open the new-decision wizard on a decided repair NCR.

        Manager or administrator only; the NCR must be decided with a
        repair decision. The wizard collects the new decision and its
        inputs — the decision itself can only change through the wizard
        confirm (a forged direct write is rejected in :meth:`write`).

        :return: wizard window action.
        :raises UserError: when the caller is neither a manager nor an
            administrator, or the NCR is not a decided repair.
        """
        self.ensure_one()
        if not self.env.user._is_ncr_manager_or_admin():
            raise UserError(
                self.env._(
                    "Only the NCR Manager group can record a new "
                    "decision on %(ncr)s.",
                    ncr=self.name,
                )
            )
        if self.state != "decided" or self.decision != "rework":
            raise UserError(
                self.env._(
                    "A new decision needs a decided repair NCR "
                    "(current: %(state)s).",
                    state=self._state_label(self.state),
                )
            )
        if self._split_child_ids():
            raise UserError(
                self.env._(
                    "NCR %(ncr)s already has child NCRs; its decision "
                    "must stay Split.",
                    ncr=self.name,
                )
            )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Record New Decision on %s", self.name),
            "res_model": "matiamobility.ncr.decide.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_ncr_id": self.id, "default_mode": "redecide"},
        }

    def _check_redecide_requirements(self, new_decision, vals):
        """Validate a re-decision (preconditions plus new inputs).

        Runs before the re-decision writes (button path) and again in
        :meth:`write` for the same context (RPC fallback), so a forged
        context with invalid content fails the same way. Unspecified
        fields fall back to the stored record, except the new
        rationale, which must always be written fresh.

        :param new_decision: the requested decision key.
        :param vals: new values being written.
        :raises UserError: naming the first blocker or every missing
            verification item.
        """
        self.ensure_one()

        def eff(field):
            """Resolve a field from new values or the stored record."""
            if field in vals:
                return vals[field]
            current = self[field]
            if isinstance(current, models.Model):
                if self._fields[field].type == "many2one":
                    return current.id or False
                return current
            return current

        if not self.env.user._is_ncr_manager_or_admin():
            raise UserError(
                self.env._(
                    "Only the NCR Manager group can record a new "
                    "decision on %(ncr)s.",
                    ncr=self.name,
                )
            )
        if self.state != "decided" or self.decision != "rework":
            raise UserError(
                self.env._(
                    "A new decision needs a decided repair NCR "
                    "(current: %(state)s).",
                    state=self._state_label(self.state),
                )
            )
        if self._split_child_ids():
            raise UserError(
                self.env._(
                    "NCR %(ncr)s already has child NCRs; its decision "
                    "must stay Split.",
                    ncr=self.name,
                )
            )
        open_jobs = self.rework_job_ids.filtered(
            lambda job: job.state in ("open", "in_progress")
        )
        if open_jobs:
            raise UserError(
                self.env._(
                    "Finish or cancel the open repair jobs first: %(jobs)s.",
                    jobs=", ".join(open_jobs.mapped("name")),
                )
            )
        missing = []
        # A cancelled job never verified its batch, so the mirror
        # verdict stays empty on purpose (it must not launder a pass).
        # The new decision rationale is the record for such rounds:
        # skip the verification quartet instead of dead-ending the
        # manager with fields no UI surface can fill.
        round_cancelled = self.rework_job_ids.filtered(
            lambda job: job.round == self.rework_round
            and job.state == "cancelled"
        )
        # Legacy rounds finished before verdicts moved to the finish
        # wizard: no job carries a verdict to mirror from, and the
        # quartet has no UI surface. The new decision rationale is
        # the record, same as the cancelled-round carve-out.
        round_jobs = self.rework_job_ids.filtered(
            lambda job: job.round == self.rework_round
        )
        legacy_unmirrored = bool(round_jobs) and not any(
            job.verify_verdict for job in round_jobs
        )
        if not round_cancelled and not legacy_unmirrored:
            if self._is_empty_text(eff("rework_verification")):
                missing.append(self.env._("Re-Verification Findings"))
            if not eff("rework_verified_by"):
                missing.append(self.env._("Re-Verified By"))
            if not eff("rework_verify_date"):
                missing.append(self.env._("Re-Verification Date"))
            if not eff("rework_verdict"):
                missing.append(self.env._("Re-Verification Verdict"))
        if missing:
            raise UserError(
                self.env._(
                    "Before recording a new decision, fill in: %(fields)s.",
                    fields=", ".join(missing),
                )
            )
        if new_decision not in self._REDECIDE_TARGETS:
            raise UserError(
                self.env._(
                    "Unknown new decision: %(decision)s.",
                    decision=new_decision,
                )
            )
        if new_decision in ("return_stock", "vendor_return") and not eff(
            "track_stock"
        ):
            raise UserError(
                self.env._(
                    "Stock-free NCRs (removed part) can only be "
                    "scrapped or repaired; no stock moves exist."
                )
            )
        note = vals.get("decision_note")
        if self._is_empty_text(note):
            raise UserError(
                self.env._(
                    "Before recording a new decision, fill in: %(fields)s.",
                    fields=self.env._("Decision Justification"),
                )
            )
        if new_decision == "split":
            # Same readiness as the decide gate: splitting must be
            # able to run (splittable quantity, final description and
            # containment) or the parent dead-ends decided-as-split
            # with no children and no way back.
            self._check_split_ready()
        if new_decision == "vendor_return":
            if eff("supplier_related") != "yes" or not eff("vendor_id"):
                raise UserError(
                    self.env._(
                        "Before recording a new decision, fill in: %(fields)s.",
                        fields=self.env._("Vendor"),
                    )
                )
            if not eff("return_type"):
                raise UserError(
                    self.env._(
                        "Before recording a new decision, fill in: %(fields)s.",
                        fields=self.env._("Return Type"),
                    )
                )
            self._check_vendor_return_eligible(vals)
        if new_decision == "rework":
            if self._is_empty_text(eff("rework_instructions")):
                raise UserError(
                    self.env._(
                        "Before recording a new decision, fill in: %(fields)s.",
                        fields=self.env._("Repair Instructions"),
                    )
                )
            if self._is_empty_text(eff("rework_adverse_effect")):
                raise UserError(
                    self.env._(
                        "Before recording a new decision, fill in: %(fields)s.",
                        fields=self.env._("Evaluation of any Adverse Effect"),
                    )
                )
        if new_decision != "rework" and self.track_stock:
            self._check_ncr_stock()
            if (
                self.return_picking_id
                and self.return_picking_id.exists()
                and self.return_picking_id.state == "done"
            ):
                raise UserError(
                    self.env._(
                        "Decision transfer %(picking)s is already "
                        "validated; a new decision cannot reuse it. Open "
                        "a new NCR if a correction is needed.",
                        picking=self.return_picking_id.name,
                    )
                )
            for line in self.line_ids:
                if (
                    line.closing_move_id
                    and line.closing_move_id.exists()
                    and line.closing_move_id.state == "done"
                ):
                    raise UserError(
                        self.env._(
                            "Decision transfer %(picking)s is already "
                            "validated; a new decision cannot reuse it. "
                            "Open a new NCR if a correction is needed.",
                            picking=self.return_picking_id.name
                            or line.closing_move_id.reference
                            or "",
                        )
                    )

    def action_redecide(self, new_decision, options=None):
        """Record a new decision on a decided repair NCR (manager or administrator).

        The NCR stays decided; the decision, its rationale, and the
        decision stamps move while history stays: consumed parts,
        labor, and finished repair jobs are never touched, and the
        previous decider stays in chatter. A new repair decision
        starts a fresh round (same pattern as the round button, so no
        job opens twice); any other new decision rebuilds its ready
        execution documents through the same helpers the decision
        uses — created ready, never auto-validated.

        :param new_decision: one of return_stock, scrap,
            vendor_return, or rework (another repair round).
        :param options: decision inputs (new rationale plus the new
            decision's fields: return type, repair instructions,
            vendor answer, and -- for a scrap re-decision -- the
            ``salvage_line_ids`` recovered-parts value dicts).
        :return: True.
        :raises UserError: on missing rights, wrong state, open jobs,
            missing verification, missing new inputs, or an already
            validated execution transfer.
        """
        self.ensure_one()
        old_status = self.execution_status
        # Suppress per-write execution notifications inside this
        # transaction (transient statuses); the final status fires
        # once below, next to the decide stage mail.
        self = self.with_context(ncr_exec_notify_suppress=True)
        self._lock_for_button()
        options = dict(options or {})
        if (
            new_decision == "rework"
            and self._is_empty_text(options.get("decision_note"))
            and not self._is_empty_text(options.get("rework_adverse_effect"))
        ):
            # Repair hides the rationale input: the adverse effect is the
            # rationale (same copy the decide wizard makes, for direct
            # API callers that send only the visible repair inputs).
            options["decision_note"] = options.get("rework_adverse_effect")
        labels = dict(
            self._fields["decision"]._description_selection(self.env)
        )
        old_decision = self.decision
        today = fields.Date.context_today(self)
        redecider = self.env.user
        old_decider = self.decider_id
        old_date = self.decide_date
        old_note = self.decision_note
        self._check_redecide_requirements(
            new_decision,
            dict(options, decision=new_decision),
        )
        try:
            if new_decision != "rework" and self.return_picking_id:
                picking = self.return_picking_id
                if picking.exists() and picking.state != "cancel":
                    picking.action_cancel()
                self.with_context(ncr_execution=True).write(
                    {"return_picking_id": False}
                )
                for line in self.line_ids:
                    if line.closing_move_id:
                        line.with_context(ncr_execution=True).write(
                            {"closing_move_id": False}
                        )
            redecide_vals = {
                "decision": new_decision,
                "decision_note": options.get("decision_note"),
                "decider_id": redecider.id,
                "decide_date": today,
            }
            for field in (
                "return_type",
                "rework_instructions",
                "rework_adverse_effect",
                "supplier_related",
                "vendor_id",
                "receipt_picking_id",
            ):
                if field in options:
                    redecide_vals[field] = options[field]
            if new_decision != "vendor_return":
                redecide_vals["return_type"] = False
                redecide_vals["receipt_picking_id"] = False
            # The decision write comes BEFORE the round reset: the
            # write-path re-validation must still see the filled
            # verification (clearing first would fail the same gate
            # and roll the whole transaction back).
            self.with_context(ncr_redecide=True).write(redecide_vals)
            if new_decision == "rework":
                self.with_context(ncr_rework_round=True).write(
                    {
                        "rework_round": self.rework_round + 1,
                        "rework_verification": False,
                        "rework_verified_by": False,
                        "rework_verify_date": False,
                        "rework_verdict": False,
                    }
                )
            self._record_decision_history()
            self.with_context(ncr_execution=True)._prepare_decision_moves()
            if new_decision == "scrap":
                if "salvage_line_ids" in options:
                    self._sync_salvage_lines(
                        options["salvage_line_ids"]
                    )
            else:
                self._clear_salvage_lines()
        except AccessError:
            raise UserError(
                self.env._(
                    "Inventory access is required to record a new "
                    "decision on %(ncr)s. Ask your administrator for "
                    "stock rights.",
                    ncr=self.name,
                )
            )
        except (UserError, ValidationError):
            raise
        except Exception as exc:
            _logger.exception(
                "Re-deciding NCR %s failed unexpectedly", self.name
            )
            raise UserError(
                self.env._("Recording a new decision on %(ncr)s failed: %(error)s",
                  ncr=self.name, error=exc)
            )
        self.message_post(
            body=self.env._(
                "Decision changed from %(old)s to %(new)s by %(user)s.",
                old=labels.get(old_decision, old_decision),
                new=labels.get(new_decision, new_decision),
                user=redecider.display_name,
            ),
            subtype_xmlid="mail.mt_note",
        )
        if old_decider.exists() or old_date or old_note:
            self.message_post(
                body=self.env._(
                    "Previously decided by %(decider)s on %(date)s: "
                    "%(note)s.",
                    decider=old_decider.display_name
                    if old_decider.exists()
                    else "-",
                    date=old_date or "-",
                    note=old_note or "-",
                ),
                subtype_xmlid="mail.mt_note",
            )
        self._notify_stage("decide")
        self.with_context(ncr_exec_notify_suppress=False)._notify_exec_change(
            old_status, self.execution_status
        )
        return True

    def action_close(self):
        """Verify the decision's execution documents and close the NCR.

        Closing never moves stock. The decision already created its
        documents ready (confirmed transfer, draft scraps), and the
        warehouse completes them in
        Inventory (scrap orders, the decision transfer, or the
        receipt's standard return), so the decider and the executor stay
        separate people. Closing only verifies that everything is done:
        an unexecuted decision can never close.

        A missing document (deleted draft, or a record decided before
        this flow existed) is recreated ready here, never executed,
        so the warehouse still has the work — but it cannot be
        verified in the same transaction (verifying would roll the
        creation back and the next attempt would consume a fresh
        sequence number while the transfer list stays empty). The
        close therefore stops here with the new document open; the
        next close verifies it.

        :return: True, or the new execution document to validate.
        :raises UserError: when a document is missing or still open.
        """
        self.ensure_one()
        self._lock_for_button()
        if (
            not self.env.context.get("ncr_autoclose")
            and self.decision == "split"
            and self._split_child_ids()
        ):
            # Split parents normally close automatically when the last
            # child closes (see `_autoclose_split_parent`). If that
            # pass was skipped, a manual close may proceed once every
            # split child is closed and coverage verifies exactly;
            # otherwise the coverage error names the mismatch.
            if any(
                child.state != "closed"
                for child in self._split_child_ids()
            ):
                raise UserError(
                    self.env._(
                        "%(ncr)s is a split parent; it closes "
                        "automatically when its last child closes. "
                        "Close the child NCRs instead.",
                        ncr=self.name,
                    )
                )
            self._check_close_split()
        closable = self.with_context(ncr_execution=True)
        try:
            created = closable._prepare_missing_execution_documents()
            if created:
                closable.message_post(
                    body=self.env._(
                        "Execution documents for %(ncr)s were missing, "
                        "so they were created again as ready; validate "
                        "them in Inventory, then close %(ncr)s.",
                        ncr=self.name,
                    ),
                    subtype_xmlid="mail.mt_note",
                )
                return closable._open_execution_documents()
            if closable.decision in ("return_stock",) or (
                closable.decision == "vendor_return"
                and closable.return_picking_id
            ):
                closable._check_close_execution()
            elif closable.decision == "rework":
                # A repair decision never closes the NCR by itself (no
                # execution transfer belongs to it): the round verdict
                # routes to a new decision first. Same message as the
                # closed gate, naming the button.
                raise UserError(
                    self.env._(
                        "Record a new decision for %(ncr)s first "
                        "(Record New Decision), then close.",
                        ncr=closable.name,
                    )
                )
            elif closable.decision == "vendor_return":
                closable._receipt_return_coverage()
            elif closable.decision == "scrap":
                closable._check_close_scrap()
            elif closable.decision == "split":
                closable._check_close_split()
            else:
                raise UserError(self.env._("No decision set; cannot close."))
        except AccessError:
            # AccessError subclasses UserError, so this clause must come
            # first to keep the friendly inventory message.
            raise UserError(
                self.env._(
                    "Inventory access is required to close %(ncr)s. "
                    "Ask your administrator for stock rights.",
                    ncr=self.name,
                )
            )
        except (UserError, ValidationError):
            raise
        except Exception as exc:
            _logger.exception(
                "Closing NCR %s failed unexpectedly", self.name
            )
            raise UserError(
                self.env._("Closing %(ncr)s failed: %(error)s",
                  ncr=self.name, error=exc)
            )
        if (
            self.decision == "split"
            and self.execution_status == "children_closed"
        ):
            self._notify_stage("children_closed")
        self.with_context(ncr_button="close").write(
            {
                "state": "closed",
                "close_date": fields.Date.context_today(self),
                "closed_by": self.env.user.id,
            }
        )
        self._notify_stage("close")
        self._autoclose_split_parent()
        return True

    def _autoclose_split_parent(self):
        """Close the split parent when its last child just closed.

        Runs at the end of a child's :meth:`action_close`. The parent
        closes only when every sibling is closed and
        :meth:`_check_close_split` (children cover the parent lines
        exactly) passes; a mismatch leaves the parent open with a
        chatter note naming the blocker. The parent path writes
        directly instead of calling :meth:`action_close`, so the
        manual split-parent lock above cannot trigger and no
        recursion is possible. State writes mirror :meth:`action_close`
        (same ``ncr_button="close"`` gate).

        Split parents never have parents of their own (enforced at
        creation), so this closes at most one level up.

        :return: None.
        """
        self.ensure_one()
        parent = self.parent_id
        if (
            not parent
            or parent.decision != "split"
            or parent.state != "decided"
        ):
            return
        parent._lock_for_button()
        parent.invalidate_recordset(["state", "decision"])
        if parent.state != "decided":
            return
        if any(
            child.state != "closed" for child in parent._split_child_ids()
        ):
            return
        try:
            parent._check_close_split()
        except UserError as exc:
            parent.message_post(
                body=self.env._(
                    "Automatic close of %(ncr)s skipped: %(error)s.",
                    ncr=parent.name,
                    error=str(exc),
                ),
                subtype_xmlid="mail.mt_note",
            )
            return
        if parent.execution_status == "children_closed":
            parent._notify_stage("children_closed")
        parent.with_context(ncr_button="close").write(
            {
                "state": "closed",
                "close_date": fields.Date.context_today(parent),
                "closed_by": self.env.user.id,
            }
        )
        parent._notify_stage("close")
        parent.message_post(
            body=self.env._(
                "Closed automatically: the last child NCR closed and "
                "the split quantities match."
            ),
            subtype_xmlid="mail.mt_note",
        )

    def action_cancel(self):
        """Cancel a draft or submitted NCR and move the quantity back.

        Draft cancel stays reporter-or-manager; submitted cancel is
        manager-only (the ``write`` gate rejects a reporter cancel past
        draft). Stock-free follow-ups (removed part) have nothing to
        move back. Submitted NCRs return to cancelled the same way as
        drafts; the ``cancelled`` gate in :meth:`write` verifies the
        reversal, so a forged cancel without the moves is rejected.
        A never-segregated NCR moves nothing back (there is nothing
        to return).

        :return: True.
        """
        self.ensure_one()
        self._lock_for_button()
        if self.track_stock and self.segregated:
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
                        self.env._("Cancel %s", self.name),
                        origin_returned_move=line.segregate_move_id,
                    )
            except AccessError:
                raise UserError(
                    self.env._(
                        "Inventory access is required to cancel %(ncr)s.",
                        ncr=self.name,
                    )
                )
        self.with_context(ncr_button="cancel").write({"state": "cancelled"})
        if self.segregated:
            self.message_post(
                body=self.env._("Cancelled; quantity moved back to source."),
                subtype_xmlid="mail.mt_note",
            )
            self._post_source_note(
                self.env._(
                    "NCR %(ncr)s returned %(lines)s to %(loc)s.",
                    ncr=self.name,
                    lines=self._batch_summary(),
                    loc=self.source_location_id.display_name,
                )
            )
        else:
            # Never segregated: nothing was ever moved, so there is
            # nothing to move back (moving back blindly would fabricate
            # stock at the source).
            self.message_post(
                body=self.env._("Cancelled before segregation; no stock to move back."),
                subtype_xmlid="mail.mt_note",
            )
        self._notify_stage("cancel")
        return True

    # -- Closing implementations (private helpers are underscore-prefixed) -----
    def _repaired_lot_ids(self, line):
        """Lot ids proving a repaired batch is in the NCR location.

        A finished repair round rotates the lot (``243800`` becomes
        ``243800A``), so the original batch lot is gone from the NCR
        location while the repaired units sit there under the new lot.
        Both prove the batch is quarantined.

        :param line: ``matiamobility.ncr.line`` record (single).
        :return: sorted lot ids (original plus repaired lots of the
            line's done repair jobs; empty when the line is untracked).
        """
        ids = set()
        if line.lot_id:
            ids.add(line.lot_id.id)
            jobs = self.env["matiamobility.ncr.rework"].search(
                [
                    ("ncr_line_id", "=", line.id),
                    ("state", "=", "done"),
                    ("repaired_lot_id", "!=", False),
                ]
            )
            ids.update(jobs.mapped("repaired_lot_id").ids)
        return sorted(ids)

    def _next_repair_lot_name(self, product, old_lot):
        """Next repaired-lot name for an old lot (cross-NCR increment).

        The repair generation is read from history, not from the round:
        the root is the oldest ancestor lot (following each repaired
        lot back to the job that created it), and the suffix steps one
        letter past the current one (``X`` -> ``XA``, ``XA`` -> ``XB``).
        A lot with no repair history starts at ``A``. A taken candidate
        is skipped forward, so a manually created same-name lot can
        never be overwritten.

        :param product: ``product.product`` record (single).
        :param old_lot: ``stock.lot`` record being repaired (single).
        :return: free lot name string.
        """
        base = old_lot.name
        seen = {old_lot.id}
        current = old_lot
        while True:
            creator = self.env["matiamobility.ncr.rework"].search(
                [
                    ("repaired_lot_id", "=", current.id),
                    ("state", "=", "done"),
                ],
                order="id desc",
                limit=1,
            )
            if not creator or not creator.lot_id or creator.lot_id.id in seen:
                break
            base = creator.lot_id.name
            seen.add(creator.lot_id.id)
            current = creator.lot_id
        suffix = (
            old_lot.name[len(base):]
            if old_lot.name.startswith(base)
            else ""
        )
        candidate = base + _next_suffix(suffix)
        company_id = self.company_id.id or False
        while True:
            if company_id:
                domain = [
                    ("name", "=", candidate),
                    ("product_id", "=", product.id),
                    "|",
                    ("company_id", "=", company_id),
                    ("company_id", "=", False),
                ]
            else:
                domain = [
                    ("name", "=", candidate),
                    ("product_id", "=", product.id),
                    ("company_id", "=", False),
                ]
            if not self.env["stock.lot"].search(domain, limit=1):
                return candidate
            candidate = base + _next_suffix(candidate[len(base):])

    def _append_repair_note(self, lot, jobs):
        """Append the NCR repair note to a lot/serial Description.

        Existing content is never touched: the note is one added
        paragraph carrying the NCR number, the repair jobs, and the
        release date.

        :param lot: ``stock.lot`` record (single).
        :param jobs: repaired jobs proven by this lot (recordset).
        :return: None.
        """
        note = self.env._(
            "Repaired under %(ncr)s (%(jobs)s); released to stock "
            "on %(date)s.",
            ncr=self.name,
            jobs=", ".join(jobs.mapped("name")),
            date=fields.Date.context_today(self),
        )
        current = lot.note or ""
        lot.write(
            {"note": "%s<p>%s</p>" % (current, escape(note))}
        )

    def _rotate_repair_lots(self):
        """Open one repaired lot per repaired batch at return to stock.

        Repairs run on the original lot through every round; only the
        final return opens the new lot, once per NCR. A line whose done
        jobs already carry a repaired lot (rotated before this rule
        existed) reuses it instead of opening another. Serials keep
        theirs and only collect the NCR note; untracked lines need
        nothing.

        :return: None.
        """
        self.ensure_one()
        Quant = self.env["stock.quant"]
        for line in self.line_ids:
            jobs = self.env["matiamobility.ncr.rework"].search(
                [
                    ("ncr_line_id", "=", line.id),
                    ("state", "=", "done"),
                ],
                order="id",
            )
            if not jobs:
                continue
            tracking = line.product_id.tracking
            if tracking == "serial" and line.lot_id:
                self._append_repair_note(line.lot_id, jobs)
                continue
            if tracking != "lot" or not line.lot_id:
                continue
            stamped = jobs.filtered("repaired_lot_id")
            if stamped:
                new_lot = stamped.sorted("id", reverse=True)[:1].repaired_lot_id
                (jobs - stamped).with_context(ncr_return_rotation=True).write(
                    {"repaired_lot_id": new_lot.id}
                )
            else:
                # Two concurrent rotations can pick the same free
                # candidate; on the unique-name clash, step to the
                # next candidate (savepoint-scoped retry) instead of
                # surfacing a raw integrity error.
                new_lot = False
                for _attempt in range(10):
                    new_name = self._next_repair_lot_name(
                        line.product_id, line.lot_id
                    )
                    try:
                        with self.env.cr.savepoint():
                            new_lot = self.env["stock.lot"].create(
                                {
                                    "name": new_name,
                                    "product_id": line.product_id.id,
                                    "company_id": self.company_id.id,
                                    "note": line.lot_id.note or False,
                                }
                            )
                    except IntegrityError:
                        continue
                    break
                if not new_lot:
                    raise UserError(
                        self.env._(
                            "Could not allocate a repaired lot name "
                            "for %(product)s.",
                            product=line.product_id.display_name,
                        )
                    )
                qty = line.uom_id._compute_quantity(
                    line.product_uom_qty, line.product_id.uom_id
                )
                available = available_qty_at(
                    self.env,
                    line.product_id,
                    self.ncr_location_id,
                    line.lot_id,
                )
                if available < qty:
                    raise UserError(
                        self.env._(
                            "Only %(avail)s available for %(product)s in "
                            "%(loc)s.",
                            avail=available,
                            product=line.product_id.display_name,
                            loc=self.ncr_location_id.display_name,
                        )
                    )
                move = self._make_internal_move(
                    line.product_id,
                    line.product_uom_qty,
                    line.uom_id,
                    line.lot_id,
                    self.ncr_location_id,
                    self.ncr_location_id,
                    self.name,
                )
                Quant._update_available_quantity(
                    line.product_id,
                    self.ncr_location_id,
                    -qty,
                    lot_id=line.lot_id,
                )
                Quant._update_available_quantity(
                    line.product_id, self.ncr_location_id, qty, lot_id=new_lot
                )
                jobs.with_context(ncr_return_rotation=True).write(
                    {
                        "repaired_lot_id": new_lot.id,
                        "lot_move_id": move.id,
                    }
                )
                self._append_repair_note(new_lot, jobs)
            for job in jobs:
                self.message_post(
                    body=self.env._(
                        "Repair job %(job)s rotated %(qty)s %(unit)s from lot "
                        "%(old)s to new lot %(new)s (round %(round)d) in "
                        "%(loc)s.",
                        job=job.name,
                        qty=job.uom_id._compute_quantity(
                            job.product_uom_qty, job.product_id.uom_id
                        ),
                        unit=job.product_id.uom_id.display_name,
                        old=job.lot_id.name,
                        new=new_lot.name,
                        round=job.round,
                        loc=self.ncr_location_id.display_name,
                    ),
                    subtype_xmlid="mail.mt_note",
                )

    def _relabel_pairs(self):
        """Old-to-new lot pairs the warehouse must relabel (single).

        A return after repair moves the batch under its repaired lot,
        so the physical label on the part must change from the old lot
        to the new one. Serials keep theirs and untracked lines have
        none, so neither ever appears here.

        :return: list of ``(old name, new name)`` tuples.
        """
        self.ensure_one()
        pairs = []
        for line in self.line_ids:
            if not line.lot_id or line.product_id.tracking == "serial":
                continue
            move = line.closing_move_id
            if not move.exists():
                continue
            move_lot = move.move_line_ids[:1].lot_id
            if move_lot and move_lot.id != line.lot_id.id:
                pairs.append((line.lot_id.name, move_lot.name))
        return pairs

    def _check_ncr_stock(self):
        """Verify every line is still physically in the NCR location.

        Someone may have moved stock out manually since segregation.
        On-hand quantity is compared (NOT free stock): the decision
        transfer reserves NCR stock when assigned, and subtracting that
        reservation would self-block closing (the guard would see 0.0
        free even though the units are present and reserved for the
        closing move itself). A finished repair round rotates the lot,
        so repaired lots count next to the original batch lot.

        :raises UserError: listing the first short line in plain language.
        """
        if not self.track_stock:
            return
        quant_model = self.env["stock.quant"]
        # Aggregate demand per (product, batch lot): two lines of the
        # same lot must together fit the quarantined on-hand, not
        # each pass alone against the same pool.
        groups = {}
        for line in self.line_ids:
            key = (line.product_id.id, line.lot_id.id or False)
            group = groups.setdefault(
                key,
                {
                    "needed": 0.0,
                    "lots": set(),
                    "line": line,
                },
            )
            group["needed"] += line.uom_id._compute_quantity(
                line.product_uom_qty, line.product_id.uom_id
            )
            if line.lot_id:
                group["lots"].update(self._repaired_lot_ids(line))
        for group in groups.values():
            line = group["line"]
            domain = [
                ("product_id", "=", line.product_id.id),
                ("location_id", "=", self.ncr_location_id.id),
            ]
            if group["lots"]:
                domain.append(("lot_id", "in", sorted(group["lots"])))
            available = sum(
                quant.quantity
                for quant in quant_model.search(domain)
            )
            if line.product_id.uom_id.compare(available, group["needed"]) < 0:
                raise UserError(
                    self.env._(
                        "NCR location holds only %(avail)s of %(product)s; "
                        "fix it manually before closing %(ncr)s.",
                        avail=available,
                        product=line.product_id.display_name,
                        ncr=self.name,
                    )
                )

    def _is_receipt_return_flow(self):
        """Whether vendor return runs through the source receipt.

        True for vendor returns from a done incoming transfer without a
        standalone decision transfer: execution and closing follow the
        receipt's standard returns instead of ``return_picking_id``.

        :return: True when the receipt flow applies.
        """
        self.ensure_one()
        return bool(
            self._use_receipt_return() and not self.return_picking_id
        )

    def _receipt_return_shortfall(self):
        """First receipt-return shortfall, if any (shared check).

        Sums done return moves of the effective receipt per
        product/lot and requires them to cover this NCR plus every
        other decided or closed vendor-return NCR on the same receipt,
        so two NCRs can never close on the same returned units.
        Returns are pooled per receipt/product/lot: an unrelated
        return of the same product also counts, so keep vendor
        returns NCR-tracked.

        :return: (qty, product, receipt) of the first short batch, or
            None when everything is covered.
        """
        self.ensure_one()
        receipt = self._effective_return_receipt()
        done = {}
        returns = self.env["stock.picking"].search(
            [("return_id", "=", receipt.id), ("state", "=", "done")]
        )
        for ret in returns:
            for move in ret.move_ids:
                if move.state != "done":
                    continue
                for line in move.move_line_ids:
                    key = (line.product_id.id, line.lot_id.id or False)
                    done[key] = done.get(key, 0.0) + (
                        line.product_uom_id._compute_quantity(
                            line.quantity, line.product_id.uom_id
                        )
                    )
        required = {}
        claimants = self.env["matiamobility.ncr"].search(
            [
                ("decision", "=", "vendor_return"),
                ("state", "in", ("decided", "closed")),
                ("return_picking_id", "=", False),
                "|",
                ("picking_id", "=", receipt.id),
                ("receipt_picking_id", "=", receipt.id),
            ]
        )
        for ncr in claimants:
            # The claimant search already narrows to receipt-flow NCRs
            # without a decision transfer; only the effective receipt
            # still needs matching (a done incoming source counts the
            # same as the picked receipt).
            if ncr._effective_return_receipt().id != receipt.id:
                continue
            for batch in ncr.line_ids:
                key = (
                    batch.product_id.id,
                    batch.lot_id.id or False,
                )
                required[key] = required.get(key, 0.0) + (
                    batch.uom_id._compute_quantity(
                        batch.product_uom_qty,
                        batch.product_id.uom_id,
                    )
                )
        for (product_id, _lot_id), qty in sorted(required.items()):
            product = self.env["product.product"].browse(product_id)
            if product.uom_id.compare(done.get((product_id, _lot_id), 0.0), qty) < 0:
                return (
                    qty,
                    product,
                    receipt,
                )
        return None

    def _receipt_return_coverage(self):
        """Require done receipt returns covering every batch.

        Runs for the receipt flow at closing (button and write gate
        alike); see :meth:`_receipt_return_shortfall` for the rule.

        :raises UserError: naming the first short product.
        """
        shortfall = self._receipt_return_shortfall()
        if shortfall:
            qty, product, receipt = shortfall
            raise UserError(
                self.env._(
                    "No completed return covers %(qty)s x %(product)s "
                    "of receipt %(receipt)s; validate the vendor "
                    "return in Inventory first.",
                    qty=qty,
                    product=product.display_name,
                    receipt=receipt.display_name,
                )
            )

    def _decision_lot_for_line(self, line):
        """Lot a batch is expected to move under at the decision transfer.

        :param line: batch line record.
        :return: repaired lot of its done jobs, else its batch lot.
        """
        repaired = self.env["matiamobility.ncr.rework"].search(
            [
                ("ncr_line_id", "=", line.id),
                ("state", "=", "done"),
                ("repaired_lot_id", "!=", False),
            ],
            order="id desc",
            limit=1,
        ).repaired_lot_id
        return repaired or line.lot_id

    def _allowed_dest_ids(self):
        """Destinations a supplementary transfer may legitimately use.

        :return: set of location ids (line origins, vendor location).
        """
        self.ensure_one()
        dest_ids = set(self.line_ids.mapped("origin_location_id").ids)
        if self.decision == "vendor_return" and self.vendor_id:
            vendor_dest = self.vendor_id.property_stock_supplier
            if not vendor_dest:
                # Same fallback the standalone vendor branch creates.
                vendor_dest = self.env["stock.location"].search(
                    [
                        ("usage", "=", "supplier"),
                        "|",
                        ("company_id", "=", False),
                        ("company_id", "=", self.company_id.id),
                    ],
                    limit=1,
                    order="id",
                )
            if vendor_dest:
                dest_ids.add(vendor_dest.id)
        return dest_ids

    def _execution_done_by_key(self, picking):
        """Done quantities per (product, lot) across execution picks.

        Sums the primary picking plus origin-matched supplementary
        transfers sourced at the NCR location and destined for an
        allowed location, excluding transfers claimed by other NCRs.

        :param picking: primary decision transfer record.
        :return: dict ``(product_id, lot_id) -> qty`` in product unit.
        """
        self.ensure_one()
        done_by_key = {}
        allowed_dest = self._allowed_dest_ids()

        def _add_done(pick):
            for move in pick.move_ids:
                if move.location_dest_id.id not in allowed_dest:
                    continue
                for move_line in move.move_line_ids:
                    qty = move_line.quantity or 0.0
                    if move.product_uom != move.product_id.uom_id:
                        qty = move.product_uom._compute_quantity(
                            qty, move.product_id.uom_id
                        )
                    key = (
                        move.product_id.id,
                        move_line.lot_id.id or False,
                    )
                    done_by_key[key] = done_by_key.get(key, 0.0) + qty

        _add_done(picking)
        supplementary = self.env["stock.picking"].search(
            [
                ("origin", "=", self.name),
                ("state", "=", "done"),
                ("company_id", "=", self.company_id.id),
                ("location_id", "=", self.ncr_location_id.id),
                ("id", "!=", picking.id),
            ]
        )
        if supplementary:
            claimed_ids = self.env["matiamobility.ncr"].search(
                [
                    ("return_picking_id", "in", supplementary.ids),
                    ("id", "!=", self.id),
                ]
            ).mapped("return_picking_id").ids
            for extra in supplementary:
                if extra.id not in claimed_ids:
                    _add_done(extra)
        return done_by_key

    def _check_close_execution(self):
        """Require the decision transfer to be completed before closing.

        Runs in the ``closed`` gate (``write()``), so a forged close
        without the warehouse's validation is rejected with the same
        message as the button path. Coverage is checked per batch: a
        transfer validated with a backorder (or with a reduced quantity)
        does not cover the decision, so closing stops here.

        :raises UserError: when the transfer is missing, open, or short.
        """
        self.ensure_one()
        if not self.track_stock:
            return
        if self._is_receipt_return_flow():
            self._receipt_return_coverage()
            return
        picking = self.return_picking_id
        if not picking.exists():
            raise UserError(
                self.env._(
                    "No decision transfer on %(ncr)s; record it "
                    "again.",
                    ncr=self.name,
                )
            )
        if picking.state != "done":
            raise UserError(
                self.env._(
                    "Decision transfer %(picking)s is still open; validate"
                    " it in Inventory, then close %(ncr)s.",
                    picking=picking.name,
                    ncr=self.name,
                )
            )
        # Coverage is checked per (move, lot): core merges same-product
        # moves of one picking into a single move (one per lot line), so
        # several batches may legitimately share one closing move as
        # long as each batch lot is covered by its own done quantity.
        required = {}
        for line in self.line_ids:
            move = line.closing_move_id
            expected_lot = self._decision_lot_for_line(line)
            if not move.exists() and expected_lot:
                # Self-heal pickings prepared before lot-based linking:
                # a merged move was only linked to the first batch.
                for candidate in picking.move_ids:
                    if candidate.move_line_ids.filtered(
                        lambda ml: ml.lot_id == expected_lot
                    ):
                        move = candidate
                        line.closing_move_id = candidate.id
                        break
            if not move.exists():
                raise UserError(
                    self.env._(
                        "No decision move for %(product)s on %(ncr)s; "
                        "record the decision again.",
                        product=line.product_id.display_name,
                        ncr=self.name,
                    )
                )
            needed = line.product_uom_qty
            if line.product_id.uom_id != line.uom_id:
                needed = line.uom_id._compute_quantity(
                    needed, line.product_id.uom_id
                )
            key = (
                line.product_id.id,
                expected_lot.id if expected_lot else False,
            )
            entry = required.setdefault(
                key,
                {
                    "qty": 0.0,
                    "rounding": line.product_id.uom_id.rounding,
                    "product": line.product_id,
                },
            )
            entry["qty"] += needed
        # Supplementary transfers recreated after a partial
        # validation carry this NCR's origin: their done quantities
        # complete the coverage (never another NCR's transfer).
        done_by_key = self._execution_done_by_key(picking)
        for key, entry in required.items():
            done = done_by_key.get(key, 0.0)
            if float_compare(
                done,
                entry["qty"],
                precision_rounding=entry["rounding"],
            ) < 0:
                raise UserError(
                    self.env._(
                        "Decision transfer %(picking)s covers %(done)s of "
                        "%(needed)s %(product)s; complete the transfer "
                        "before closing %(ncr)s.",
                        picking=picking.name,
                        done=done,
                        needed=entry["qty"],
                        product=entry["product"].display_name,
                        ncr=self.name,
                    )
                )

    def _check_close_scrap(self):
        """Require every batch scrap order to be done before closing.

        Runs in the ``closed`` gate (``write()``), mirroring the button
        path so a forged close cannot skip scrapping. The scrapped
        quantity must cover the batch: a scrap validated with a smaller
        quantity leaves nonconforming stock behind, so closing stops.

        :raises UserError: when a scrap order is missing, open, or short.
        """
        self.ensure_one()
        if not self.track_stock:
            return
        seen = set()
        # Supplementary scraps are a shared pool per batch sequence:
        # each unit of pool quantity may cover only one line's
        # shortfall, consumed in line order (never double-counted
        # across sibling lines of the same product/lot).
        extras_remaining = {}
        for line in self.line_ids:
            scrap = line.scrap_id
            if not scrap.exists():
                raise UserError(
                    self.env._(
                        "No scrap order for %(product)s on %(ncr)s; record "
                        "the decision again.",
                        product=line.product_id.display_name,
                        ncr=self.name,
                    )
                )
            if scrap.id in seen:
                raise UserError(
                    self.env._(
                        "Scrap %(scrap)s is linked to more than one batch "
                        "on %(ncr)s; link one scrap order per batch.",
                        scrap=scrap.name,
                        ncr=self.name,
                    )
                )
            seen.add(scrap.id)
            # The linked scrap must be THIS batch's scrap: same
            # product, scrapped from the NCR location, under the
            # batch (or repaired) lot, and not claimed by another
            # NCR's line. A foreign done scrap never closes this NCR.
            expected_lots = self._repaired_lot_ids(line)
            claimed_elsewhere = self.env["matiamobility.ncr.line"].search(
                [("scrap_id", "=", scrap.id), ("id", "!=", line.id)],
                limit=1,
            )
            lot_ok = (
                scrap.lot_id.id in expected_lots
                if expected_lots
                else not scrap.lot_id
            )
            if (
                claimed_elsewhere
                or scrap.product_id.id != line.product_id.id
                or scrap.location_id.id != self.ncr_location_id.id
                or scrap.company_id.id != self.company_id.id
                or not lot_ok
            ):
                raise UserError(
                    self.env._(
                        "Scrap %(scrap)s is not the scrap order of "
                        "%(product)s on %(ncr)s; record the decision "
                        "again.",
                        scrap=scrap.name,
                        product=line.product_id.display_name,
                        ncr=self.name,
                    )
                )
            if scrap.state != "done":
                raise UserError(
                    self.env._(
                        "Scrap %(scrap)s is still a draft; validate it in "
                        "Inventory > Scrap Orders, then close %(ncr)s.",
                        scrap=scrap.name,
                        ncr=self.name,
                    )
                )
            done = scrap.scrap_qty
            if scrap.product_uom_id != line.uom_id:
                done = scrap.product_uom_id._compute_quantity(
                    done, line.uom_id
                )
            # Supplementary scraps created for a partial validation
            # carry this NCR's origin: their done quantities add to
            # this batch's coverage (never another NCR's scrap).
            extra_domain = [
                ("origin", "=", self.name),
                ("state", "=", "done"),
                ("product_id", "=", line.product_id.id),
                ("location_id", "=", self.ncr_location_id.id),
                ("company_id", "=", self.company_id.id),
                ("id", "!=", scrap.id),
            ]
            if expected_lots:
                extra_domain.append(("lot_id", "in", expected_lots))
            else:
                extra_domain.append(("lot_id", "=", False))
            # Sibling batches' own scraps belong to those batches:
            # only unlinked (repointed-away) former primaries and
            # true supplementaries of THIS batch may add coverage.
            extra_domain.append(
                ("id", "not in", self.line_ids.mapped("scrap_id").ids)
            )
            extras = self.env["stock.scrap"].search(extra_domain)
            if extras:
                claimed_ids = self.env["matiamobility.ncr.line"].search(
                    [
                        ("scrap_id", "in", extras.ids),
                        ("ncr_id", "!=", self.id),
                    ]
                ).mapped("scrap_id").ids
                for extra in extras:
                    if extra.id in claimed_ids:
                        continue
                    remaining = extras_remaining.get(
                        extra.id, extra.scrap_qty
                    )
                    if remaining <= 0:
                        continue
                    qty = remaining
                    if extra.product_uom_id != line.uom_id:
                        qty = extra.product_uom_id._compute_quantity(
                            qty, line.uom_id
                        )
                    shortfall = line.product_uom_qty - done
                    if shortfall <= 0:
                        break
                    take = min(qty, shortfall)
                    done += take
                    spent = (
                        extra.product_uom_id._compute_quantity(
                            take, extra.product_uom_id
                        )
                        if extra.product_uom_id == line.uom_id
                        else line.uom_id._compute_quantity(
                            take, extra.product_uom_id
                        )
                    )
                    extras_remaining[extra.id] = remaining - spent
            if float_compare(
                done,
                line.product_uom_qty,
                precision_rounding=line.uom_id.rounding,
            ) < 0:
                raise UserError(
                    self.env._(
                        "Scrap %(scrap)s covers %(done)s of %(needed)s "
                        "%(product)s; scrap the full batch before closing "
                        "%(ncr)s.",
                        scrap=scrap.name,
                        done=done,
                        needed=line.product_uom_qty,
                        product=line.product_id.display_name,
                        ncr=self.name,
                    )
                )

    def _prepare_missing_execution_documents(self):
        """Recreate execution documents that are missing (never execute).

        Decision-time creation is the normal path; this rescue covers
        a draft that was deleted, or a record decided before the flow
        existed. The documents land ready again: the warehouse
        completes them in Inventory and a later close verifies them,
        so closing still moves no stock.

        :return: True when at least one document was created.
        """
        self.ensure_one()
        if self.state != "decided" or not self.track_stock:
            return False
        if self.decision == "scrap":
            return self._prepare_scrap()
        elif self.decision in ("return_stock", "vendor_return"):
            if self._is_receipt_return_flow():
                return False
            if (
                self.return_picking_id
                and self.return_picking_id.state == "cancel"
            ):
                # A cancelled transfer can never be validated; unlock a
                # fresh document so the warehouse still has the work.
                self.return_picking_id = False
            remaining_by_key = None
            required_by_key = {}
            if (
                self.return_picking_id
                and self.return_picking_id.state == "done"
            ):
                # Done but short (partial validation/backorder):
                # recreate the transfer carrying only the missing
                # remainder, so validating it can never move the
                # already-returned units a second time. Closing sums
                # every origin-matched done transfer.
                try:
                    self._check_close_execution()
                except UserError:
                    done_by_key = self._execution_done_by_key(
                        self.return_picking_id
                    )
                    for line in self.line_ids:
                        needed = line.product_uom_qty
                        if line.uom_id != line.product_id.uom_id:
                            needed = line.uom_id._compute_quantity(
                                needed, line.product_id.uom_id
                            )
                        expected_lot = self._decision_lot_for_line(line)
                        key = (
                            line.product_id.id,
                            expected_lot.id if expected_lot else False,
                        )
                        required_by_key[key] = (
                            required_by_key.get(key, 0.0) + needed
                        )
                    # A partial validation may already have spawned
                    # a backorder carrying the rest: its demand is
                    # pending coverage, not missing quantity. Core
                    # backorder moves may carry no move lines (the
                    # lot split is lost), so lot-less pending demand
                    # is allocated across this product's still-missing
                    # lot keys instead of being keyed to False.
                    preliminary = {
                        key: max(
                            qty - done_by_key.get(key, 0.0), 0.0
                        )
                        for key, qty in required_by_key.items()
                    }
                    pending_pickings = self.env["stock.picking"].search(
                        [
                            ("origin", "=", self.name),
                            ("state", "not in", ("done", "cancel")),
                            ("company_id", "=", self.company_id.id),
                            (
                                "location_id",
                                "=",
                                self.ncr_location_id.id,
                            ),
                            ("id", "!=", self.return_picking_id.id),
                        ],
                        order="id",
                    )
                    allowed_dest = self._allowed_dest_ids()
                    contributing_pickings = self.env["stock.picking"]
                    for pending in pending_pickings:
                        for move in pending.move_ids:
                            if (
                                move.location_dest_id.id
                                not in allowed_dest
                            ):
                                continue
                            pending_qty = move.product_uom_qty
                            if (
                                move.product_uom
                                != move.product_id.uom_id
                            ):
                                pending_qty = (
                                    move.product_uom._compute_quantity(
                                        pending_qty,
                                        move.product_id.uom_id,
                                    )
                                )
                            move_lots = move.move_line_ids.mapped(
                                "lot_id"
                            )
                            if not move_lots and move.move_orig_ids:
                                move_lots = (
                                    move.move_orig_ids.mapped(
                                        "move_line_ids.lot_id"
                                    )
                                )
                            allocations = []
                            if len(move_lots) == 1:
                                allocations = [
                                    (
                                        (
                                            move.product_id.id,
                                            move_lots.id,
                                        ),
                                        pending_qty,
                                    )
                                ]
                            else:
                                # Multi-lot pending move: allocate by
                                # its own move-line lot quantities
                                # first, greedy remainder after.
                                per_lot = {}
                                for move_line in move.move_line_ids:
                                    if not move_line.lot_id:
                                        continue
                                    line_qty = (
                                        move_line.quantity
                                        or move_line.reserved_uom_quantity
                                        or 0.0
                                    )
                                    if line_qty <= 0:
                                        continue
                                    per_lot[move_line.lot_id.id] = (
                                        per_lot.get(move_line.lot_id.id, 0.0)
                                        + move_line.product_uom_id._compute_quantity(
                                            line_qty,
                                            move.product_id.uom_id,
                                        )
                                    )
                                allocated = sum(per_lot.values())
                                if allocated > 0:
                                    allocations = [
                                        (
                                            (move.product_id.id, lot_id),
                                            lot_qty,
                                        )
                                        for lot_id, lot_qty in per_lot.items()
                                    ]
                                    if allocated < pending_qty:
                                        allocations += [
                                            (key, pending_qty - allocated)
                                            for key in preliminary
                                            if key[0] == move.product_id.id
                                            and preliminary[key] > 0
                                        ]
                                else:
                                    allocations = [
                                        (key, pending_qty)
                                        for key in preliminary
                                        if key[0] == move.product_id.id
                                        and preliminary[key] > 0
                                    ]
                            for pkey, cap_qty in allocations:
                                if pending_qty <= 0:
                                    break
                                applied = min(
                                    cap_qty,
                                    pending_qty,
                                    preliminary.get(pkey, 0.0),
                                )
                                if applied > 0:
                                    contributing_pickings |= pending
                                preliminary[pkey] = (
                                    preliminary.get(pkey, 0.0) - applied
                                )
                                pending_qty -= applied
                    remaining_by_key = preliminary
                    if all(
                        qty <= 0 for qty in remaining_by_key.values()
                    ):
                        if not contributing_pickings:
                            # Done quantities already cover the demand
                            # (the close failure is elsewhere): keep
                            # the primary link so a later Close never
                            # recreates the full quantity on top of it.
                            return False
                        # A contributing backorder already carries
                        # the rest: reopen it instead of duplicating.
                        self.return_picking_id = contributing_pickings[:1].id
                        return True
                    self.return_picking_id = False
                else:
                    return False
            before = (
                self.return_picking_id.id
                if self.return_picking_id
                else False
            )
            self._prepare_execution_picking(
                remaining_by_key=remaining_by_key
            )
            return bool(self.return_picking_id) and (
                self.return_picking_id.id != before
            )
        return False

    def _open_execution_documents(self):
        """Open the NCR's execution documents for validation.

        Used when closing recreates missing documents: the warehouse
        validates them in Inventory, then the next close verifies
        them. A return decision opens its transfer; scrap
        opens its scrap orders.

        :return: window action on the transfer or the scrap orders.
        """
        self.ensure_one()
        if self.return_picking_id:
            return {
                "type": "ir.actions.act_window",
                "name": self.env._("Decision Transfer"),
                "res_model": "stock.picking",
                "view_mode": "form",
                "res_id": self.return_picking_id.id,
            }
        scraps = self.line_ids.mapped("scrap_id")
        if scraps:
            return {
                "type": "ir.actions.act_window",
                "name": self.env._("Scrap Order"),
                "res_model": "stock.scrap",
                "view_mode": "list,form",
                "domain": [("id", "in", scraps.ids)],
            }
        return True

    def _check_cancel_reversal(self):
        """Require the segregated quantity to be moved back before cancel.

        Runs in the ``cancelled`` gate (``write()``). The cancel button
        moves every batch back first, linking each return to its
        segregation move; a forged cancel without those moves still
        finds no linked return and is rejected here. Returns are matched
        per NCR (not per location shelf), so other NCRs' stock in the
        shared NCR location never blocks this cancel. Lines migrated
        without a segregation link fall back to the shelf-holdings check.

        :raises UserError: when this NCR's quantity was not returned.
        """
        self.ensure_one()
        if (
            self.parent_id
            and self.parent_id.decision == "split"
            and self in self.parent_id._split_child_ids()
        ):
            # A cancelled split child can never close, so the parent
            # could never close either: finish the child instead.
            raise UserError(
                self.env._(
                    "A split child cannot be cancelled; close it instead."
                )
            )
        if not self.track_stock or not self.segregated:
            return
        quant_model = self.env["stock.quant"]
        move_model = self.env["stock.move"]
        for line in self.line_ids:
            needed = line.uom_id._compute_quantity(
                line.product_uom_qty, line.product_id.uom_id
            )
            if line.segregate_move_id:
                returns = move_model.search(
                    [
                        (
                            "origin_returned_move_id",
                            "=",
                            line.segregate_move_id.id,
                        ),
                        ("state", "=", "done"),
                    ]
                )
                returned = 0.0
                for move in returns:
                    if move.location_dest_id.id != (
                        line.origin_location_id.id
                    ):
                        continue
                    if line.lot_id:
                        for move_line in move.move_line_ids:
                            if move_line.lot_id.id != line.lot_id.id:
                                continue
                            returned += (
                                move_line.product_uom_id._compute_quantity(
                                    move_line.quantity,
                                    line.product_id.uom_id,
                                )
                        )
                    else:
                        returned += move.product_uom._compute_quantity(
                            move.quantity, line.product_id.uom_id
                        )
                if line.product_id.uom_id.compare(returned, needed) < 0:
                    raise UserError(
                        self.env._(
                            "NCR location still holds %(qty)s of %(product)s; "
                            "cancel through the button so the quantity moves back.",
                            qty=needed - returned,
                            product=line.product_id.display_name,
                        )
                    )
                continue
            domain = [
                ("product_id", "=", line.product_id.id),
                ("location_id", "=", self.ncr_location_id.id),
            ]
            if line.lot_id:
                domain.append(("lot_id", "=", line.lot_id.id))
            remaining = sum(
                quant.quantity - quant.reserved_quantity
                for quant in quant_model.search(domain)
            )
            # Other live NCRs' unstamped batches in the same shared
            # pool are not this record's to return: subtract their
            # claims before judging what this cancel left behind.
            others = self.env["matiamobility.ncr.line"].search(
                [
                    ("product_id", "=", line.product_id.id),
                    ("lot_id", "=", line.lot_id.id or False),
                    ("ncr_id", "!=", self.id),
                    ("ncr_id.track_stock", "=", True),
                    (
                        "ncr_id.ncr_location_id",
                        "=",
                        self.ncr_location_id.id,
                    ),
                    "|",
                    ("ncr_id.state", "in", ("submitted", "decided")),
                    "&",
                    ("ncr_id.state", "=", "draft"),
                    ("ncr_id.segregated", "=", True),
                ]
            ).filtered(
                lambda ln: not ln.segregate_move_id
                and not (
                    ln.ncr_id.decision == "split"
                    and ln.ncr_id._split_child_ids()
                )
            )
            other_claim = sum(
                other.uom_id._compute_quantity(
                    other.product_uom_qty, line.product_id.uom_id
                )
                for other in others
            )
            remaining = max(remaining - other_claim, 0.0)
            if line.product_id.uom_id.compare(remaining, 0.0) > 0:
                raise UserError(
                    self.env._(
                        "NCR location still holds %(qty)s of %(product)s; "
                        "cancel through the button so the quantity moves back.",
                        qty=remaining,
                        product=line.product_id.display_name,
                    )
                )

    # -- Decision-time execution (no unexecuted decision) --------------------------
    # Recording the decision immediately creates the execution documents
    # as ready: the confirmed decision transfer (return and
    # grandfathered vendor decisions) and draft scrap orders (rework
    # jobs are created too, with no stock moves of their own yet).
    # Ready transfers stay visible in Inventory until closing
    # completes them, so a decision can never silently stay unexecuted
    # (the 15-era "marked return, never executed" cases). Closing only
    # verifies and completes these documents. A rework decision opens
    # only repair jobs: the repaired units return through a later
    # return decision (Record New Decision), never through the repair
    # decision itself. Rework follows ISO 13485 §8.3.4:
    # documented instructions, adverse-effect assessment, and
    # re-verification before release; one rework job per batch is the
    # work record (no-BOM labor rework, traceable via origin).
    def _prepare_decision_moves(self):
        """Create ready execution documents for the recorded decision.

        Called by :meth:`action_decide` right after the decided write, in
        the same transaction, so a failure rolls everything back atomically.
        The decided-state check makes "no execution before decision"
        structural: no caller can prepare documents earlier.

        :raises UserError: when the decision is not recorded yet, or
            when operation types or locations are missing.
        """
        self.ensure_one()
        if self.state != "decided":
            raise UserError(
                self.env._(
                    "Execution documents for %(ncr)s can only be prepared "
                    "once the decision is recorded.",
                    ncr=self.name,
                )
            )
        if self.decision == "split":
            return
        if not self.track_stock:
            if self.decision == "rework":
                self._prepare_rework_jobs()
            return
        if self.decision == "scrap":
            self._prepare_scrap()
            return
        if self.decision == "rework":
            # A repair decision opens only repair jobs. The repaired
            # units return through a later return decision (Record New
            # Decision): repair rounds can repeat and the verdict can
            # still turn into scrap, so the return transfer belongs to
            # the decision that sends stock back, never to the repair.
            self._prepare_rework_jobs()
            return
        if self.decision == "return_stock":
            # Repairs run on the original lot through every round; only
            # the final return opens the single repaired lot per NCR
            # (serials keep theirs). The execution picking below then
            # pins the lot the warehouse must pick.
            self._rotate_repair_lots()
        self._prepare_execution_picking()

    def _prepare_scrap(self):
        """Create one draft scrap order per line (validated at closing).

        :return: True when at least one scrap order was created.
        """
        self.ensure_one()
        created = False
        scrap_model = self.env["stock.scrap"]
        # Supplementary pool consumption across lines: an existing
        # supplementary scrap may top up only one batch's shortfall.
        extras_remaining = {}
        for line in self.line_ids:
            # A repaired batch is scrapped under its repaired lot when
            # one exists (legacy finish-time rotation); otherwise the
            # original batch lot is scrapped: no new lot is ever opened
            # for a scrap decision.
            repaired = self.env["matiamobility.ncr.rework"].search(
                [
                    ("ncr_line_id", "=", line.id),
                    ("state", "=", "done"),
                    ("repaired_lot_id", "!=", False),
                ],
                order="id desc",
                limit=1,
            ).repaired_lot_id
            if line.scrap_id and line.scrap_id.state != "cancel":
                # Done but partial validation: top up with a
                # supplementary scrap for the shortfall and link it;
                # closing sums every origin-matched done scrap.
                # A cancelled primary falls through to a fresh draft.
                scrap = line.scrap_id
                if scrap.state == "done":
                    done_qty = scrap.scrap_qty
                    if scrap.product_uom_id != line.uom_id:
                        done_qty = scrap.product_uom_id._compute_quantity(
                            done_qty, line.uom_id
                        )
                    shortfall = line.product_uom_qty - done_qty
                    # Already-created supplementary scraps count too:
                    # same lot only, and never a sibling batch's own
                    # scrap (its quantity belongs to that batch).
                    others = scrap_model.search(
                        [
                            ("origin", "=", self.name),
                            ("state", "=", "done"),
                            ("product_id", "=", line.product_id.id),
                            ("location_id", "=", self.ncr_location_id.id),
                            ("company_id", "=", self.company_id.id),
                            ("lot_id", "=", repaired.id or line.lot_id.id or False),
                            ("id", "!=", scrap.id),
                            (
                                "id",
                                "not in",
                                self.line_ids.mapped("scrap_id").ids,
                            ),
                        ]
                    )
                    for extra in others:
                        remaining = extras_remaining.get(
                            extra.id, extra.scrap_qty
                        )
                        if remaining <= 0 or shortfall <= 0:
                            continue
                        extra_qty = remaining
                        if extra.product_uom_id != line.uom_id:
                            extra_qty = (
                                extra.product_uom_id._compute_quantity(
                                    extra_qty, line.uom_id
                                )
                            )
                        take = min(extra_qty, shortfall)
                        shortfall -= take
                        spent = (
                            take
                            if extra.product_uom_id == line.uom_id
                            else line.uom_id._compute_quantity(
                                take, extra.product_uom_id
                            )
                        )
                        extras_remaining[extra.id] = remaining - spent
                    if shortfall > 0:
                        line.scrap_id = scrap_model.create(
                            {
                                "product_id": line.product_id.id,
                                "product_uom_id": line.uom_id.id,
                                "scrap_qty": shortfall,
                                "lot_id": repaired.id
                                or line.lot_id.id
                                or False,
                                "location_id": self.ncr_location_id.id,
                                "origin": self.name,
                                "company_id": self.company_id.id,
                            }
                        ).id
                        created = True
                continue
            line.scrap_id = scrap_model.create(
                {
                    "product_id": line.product_id.id,
                    "product_uom_id": line.uom_id.id,
                    "scrap_qty": line.product_uom_qty,
                    "lot_id": repaired.id or line.lot_id.id or False,
                    "location_id": self.ncr_location_id.id,
                    "origin": self.name,
                    "company_id": self.company_id.id,
                }
            ).id
            created = True
        return created

    def _effective_return_receipt(self):
        """Return the receipt running the vendor return (done incoming wins).

        The source transfer counts when it is a done incoming receipt;
        otherwise the manager-picked Vendor Return Receipt applies. Does
        not overload ``picking_id``: the source link stays history while
        this receipt is the execution document.

        :return: stock.picking record (may be empty).
        """
        self.ensure_one()
        picking = self.picking_id
        if (
            picking.exists()
            and picking.state == "done"
            and picking.picking_type_id.code == "incoming"
        ):
            return picking
        return self.receipt_picking_id

    def _is_finished_good_ncr(self):
        """Whether this NCR holds finished (or byproduct) quantities.

        Compares every batch product against the source manufacturing
        order: products in ``move_finished_ids`` (finished plus
        byproducts) are finished; products only in ``move_raw_ids``
        are components. No order, no lines, empty moves, or a product
        in neither set is unresolvable and counts as finished (blocked):
        vendor return is only for components and purchased parts.

        :return: True when vendor return must not be offered.
        """
        self.ensure_one()
        production = self.production_id
        if not production.exists():
            return False
        line_ids = set(self.line_ids.mapped("product_id").ids)
        if not line_ids:
            return True
        try:
            finished_ids = set(
                production.move_finished_ids.mapped("product_id").ids
            )
            raw_ids = set(
                production.move_raw_ids.mapped("product_id").ids
            )
        except Exception:
            _logger.warning(
                "Finished-good check failed for %s; blocking vendor "
                "return fail-closed",
                self.name,
                exc_info=True,
            )
            return True
        if not finished_ids and not raw_ids:
            return True
        if line_ids & finished_ids:
            return True
        if line_ids <= raw_ids:
            return False
        return True

    def _hide_vendor_return_option(self):
        """Whether the vendor-return decision must be hidden.

        Finished-good NCRs never offer it; outgoing transfers already
        left the warehouse and field detections already left the
        company. Supplier answers stay visible here: a non-Yes answer
        is blocked at Submit instead (same messages as before).

        :return: True to remove vendor_return from wizard selections.
        """
        self.ensure_one()
        if self.detected_at_location == "field":
            return True
        picking = self.picking_id
        if (
            picking.exists()
            and picking.picking_type_id
            and picking.picking_type_id.code == "outgoing"
        ):
            return True
        return self._is_finished_good_ncr()

    def _check_vendor_return_eligible(self, vals=None):
        """Require a linked done incoming receipt for a vendor return.

        Supplier and vendor stay validated by the callers with their
        own messages; this choke adds the origin and receipt rules.
        Delivered goods never return to the vendor this way: an NCR
        from an outgoing transfer or detected in the field fails
        closed (scrap or concession instead), even with a valid
        receipt — the wizard hides the option, this gate stops an
        RPC bypass. Finished goods never return to the vendor; every
        other vendor return runs only through the linked done
        incoming receipt's standard Return flow (no standalone
        outgoing transfer for new decisions), and that receipt must
        belong to the NCR's company. ``vals`` carries a pending
        receipt write (decide and re-decide validate before writing),
        so the gate sees the new link instead of the stored one.

        :param vals: pending write values (may hold receipt_picking_id).
        :raises UserError: when delivered, finished, unresolvable,
            cross-company, or without a done incoming receipt.
        """
        self.ensure_one()
        if self.detected_at_location == "field":
            raise UserError(
                self.env._(
                    "NCR %(ncr)s was detected in the field; delivered "
                    "goods cannot return to the vendor this way, scrap "
                    "them or accept them under concession instead.",
                    ncr=self.name,
                )
            )
        picking = self.picking_id
        if (
            picking.exists()
            and picking.picking_type_id
            and picking.picking_type_id.code == "outgoing"
        ):
            raise UserError(
                self.env._(
                    "NCR %(ncr)s comes from outgoing transfer %(picking)s; "
                    "delivered goods cannot return to the vendor this "
                    "way, scrap them or accept them under concession "
                    "instead.",
                    ncr=self.name,
                    picking=picking.display_name,
                )
            )
        if self._is_finished_good_ncr():
            raise UserError(
                self.env._(
                    "Vendor return is only for components and purchased "
                    "parts; finished products of %(ncr)s cannot return "
                    "to the vendor.",
                    ncr=self.name,
                )
            )
        if vals and "receipt_picking_id" in vals:
            receipt_id = vals["receipt_picking_id"]
            if isinstance(receipt_id, models.Model):
                receipt_id = receipt_id.id or False
            # The source transfer counts when it is a done incoming
            # receipt (same rule as _effective_return_receipt): an empty
            # pending receipt still passes then, and a picked receipt
            # never overrides the qualifying source.
            picking_val = vals.get("picking_id", self.picking_id)
            if isinstance(picking_val, models.Model):
                picking_val = picking_val
            elif picking_val:
                picking_val = self.env["stock.picking"].browse(picking_val)
            else:
                picking_val = self.env["stock.picking"].browse()
            if (
                picking_val.exists()
                and picking_val.state == "done"
                and picking_val.picking_type_id.code == "incoming"
            ):
                receipt = picking_val
            elif receipt_id:
                receipt = self.env["stock.picking"].browse(receipt_id)
            else:
                receipt = self.env["stock.picking"].browse()
        else:
            receipt = self._effective_return_receipt()
        if not receipt.exists():
            raise UserError(
                self.env._(
                    "Vendor return needs a done incoming receipt; link "
                    "it as Vendor Return Receipt on %(ncr)s before "
                    "deciding.",
                    ncr=self.name,
                )
            )
        if receipt.picking_type_id.code != "incoming":
            raise UserError(
                self.env._(
                    "Vendor return needs an incoming receipt; %(receipt)s "
                    "is not incoming.",
                    receipt=receipt.display_name,
                )
            )
        if receipt.state != "done":
            raise UserError(
                self.env._(
                    "Vendor return needs the receipt to be done; "
                    "%(receipt)s is still %(state)s.",
                    receipt=receipt.display_name,
                    state=receipt.state,
                )
            )
        if receipt.company_id.id != self.company_id.id:
            raise UserError(
                self.env._(
                    "Vendor Return Receipt %(receipt)s belongs to another "
                    "company; it must match the company of %(ncr)s.",
                    receipt=receipt.display_name,
                    ncr=self.name,
                )
            )

    def _use_receipt_return(self):
        """Whether vendor return runs through the source receipt.

        True when the effective receipt (done incoming source transfer
        wins, else the manager-picked Vendor Return Receipt) is a done
        incoming receipt: the vendor return is executed with the
        receipt's standard Return flow instead of a standalone NCR
        transfer, so vendor paperwork stays tied to the purchase
        receipt.

        :return: True for decided vendor returns from a done receipt.
        """
        self.ensure_one()
        if self.decision != "vendor_return":
            return False
        receipt = self._effective_return_receipt()
        return bool(
            receipt.exists()
            and receipt.state == "done"
            and receipt.picking_type_id.code == "incoming"
        )

    def _prepare_receipt_return(self):
        """Move batches back to source for a receipt-based vendor return.

        Runs at decision instead of creating a standalone outgoing
        transfer: stock returns to the shelf it was segregated from,
        and the vendor return itself is completed with the receipt's
        standard Return flow (Return / Return for Exchange). The draft
        receipt return stays the user's job in Inventory, so closing
        this NCR later only verifies it.

        :raises UserError: when a batch is short on NCR stock.
        """
        self.ensure_one()
        self._check_ncr_stock()
        for line in self.line_ids:
            self._make_internal_move(
                line.product_id,
                line.product_uom_qty,
                line.uom_id,
                line.lot_id,
                self.ncr_location_id,
                line.origin_location_id,
                self.name,
                origin_returned_move=line.segregate_move_id,
            )
        self.write({"segregated": False})
        mode = dict(
            self._fields["return_type"]._description_selection(self.env)
        ).get(self.return_type, "")
        receipt = self._effective_return_receipt()
        self.message_post(
            body=self.env._(
                "Returned %(lines)s to %(loc)s for %(mode)s; complete "
                "the vendor return from receipt %(receipt)s.",
                lines=self._batch_summary(),
                loc=self.source_location_id.display_name,
                mode=mode,
                receipt=receipt.display_name,
            ),
            subtype_xmlid="mail.mt_note",
        )
        self._post_source_note(
            self.env._(
                "NCR %(ncr)s returned %(lines)s to %(loc)s for %(mode)s; "
                "complete the vendor return from this receipt.",
                ncr=self.name,
                lines=self._batch_summary(),
                loc=self.source_location_id.display_name,
                mode=mode,
            )
        )

    def _prepare_execution_picking(self, remaining_by_key=None):
        """Create the decision transfer, confirmed (internal/vendor return).

        :param remaining_by_key: optional ``(product, lot) -> qty``
            in product unit; when given, each line's demand is
            trimmed to the still-missing remainder for its key.

        The transfer opens confirmed instead of draft, so the
        warehouse catches it on its main Inventory screen and the
        stock is reserved. Internal decisions move NCR stock back to
        its origin. Vendor returns from a done incoming receipt instead
        move stock back to source and leave the return to the
        receipt's standard flow (see :meth:`_prepare_receipt_return`);
        the standalone outgoing branch below stays only for
        grandfathered rows decided before the receipt-only rule (new
        vendor returns are blocked without a done incoming receipt, so
        they never reach it).

        :raises UserError: when the operation type or vendor location
            is missing.
        """
        self.ensure_one()
        if self.return_picking_id:
            return
        if self.decision == "vendor_return" and self._use_receipt_return():
            self._prepare_receipt_return()
            return
        vendor_return = self.decision == "vendor_return"
        picking_type = self.env["stock.picking.type"].search(
            [
                ("code", "=", "outgoing" if vendor_return else "internal"),
                ("warehouse_id", "=", self.warehouse_id.id),
            ],
            limit=1,
        )
        if not picking_type:
            raise UserError(
                self.env._(
                    "No %(kind)s operation type in warehouse %(wh)s.",
                    kind=self.env._("outgoing") if vendor_return else self.env._("internal"),
                    wh=self.warehouse_id.display_name,
                )
            )
        if vendor_return:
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
                    order="id",
                )
            if not dest:
                raise UserError(
                    self.env._(
                        "No vendor location found; set a vendor with a "
                        "vendor location first."
                    )
                )
            partner = vendor.id if vendor else False
            default_dest = dest
        else:
            partner = False
            default_dest = False
        moves = []
        created_line_ids = []
        for line in self.line_ids:
            line_dest = (
                default_dest
                if vendor_return
                else (line.origin_location_id or self.source_location_id)
            )
            # The move line quantity is prefilled so reservation
            # pins the batch lot: with quantity 0.0 the assign step
            # would happily reserve any lot of the product sitting
            # in the shared NCR location. The warehouse still sets
            # the actual done quantities when validating.
            # A repaired batch returns under its repaired lot: the lot
            # rotation at the return decision renames it, so a pinned
            # old lot could never be fulfilled at closing. Lines never
            # repaired keep the original batch lot.
            repaired = self.env["matiamobility.ncr.rework"].search(
                [
                    ("ncr_line_id", "=", line.id),
                    ("state", "=", "done"),
                    ("repaired_lot_id", "!=", False),
                ],
                order="id desc",
                limit=1,
            ).repaired_lot_id
            expected_lot = (
                False
                if self.decision == "rework"
                else (repaired or line.lot_id or False)
            )
            demand_qty = line.product_uom_qty
            if remaining_by_key is not None:
                key = (
                    line.product_id.id,
                    expected_lot.id if expected_lot else False,
                )
                remaining = remaining_by_key.get(key, 0.0)
                if remaining <= 0:
                    continue
                demand_product = line.product_uom_qty
                if line.uom_id != line.product_id.uom_id:
                    demand_product = line.uom_id._compute_quantity(
                        demand_product, line.product_id.uom_id
                    )
                applied_product = min(demand_product, remaining)
                remaining_by_key[key] = (
                    remaining_by_key.get(key, 0.0) - applied_product
                )
                demand_qty = applied_product
                if line.uom_id != line.product_id.uom_id:
                    demand_qty = line.product_id.uom_id._compute_quantity(
                        demand_qty, line.uom_id
                    )
            created_line_ids.append(line.id)
            move_vals = {
                "product_id": line.product_id.id,
                "product_uom_qty": demand_qty,
                "product_uom": line.uom_id.id,
                "location_id": self.ncr_location_id.id,
                "location_dest_id": line_dest.id,
                "company_id": self.company_id.id,
                "origin": self.name,
                "move_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": line.product_id.id,
                            "product_uom_id": line.uom_id.id,
                            "quantity": demand_qty,
                            "location_id": self.ncr_location_id.id,
                            "location_dest_id": line_dest.id,
                            "lot_id": (
                                expected_lot.id if expected_lot else False
                            ),
                        },
                    )
                ],
            }
            moves.append((0, 0, move_vals))
        if remaining_by_key is not None and not moves:
            # Nothing remains to move: never create an empty picking
            # (it would unlink the done primary without replacing it).
            return
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": picking_type.id,
                "partner_id": partner,
                "location_id": self.ncr_location_id.id,
                "location_dest_id": (
                    default_dest.id
                    if vendor_return
                    else self.source_location_id.id
                ),
                "origin": self.name,
                "company_id": self.company_id.id,
                "move_ids": moves,
            }
        )
        self.return_picking_id = picking.id
        # Link each batch to its move by expected lot: core may merge
        # same-product moves into one (one move line per lot), so a
        # positional zip would leave later batches unlinked.
        moves_by_lot = {}
        for mv in picking.move_ids:
            for ml in mv.move_line_ids:
                if ml.lot_id:
                    moves_by_lot.setdefault(ml.lot_id.id, mv)
        used_move_ids = set()
        for line in self.line_ids:
            if remaining_by_key is not None and line.id not in created_line_ids:
                # Fully covered by done/pending quantities: no move
                # was created for this line, so do not steal a sibling's.
                continue
            expected_lot = self._decision_lot_for_line(line)
            move = (
                moves_by_lot.get(expected_lot.id) if expected_lot else False
            )
            if not move:
                candidates = picking.move_ids.filtered(
                    lambda mv: mv.id not in used_move_ids
                    and mv.product_id == line.product_id
                )
                move = candidates[:1]
            if not move and not expected_lot:
                # Lot-less lines can share a core-merged move.
                candidates = picking.move_ids.filtered(
                    lambda mv: mv.product_id == line.product_id
                )
                move = candidates[:1]
            if move:
                line.closing_move_id = move.id
                used_move_ids.add(move.id)
        # Confirmed, not draft: the warehouse works from its main
        # Inventory screen and the NCR stock is reserved. Done
        # quantities stay zero (and the rework lot stays open), so
        # confirming reserves without validating anything early.
        # Confirm alone is not enough: it only reserves when the
        # operation type auto-assigns (at_confirm); otherwise the
        # transfer sits at Waiting despite stock on hand. Assigning
        # explicitly reserves whenever the NCR location holds the
        # quantity and stays Waiting only when stock is truly short.
        picking.action_confirm()
        picking.action_assign()
        self.message_post(
            body=self.env._(
                "Decision transfer %(picking)s is ready in Inventory; "
                "validate it there, then close %(ncr)s.",
                picking=picking.display_name,
                ncr=self.name,
            ),
            subtype_xmlid="mail.mt_note",
        )
        if self.decision == "vendor_return" and not self._use_receipt_return():
            self.message_post(
                body=self.env._(
                    "No receipt linked, so a standalone vendor return "
                    "%(picking)s was created. Link the incoming "
                    "transfer on the draft next time to run the return "
                    "through the receipt instead.",
                    picking=picking.display_name,
                ),
                subtype_xmlid="mail.mt_note",
            )

    def _prepare_rework_jobs(self):
        """Create one open rework job per batch (ISO 13485 §8.3.4).

        The job is the work record: type, consumed parts, labor, removed
        parts, and result all live on the job, which the Quality Rework
        list shows. No stock moves here — consumption executes when each
        job finishes, and the verified units return through the execution
        transfer at NCR closing.

        Each job's consumption rows are prefilled from its resolved BOM
        (one row per BOM row, changed quantity zero); later BOM edits do
        not touch these rows (snapshot). Jobs without a BOM keep no
        rows.

        :return: created job recordset.
        """
        self.ensure_one()
        jobs = self.env["matiamobility.ncr.rework"]
        consume_line = self.env["matiamobility.ncr.rework.line"]
        index = 0
        for line in self.line_ids:
            index += 1
            base = "%s-R%d" % (self.name, self.rework_round)
            name = base if index == 1 else "%s-%d" % (base, index)
            while self.env["matiamobility.ncr.rework"].search(
                [("name", "=", name)], limit=1
            ):
                index += 1
                name = "%s-%d" % (base, index)
            job = self.env["matiamobility.ncr.rework"].with_context(
                ncr_rework_auto=True
            ).create(
                {
                    "name": name,
                    "ncr_id": self.id,
                    "ncr_line_id": line.id,
                    "round": self.rework_round,
                    "product_id": line.product_id.id,
                    "product_uom_qty": line.product_uom_qty,
                    "uom_id": line.uom_id.id,
                    "lot_id": line.lot_id.id or False,
                }
            )
            jobs += job
            bom = resolve_job_bom(self.env, job.product_id, job.company_id)
            for bom_line in bom.bom_line_ids:
                consume_line.create(
                    {
                        "job_id": job.id,
                        "bom_line_id": bom_line.id,
                        "product_id": bom_line.product_id.id,
                        "uom_id": bom_line.product_id.uom_id.id,
                        "product_uom_qty": 0.0,
                    }
                )
        self.message_post(
            body=self.env._(
                "Repair jobs created: %(jobs)s (consumption prefilled "
                "from BOM; later BOM changes do not affect jobs)",
                jobs=", ".join(jobs.mapped("name")),
            ),
            subtype_xmlid="mail.mt_note",
        )
        return jobs

    def _make_internal_move(
        self, product, qty, uom, lot, source, dest, origin,
        origin_returned_move=None,
    ):
        """Create and complete one internal move (mirrors stock.scrap core).

        :param product: product.product record.
        :param qty: quantity in ``uom``.
        :param uom: uom.uom record.
        :param lot: stock.lot record or empty recordset.
        :param source: source stock.location.
        :param dest: destination stock.location.
        :param origin: origin reference (NCR number).
        :param origin_returned_move: optional stock.move this move returns
            (cancel reversals link their segregation move, so the cancel
            guard can tell each NCR's own return apart).
        :return: created stock.move.
        """
        move = self.env["stock.move"].create(
            {
                "product_id": product.id,
                "product_uom_qty": qty,
                "quantity": qty,
                "product_uom": uom.id,
                # Never inherit the caller's transfer: button flows carry
                # default_picking_id in context, which stock.move.create
                # would otherwise stamp onto this standalone NCR move,
                # polluting that transfer's Operations list.
                "picking_id": False,
                "location_id": source.id,
                "location_dest_id": dest.id,
                "company_id": self.company_id.id,
                "origin": origin,
                "picked": True,
                "origin_returned_move_id": (
                    origin_returned_move.id
                    if origin_returned_move
                    else False
                ),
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
        # Standalone move (no picking/scrap/inventory): core computes
        # ``reference`` only from those, so it stays False and
        # stock_account crashes on ``self.reference + ' - '`` at
        # valuation. A create value would be overwritten by the
        # compute, so pin it with a write (no dependency changes
        # afterwards, the value sticks).
        move.write({"reference": origin})
        move._action_done()
        return move


# Migration-year (2026) sequence seeds: TR starts at 1 (no WHTR/26-*
# migrated), US continues after the 14 migrated WHUS/26-00001..00014.
# Seeds are FLOORS, not targets: the hook below bumps ``number_next``
# forward to ``max(existing numbers) + 1`` so a missing range (or a
# stale ``next=1`` left behind by a restore) can never collide with an
# existing NCR name (``duplicate key``). Counters are never rewound.
_NCR_SEQ_SEEDS_2026 = {
    "matiamobility.ncr.tr": 1,
    "matiamobility.ncr.us": 15,
}
_NCR_SEED_YEAR = 2026
_NCR_SEQ_PREFIX = {
    "matiamobility.ncr.tr": "WHTR/NCR/",
    "matiamobility.ncr.us": "WHUS/NCR/",
}
_NCR_NAME_RE = re.compile(r"^(WHTR|WHUS)/NCR/(\d{2})-(\d+)$")


def _ncr_max_existing(env, prefix, year_two_digits):
    """Return the highest consumed NCR number for a prefix/year.

    :param env: Odoo environment.
    :param prefix: e.g. ``"WHTR/NCR/"``.
    :param year_two_digits: e.g. ``"26"`` for 2026.
    :return: max number or 0 when no record matches.
    """
    names = env["matiamobility.ncr"].search(
        [("name", "=like", prefix + year_two_digits + "-%")]
    ).mapped("name")
    top = 0
    for name in names:
        match = _NCR_NAME_RE.match(name or "")
        if not match:
            continue
        if match.group(2) != year_two_digits:
            continue
        if prefix == "WHTR/NCR/" and match.group(1) != "WHTR":
            continue
        if prefix == "WHUS/NCR/" and match.group(1) != "WHUS":
            continue
        try:
            top = max(top, int(match.group(3)))
        except ValueError:
            continue
    return top


def ensure_ncr_sequence_ranges(env):
    """Create missing year ranges and heal stale ``number_next`` counters.

    Runs on install and upgrade (post-init hook). For each warehouse
    sequence: when the migration-year range is missing it is created
    with ``number_next = max(seed, max(existing) + 1)``; when it exists
    but ``number_next`` lags behind the consumed names it is bumped
    forward (never rewound, so consumed numbers are never recycled).
    Later years are auto-created by Odoo starting at 1, which is
    correct for yearly series.

    :param env: migration environment.
    """
    seq_model = env["ir.sequence"]
    range_model = env["ir.sequence.date_range"]
    year_start = "%d-01-01" % _NCR_SEED_YEAR
    year_end = "%d-12-31" % _NCR_SEED_YEAR
    year_two = "%02d" % (_NCR_SEED_YEAR % 100)
    for code, seed in _NCR_SEQ_SEEDS_2026.items():
        seq = seq_model.search([("code", "=", code)], limit=1)
        if not seq:
            _logger.error("NCR sequence %s missing; skipping range seed.", code)
            continue
        prefix = _NCR_SEQ_PREFIX.get(code, "")
        desired = seed
        if prefix:
            desired = max(seed, _ncr_max_existing(env, prefix, year_two) + 1)
        existing = range_model.search(
            [
                ("sequence_id", "=", seq.id),
                ("date_from", "=", year_start),
                ("date_to", "=", year_end),
            ],
            limit=1,
        )
        if not existing:
            # NOTE (Odoo 19 quirk, staging-proven 2026-11-14): create()
            # SILENTLY drops ``number_next`` (row lands on 1 even when 99 is
            # passed, correct list-format RPC teyitli); the counter sticks
            # only via write() (house pattern: kdd_fix_seq create-then-write).
            rng = range_model.create(
                {
                    "sequence_id": seq.id,
                    "date_from": year_start,
                    "date_to": year_end,
                }
            )
            _logger.warning(
                "NCR sequence %s: 2026 range created (id=%d), setting "
                "number_next=%d.",
                code,
                rng.id,
                desired,
            )
            rng.write({"number_next": desired})
            continue
        if existing.number_next < desired:
            _logger.warning(
                "NCR sequence %s: number_next %d lags behind consumed "
                "names, bumping to %d.",
                code,
                existing.number_next,
                desired,
            )
            existing.write({"number_next": desired})
