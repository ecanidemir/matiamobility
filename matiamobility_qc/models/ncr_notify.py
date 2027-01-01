# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Settings-driven NCR notifications (no hardcoded recipients).

Reads ``matiamobility.ncr.notify.rule`` per event. Broadcast events
(submit/decide/close/cancel/back/execution-status changes) never
schedule per-recipient to-dos - they
piled up identical overdue entries on the record chatter - they
only mail when the rule opted in. The single scheduled to-do left
is the technician assignment (one user, one job). Record history
(chatter posts) is always kept.
"""

import logging

from odoo import _, api, fields, models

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
        texts = {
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
            "cancel": (
                self.env._("NCR cancelled: %s", name),
                self.env._("This NCR was cancelled."),
            ),
            "back_to_draft": (
                self.env._("NCR back to draft: %s", name),
                self.env._(
                    "This NCR was sent back to draft for rework "
                    "of the submission."
                ),
            ),
        }
        if stage in texts:
            return texts[stage]
        # Execution-status stages share one wording; the label comes
        # from the execution_status selection itself.
        labels = dict(
            self._fields["execution_status"]._description_selection(
                self.env
            )
        )
        label = labels.get(stage, stage)
        return (
            self.env._("NCR status changed: %s (%s)", name, label),
            self.env._(
                "The execution status of this NCR is now: %s.", label
            ),
        )

    def _notify_stage(self, stage, technician=None, reminder=False):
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
        # mail_enabled is a new stored column: during the deploy
        # window (code pulled, module not yet upgraded) reading it
        # raises UndefinedColumn. A savepoint-guarded read defaults
        # to enabled instead of breaking the transition.
        try:
            with self.env.cr.savepoint(flush=False):
                mail_enabled = rule.mail_enabled
        except Exception:
            _logger.warning(
                "Notify mail flag read failed for %s; sending anyway",
                self.name,
                exc_info=True,
            )
            mail_enabled = True
        if not mail_enabled:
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
        if self.decider_id:
            # to_decider is a new stored column: during the deploy
            # window (code pulled, module not yet upgraded) reading
            # it raises UndefinedColumn. A savepoint-guarded read
            # degrades to "off" instead of breaking the transition;
            # after the upgrade the flag works normally.
            try:
                with self.env.cr.savepoint(flush=False):
                    to_decider = rule.to_decider
            except Exception:
                _logger.warning(
                    "Notify decider flag read failed for %s; "
                    "decider not notified",
                    self.name,
                    exc_info=True,
                )
                to_decider = False
            if to_decider:
                recipients |= self.decider_id
        recipients |= rule.extra_user_ids.sudo()
        recipients = recipients.filtered("active")
        # Company scope: a TR record never mails US-only users (and
        # vice versa). Allowed companies decide, read via sudo so
        # multi-company record rules cannot hide foreign users.
        if self.company_id:
            recipients = recipients.sudo().filtered(
                lambda user: self.company_id.id
                in user.company_ids.sudo().ids
            )
        if not recipients:
            return True
        summary, note = self._notify_texts(stage, self.name)
        if reminder:
            summary = self.env._("Reminder: %s", summary)
        if (
            stage == "rework_assign"
            and technician
            and technician in recipients
        ):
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
        # An active rule mails its recipients (the legacy
        # send_email column no longer gates anything).
        try:
            self._notify_email(summary, note, recipients)
        except Exception:
            _logger.warning(
                "NCR notification email failed for %s", self.name,
                exc_info=True,
            )
        return True

    def _notify_exec_change(self, old_status, new_status, technician=None):
        """Notify when the execution status changed to a new value.

        The changed-to value is used as the rule stage, so every
        Execution Status badge value has its own rule row. Silent
        for trusted migrations, for suppressed transactions (the
        decide/close flows fire their own stage at the end), and
        when the status did not change or became empty.

        :param old_status: execution_status before the change.
        :param new_status: execution_status after the change.
        :param technician: user record for the technician branch.
        :return: True.
        """
        if is_trusted_migration(self.env):
            return True
        if self.env.context.get("ncr_exec_notify_suppress"):
            return True
        if not new_status or old_status == new_status:
            return True
        # A new status starts a fresh reminder clock: clear the
        # previous stage's reminder stamp so the stale-status
        # cron cannot fire immediately on entry.
        if self.last_reminder_date:
            self.sudo().write({"last_reminder_date": False})
        return self._notify_stage(
            new_status, technician=technician
        )

    def write(self, vals):
        """Write, then notify on execution-status changes.

        Snapshots the (stored) execution_status before the write
        and fires the changed-to stage afterwards. Trusted
        migrations and suppressed transactions pass through plain.

        :param vals: values to write.
        :return: True.
        """
        if is_trusted_migration(self.env):
            return super().write(vals)
        old_statuses = {
            rec.id: rec.execution_status for rec in self
        }
        result = super().write(vals)
        if not self.env.context.get("ncr_exec_notify_suppress"):
            for rec in self:
                rec._notify_exec_change(
                    old_statuses.get(rec.id), rec.execution_status
                )
        return result

    @api.model
    def _cron_status_reminders(self):
        """Remind rule recipients when an execution status goes stale.

        Daily cron: a decided NCR whose execution status has not
        changed for at least the stage rule's reminder_days
        (measured from the last reminder, or the last write
        before the first reminder) gets one reminder mail to its
        stage rule's recipients, then again every reminder_days
        days. Inactive rules stay silent and are not stamped, so
        enabling a rule later reminds at once on the next cron run.

        :return: number of reminders sent.
        """
        today = fields.Date.context_today(self)
        awaiting = (
            "awaiting_repair",
            "awaiting_verification",
            "awaiting_decision",
            "awaiting_transfer",
            "awaiting_return",
            "awaiting_scrap",
            "awaiting_children",
        )
        candidates = self.search(
            [
                ("state", "=", "decided"),
                ("execution_status", "in", awaiting),
                ("active", "=", True),
            ]
        )
        sent = 0
        for rec in candidates:
            try:
                rule = (
                    self.env["matiamobility.ncr.notify.rule"]
                    .sudo()
                    ._ensure_stage(rec.execution_status)
                )
                if not rule.active or not rule.mail_enabled:
                    continue
                days = (
                    rule.reminder_days
                    if rule.reminder_days and rule.reminder_days > 0
                    else 3
                )
                # The stamp resets on every execution-status
                # change (see _notify_exec_change), so within one
                # status it alone governs the repeat cadence;
                # write_date only seeds the first reminder.
                base = rec.last_reminder_date or (
                    rec.write_date.date() if rec.write_date else today
                )
                if (today - base).days < days:
                    continue
                technician = None
                jobs = rec.rework_job_ids.filtered(
                    lambda job: job.state
                    in ("open", "in_progress", "done")
                )
                if jobs:
                    technician = jobs[-1].operator_id or None
                rec._notify_stage(
                    rec.execution_status,
                    technician=technician,
                    reminder=True,
                )
                rec.sudo().write({"last_reminder_date": today})
                sent += 1
            except Exception:
                _logger.warning(
                    "Status reminder skipped for %s", rec.name,
                    exc_info=True,
                )
                continue
        return sent

    def _notify_email_from(self, message=None):
        """From address for the grouped notification mail.

        Uses ``notifications@<domain>`` (display name = company
        name) so an acting user who is also a recipient does not
        trigger a sender-copy duplicate from the mail server.
        Domain resolution order: (1) the first active outgoing mail
        server's ``from_filter`` - the deployment mail domain the
        server accepts From headers for; (2) the NCR company's
        email domain; (3) the previous chain (sender, then company,
        then message). The mail-server lookup is savepoint-guarded
        so a missing/broken server config never breaks the NCR
        transition.

        :param message: chatter message already created (fallback).
        :return: ``email_from`` value for ``mail.mail``.
        """
        company = self.company_id
        domain = ""
        try:
            with self.env.cr.savepoint(flush=False):
                server = (
                    self.env["ir.mail_server"]
                    .sudo()
                    .search(
                        [("active", "=", True)],
                        order="sequence",
                        limit=1,
                    )
                )
                from_filter = (server.from_filter or "") if server else ""
                first = next(
                    (
                        part.strip()
                        for part in from_filter.split(",")
                        if part.strip()
                    ),
                    "",
                )
                candidate = first.rsplit("@", 1)[-1].strip().lower()
                if candidate and "." in candidate and not any(
                    ch.isspace() or ch in "<>\"'(),;:@[]\\"
                    for ch in candidate
                ):
                    domain = candidate
        except Exception:
            _logger.warning(
                "NCR notification mail server lookup failed for %s; "
                "falling back to the company domain",
                self.name,
                exc_info=True,
            )
            domain = ""
        if not domain:
            email = (company.email or "").strip() if company else ""
            if "@" in email:
                domain = email.rsplit("@", 1)[-1].strip().lower()
        if domain:
            addr = "notifications@%s" % domain
            return "%s <%s>" % (company.name or addr, addr)
        return (
            self.env.user.partner_id.email_formatted
            or self.env.company.email_formatted
            or (message.email_from if message else False)
        )

    def _notify_email(self, summary, note, recipients):
        """Email the rule recipients with ONE grouped mail.

        Same summary/note wording as the to-do; the body adds the NCR
        name. All recipients that have an email address share a
        single outgoing mail (one To: list) instead of one mail per
        manager/recipient, so a status change never spams a flurry
        of identical mails. The chatter message is still posted and
        every recipient keeps their own notification tracking row.
        Recipients without an email address are skipped silently,
        and any mail failure is swallowed so notifications never
        break the NCR transition.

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
            partners = emailed.mapped("partner_id")
            # Create the chatter message directly: message_post
            # would notify every partner with its own mail, which
            # is exactly the per-recipient spam this grouping
            # avoids (and 19.0 has no notify=False escape hatch).
            sender = self.env.user
            message = (
                self.sudo()
                .env["mail.message"]
                .sudo()
                .create(
                    {
                        "model": self._name,
                        "res_id": self.id,
                        "subject": summary,
                        "body": body,
                        "message_type": "user_notification",
                        "subtype_id": self.env.ref("mail.mt_note").id,
                        "author_id": self.env.user.partner_id.id,
                        "email_from": sender.partner_id.email_formatted,
                        "partner_ids": [(6, 0, partners.ids)],
                    }
                )
            )
            mail = (
                self.env["mail.mail"]
                .sudo()
                .create(
                    {
                        "subject": summary,
                        "body_html": body,
                        "email_from": self._notify_email_from(message),
                        "email_to": ", ".join(
                            user.email.strip() for user in emailed
                        ),
                        "recipient_ids": [(6, 0, partners.ids)],
                        "mail_message_id": message.id,
                        "auto_delete": False,
                    }
                )
            )
            self.env["mail.notification"].sudo().create(
                [
                    {
                        "mail_message_id": message.id,
                        "mail_mail_id": mail.id,
                        "res_partner_id": user.partner_id.id,
                        "mail_email_address": user.email.strip(),
                        "notification_type": "email",
                        "notification_status": "ready",
                    }
                    for user in emailed
                ]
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
        # Mixed models cannot be unioned into one recordset
        # ("inconsistent models"); collect records in a plain list.
        records = [self]
        if self.decision in ("return_stock", "vendor_return"):
            if self.return_picking_id:
                records.append(self.return_picking_id)
        if self.decision == "scrap":
            records.extend(self.line_ids.mapped("scrap_id"))
        if self.decision in ("rework", "split"):
            records.extend(
                self.rework_job_ids.filtered(
                    lambda job: job.state in ("open", "in_progress", "done")
                )
            )
            records.extend(self._split_child_ids())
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
        old_statuses = {}
        if not is_trusted_migration(self.env):
            ncr_ids = {
                vals.get("ncr_id")
                for vals in vals_list
                if vals.get("ncr_id")
            }
            for ncr in self.env["matiamobility.ncr"].browse(ncr_ids):
                old_statuses[ncr.id] = ncr.execution_status
        jobs = super().create(vals_list)
        if is_trusted_migration(self.env):
            return jobs
        for job in jobs:
            if job.ncr_id:
                job.ncr_id._notify_exec_change(
                    old_statuses.get(job.ncr_id.id),
                    job.ncr_id.execution_status,
                    technician=job.operator_id or None,
                )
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
        old_statuses = {}
        if not is_trusted_migration(self.env):
            for job in self:
                if job.ncr_id:
                    old_statuses[job.ncr_id.id] = (
                        job.ncr_id.execution_status
                    )
        result = super().write(vals)
        if not is_trusted_migration(self.env):
            for job in self:
                if job.ncr_id:
                    job.ncr_id._notify_exec_change(
                        old_statuses.get(job.ncr_id.id),
                        job.ncr_id.execution_status,
                        technician=job.operator_id or None,
                    )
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
