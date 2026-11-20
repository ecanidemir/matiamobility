# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Quality / Settings / Users checkboxes (no row buttons).

The users screen is a single list: ticking ``NCR Reporter`` or
``NCR Manager`` grants the right, clearing it revokes it. These tests
drive the same write path the checkbox uses (``x_ncr_*`` inverse), so
they cover the screen without a browser.
"""

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged


@tagged("standard", "at_install")
class TestQcUserToggles(TransactionCase):
    """Checkbox toggles grant/revoke the NCR rights."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.reporter_group = cls.env.ref("matiamobility_qc.group_ncr_user")
        cls.manager_group = cls.env.ref("matiamobility_qc.group_ncr_manager")
        sysadmin_group = cls.env.ref("base.group_system")
        # The test user is the administrator: manager toggles pass.
        cls.env.user.write(
            {
                "group_ids": [
                    (4, sysadmin_group.id),
                    (4, cls.manager_group.id),
                ]
            }
        )
        cls.target = cls.env["res.users"].create(
            {
                "name": "Toggle Target",
                "login": "qc_toggle_target",
            }
        )
        cls.manager_only = cls.env["res.users"].create(
            {
                "name": "Toggle Manager Only",
                "login": "qc_toggle_manager_only",
                "group_ids": [(4, cls.manager_group.id)],
            }
        )

    def test_reporter_checkbox_grants_and_revokes(self):
        """Tick adds the reporter group; clearing removes it again."""
        self.target.write({"x_ncr_reporter": True})
        self.assertIn(self.reporter_group, self.target.group_ids)
        self.assertTrue(self.target.x_ncr_reporter)

        self.target.write({"x_ncr_reporter": False})
        self.assertNotIn(self.reporter_group, self.target.group_ids)
        self.assertFalse(self.target.x_ncr_reporter)

    def test_manager_checkbox_grants_and_steps_down(self):
        """Tick adds the manager group; clearing keeps reporter access."""
        self.target.write({"x_ncr_manager": True})
        self.assertIn(self.manager_group, self.target.group_ids)
        self.assertTrue(self.target.x_ncr_manager)
        self.assertTrue(self.target.x_ncr_reporter)

        self.target.write({"x_ncr_manager": False})
        self.assertNotIn(self.manager_group, self.target.group_ids)
        self.assertIn(self.reporter_group, self.target.group_ids)
        self.assertFalse(self.target.x_ncr_manager)
        self.assertTrue(self.target.x_ncr_reporter)

    def test_manager_checkbox_refused_for_manager_only_caller(self):
        """Only the system administrator may switch the manager box."""
        with self.assertRaises(UserError):
            self.target.with_user(self.manager_only).write(
                {"x_ncr_manager": True}
            )
        self.assertNotIn(self.manager_group, self.target.group_ids)

    def test_manager_only_caller_switches_reporter_box(self):
        """A manager may use the reporter box without users write access."""
        self.target.with_user(self.manager_only).write(
            {"x_ncr_reporter": True}
        )
        self.assertIn(self.reporter_group, self.target.group_ids)

    def test_toggle_exception_never_covers_other_user_fields(self):
        """A manager still cannot edit any other field of the user."""
        with self.assertRaises(AccessError):
            self.target.with_user(self.manager_only).write(
                {"name": "Renamed By Manager"}
            )

    def test_can_manage_flags_mark_editable_boxes(self):
        """The list keeps a box read-only when the caller lacks the right."""
        admin_view = self.target.with_user(self.env.user)
        self.assertTrue(admin_view.x_ncr_can_manage_reporters)
        self.assertTrue(admin_view.x_ncr_can_manage_managers)

        manager_view = self.target.with_user(self.manager_only)
        self.assertTrue(manager_view.x_ncr_can_manage_reporters)
        self.assertFalse(manager_view.x_ncr_can_manage_managers)
