# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Quality user administration (Quality / Settings / Users).

NCR managers can grant/revoke the NCR Reporter right (which also
covers inspection checks and plans) on internal users — WITHOUT the
standard Access Rights permission. The toggle runs with sudo and is
narrowly guarded: the caller must be a manager or a system
administrator, and the ONLY group ever touched is the reporter group.

The NCR Manager right is reserved for system administrators
(``base.group_system``): they can grant/revoke it on the same screen,
while a manager-only caller keeps the previous behaviour (reporter
only). Manager assignment via the standard Settings, Users screen is
unchanged.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_REPORTER_XMLID = "matiamobility_qc.group_ncr_user"
_MANAGER_XMLID = "matiamobility_qc.group_ncr_manager"
_SYSADMIN_XMLID = "base.group_system"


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
        help="Read-only: managers are assigned by the system "
        "administrator, here or in Settings, Users.",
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
        """Enforce the manager-or-administrator guard for reporter toggles.

        System administrators are accepted alongside managers; the toggle
        itself still touches only the reporter group.

        :raises UserError: when the caller is neither a manager nor a
            system administrator.
        """
        user = self.env.user
        if not (
            user.has_group(_MANAGER_XMLID) or user.has_group(_SYSADMIN_XMLID)
        ):
            raise UserError(
                _(
                    "Only the NCR Manager group or the system administrator "
                    "can manage quality users."
                )
            )

    def _check_qc_admin_guard(self):
        """Enforce the system-administrator-only guard for manager toggles.

        A manager-only caller keeps the previous behaviour (reporter
        rights only) and is refused here.

        :raises UserError: when the caller is not a system administrator.
        """
        if not self.env.user.has_group(_SYSADMIN_XMLID):
            raise UserError(
                _(
                    "Only the system administrator can grant or revoke "
                    "the NCR Manager right."
                )
            )

    def _is_ncr_manager_or_admin(self):
        """Whether this user may act as an NCR Manager.

        System administrators (``base.group_system``) carry every NCR
        step for development/test ease. A manager may also approve the
        concession they decided themselves (small team; the role is
        what counts).

        :return: True for NCR Managers and system administrators.
        """
        return self.has_group(_MANAGER_XMLID) or self.has_group(
            _SYSADMIN_XMLID
        )

    def action_grant_ncr_reporter(self):
        """Grant the reporter right (manager or administrator, sudo).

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
        """Revoke the reporter right (manager or administrator, sudo).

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

    def action_grant_ncr_manager(self):
        """Grant the manager right (system administrator only, sudo).

        Idempotent; the manager group implies the reporter group.

        :return: True.
        """
        self._check_qc_admin_guard()
        manager = self.env.ref(_MANAGER_XMLID).sudo()
        for user in self:
            if user.share:
                raise UserError(_("Internal users only."))
            user.sudo().write({"group_ids": [(4, manager.id)]})
        return True

    def action_revoke_ncr_manager(self):
        """Revoke the manager right (system administrator only, sudo).

        Steps the user down to reporter instead of removing access
        entirely: the manager group is removed and the reporter group
        is kept explicitly.

        :return: True.
        """
        self._check_qc_admin_guard()
        manager = self.env.ref(_MANAGER_XMLID).sudo()
        reporter = self.env.ref(_REPORTER_XMLID).sudo()
        for user in self:
            if user.share:
                raise UserError(_("Internal users only."))
            user.sudo().write(
                {"group_ids": [(3, manager.id), (4, reporter.id)]}
            )
        return True
