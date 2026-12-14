# -*- coding: utf-8 -*-
"""Purchase watcher: flag released plans when a linked RFQ/PO is gone.

Kaynak: matia (Odoo 15) ``purchase_order_mpp_watcher.py``.
19 degisikligi: ``unlink()`` override YOK -> ``@api.ondelete`` (19 kalibi).
Never blocks: cancel/delete always succeed; released plans linked by
PO origin (= plan name) only get needs_revision + a chatter note.
"""
import logging

from odoo import _, api, models


_logger = logging.getLogger(__name__)


class PurchaseOrderPlanningWatcher(models.Model):
    """Watch plan-linked RFQs/POs for cancel/unlink after release."""

    _inherit = 'purchase.order'

    def _planning_flag_released_plans(self, what, names=None,
                                      origins=None):
        """Set needs_revision + chatter note on released plans.

        Best-effort by design: watcher failures must never break the
        underlying cancel/unlink.

        @param what: 'cancelled' or 'deleted' (for the message).
        @param names: PO names for the message (default: self names).
        @param origins: PO origins to match plans (default: self
            origins; ondelete passes these explicitly because the
            records are already gone).
        @return: None.
        """
        try:
            if origins is None:
                try:
                    origins = list({
                        o for o in self.mapped('origin') if o})
                except Exception:
                    origins = []
            if names is None:
                try:
                    names = self.mapped('name')
                except Exception:
                    names = []
            plans = self.env['matiamobility.planning.plan'].browse()
            if origins:
                try:
                    plans = self.env[
                        'matiamobility.planning.plan'].search([
                            ('name', 'in', origins),
                            ('release_state', 'in',
                             ['released', 'closed']),
                        ])
                except Exception:
                    _logger.warning(
                        'Planning watcher plan lookup failed.',
                        exc_info=True)
        except Exception:
            _logger.warning(
                'Planning watcher flag failed.', exc_info=True)
            return
        for plan in plans:
            try:
                # sudo for access: group_user is read-only on plans
                # (direct writes stay blocked), so the system flag is
                # written elevated. The chatter author still resolves
                # to the acting user (message_post through the caller
                # env, like _rfq_bom_chatter does).
                sudo_plan = self.env[
                    'matiamobility.planning.plan'].sudo().browse(plan.id)
                sudo_plan.write({'needs_revision': True})
                user_plan = self.env['matiamobility.planning.plan'].browse(
                    plan.id)
                if what == 'deleted':
                    user_plan.message_post(body=self.env._(
                        '%s was deleted after release rev %s. Check '
                        'the tracking screen and revise the plan if '
                        'needed.') % (', '.join(names),
                                       plan.released_rev))
                else:
                    user_plan.message_post(body=self.env._(
                        '%s was cancelled after release rev %s. Check '
                        'the tracking screen and revise the plan if '
                        'needed.') % (', '.join(names),
                                       plan.released_rev))
            except Exception:
                _logger.warning(
                    'Planning watcher could not flag plan %s.',
                    plan.name, exc_info=True)

    def button_cancel(self):
        """Cancel, then flag released plans (non-blocking).

        @return: super result.
        """
        res = super(
            PurchaseOrderPlanningWatcher, self).button_cancel()
        self._planning_flag_released_plans('cancelled')
        return res

    @api.ondelete(at_uninstall=False)
    def _planning_ondelete_flag(self):
        """Flag released plans when a linked PO is deleted.

        Origins/names are still readable here; capture them before
        the records are gone.

        @return: None.
        """
        try:
            names = self.mapped('name')
            origins = list({o for o in self.mapped('origin') if o})
        except Exception:
            return
        if origins and names:
            self._planning_flag_released_plans(
                'deleted', names=names, origins=origins)
