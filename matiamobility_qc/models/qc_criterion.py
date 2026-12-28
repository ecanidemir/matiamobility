# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Reusable criterion library: standard criteria with default targets.

Plan lines pick a library entry; name and default target are copied into
the line (onchange) and stay editable per plan revision. Editing a
library entry never changes existing plans or past checks.
"""

from odoo import fields, models
from odoo.exceptions import UserError


class QcCriterion(models.Model):
    """One standard inspection criterion offered when building plans."""

    _name = "matiamobility.qc.criterion"
    _description = "QC Criterion Library"
    _order = "name"

    name = fields.Char(
        string="Criterion",
        required=True,
        translate=True,
        help="Criterion wording copied into plan lines that pick this entry.",
    )
    target_value = fields.Char(
        string="Target Value",
        translate=True,
        help="Default target copied into the plan line; leave empty when "
        "the target is product-specific (e.g. supplier part number).",
    )
    active = fields.Boolean(
        string="Active",
        default=True,
        help="Inactive entries disappear from the picking list but stay "
        "on existing plan lines that already use them.",
    )

    def unlink(self):
        """Block deletion while plan lines still reference the criterion.

        :raises UserError: when any criterion is used by a plan line; the
            message names every blocked criterion with its line and plan
            counts and tells the user to transfer the lines first.
        :return: True when the deletion went through.
        """
        lines = self.env["matiamobility.qc.plan.line"].with_context(
            active_test=False
        ).search([("criterion_id", "in", self.ids)])
        if lines:
            blockers = []
            for criterion in self:
                used = lines.filtered(
                    lambda line: line.criterion_id == criterion
                )
                if used:
                    blockers.append(
                        self.env._(
                            "%(name)s is used by %(lines)d plan line(s) in "
                            "%(plans)d plan(s); transfer its lines to "
                            "another criterion before deleting it.",
                            name=criterion.name,
                            lines=len(used),
                            plans=len(used.mapped("plan_id")),
                        )
                    )
            raise UserError("\n".join(blockers))
        return super().unlink()

    def action_open_transfer_wizard(self):
        """Open the transfer wizard for this criterion.

        :return: ``ir.actions.act_window`` dict opening the wizard form.
        """
        self.ensure_one()
        # Open as a virtual record: the replacement is required but only
        # chosen by the user in the form, so creating the wizard here
        # would raise on the missing required field. The web client fills
        # criterion_id from the default context instead.
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Transfer and Delete"),
            "res_model": "matiamobility.qc.criterion.transfer",
            "context": {"default_criterion_id": self.id},
            "view_mode": "form",
            "views": [
                (
                    self.env.ref(
                        "matiamobility_qc."
                        "view_qc_criterion_transfer_wizard_form"
                    ).id,
                    "form",
                )
            ],
            "target": "new",
        }
