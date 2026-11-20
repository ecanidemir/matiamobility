# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Decision mini-form: Save draft inputs or Submit the initial decision.

The header Record Decision button opens this wizard on a submitted NCR
instead of deciding inline. ``default_get`` loads the NCR's current
values, so reopening resumes where the manager left off.

Two exits, no parallel logic:

* Save writes the wizard inputs to the NCR with a plain write (no state
  change, no transition gates — the same writes inline editing would do;
  phase locks and manager rights are still enforced by ``write()``),
  then closes.
* Submit validates completeness with the SAME messages as the decide
  gate (it calls ``_check_state_requirements`` for ``decided`` before
  writing anything, so a blocked Submit persists nothing) and, when
  complete, performs the decided transition through the existing path
  (``action_decide`` mechanics: state/decider/date plus
  ``_prepare_decision_moves``). A Split pick is decided the same way;
  the split itself then waits for the header "Split by Decision"
  button instead of popping the split wizard open.

Covers all five decision types with conditional inputs: Accept Under
Concession (justification trio), Scrap, Vendor Return (return type plus
vendor), Repair (instructions plus adverse effect), Split (redirect).

History (past repair rounds' jobs plus the verification verdict) is
shown READONLY; the initial decision usually has none, so an empty
state renders gracefully.
"""

from odoo import api, fields, models


class NcrDecideWizard(models.TransientModel):
    """Collect the initial decision on a submitted NCR.

    :param ncr_id: submitted NCR receiving its initial decision.
    """

    _name = "matiamobility.ncr.decide.wizard"
    _description = "NCR Record Decision"

    ncr_id = fields.Many2one(
        string="NCR",
        comodel_name="matiamobility.ncr",
        required=True,
        readonly=True,
        help="Submitted NCR receiving its initial decision.",
    )
    decision = fields.Selection(
        string="Decision Result",
        selection=[
            ("return_stock", "Accept Under Concession"),
            ("scrap", "Scrap"),
            ("vendor_return", "Return to Vendor"),
            ("rework", "Repair"),
            ("split", "Split into Child NCRs"),
        ],
        help="Manager's decision. Set during evaluation.",
    )
    decision_note = fields.Text(
        string="Decision Justification",
        help="Justification of the decision (mandatory). "
        "Guide: Facts / Options considered / Why this decision: ... "
        "Fill in the template or delete it.",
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
    vendor_id = fields.Many2one(
        string="Vendor",
        comodel_name="res.partner",
        domain="[('is_company', '=', True)]",
        help="Responsible vendor (mandatory for a vendor return).",
    )
    receipt_picking_id = fields.Many2one(
        string="Vendor Return Receipt",
        comodel_name="stock.picking",
        domain="[('state', '=', 'done'), ('picking_type_id.code', '=', 'incoming')]",
        help="Done incoming receipt running the vendor return through "
        "its standard Return flow. The source transfer counts when it "
        "is a done incoming receipt.",
    )
    return_type = fields.Selection(
        string="Return Type",
        selection=[
            ("return", "Return"),
            ("exchange", "Return for Exchange"),
        ],
        help="Vendor return mode: a plain return, or a return whose "
        "replacement is expected separately.",
    )
    concession_justification = fields.Text(
        string="Concession Justification",
        help="Why the nonconforming product may still be used "
        "without repair (concession). "
        "Guide: Why use-as-is is safe / Evidence (test, history): ... / "
        "Customer impact: ... Fill in the template or delete it.",
    )
    concession_approved_by = fields.Many2one(
        string="Concession Approved By",
        comodel_name="res.users",
        related="ncr_id.concession_approved_by",
        readonly=True,
    )
    customer_regulatory_ok = fields.Boolean(
        string="Customer / Regulatory Approval Confirmed",
        default=False,
        help="Confirmed: no customer contract or regulatory rule forbids concession (use-as-is).",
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
    risk_assessment = fields.Text(
        string="Risk Assessment",
        help="Impact on safety, performance, and compliance (ISO 14971 reference). "
        "Guide: Impact: ... / Likelihood: ... / Rationale: ... "
        "Fill in the template or delete it.",
    )
    rework_verdict = fields.Selection(
        string="Re-Verification Verdict",
        related="ncr_id.rework_verdict",
        readonly=True,
    )
    rework_job_ids = fields.Many2many(
        string="Repair Jobs",
        comodel_name="matiamobility.ncr.rework",
        compute="_compute_rework_job_ids",
        store=False,
        readonly=True,
        help="Repair jobs of this NCR, one per batch and round.",
    )

    @api.depends("ncr_id")
    def _compute_rework_job_ids(self):
        """Mirror the NCR's repair jobs for the readonly history.

        :return: None (writes computed fields).
        """
        for rec in self:
            rec.rework_job_ids = rec.ncr_id.rework_job_ids

    @api.model
    def fields_get(self, allfields=None, attributes=None):
        """Hide vendor return for finished, outgoing, or field NCRs.

        Selection fields cannot vary per record in the view, so the
        ``vendor_return`` option is filtered here when the target NCR
        must not offer it (same rule as ``_hide_vendor_return_option``).
        The NCR is read from the ``default_ncr_id`` context (same source
        ``default_get`` uses); when it cannot be resolved all five
        options are shown (never block). Supplier answers stay visible:
        a non-Yes answer is blocked at Submit instead.

        :param allfields: field names to describe (None for all).
        :param attributes: attributes to include per field.
        :return: field descriptions, with ``vendor_return`` removed for
            finished, outgoing, or field NCRs.
        """
        res = super().fields_get(allfields=allfields, attributes=attributes)
        if "decision" not in res:
            return res
        try:
            ncr_id = self.env.context.get("default_ncr_id")
            if isinstance(ncr_id, (list, tuple)):
                ncr_id = ncr_id[0] if ncr_id else False
            if not ncr_id:
                return res
            ncr = self.env["matiamobility.ncr"].browse(ncr_id)
            if not ncr.exists():
                return res
            if not ncr._hide_vendor_return_option():
                return res
            selection = res["decision"].get("selection") or []
            res["decision"]["selection"] = [
                opt for opt in selection if opt[0] != "vendor_return"
            ]
        except Exception:
            return res
        return res

    @api.model
    def default_get(self, fields_list):
        """Prefill the wizard from the NCR's current decision inputs.

        Reopening resumes where the manager left off: every editable
        input carries over, including a previously saved (but not yet
        submitted) decision. The receipt defaults to the effective
        return receipt, so a done incoming source transfer already
        shows as the receipt instead of asking again.

        :param fields_list: fields to compute defaults for.
        :return: defaults dict.
        """
        defaults = super().default_get(fields_list)
        parent = self.env["matiamobility.ncr"].browse(
            defaults.get("ncr_id") or self.env.context.get("default_ncr_id")
        )
        if parent.exists():
            defaults["ncr_id"] = parent.id
            defaults["decision"] = parent.decision or False
            defaults["decision_note"] = parent.decision_note or False
            defaults["supplier_related"] = parent.supplier_related or False
            defaults["vendor_id"] = parent.vendor_id.id or False
            defaults["receipt_picking_id"] = (
                parent._effective_return_receipt().id or False
            )
            defaults["return_type"] = parent.return_type or False
            defaults["concession_justification"] = (
                parent.concession_justification or False
            )
            defaults["customer_regulatory_ok"] = (
                parent.customer_regulatory_ok
            )
            defaults["rework_instructions"] = (
                parent.rework_instructions or False
            )
            defaults["rework_adverse_effect"] = (
                parent.rework_adverse_effect or False
            )
            defaults["risk_assessment"] = parent.risk_assessment or False
        return defaults

    def _decide_vals(self):
        """Map wizard inputs to NCR values (plain-write compatible).

        The concession approver is deliberately excluded: it is stamped
        only by the Approve Concession button on the NCR form, never
        typed here. A receipt equal to the source transfer is stored as
        empty: the source already counts as the receipt, so no duplicate
        link is kept.

        :return: values for a plain NCR write.
        """
        self.ensure_one()
        receipt_id = self.receipt_picking_id.id or False
        source_id = self.ncr_id.picking_id.id or False
        if receipt_id and source_id and receipt_id == source_id:
            receipt_id = False
        return {
            "decision": self.decision or False,
            "decision_note": self.decision_note or False,
            "supplier_related": self.supplier_related or False,
            "vendor_id": self.vendor_id.id or False,
            "receipt_picking_id": receipt_id,
            "return_type": self.return_type or False,
            "concession_justification": self.concession_justification
            or False,
            "customer_regulatory_ok": self.customer_regulatory_ok,
            "rework_instructions": self.rework_instructions or False,
            "rework_adverse_effect": self.rework_adverse_effect or False,
            "risk_assessment": self.risk_assessment or False,
        }

    def action_save_decision(self):
        """Save the wizard inputs on the NCR without deciding.

        A plain write: no state change, no transition gates — the same
        writes inline editing would do. Phase locks and manager rights
        are still enforced by the NCR ``write()``. A ``split`` pick is
        never persisted: Save is a draft, only Submit records a decision.

        :return: window-close action.
        """
        self.ensure_one()
        vals = self._decide_vals()
        if vals.get("decision") == "split":
            vals["decision"] = False
        self.ncr_id.write(vals)
        return {"type": "ir.actions.act_window_close"}

    def action_submit_decision(self):
        """Validate and record the decision through the existing path.

        Completeness is validated with the SAME messages as the decide
        gate (``_check_state_requirements`` for ``decided`` runs before
        anything is written, so a blocked Submit persists nothing).
        When complete, the decided transition runs through
        ``action_decide`` (state/decider/date plus decision documents),
        never a parallel implementation. A Split pick is decided the
        same way; the split itself then waits for the header "Split by
        Decision" button, and the split wizard validates everything at
        confirm time.

        :return: action opening the decided NCR.
        """
        self.ensure_one()
        ncr = self.ncr_id
        vals = self._decide_vals()
        ncr._check_state_requirements("decided", vals)
        ncr.write(vals)
        ncr.action_decide()
        return {
            "type": "ir.actions.act_window",
            "name": ncr.name,
            "res_model": "matiamobility.ncr",
            "res_id": ncr.id,
            "view_mode": "form",
        }
