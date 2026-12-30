# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Per-event NCR notification rules (Quality / Settings).

One row per workflow event (submitted, decision, closed, rework
assigned, cancelled, back to draft) and per execution status (the
intermediate Execution Status badge values). Each row says WHO gets
notified (managers, reporter, technician, decider, extra people),
whether the event notifies at all, and whether the same recipients
also get an email. The NCR flow reads these rows (see
``ncr_notify.py``); there are no hardcoded recipients in the flow
anymore.
"""

import logging

from psycopg2 import IntegrityError

from odoo import _, api, fields, models

_logger = logging.getLogger(__name__)


class NcrNotifyRule(models.Model):
    """Who gets notified for each NCR workflow event.

    Fixed event set (created by data file, never by hand):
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
            ("cancel", "NCR Cancelled"),
            ("back_to_draft", "Returned to Draft"),
            ("awaiting_repair", "Execution: Awaiting Repair"),
            ("in_repair", "Execution: In Repair"),
            ("awaiting_verification", "Execution: Awaiting Verification"),
            ("awaiting_decision", "Execution: Awaiting Decision"),
            ("ready_to_close", "Execution: Ready to Close"),
            ("awaiting_transfer", "Execution: Awaiting Transfer"),
            ("transferred", "Execution: Transferred"),
            ("awaiting_return", "Execution: Awaiting Return"),
            ("returned", "Execution: Returned"),
            ("awaiting_scrap", "Execution: Awaiting Scrap"),
            ("scrapped", "Execution: Scrapped"),
            ("awaiting_children", "Execution: Awaiting Children"),
            ("children_closed", "Execution: Children Closed"),
            ("in_execution", "Execution: In Execution"),
            ("qc_check_stale", "QC Check Waiting"),
        ],
        required=True,
        readonly=True,
        help="Workflow event this rule applies to. One rule per event.",
    )
    description = fields.Char(
        string="Description",
        compute="_compute_description",
        help="What this event means, shown next to the event name "
        "so the right mail can be switched on at a glance.",
    )
    active = fields.Boolean(
        string="Active",
        default=True,
        help="Archive this rule record. Mail sending is controlled "
        "by Mail Enabled below; archived rules never notify. "
        "The record history (chatter) is always kept.",
    )
    mail_enabled = fields.Boolean(
        string="Mail Enabled",
        default=True,
        help="Send the notification mail for this event while the "
        "rule is active. Untick to silence mail without archiving "
        "the rule.",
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
    to_decider = fields.Boolean(
        string="Notify Decider",
        default=False,
        help="Notify the user who recorded the current decision "
        "on the NCR (execution-status events only).",
    )
    reminder_days = fields.Integer(
        string="Remind Every (days)",
        default=3,
        help="Awaiting-status rules only: send a reminder mail "
        "when the status has not changed for this many days, "
        "then repeat every this many days (0 means 3).",
    )
    send_email = fields.Boolean(
        string="Send Email",
        default=False,
        help="Legacy flag kept for upgrades; notifications are "
        "sent whenever the rule is active, this switch no longer "
        "gates mail.",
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

    @api.depends("stage")
    def _compute_description(self):
        """Explain each event next to its name on the rules screen.

        :return: None (writes computed field).
        """
        texts = {
            "submit": self.env._(
                "NCR submitted for review; the managers who must "
                "decide are notified."
            ),
            "decide": self.env._(
                "A decision was recorded on the NCR (also used when "
                "a repair NCR gets a new decision)."
            ),
            "close": self.env._(
                "The NCR was closed after its execution finished."
            ),
            "rework_assign": self.env._(
                "A repair technician was assigned to a repair job."
            ),
            "cancel": self.env._(
                "The NCR was cancelled before any decision."
            ),
            "back_to_draft": self.env._(
                "A submitted NCR was sent back to draft for correction."
            ),
            "awaiting_repair": self.env._(
                "Decision is repair, but no repair job exists yet."
            ),
            "in_repair": self.env._(
                "At least one repair job is open or in progress."
            ),
            "awaiting_verification": self.env._(
                "Repair jobs exist but the round is not verified "
                "with a pass verdict yet."
            ),
            "awaiting_decision": self.env._(
                "Repair finished and verified; a manager must record "
                "a new decision."
            ),
            "ready_to_close": self.env._(
                "Execution finished; the NCR can be closed. "
                "(Reserved: not assigned by the system yet.)"
            ),
            "awaiting_transfer": self.env._(
                "A decision transfer is pending or incomplete."
            ),
            "transferred": self.env._(
                "The decision transfer was validated in full."
            ),
            "awaiting_return": self.env._(
                "A vendor return is pending or incomplete."
            ),
            "returned": self.env._("The vendor return was completed in full."),
            "awaiting_scrap": self.env._(
                "Scrap orders are pending or incomplete."
            ),
            "scrapped": self.env._("All scrap orders validated in full."),
            "awaiting_children": self.env._(
                "Split decision: child NCRs are still open."
            ),
            "children_closed": self.env._(
                "All split child NCRs are closed."
            ),
            "in_execution": self.env._(
                "Execution is in progress. "
                "(Reserved: not assigned by the system yet.)"
            ),
            "qc_check_stale": self.env._(
                "A draft QC check has been waiting unfinished "
                "longer than the reminder interval."
            ),
        }
        for rule in self:
            rule.description = texts.get(rule.stage, False)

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
            # New stages start INACTIVE (mail off) except
            # awaiting_decision: the user switches each event on
            # from Notification Rules. Active means mail is sent.
            "cancel": {
                "mail_enabled": False,
                "to_managers": True,
                "to_reporter": True,
            },
            "back_to_draft": {
                "mail_enabled": False,
                "to_reporter": True,
                "to_decider": True,
            },
            "awaiting_repair": {
                "mail_enabled": False,
                "to_reporter": True,
            },
            "in_repair": {
                "mail_enabled": False,
                "to_technician": True,
            },
            "awaiting_verification": {
                "mail_enabled": False,
                "to_technician": True,
            },
            "awaiting_decision": {
                "to_managers": True,
                "to_reporter": True,
                "to_decider": True,
            },
            "ready_to_close": {
                "mail_enabled": False,
                "to_managers": True,
                "to_reporter": True,
                "to_decider": True,
            },
            "awaiting_transfer": {
                "mail_enabled": False,
                "to_reporter": True,
            },
            "transferred": {
                "mail_enabled": False,
                "to_managers": True,
                "to_reporter": True,
                "to_decider": True,
            },
            "awaiting_return": {
                "mail_enabled": False,
                "to_reporter": True,
            },
            "returned": {
                "mail_enabled": False,
                "to_managers": True,
                "to_reporter": True,
                "to_decider": True,
            },
            "awaiting_scrap": {
                "mail_enabled": False,
                "to_reporter": True,
            },
            "scrapped": {
                "mail_enabled": False,
                "to_managers": True,
                "to_reporter": True,
                "to_decider": True,
            },
            "awaiting_children": {
                "mail_enabled": False,
                "to_managers": True,
                "to_decider": True,
            },
            "children_closed": {
                "mail_enabled": False,
                "to_managers": True,
                "to_reporter": True,
                "to_decider": True,
            },
            "qc_check_stale": {
                "active": True,
                "to_managers": True,
                "to_reporter": True,
            },
            "in_execution": {
                "mail_enabled": False,
                "to_managers": True,
                "to_reporter": True,
                "to_decider": True,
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
            except Exception:
                # Deploy window: default vals may carry the new
                # to_decider column before the module upgrade has
                # created it (UndefinedColumn escapes the insert).
                # Fall back to an empty rule: every flag reads
                # False on it, so the caller stays silent instead
                # of breaking the NCR transition.
                _logger.warning(
                    "Notify rule creation for %s failed; "
                    "notification skipped",
                    stage,
                    exc_info=True,
                )
                rule = self.with_context(active_test=False).search(
                    [("stage", "=", stage)], limit=1
                )
                if not rule:
                    return self.env[self._name]
        return rule
