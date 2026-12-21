# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Settings-driven NCR notifications (no hardcoded recipients).

Reads ``matiamobility.ncr.notify.rule`` per event. Broadcast events
(submit/decide/close) never schedule per-recipient to-dos - they
piled up identical overdue entries on the record chatter - they
only mail when the rule opted in. The single scheduled to-do left
is the technician assignment (one user, one job). Record history
(chatter posts) is always kept.
"""

import logging

from odoo import _, api, models

from markupsafe import Markup, escape

_logger = logging.getLogger(__name__)

from ..ncr_stock import is_trusted_migration


class NcrNotify(models.Model):
    """Notification helper mixed into the NCR."""

    _inherit = "matiamobility.ncr"

    def _decision_label(self):
        """Translated label of the current decision (or the key)."""
        selection = dict(
            self._fields["decision"]._description_selection(self.env)
        )
        return selection.get(self.decision, self.decision or "")

    def _notify_texts(self, stage, name):
        """Summary + note per event (single source for wording).

        :param stage: event key.
        :param name: record display name for the summary.
        :return: (summary, note) lazy-translated pair.
        """
        return {
            "submit": (
                self.env._("NCR awaiting decision: %s", name),
                self.env._("Evaluate the nonconformity and record a decision."),
            ),
            "decide": (
                self.env._("Decision recorded: %s", name),
                self.env._(
                    "The manager recorded a decision on this NCR "
                    "(decision: %s). Please complete the Impact tab "
                    "before closing and carry out the required action.",
                    self._decision_label(),
                ),
            ),
            "close": (
                self.env._("NCR closed: %s", name),
                self.env._("This NCR is closed."),
            ),
            "rework_assign": (
                self.env._("Repair assigned: %s", name),
                self.env._("You are assigned as technician."),
            ),
        }[stage]

    def _notify_stage(self, stage, technician=None):
        """Email the rule recipients; to-do only for technician assignment.

        Reads the rule with sudo (reporters have no settings rights);
        skips silently when the event is disabled or nobody matches.

        :param stage: event key (submit/decide/close/rework_assign).
        :param technician: user record for rework assignment.
        :return: True.
        """
        self.ensure_one()
        rule = (
            self.env["matiamobility.ncr.notify.rule"]
            .sudo()
            ._ensure_stage(stage)
        )
        if not rule.active:
            return True
        recipients = self.env["res.users"]
        if rule.to_managers:
            recipients |= (
                self.env.ref("matiamobility_qc.group_ncr_manager")
                .sudo()
                .user_ids
            )
        if rule.to_reporter and self.reporter_id:
            recipients |= self.reporter_id
        if rule.to_technician and technician:
            recipients |= technician
        recipients |= rule.extra_user_ids.sudo()
        recipients = recipients.filtered("active")
        if not recipients:
            return True
        summary, note = self._notify_texts(stage, self.name)
        if stage == "rework_assign" and technician:
            try:
                self.activity_schedule(
                    "mail.mail_activity_data_todo",
                    user_id=technician.id,
                    summary=summary,
                    note=note,
                )
            except Exception:
                _logger.warning(
                    "Technician to-do scheduling failed for %s", self.name,
                    exc_info=True,
                )
        if rule.send_email:
            try:
                self._notify_email(summary, note, recipients)
            except Exception:
                _logger.warning(
                    "NCR notification email failed for %s", self.name,
                    exc_info=True,
                )
        return True

    def _notify_email(self, summary, note, recipients):
        """Email the rule recipients that have an email address.

        Same summary/note wording as the to-do; the body adds the NCR
        name. Recipients without an email address are skipped silently,
        and any mail failure is swallowed so notifications never break
        the NCR transition.

        :param summary: email subject (same as the to-do summary).
        :param note: email body text (same as the to-do note).
        :param recipients: user recordset resolved by the rule.
        :return: True.
        """
        emailed = recipients.sudo().filtered(
            lambda user: (user.email or "").strip()
        )
        if not emailed:
            return True
        try:
            body = Markup("%s<br/>%s") % (note, self.name)
            links = self._notify_link_html()
            if links:
                body = Markup("%s<br/>%s") % (body, links)
            self.sudo().message_notify(
                subject=summary,
                body=body,
                partner_ids=emailed.mapped("partner_id").ids,
            )
        except Exception:
            _logger.warning(
                "NCR notification email failed for %s", self.name,
                exc_info=True,
            )
        return True


    def _notify_link_html(self):
        """Clickable links to this NCR and its execution documents.

        :return: Markup with anchors, or empty Markup when no base
            URL is configured (names then stay plain body text).
        """
        base = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("web.base.url", "")
            or ""
        ).rstrip("/")
        if not base:
            return Markup("")
        records = self
        if self.decision in ("return_stock", "vendor_return"):
            records |= self.return_picking_id
        if self.decision == "scrap":
            records |= self.line_ids.mapped("scrap_id")
        if self.decision in ("rework", "split"):
            records |= self.rework_job_ids.filtered(
                lambda job: job.state in ("open", "in_progress", "done")
            )
            records |= self._split_child_ids()
        anchors = []
        for record in records:
            anchors.append(
                Markup('<a href="%s/web#id=%s&model=%s">%s</a>')
                % (
                    escape(base),
                    record.id,
                    escape(record._name),
                    escape(record.display_name),
                )
            )
        return Markup(", ").join(anchors)


class NcrReworkNotify(models.Model):
    """Notify the technician when a rework job gets one."""

    _inherit = "matiamobility.ncr.rework"

    @api.model_create_multi
    def create(self, vals_list):
        """Notify on creation with a technician set.

        :param vals_list: list of value dicts.
        :return: created recordset.
        """
        jobs = super().create(vals_list)
        if is_trusted_migration(self.env):
            return jobs
        for job in jobs:
            if job.operator_id and job.state in ("open", "in_progress"):
                try:
                    job.ncr_id._notify_stage(
                        "rework_assign", technician=job.operator_id
                    )
                except Exception:
                    _logger.warning(
                        "Technician assignment notification failed for %s",
                        job.name,
                        exc_info=True,
                    )
                    continue
        return jobs

    def write(self, vals):
        """Notify when the technician changes.

        :param vals: values to write.
        :return: True.
        """
        result = super().write(vals)
        if "operator_id" in vals and not is_trusted_migration(self.env):
            for job in self:
                if job.operator_id and job.state in (
                    "open",
                    "in_progress",
                ):
                    try:
                        job.ncr_id._notify_stage(
                            "rework_assign", technician=job.operator_id
                        )
                    except Exception:
                        _logger.warning(
                            "Technician assignment notification failed "
                            "for %s",
                            job.name,
                            exc_info=True,
                        )
                        continue
        return result
