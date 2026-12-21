# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Confirmation for finishing a repair job without material.

When every consumed-part quantity is still zero at finish, the
technician may simply have forgotten to enter the parts actually
changed during the repair. Finishing once asks for confirmation
instead of silently closing as a no-material repair; confirming
re-runs the finish with the ``ncr_nomaterial_confirmed`` context
flag, so every other guard still applies in the same transaction.
Jobs without any consumption row (no BOM) never see this wizard.
"""

from odoo import fields, models
from odoo.exceptions import UserError


class NcrReworkNomaterialWizard(models.TransientModel):
    """Confirm finishing a job whose changed quantities are all zero."""

    _name = "matiamobility.ncr.rework.nomaterial.wizard"
    _description = "NCR Repair No Material Confirmation"

    job_id = fields.Many2one(
        string="Repair Job",
        comodel_name="matiamobility.ncr.rework",
        required=True,
        readonly=True,
        help="Job whose finish is being confirmed.",
    )
    message = fields.Text(
        string="Message",
        readonly=True,
        help="All changed quantities of this job are zero.",
    )
    snapshot = fields.Char(
        string="Quantities Snapshot",
        readonly=True,
        help="Changed quantities when the wizard opened; confirming "
        "after a later edit is refused as stale.",
    )

    def action_confirm(self):
        """Finish the job as a no-material repair, in one transaction.

        :return: close-window action.
        """
        self.ensure_one()
        if self.snapshot and self.snapshot != (
            self.job_id._consumption_signature()
        ):
            raise UserError(
                self.env._(
                    "Quantities changed after this confirmation opened; "
                    "finish again to review the current consumption."
                )
            )
        self.job_id.ncr_id.message_post(
            body=self.env._(
                "No-material finish confirmed by %(user)s for %(job)s.",
                user=self.env.user.display_name,
                job=self.job_id.display_name,
            ),
            subtype_xmlid="mail.mt_note",
        )
        self.job_id.with_context(
            ncr_nomaterial_wizard_id=self.id
        ).action_finish()
        return {"type": "ir.actions.act_window_close"}
