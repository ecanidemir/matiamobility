# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Quality user administration (Quality / Settings / Users).

The rights are switched with the ``NCR Reporter`` / ``NCR Manager``
checkboxes of the user list — the list itself is the whole screen (no
user form page). The list is editable (like the Notification Rules
screen) so a plain checkbox cell toggles on click, while every other
column is readonly. Ticking a box grants the right, clearing it revokes
it. NCR Managers only hold read access to ``res.users`` on purpose
(real write access would expose passwords and groups), so a one-key
checkbox write is routed to the guarded action methods
(``ResUsersQc.write``); the user record itself is never edited.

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

# Keys the users-list checkboxes write. A write made only of these keys
# is a right switch, not a user edit (see ``ResUsersQc.write``).
_QC_TOGGLE_FIELDS = {"x_ncr_reporter", "x_ncr_manager"}


class ResUsersQc(models.Model):
    """Reporter flag on internal users for the Quality settings screen."""

    _inherit = "res.users"

    x_ncr_reporter = fields.Boolean(
        string="NCR Reporter",
        compute="_compute_x_ncr_flags",
        inverse="_inverse_x_ncr_reporter",
        compute_sudo=True,
        help="Tick to give NCR Reporter rights: open NCRs, file "
        "reports, run inspection checks and plans. Untick to take "
        "them back. NCR Managers always carry this right.",
    )
    x_ncr_manager = fields.Boolean(
        string="NCR Manager",
        compute="_compute_x_ncr_flags",
        inverse="_inverse_x_ncr_manager",
        compute_sudo=True,
        help="Tick to give NCR Manager rights; untick to step the "
        "user back to reporter. Only a system administrator can "
        "change this.",
    )
    x_ncr_can_manage_reporters = fields.Boolean(
        compute="_compute_x_ncr_flags",
        compute_sudo=True,
    )
    x_ncr_can_manage_managers = fields.Boolean(
        compute="_compute_x_ncr_flags",
        compute_sudo=True,
    )

    @api.depends("group_ids")
    @api.depends_context("uid")
    def _compute_x_ncr_flags(self):
        """Read both flags from real group membership (sudo).

        The two ``x_ncr_can_manage_*`` helpers repeat what the caller
        may switch (kept for API/reporting use; the screen itself keeps
        the boxes clickable and refuses the forbidden switch with a
        clear message).

        :return: None (writes computed fields).
        """
        reporter = self.env.ref(_REPORTER_XMLID)
        manager = self.env.ref(_MANAGER_XMLID)
        caller = self.env.user
        can_manage_reporters = caller.has_group(
            _MANAGER_XMLID
        ) or caller.has_group(_SYSADMIN_XMLID)
        can_manage_managers = caller.has_group(_SYSADMIN_XMLID)
        for user in self:
            groups = user.sudo().group_ids
            user.x_ncr_reporter = reporter in groups or manager in groups
            user.x_ncr_manager = manager in groups
            user.x_ncr_can_manage_reporters = can_manage_reporters
            user.x_ncr_can_manage_managers = can_manage_managers

    def _inverse_x_ncr_reporter(self):
        """Apply the reporter checkbox: tick grants, clear revokes.

        The real work (guards, sudo, share-user refusal) stays in the
        action methods; the inverse only picks the direction.

        :return: None
        """
        for user in self:
            if user.x_ncr_reporter:
                user.action_grant_ncr_reporter()
            else:
                user.action_revoke_ncr_reporter()

    def _inverse_x_ncr_manager(self):
        """Apply the manager checkbox: tick grants, clear steps down.

        Clearing the box revokes the manager group and keeps the
        reporter group, so the user never loses quality access.

        :return: None
        """
        for user in self:
            if user.x_ncr_manager:
                user.action_grant_ncr_manager()
            else:
                user.action_revoke_ncr_manager()

    def write(self, vals):
        """Let the users-list checkboxes switch the NCR rights.

        NCR Managers hold READ-ONLY access to ``res.users`` on purpose
        (real write access would expose passwords and groups), so a
        plain checkbox save would fail with an access error. A payload
        made ONLY of the two toggle keys is therefore written as the
        superuser; the inverses still run the guarded action methods
        with the caller's own rights, so a manager-only caller can
        switch the reporter box but never the manager box. Any other
        key — or a mixed payload — keeps the standard access rules.

        :param vals: values to write.
        :return: True.
        """
        if not self.env.su and vals and set(vals) <= _QC_TOGGLE_FIELDS:
            return self.sudo().write(vals)
        return super().write(vals)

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
                self.env._(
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
                self.env._(
                    "Only the system administrator can grant or revoke "
                    "the NCR Manager right."
                )
            )

    def _is_ncr_manager_or_admin(self):
        """Whether this user may act as an NCR Manager.

        System administrators (``base.group_system``) carry every NCR
        step for development/test ease.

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
                raise UserError(self.env._("Internal users only."))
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
                raise UserError(self.env._("Internal users only."))
            if manager in user.sudo().group_ids:
                raise UserError(
                    self.env._(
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
                raise UserError(self.env._("Internal users only."))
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
                raise UserError(self.env._("Internal users only."))
            user.sudo().write(
                {"group_ids": [(3, manager.id), (4, reporter.id)]}
            )
        return True
