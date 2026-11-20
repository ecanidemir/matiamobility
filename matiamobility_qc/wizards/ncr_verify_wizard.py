# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Repair verification mini-form: Save inputs or Submit the verification.

The header Save Verification button opens this wizard on a decided repair
NCR instead of verifying inline. ``default_get`` loads the NCR's current
values, so reopening resumes where the verifier left off.

Two exits, no parallel logic:

* Save writes the wizard inputs to the NCR with plain writes (no state
  change, no transition gates — the same writes inline editing would do;
  phase locks and manager rights are still enforced by ``write()``),
  then closes.
* Submit validates completeness with the SAME messages as the close
  gate (it calls ``_check_state_requirements`` for ``closed`` before
  writing anything, so a blocked Submit persists nothing) and, when
  complete, records the verification with plain writes (the state stays
  decided; closing happens separately via Close).

The concession approval itself is never typed here: it is stamped only
by the Approve Concession button on the NCR form (same exclusion as
the decide wizard's approver). The wizard carries only the justification
trio inputs, written in a second write when the verdict is conditional
(the decided phase lock allows the trio only on a conditional verdict,
so a combined single write would be rejected).

History (the current round's repair jobs with their work notes) is shown
READONLY, so the verifier reads the notes while writing the findings.
"""

from odoo import api, fields, models


class NcrVerifyWizard(models.TransientModel):
    """Collect the repair verification on a decided repair NCR.

    :param ncr_id: decided repair NCR receiving its verification.
    """

    _name = "matiamobility.ncr.verify.wizard"
    _description = "NCR Repair Verification"

    ncr_id = fields.Many2one(
        string="NCR",
        comodel_name="matiamobility.ncr",
        required=True,
        readonly=True,
        help="Decided repair NCR receiving its verification.",
    )
    rework_verification = fields.Text(
        string="Re-Verification Findings",
        help="Acceptance criteria and result after repair (mandatory at closing). "
        "Guide: Criterion / Measured / Result: ... "
        "Fill in the template or delete it.",
    )
    rework_verified_by = fields.Many2one(
        string="Re-Verified By",
        comodel_name="res.users",
        help="Person who verified the repair. "
        "Must differ from the decision maker.",
    )
    rework_verify_date = fields.Date(
        string="Re-Verification Date",
        help="Date the repair was verified.",
    )
    rework_verdict = fields.Selection(
        string="Re-Verification Verdict",
        selection=[
            ("pass", "Pass"),
            ("conditional", "Conditional Pass"),
            ("fail", "Fail"),
        ],
        help="Outcome of the re-verification. Pass returns the quantity "
        "to stock; conditional pass closes with a concession record; "
        "fail requires a new repair round or a new NCR.",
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
    current_job_ids = fields.Many2many(
        string="Repair Jobs",
        comodel_name="matiamobility.ncr.rework",
        compute="_compute_current_job_ids",
        store=False,
        readonly=True,
        help="Repair jobs of the current round, with their work notes.",
    )

    @api.depends("ncr_id", "ncr_id.rework_job_ids", "ncr_id.rework_round")
    def _compute_current_job_ids(self):
        """Mirror the NCR's current-round repair jobs for the readonly history.

        :return: None (writes computed fields).
        """
        for rec in self:
            jobs = rec.ncr_id.rework_job_ids
            rec.current_job_ids = jobs.filtered(
                lambda job, round_no=rec.ncr_id.rework_round: job.round
                == round_no
            )

    @api.model
    def default_get(self, fields_list):
        """Prefill the wizard from the NCR's current verification inputs.

        Reopening resumes where the verifier left off: every saved input
        carries over, including a previously saved (but not yet
        submitted) verification.

        :param fields_list: fields to compute defaults for.
        :return: defaults dict.
        """
        defaults = super().default_get(fields_list)
        parent = self.env["matiamobility.ncr"].browse(
            defaults.get("ncr_id") or self.env.context.get("default_ncr_id")
        )
        if parent.exists():
            defaults["ncr_id"] = parent.id
            defaults["rework_verification"] = (
                parent.rework_verification or False
            )
            defaults["rework_verified_by"] = (
                parent.rework_verified_by.id or False
            )
            defaults["rework_verify_date"] = (
                parent.rework_verify_date or False
            )
            defaults["rework_verdict"] = parent.rework_verdict or False
            defaults["concession_justification"] = (
                parent.concession_justification or False
            )
            defaults["customer_regulatory_ok"] = (
                parent.customer_regulatory_ok
            )
        return defaults

    def _verify_vals(self):
        """Map wizard inputs to NCR verification values (plain-write compatible).

        :return: values for a plain NCR write.
        """
        self.ensure_one()
        return {
            "rework_verification": self.rework_verification or False,
            "rework_verified_by": self.rework_verified_by.id or False,
            "rework_verify_date": self.rework_verify_date or False,
            "rework_verdict": self.rework_verdict or False,
        }

    def _concession_vals(self):
        """Map wizard inputs to NCR concession values (approver excluded).

        The concession approver is deliberately excluded: it is stamped
        only by the Approve Concession button on the NCR form, never
        typed here.

        :return: values for a plain NCR write.
        """
        self.ensure_one()
        return {
            "concession_justification": self.concession_justification
            or False,
            "customer_regulatory_ok": self.customer_regulatory_ok,
        }

    def action_save_verification(self):
        """Save the wizard inputs on the NCR without closing.

        Plain writes: no state change, no transition gates — the same
        writes inline editing would do. Phase locks and manager rights
        are still enforced by the NCR ``write()``. The concession trio
        goes in a second write when the verdict is conditional (the
        decided phase lock accepts the trio only then).

        :return: window-close action.
        """
        self.ensure_one()
        self.ncr_id.write(self._verify_vals())
        if self.rework_verdict == "conditional":
            self.ncr_id.write(self._concession_vals())
        return {"type": "ir.actions.act_window_close"}

    def action_submit_verification(self):
        """Validate and record the verification without closing.

        Completeness is validated with the SAME messages as the close
        gate (``_check_state_requirements`` for ``closed`` runs before
        anything is written, so a blocked Submit persists nothing).
        When complete, the verification is recorded with plain writes
        (the state stays decided; closing happens separately via Close).

        :return: action opening the verified decided NCR.
        """
        self.ensure_one()
        ncr = self.ncr_id
        vals = self._verify_vals()
        if self.rework_verdict == "conditional":
            vals.update(self._concession_vals())
        ncr._check_state_requirements("closed", vals)
        ncr.write(self._verify_vals())
        if self.rework_verdict == "conditional":
            ncr.write(self._concession_vals())
        return {
            "type": "ir.actions.act_window",
            "name": ncr.name,
            "res_model": "matiamobility.ncr",
            "res_id": ncr.id,
            "view_mode": "form",
        }
