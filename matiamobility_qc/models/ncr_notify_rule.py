# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Per-event NCR notification rules (Quality / Settings).

One row per workflow event (submitted, decision, closed, rework
assigned). Each row says WHO gets a to-do (managers, reporter,
technician, extra people), whether the event notifies at all, and
whether the same recipients also get an email. The NCR flow reads
these rows (see ``ncr_notify.py``); there are no hardcoded recipients
in the flow anymore.
"""

from psycopg2 import IntegrityError

from odoo import _, api, fields, models


class NcrNotifyRule(models.Model):
    """Who gets a to-do for each NCR workflow event.

    Fixed set of four events (created by data file, never by hand):
    managers edit the flags from Quality / Settings / Notification
    Rules. Reads in the flow use sudo; the rows are manager-only.
    An optional email goes to the same recipients when Send Email is
    on (recipients without an email address are skipped).
    """

    _name = "matiamobility.ncr.notify.rule"
    _description = "NCR Notification Rule"
    _rec_name = "stage"
    _order = "id"

    stage = fields.Selection(
        string="Event",
        selection=[
            ("submit", "NCR Submitted"),
            ("decide", "Decision Recorded"),
            ("close", "NCR Closed"),
            ("rework_assign", "Repair Assigned"),
        ],
        required=True,
        readonly=True,
        help="Workflow event this rule applies to. One rule per event.",
    )
    active = fields.Boolean(
        string="Enabled",
        default=True,
        help="Untick to silence all notifications for this event. "
        "The record history (chatter) is always kept.",
    )
    to_managers = fields.Boolean(
        string="Notify NCR Managers",
        default=False,
        help="Send a to-do to every NCR manager.",
    )
    to_reporter = fields.Boolean(
        string="Notify Reporter",
        default=False,
        help="Send a to-do to the user who reported the NCR.",
    )
    to_technician = fields.Boolean(
        string="Notify Technician",
        default=False,
        help="Send a to-do to the assigned repair technician "
        "(repair events only).",
    )
    send_email = fields.Boolean(
        string="Send Email",
        default=False,
        help="Also email this event to the recipients above who have "
        "an email address. Recipients without one are skipped.",
    )
    extra_user_ids = fields.Many2many(
        string="Additional People",
        comodel_name="res.users",
        relation="matiamobility_ncr_notify_rule_users_rel",
        column1="rule_id",
        column2="user_id",
        help="Extra users who also receive a to-do for this event.",
    )

    _stage_unique = models.Constraint(
        "UNIQUE(stage)",
        # pylint: disable-next=prefer-env-translation
        _("One notification rule per event; edit the existing row."),
    )

    @api.model
    def _defaults_for(self, stage):
        """Default flags for an event (used on first creation).

        :param stage: event key.
        :return: values dict.
        """
        return {
            "submit": {
                "to_managers": True,
            },
            "decide": {
                "to_reporter": True,
            },
            "close": {
                "to_managers": True,
                "to_reporter": True,
            },
            "rework_assign": {
                "to_technician": True,
            },
        }.get(stage, {})

    @api.model
    def _ensure_stage(self, stage):
        """Fetch the rule row for an event, creating the default if missing.

        Idempotent; makes the flow robust when a row was deleted by hand.

        :param stage: event key.
        :return: rule record.
        """
        rule = self.with_context(active_test=False).search(
            [("stage", "=", stage)], limit=1
        )
        if not rule:
            vals = {"stage": stage, "active": True}
            vals.update(self._defaults_for(stage))
            try:
                with self.env.cr.savepoint():
                    rule = self.create(vals)
            except IntegrityError:
                # Concurrent submit created the row first (UNIQUE
                # stage): fall back to the winner's record.
                rule = self.with_context(active_test=False).search(
                    [("stage", "=", stage)], limit=1
                )
        return rule
