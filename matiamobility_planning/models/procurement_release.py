# -*- coding: utf-8 -*-
"""Release state machine + lock + tracking entry points (19).

Kaynak: matia (Odoo 15) ``matia_procurement_plan_release.py``.
``_inherit`` ile ayni modele + ``mail.thread`` eklenir (``_name``
sarti 15'teki yorumdaki gibi korunur: M2M tablo cakismasini onler).

19 degisikligi: 15 upgrade-arti temizlik helper'i
(``_cleanup_release_transient_selection_rows`` + cleanup XML)
TASINMADI (19 kurulumda o gecici modeller hic var olmadi).
"""
import json
import logging

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError

from .procurement_helpers import (
    _planning_browse_plan,
    _planning_can_create_docs,
    _planning_env_sudo,
    _planning_uom_en,
)
from .release_common import (
    build_snapshot_payload,
    line_tracking_status,
)


_logger = logging.getLogger(__name__)


class MatiamobilityPlanningRelease(models.Model):
    """Release state machine + lock + tracking entry points."""

    # NOTE: _name is required explicitly with list-form _inherit (15'ten
    # tasinan kural). Without it Odoo builds a shadow new model, copying
    # all stored fields incl. purchase_order_ids (same M2M table) -> the
    # registry dies with "Many2many fields ... use the same table and
    # columns". Explicit _name forces extension.
    _name = 'matiamobility.planning.plan'
    _inherit = ['matiamobility.planning.plan', 'mail.thread']

    release_state = fields.Selection([
        ('draft', 'Draft'),
        ('released', 'Released'),
        ('closed', 'Closed'),
    ], default='draft', required=True, tracking=True,
        help='Release lock: a released plan refuses rebuilds '
             '(target_json writes) until it is opened for revision.')
    release_snapshot = fields.Text(
        readonly=True,
        help='JSON snapshot of the last release (rev, user, RFQ/MO '
             'created/relinked/skipped summaries).')
    released_rev = fields.Integer(
        default=0, readonly=True,
        help='Release revision counter, bumped on every release.')
    needs_revision = fields.Boolean(
        default=False,
        help='Set by the purchase watcher when a plan-linked RFQ/PO '
             'is cancelled or deleted after release.')

    def write(self, vals):
        """Block rebuild writes on released plans.

        Locked fields: target_json (rebuild choke-point) + edge_json,
        built_target_json, producible_json, state, purchase_order_ids,
        mo_ids, line_ids. The guard is deliberately unconditional:
        bundling a locked key with a release_state change in one
        write() never unlocks the rebuild.

        @param vals: write values.
        @return: super result.
        """
        locked_fields = ('target_json', 'edge_json', 'built_target_json',
                         'producible_json', 'state', 'purchase_order_ids',
                         'mo_ids', 'line_ids')
        if any(f in vals for f in locked_fields):
            locked = self.filtered(
                lambda p: p.release_state in ('released', 'closed'))
            if locked:
                raise UserError(self.env._(
                    'Plan %s is released and locked. Open it for '
                    'revision first, then rebuild.')
                    % ', '.join(locked.mapped('name')))
        return super(MatiamobilityPlanningRelease, self).write(vals)

    def action_unrelease(self, reason=False):
        """Open a released/closed plan for revision (unlock).

        @param reason: optional revision reason, logged to chatter.
        @return: True.
        """
        if not _planning_can_create_docs(self):
            raise AccessError(self.env._(
                'Only administrators can open a release for revision.'))
        for plan in self:
            if plan.release_state == 'draft':
                continue
            plan.write({'release_state': 'draft'})
            msg = self.env._(
                'Release rev %s opened for revision by %s.'
            ) % (plan.released_rev, self.env.user.display_name)
            if reason:
                msg += ' ' + self.env._('Reason: %s') % str(reason)
            self.env['matiamobility.planning.plan'].browse(
                plan.id).message_post(body=msg)
        return True

    def action_close_release(self):
        """Mark a released plan closed (archival, stays locked).

        @return: True.
        """
        if not _planning_can_create_docs(self):
            raise AccessError(self.env._(
                'Only administrators can close a release.'))
        for plan in self:
            if plan.release_state != 'released':
                raise UserError(self.env._(
                    'Only a released plan can be closed.'))
            plan.write({'release_state': 'closed'})
            self.env['matiamobility.planning.plan'].browse(
                plan.id).message_post(body=self.env._(
                    'Release rev %s closed by %s.')
                % (plan.released_rev, self.env.user.display_name))
        return True

    @api.model
    def _release_preview_data(self, plan):
        """Shared preview computation (open lines + RFQ groups).

        Below-minimum lines are listed separately in 'min_below' with
        the seller minimum and the open remainder; the choice of what
        to do with them (round / split / as-is) belongs to the user
        on the release screen and defaults to as-is (no change).

        @param plan: planning plan record (sudo env).
        @return: (lines, summary, counts, groups, min_below) tuple.
        """
        env_sudo = _planning_env_sudo(self)
        mpp = self.env['matiamobility.planning.plan']
        groups, skipped = mpp._rfq_groups(plan)
        cov = mpp._rfq_coverage_map(env_sudo, plan)
        try:
            _min_map = mpp._planning_min_choice_map(env_sudo, plan)
        except Exception:
            _min_map = {}
        lines = []
        min_below = []
        for line in plan.line_ids:
            route = line.route_type or 'unknown'
            if route in ('buy', 'subcontract'):
                rem = float((cov.get(line.id) or {}).get(
                    'remaining', line.order_qty) or 0.0)
                if rem > 1e-9:
                    try:
                        _mq = float((_min_map.get(line.id) or {}).get(
                            'min_qty', 0.0) or 0.0)
                    except (TypeError, ValueError):
                        _mq = 0.0
                    lines.append({
                        'plan_line_id': line.id,
                        'product_name':
                            line.product_id.display_name or '',
                        'qty': rem,
                        'route': route,
                        'kind': 'rfq',
                        'detail': line.seller_id.display_name or self.env._(
                            'No supplier'),
                        'include': True,
                        'min_qty': _mq,
                        'below_min': bool(_mq > 0 and rem < _mq),
                    })
                    if _mq > 0 and rem < _mq:
                        min_below.append({
                            'line_id': line.id,
                            'code':
                                line.product_id.default_code or '',
                            'product_name':
                                line.product_id.display_name or '',
                            'rem': rem,
                            'min_qty': _mq,
                            'uom': _planning_uom_en(
                                line.uom_id.name
                                if line.uom_id else ''),
                            'seller': line.seller_id.display_name
                            if line.seller_id else '',
                        })
            elif route == 'make' and (line.order_qty or 0.0) > 0 \
                    and not line.mo_id:
                lines.append({
                    'plan_line_id': line.id,
                    'product_name':
                        line.product_id.display_name or '',
                    'qty': float(line.order_qty),
                    'route': route,
                    'kind': 'mo',
                    'detail': line.product_id.default_code or '',
                    'include': True,
                })
        summary = self.env._(
            '%d RFQ group(s), %d open line(s) shown, %d skipped '
            '(covered/no supplier/zero qty/make-with-MO). '
            '%d draft RFQ(s), %d MO(s) already linked to the plan.')
        summary = summary % (
            len(groups), len(lines), sum(skipped.values()),
            len(plan.purchase_order_ids), len(plan.mo_ids))
        counts = {
            'groups': len(groups),
            'skipped': sum(skipped.values()),
            'draft_rfqs': len([po for po in plan.purchase_order_ids
                               if po.state != 'cancel']),
            'mos': len([mo for mo in plan.mo_ids
                        if mo.state != 'cancel']),
        }
        return lines, summary, counts, groups, min_below

    @api.model
    def get_release_preview(self, plan_id):
        """Release preview for the dashboard.

        @param plan_id: plan id.
        @return: dict with state, summary, RFQ groups, MO-eligible lines.
        """
        env_sudo = _planning_env_sudo(self)
        plan = _planning_browse_plan(env_sudo, plan_id)
        if not plan.exists():
            raise UserError(self.env._('Plan not found.'))
        mpp = env_sudo['matiamobility.planning.plan']
        lines, summary, counts, groups, min_below = \
            self._release_preview_data(plan)
        usd = env_sudo['res.currency'].search(
            [('name', '=', 'USD')], limit=1)
        groups_out = []
        for grp in groups:
            _eff_cur = mpp._rfq_resolve_currency(
                env_sudo, grp['company_id'], grp['currency_id'])
            updatable = mpp._rfq_find_updatable(
                plan, grp['seller_id'], grp['company_id'], _eff_cur)
            total = grp['subtotal']
            has_currency = bool(grp.get('currency_id'))
            cur = env_sudo['res.currency'].browse(
                grp['currency_id'])
            if usd and cur.exists() and cur.id != usd.id:
                try:
                    total = cur._convert(
                        total, usd,
                        env_sudo['res.company'].browse(
                            grp['company_id']),
                        fields.Date.today())
                except Exception:
                    total = grp['subtotal']
            groups_out.append({
                'name': '%s (%s / %s)%s' % (
                    grp['seller_name'], grp['currency_name'],
                    grp['company'],
                    '' if has_currency else ' (no currency)'),
                'line_count': len(grp['lines']),
                'total_usd': round(total or 0.0, 2) if has_currency
                else False,
                'action': 'update' if updatable else 'create',
            })
        mo_eligible = [{
            'line_id': line['plan_line_id'],
            'product': line['product_name'],
            'qty': line['qty'],
        } for line in lines if line.get('kind') == 'mo']
        return {
            'plan_id': plan.id,
            'release_state': plan.release_state,
            'released_rev': plan.released_rev or 0,
            'needs_revision': bool(plan.needs_revision),
            'summary': summary,
            'group_count': counts['groups'],
            'skipped_count': counts['skipped'],
            'draft_rfq_count': counts['draft_rfqs'],
            'mo_count': counts['mos'],
            'groups': groups_out,
            'mo_eligible': mo_eligible,
            'lines': lines,
            'min_below': min_below,
        }

    @api.model
    def action_release_confirm(self, plan_id, mode='update',
                               include_mo_line_ids=None,
                               min_choices=None):
        """Confirm a release from the dashboard (no wizard record).

        Below-minimum lines follow min_choices ('round' sends the
        seller minimum, 'split' isolates the line in its own RFQ,
        anything else sends the remainder as-is). Untouched lines
        default to as-is: no automatic quantity change.

        @param plan_id: plan id.
        @param mode: 'update' (reuse matching draft RFQs) or 'create'.
        @param include_mo_line_ids: plan line ids to manufacture.
        @param min_choices: optional {plan_line_id: choice} from the
            release preview (keys may be str).
        @return: dict with rev + created/updated/relinked name lists.
        """
        if not _planning_can_create_docs(self):
            raise AccessError(self.env._(
                'Only administrators can release a plan.'))
        mpp = self.env['matiamobility.planning.plan']
        env_sudo = _planning_env_sudo(self)
        plan = _planning_browse_plan(env_sudo, plan_id)
        if not plan.exists() or not plan.line_ids:
            raise UserError(self.env._('Plan has no lines to release.'))
        try:
            env_sudo.cr.execute(
                'SELECT id FROM matiamobility_planning_plan '
                'WHERE id = %s FOR UPDATE NOWAIT',
                (plan.id,))
        except Exception:
            raise UserError(self.env._(
                'Another release is already running for this plan. '
                'Please wait, then check the RFQ/MO lists before '
                'trying again.'))
        if plan.release_state in ('released', 'closed'):
            raise UserError(self.env._(
                'Plan is already released. Open it for revision first '
                'to release again.'))
        groups, skipped = mpp._rfq_groups(
            plan, min_choices=min_choices)
        if groups:
            rfq_res = mpp.action_create_draft_rfqs(
                plan.id, confirm=True, mode=mode or 'update',
                _groups=groups, _skipped=skipped)
        else:
            rfq_res = {'created': [], 'updated': [],
                       'skipped': skipped}
        wanted = set()
        if isinstance(include_mo_line_ids, (list, tuple, set)):
            for _x in include_mo_line_ids:
                try:
                    _i = int(_x)
                except (TypeError, ValueError):
                    continue
                if _i > 0:
                    wanted.add(_i)
        mo_line_ids = plan.line_ids.filtered(
            lambda l: l.id in wanted and l.route_type == 'make'
            and (l.order_qty or 0.0) > 0 and not l.mo_id).ids
        if mo_line_ids:
            mo_res = mpp.action_create_mos(plan.id, line_ids=mo_line_ids)
        else:
            mo_res = {'created': [], 'relinked': [], 'skipped': []}

        def _names(items):
            """Display names for created/linked records.

            @param items: dicts or record-like objects.
            @return: list of name strings.
            """
            out = []
            for item in (items or []):
                if isinstance(item, dict):
                    out.append(item.get('name') or
                               '#%s' % item.get('id'))
                else:
                    out.append(str(item))
            return out

        rfq_summary = {
            'created': rfq_res.get('created') or [],
            'updated': rfq_res.get('updated') or [],
            'skipped': rfq_res.get('skipped') or {},
        }
        mo_summary = {
            'created': mo_res.get('created') or [],
            'relinked': mo_res.get('relinked') or [],
            'skipped': mo_res.get('skipped') or [],
        }
        rev = (plan.released_rev or 0) + 1
        snapshot = build_snapshot_payload(
            rev, self.env.user.login, rfq_summary, mo_summary)
        try:
            plan.write({
                'release_state': 'released',
                'release_snapshot': json.dumps(snapshot),
                'released_rev': rev,
                'needs_revision': False,
            })
        except Exception as exc:
            _logger.warning(
                'Planning release: lock write failed for plan %s (%s) '
                'rev %s: %s',
                plan.name, plan.id, rev, exc)
            # The exception above rolls the whole transaction back, so
            # no RFQ/MO survives: report the rollback, not phantom docs.
            raise UserError(self.env._(
                'Release failed before the plan could be locked (rev %s) '
                'and all release documents were rolled back. Check the '
                'RFQ/MO lists, then try again.') % rev)
        self.env['matiamobility.planning.plan'].browse(
            plan.id).message_post(
            body=self.env._(
                'Released rev %(rev)s by %(user)s: %(rfq)d RFQ(s) '
                'created, %(upd)d updated, %(mo)d MO(s) created, '
                '%(rel)d relinked.')
            % {'rev': rev, 'user': self.env.user.display_name,
               'rfq': len(rfq_summary['created']),
               'upd': len(rfq_summary['updated']),
               'mo': len(mo_summary['created']),
               'rel': len(mo_summary['relinked'])})
        return {
            'rev': rev,
            'rfq_created': _names(rfq_summary['created']),
            'rfq_updated': _names(rfq_summary['updated']),
            'mo_created': _names(mo_summary['created']),
            'mo_relinked': _names(mo_summary['relinked']),
        }

    @api.model
    def get_release_tracking(self, plan_id, attention_only=False):
        """Live per-line tracking data for the dashboard.

        @param plan_id: plan id.
        @param attention_only: only return attention lines.
        @return: dict with state, snapshot header and tracking lines.
        """
        env_sudo = _planning_env_sudo(self)
        plan = _planning_browse_plan(env_sudo, plan_id)
        if not plan.exists():
            raise UserError(self.env._('Plan not found.'))
        lines = self._release_tracking_lines_vals(plan)
        if attention_only:
            lines = [l for l in lines if l.get('attention')]
        snapshot = {}
        if plan.release_snapshot:
            try:
                snapshot = json.loads(plan.release_snapshot)
            except ValueError:
                snapshot = {}
        return {
            'plan_id': plan.id,
            'release_state': plan.release_state,
            'released_rev': plan.released_rev or 0,
            'needs_revision': bool(plan.needs_revision),
            'snapshot': snapshot,
            'attention_count': sum(1 for l in lines
                                   if l.get('attention')),
            'line_count': len(lines),
            'lines': lines,
        }

    @api.model
    def action_release_confirm_docs(self, plan_id):
        """Confirm all draft plan RFQs (dashboard tracking button).

        Per-PO errors are collected, never abort the batch.

        @param plan_id: plan id.
        @return: dict with confirmed/failed name lists.
        """
        if not _planning_can_create_docs(self):
            raise AccessError(self.env._(
                'Only administrators can confirm RFQs.'))
        env_sudo = _planning_env_sudo(self)
        plan = _planning_browse_plan(env_sudo, plan_id)
        if not plan.exists():
            raise UserError(self.env._('Plan not found.'))
        ok, failed = [], []
        for po in plan.purchase_order_ids.filtered(
                lambda p: p.state == 'draft'):
            try:
                env_sudo['purchase.order'].browse(po.id).button_confirm()
                ok.append(po.name)
            except Exception as exc:
                _logger.warning(
                    'Planning dashboard confirm failed for %s: %s',
                    po.name, exc, exc_info=True)
                failed.append('%s (%s)' % (
                    po.name, self.env._('could not be confirmed; see server log')))
        self.env['matiamobility.planning.plan'].browse(
            plan.id).message_post(
            body=self.env._(
                'Dashboard confirm by %s: %d RFQ(s) confirmed%s%s.')
            % (self.env.user.display_name, len(ok),
               '; failed: ' + ', '.join(failed) if failed else '',
               ': ' + ', '.join(ok) if ok else ''))
        return {'confirmed': ok, 'failed': failed}

    @api.model
    def action_release_unrelease(self, plan_id, reason=False):
        """Dashboard wrapper for action_unrelease (unlock for revision).

        @param plan_id: plan id.
        @param reason: optional revision reason, logged to chatter.
        @return: True.
        """
        if not _planning_can_create_docs(self):
            raise AccessError(self.env._(
                'Only administrators can open a release for revision.'))
        env_sudo = _planning_env_sudo(self)
        plan = _planning_browse_plan(env_sudo, plan_id)
        if not plan.exists():
            raise UserError(self.env._('Plan not found.'))
        if plan.release_state == 'draft':
            raise UserError(self.env._('Plan is already in draft.'))
        self.env['matiamobility.planning.plan'].browse(
            plan.id).action_unrelease(reason=reason)
        return True

    @api.model
    def action_release_close(self, plan_id):
        """Dashboard wrapper for action_close_release.

        @param plan_id: plan id.
        @return: True.
        """
        if not _planning_can_create_docs(self):
            raise AccessError(self.env._(
                'Only administrators can close a release.'))
        env_sudo = _planning_env_sudo(self)
        plan = _planning_browse_plan(env_sudo, plan_id)
        if not plan.exists():
            raise UserError(self.env._('Plan not found.'))
        self.env['matiamobility.planning.plan'].browse(
            plan.id).action_close_release()
        return True

    @api.model
    def _release_tracking_lines_vals(self, plan):
        """Plain-dict tracking lines for the dashboard.

        @param plan: planning plan record (sudo env).
        @return: list of dicts (plan_line_id, code, product_name, qty,
            route, rfq_name, rfq_state, mo_name, mo_state, status,
            attention, selected).
        """
        vals = []
        for line in plan.line_ids:
            po = line.purchase_order_id
            mo = line.mo_id
            if not (line.order_qty or 0.0) > 0:
                code, attn = 'no_need', False
            else:
                code, attn = line_tracking_status(
                    line.route_type or 'unknown',
                    po.state if po else None,
                    mo.state if mo else None)
            vals.append({
                'plan_line_id': line.id,
                'code': line.product_id.default_code or '',
                'product_name': line.product_id.display_name or '',
                'qty': float(line.order_qty or 0.0),
                'route': line.route_type or '',
                'rfq_name': po.name if po else '',
                'rfq_state': po.state if po else '',
                'mo_name': mo.name if mo else '',
                'mo_state': mo.state if mo else '',
                'status': code,
                'attention': attn,
            })
        return vals
