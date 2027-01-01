# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Notify the source NCR when its scrap order is validated."""

import logging

from odoo import _, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class StockScrap(models.Model):
    """Tell the NCR when the warehouse completes its scrap order.

    The decision creates the scrap order as a draft and the warehouse
    validates it later; the manager closes the NCR only afterwards. This
    hook keeps the NCR informed (chatter note + stored execution badge)
    without ever disturbing the scrap validation: every failure is
    logged and swallowed. The note only promises "can be closed" when
    the closing coverage check really passes.
    """

    _inherit = "stock.scrap"

    def do_scrap(self):
        """Post on the linked NCR after the scrap is validated.

        Only a scrap that actually moved from draft to done notifies, so
        repeated calls never duplicate the note.

        :return: super result.
        """
        was_draft = {
            scrap.id: scrap.state == "draft" for scrap in self
        }
        # Snapshot execution statuses BEFORE the scrap validates:
        # the stored compute may refresh during validation, and the
        # hook below needs the pre-change value to fire once.
        old_statuses = {}
        for scrap in self:
            if scrap.state != "draft":
                continue
            try:
                linked = self.env["matiamobility.ncr"].sudo().search(
                    [
                        ("line_ids.scrap_id", "=", scrap.id),
                        ("state", "=", "decided"),
                    ]
                )
                if scrap.origin:
                    linked |= self.env["matiamobility.ncr"].sudo().search(
                        [
                            ("name", "=", scrap.origin),
                            ("state", "=", "decided"),
                        ]
                    )
                for ncr in linked:
                    old_statuses[ncr.id] = ncr.execution_status
            except Exception:
                _logger.warning(
                    "NCR execution status snapshot skipped for %s",
                    scrap.name,
                    exc_info=True,
                )
        res = super().do_scrap()
        for scrap in self:
            if scrap.state != "done" or not was_draft.get(scrap.id):
                continue
            try:
                ncrs = self.env["matiamobility.ncr"].sudo().search(
                    [
                        ("line_ids.scrap_id", "=", scrap.id),
                        ("state", "=", "decided"),
                    ]
                )
                if scrap.origin:
                    # Supplementary scraps are not any line's primary:
                    # resolve their NCR by the origin name too, so the
                    # stored badge refreshes after they validate.
                    ncrs |= self.env["matiamobility.ncr"].sudo().search(
                        [
                            ("name", "=", scrap.origin),
                            ("state", "=", "decided"),
                        ]
                    )
            except Exception:
                _logger.warning(
                    "NCR scrap notification skipped for %s",
                    scrap.name,
                    exc_info=True,
                )
                continue
            for ncr in ncrs:
                try:
                    ncr._compute_execution_status()
                except Exception:
                    _logger.warning(
                        "NCR execution badge refresh skipped for %s",
                        ncr.name,
                        exc_info=True,
                    )
                try:
                    ncr._notify_exec_change(
                        old_statuses.get(ncr.id, ncr.execution_status),
                        ncr.execution_status,
                    )
                except Exception:
                    _logger.warning(
                        "NCR execution status notification skipped for %s",
                        ncr.name,
                        exc_info=True,
                    )
                try:
                    if self._ncr_scrap_ready(ncr):
                        ncr.message_post(
                            body=self.env._(
                                "Scrap %(scrap)s was validated by %(user)s; "
                                "%(ncr)s can be closed.",
                                scrap=scrap.name,
                                user=self.env.user.display_name,
                                ncr=ncr.name,
                            ),
                            subtype_xmlid="mail.mt_note",
                        )
                    else:
                        ncr.message_post(
                            body=self.env._(
                                "Scrap %(scrap)s was validated by %(user)s; "
                                "%(ncr)s still has open execution "
                                "documents.",
                                scrap=scrap.name,
                                user=self.env.user.display_name,
                                ncr=ncr.name,
                            ),
                            subtype_xmlid="mail.mt_note",
                        )
                except Exception:
                    _logger.warning(
                        "NCR scrap notification skipped for %s",
                        ncr.name,
                        exc_info=True,
                    )
                try:
                    # Recovered parts return to stock now that the
                    # scrap moved: one adjustment + internal move per
                    # unexecuted salvage line, idempotent via the
                    # move stamp, failures logged and swallowed so
                    # the scrap validation above never rolls back.
                    ncr._execute_salvage_lines()
                except Exception:
                    _logger.warning(
                        "Recovered parts execution skipped for %s",
                        ncr.name,
                        exc_info=True,
                    )
        return res

    def _ncr_scrap_ready(self, ncr):
        """Tell whether the NCR's scrap coverage check would pass.

        Only used to choose the chatter wording; the real gate always
        runs at closing.

        :param ncr: the linked NCR (sudo recordset).
        :return: True when every batch's scrap order is done and covers
            the batch.
        """
        try:
            ncr._check_close_scrap()
        except UserError:
            return False
        return True
