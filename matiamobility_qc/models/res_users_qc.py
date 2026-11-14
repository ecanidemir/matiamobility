# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Quality user administration (Quality / Settings / Users).

NCR managers can grant/revoke the NCR Reporter right (which also
covers inspection checks and plans) on internal users — WITHOUT the
standard Access Rights permission. The toggle runs with sudo and is
narrowly guarded: the caller must be a manager, and the ONLY group
ever touched is the reporter group. Manager assignment stays
exclusively with the system administrator via Settings, Users.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_REPORTER_XMLID = "matiamobility_qc.group_ncr_user"
_MANAGER_XMLID = "matiamobility_qc.group_ncr_manager"


class ResUsersQc(models.Model):
    """Reporter flag on internal users for the Quality settings screen."""

    _inherit = "res.users"

    x_ncr_reporter = fields.Boolean(
        string="NCR Reporter",
        compute="_compute_x_ncr_flags",
        compute_sudo=True,
        help="Grants NCR Reporter: open NCRs, file reports, run "
        "inspection checks and plans. NCR Managers always carry "
        "this right.",
    )
    x_ncr_manager = fields.Boolean(
        string="NCR Manager",
        compute="_compute_x_ncr_flags",
        compute_sudo=True,
        help="Read-only: managers are assigned only by the system "
        "administrator in Settings, Users.",
    )

    @api.depends_context("uid")
    def _compute_x_ncr_flags(self):
        """Read both flags from real group membership (sudo).

        :return: None (writes computed fields).
        """
        reporter = self.env.ref(_REPORTER_XMLID)
        manager = self.env.ref(_MANAGER_XMLID)
        for user in self:
            groups = user.sudo().group_ids
            user.x_ncr_reporter = reporter in groups or manager in groups
            user.x_ncr_manager = manager in groups

    def _check_qc_user_guard(self):
        """Enforce the manager-only, reporter-only guard.

        :raises UserError: when the caller is not a manager.
        """
        if not self.env.user.has_group(_MANAGER_XMLID):
            raise UserError(
                _(
                    "Only the NCR Manager group can manage quality users."
                )
            )

    def action_grant_ncr_reporter(self):
        """Grant the reporter right (manager only, sudo).

        Idempotent; managers already carry the right implicitly.

        :return: True.
        """
        self._check_qc_user_guard()
        reporter = self.env.ref(_REPORTER_XMLID).sudo()
        for user in self:
            if user.share:
                raise UserError(_("Internal users only."))
            user.sudo().write({"group_ids": [(4, reporter.id)]})
        return True

    def action_revoke_ncr_reporter(self):
        """Revoke the reporter right (manager only, sudo).

        Never touches the manager group: managers keep the right
        through implication, and revoking it is refused explicitly.

        :raises UserError: when the target is a manager.
        :return: True.
        """
        self._check_qc_user_guard()
        reporter = self.env.ref(_REPORTER_XMLID).sudo()
        manager = self.env.ref(_MANAGER_XMLID).sudo()
        for user in self:
            if user.share:
                raise UserError(_("Internal users only."))
            if manager in user.sudo().group_ids:
                raise UserError(
                    _(
                        "NCR managers always carry reporter rights; "
                        "manager assignment is done by the administrator."
                    )
                )
            user.sudo().write({"group_ids": [(3, reporter.id)]})
        return True
