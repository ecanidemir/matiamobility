# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Record a concession (Conditional Pass) on a verified repair NCR.

Legacy wizard (the Repair-tab button was unlisted: every finished
round now routes to Record New Decision instead, and a return to
stock records its rationale there). The wizard itself still works
for records that reached it before the button was removed: the
manager records why the repaired product may be used despite the
deviation. Confirming sets the NCR verdict to Conditional Pass together
with the rationale, in one transaction. The rationale is the single
decision note (no separate concession record); the manager recording
it is the approver.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class NcrConcessionWizard(models.TransientModel):
    """Record a concession on a passed repair NCR.

    :param ncr_id: decided repair NCR with a passing verification.
    """

    _name = "matiamobility.ncr.concession.wizard"
    _description = "NCR Repair Concession"

    ncr_id = fields.Many2one(
        string="NCR",
        comodel_name="matiamobility.ncr",
        required=True,
        readonly=True,
        help="Decided repair NCR receiving the concession.",
    )
    decision_note = fields.Text(
        string="Decision Justification",
        required=True,
        help="Why the repaired product may still be used despite the "
        "deviation (the single concession rationale). "
        "Guide: Why use-as-is is safe / Evidence (test, history): ... / "
        "Customer impact: ... Fill in the template or delete it.",
    )

    @api.model
    def default_get(self, fields_list):
        """Prefill from the NCR's recorded decision note, if any.

        :param fields_list: fields to compute defaults for.
        :return: defaults dict.
        """
        defaults = super().default_get(fields_list)
        parent = self.env["matiamobility.ncr"].browse(
            defaults.get("ncr_id") or self.env.context.get("default_ncr_id")
        )
        if parent.exists():
            defaults["ncr_id"] = parent.id
            defaults["decision_note"] = parent.decision_note or False
        return defaults

    def action_confirm_concession(self):
        """Validate and record the concession.

        Manager or administrator only, on a decided repair NCR whose
        verification passed and whose jobs are all closed. The
        justification and the Conditional Pass verdict are written
        together with the ``ncr_concession`` context (re-verified in
        ``write()``), so a forged context with invalid content fails
        the same way.

        :return: action opening the NCR.
        :raises UserError: on missing rights, wrong state, open jobs,
            or missing concession inputs.
        """
        self.ensure_one()
        ncr = self.ncr_id
        if not self.env.user._is_ncr_manager_or_admin():
            raise UserError(
                self.env._(
                    "Only the NCR Manager group can record a concession "
                    "on %(ncr)s.",
                    ncr=ncr.name,
                )
            )
        if ncr.state != "decided" or ncr.decision != "rework":
            raise UserError(
                self.env._(
                    "A concession needs a decided repair NCR "
                    "(current: %(state)s).",
                    state=dict(
                        ncr._fields["state"]._description_selection(
                            self.env
                        )
                    ).get(ncr.state, ncr.state),
                )
            )
        open_jobs = ncr.rework_job_ids.filtered(
            lambda job: job.state in ("open", "in_progress")
        )
        if open_jobs:
            raise UserError(
                self.env._(
                    "Finish or cancel the open repair jobs first: %(jobs)s.",
                    jobs=", ".join(open_jobs.mapped("name")),
                )
            )
        if ncr.rework_verdict != "pass":
            raise UserError(
                self.env._(
                    "A concession needs a passing verification first "
                    "(current: %(verdict)s).",
                    verdict=dict(
                        ncr._fields["rework_verdict"]._description_selection(
                            self.env
                        )
                    ).get(ncr.rework_verdict, ncr.rework_verdict or "-"),
                )
            )
        if not (self.decision_note or "").strip():
            raise UserError(
                self.env._(
                    "Before recording the concession, fill in: %(label)s.",
                    label=self.env._("Decision Justification"),
                )
            )
        ncr.with_context(ncr_concession=True).write(
            {
                "decision_note": self.decision_note,
                "rework_verdict": "conditional",
            }
        )
        ncr.message_post(
            body=self.env._(
                "Concession recorded with Conditional Pass by %(user)s.",
                user=self.env.user.display_name,
            ),
            subtype_xmlid="mail.mt_note",
        )
        return {
            "type": "ir.actions.act_window",
            "name": ncr.name,
            "res_model": "matiamobility.ncr",
            "res_id": ncr.id,
            "view_mode": "form",
        }
