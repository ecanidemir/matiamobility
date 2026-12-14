# -*- coding: utf-8 -*-
"""Plan summary, last-buy snapshots and startup tree (19).

Kaynak: matia (Odoo 15) ``matia.procurement.plan`` 3a dilimi.
``_inherit`` ile ayni modele eklenir.
"""
import calendar
import logging

from odoo import api, fields, models, _
from odoo.exceptions import UserError

from .procurement_helpers import (
    _planning_can_create_docs,
    _planning_env_sudo,
    _planning_find_kit_boms,
    _planning_own_partner_ids,
    _planning_override_company,
    _planning_price_overrides,
    _planning_uom_en,
)


_logger = logging.getLogger(__name__)


# Short company-code cache: TR/US roots are static. A server restart
# clears it.
_PLANNING_COMPANY_CODE_CACHE = {}


class MatiamobilityPlanningSummary(models.Model):
    """Summary + last-buy layer for the preview plan."""

    _inherit = 'matiamobility.planning.plan'

    @api.model
    def _planning_company_code(self, env_sudo, company_id):
        """Short TR/USA label for the source-company column.

        @param env_sudo: sudo environment.
        @param company_id: res.company ID (or False).
        @return: 'TR', 'USA', or the company name as fallback.
        """
        try:
            cid = int(company_id)
        except (TypeError, ValueError):
            return ''
        _cached = _PLANNING_COMPANY_CODE_CACHE.get(cid)
        if _cached is not None:
            return _cached
        comp = env_sudo['res.company'].browse(cid)
        if comp.exists():
            if (comp.currency_id.name or '').upper() == 'USD':
                _label = 'USA'
            else:
                _label = comp.name or ''
            _PLANNING_COMPANY_CODE_CACHE[cid] = _label
            return _label
        return ''

    @api.model
    def _planning_source_label(self, env_sudo, company_id, pid,
                               ovr_map):
        """Source badge text: last-buy company, else manual location.

        @param env_sudo: sudo environment.
        @param company_id: res.company ID of the last purchase (or False).
        @param pid: product.product ID (manual-location fallback).
        @param ovr_map: _planning_price_overrides() map (or {}).
        @return: (label, manual) tuple.
        """
        if company_id:
            return self._planning_company_code(env_sudo, company_id), \
                False
        _loc = (ovr_map or {}).get(pid, {}).get('location')
        _cid = _planning_override_company(env_sudo).get(_loc) \
            if _loc else False
        if _cid:
            return self._planning_company_code(env_sudo, _cid), True
        return '', False

    @api.model
    def _planning_last_buys(self, env_sudo, pids, company_by_pid=None):
        """Latest purchase per product, optionally scoped to one company.

        Only confirmed purchase history counts (purchase/done states):
        draft RFQs, sent RFQs and approval requests are never valid
        sellers' prices. Our own companies (TR/US) are never valid
        sellers: inter-company PO lines are skipped. Cancelled orders
        are ignored.

        @param env_sudo: sudo environment.
        @param pids: product IDs.
        @param company_by_pid: optional {pid: res.company ID} scope.
        @return: {pid: {partner_id, price_unit, currency_id,
            product_uom, order_id, buy_dt, company_id, company_name}}.
        """
        res = {}
        pids = sorted({p for p in (pids or []) if p})
        if not pids:
            return res
        own_partners = _planning_own_partner_ids(env_sudo)
        POLine = env_sudo['purchase.order.line']
        scope = company_by_pid or {}
        _scoped = {}
        for _pid, _cid in scope.items():
            if _pid in pids and _cid:
                _scoped.setdefault(_cid, []).append(_pid)
        _groups = [([p for p in pids if p not in scope], [])]
        for _cid, _cpids in _scoped.items():
            _groups.append((_cpids,
                            [('order_id.company_id', '=', _cid)]))
        by_pid = {}
        for _gpids, _extra in _groups:
            if not _gpids:
                continue
            for c in POLine.search_read([
                    ('product_id', 'in', _gpids),
                    ('order_id.state', 'in', ['purchase', 'done']),
            ] + list(_extra),
                    ['product_id', 'partner_id', 'date_planned',
                     'price_unit', 'currency_id', 'product_uom_id',
                     'order_id'],
                    order='date_planned desc, id desc'):
                _cp = c.get('product_id')
                _cpid = _cp[0] if _cp else False
                if not _cpid:
                    continue
                _pp = c.get('partner_id')
                _ppid = _pp[0] if _pp else False
                if _ppid and _ppid in own_partners:
                    continue
                bucket = by_pid.setdefault(_cpid, [])
                if len(bucket) < 5:
                    bucket.append(c)
        oids = list({
            c['order_id'][0] for _cl in by_pid.values()
            for c in _cl if c.get('order_id')})
        omap = {}
        if oids:
            for o in env_sudo['purchase.order'].browse(oids).read(
                    ['date_order', 'company_id']):
                dt = o.get('date_order')
                omap[o['id']] = (
                    fields.Datetime.from_string(dt)
                    if isinstance(dt, str) else dt,
                    o.get('company_id'),
                )
        for pid in pids:
            cands = by_pid.get(pid)
            if not cands:
                continue
            best, best_dt = False, False
            for c in cands:
                _oid = c['order_id'][0] if c.get('order_id') else 0
                dt, _comp = omap.get(_oid, (False, False))
                if not dt and c.get('date_planned'):
                    dp = c['date_planned']
                    dt = fields.Datetime.from_string(dp) \
                        if isinstance(dp, str) else dp
                if not best or (dt and (not best_dt or dt > best_dt)):
                    best, best_dt = c, dt
            if not best:
                continue
            _oid = best['order_id'][0] if best.get('order_id') else 0
            _dt, comp = omap.get(_oid, (False, False))
            cid = comp[0] if comp else False
            res[pid] = {
                'partner_id': best.get('partner_id'),
                'price_unit': float(best.get('price_unit') or 0.0),
                'currency_id': best.get('currency_id'),
                'product_uom': best.get('product_uom_id'),
                'order_id': _oid or False,
                'buy_dt': best_dt,
                'company_id': cid,
                'company_name': comp[1] if comp else '',
            }
        return res

    @api.model
    def _kits_from_stored(self, env_sudo, plan, targets):
        """Kit totals from the stored scratch line values (no writes).

        @param env_sudo: sudo environment.
        @param plan: planning plan record.
        @param targets: {str(pid): qty} entry quantities.
        @return: {'kits': [...], 'total': grand_usd,
            'total_try': grand_try}.
        """
        unit_by_pid = {}
        for line in plan.line_ids:
            unit_by_pid.setdefault(
                line.product_id.id,
                (float(line.scratch_unit_usd or 0.0),
                 float(line.scratch_unit_try or 0.0)))
        return self._aggregate_kits(
            env_sudo, targets,
            lambda pid: unit_by_pid.get(pid, (0.0, 0.0))[0],
            lambda pid: unit_by_pid.get(pid, (0.0, 0.0))[1])

    @api.model
    def _planning_write_if_changed(self, line, vals):
        """Write only values that actually changed.

        Many2one values compare by id.

        @param line: planning plan line record.
        @param vals: write dict.
        @return: True when a write happened.
        """
        diff = {}
        for field, new in vals.items():
            cur = line[field]
            if hasattr(cur, '_name') and cur._name:
                if (cur.id or False) != (new or False):
                    diff[field] = new
            elif cur != new:
                diff[field] = new
        if diff:
            try:
                line.write(diff)
            except Exception as exc:
                _logger.warning(
                    'Planning line write failed for line %s: %s',
                    getattr(line, 'id', '?'), exc)
                return False
            return True
        return False

    @api.model
    def _last_buy_vals(self, env_sudo, plan, usd, lb, order_dates,
                       line=False):
        """Last-purchase snapshot vals for one plan line.

        FX policy (never silent-0): when the historical conversion
        fails, the stored snapshot is 0.0 (a Float column must never
        receive False) and the line note carries an '[FX]' marker so
        the row and the supplier summary can flag it.

        @param env_sudo: sudo environment.
        @param plan: planning plan record.
        @param usd: USD res.currency record.
        @param lb: last-buy dict from _planning_last_buys.
        @param order_dates: {purchase.order id: buy datetime} fallback.
        @param line: planning plan line (for FX note merge/strip).
        @return: vals dict for the plan line last-* fields.
        """
        vals = {'last_price': 0.0, 'last_currency_id': False,
                'last_uom_id': False,
                'last_price_usd': 0.0, 'last_date': False,
                'last_company_id': False}
        if not lb:
            return vals
        price = float(lb.get('price_unit') or 0.0)
        cur = lb.get('currency_id')
        cur_id = cur[0] if cur else False
        pou = lb.get('product_uom')
        pou_id = pou[0] if pou else False
        buy_dt = lb.get('buy_dt') or None
        if not buy_dt:
            _oid_raw = lb.get('order_id')
            if isinstance(_oid_raw, (list, tuple)):
                _oid = _oid_raw[0] if _oid_raw else False
            else:
                _oid = _oid_raw or False
            if _oid and _oid in (order_dates or {}):
                buy_dt = order_dates[_oid]
        if not buy_dt and lb.get('date_planned'):
            dp = lb['date_planned']
            buy_dt = fields.Datetime.from_string(dp) if isinstance(
                dp, str) else dp
        buy_date = buy_dt.date() if buy_dt else fields.Date.today()
        usd_price = price
        _fx_failed = False
        if cur_id and usd:
            if not usd.exists():
                raise UserError(self.env._(
                    'USD currency not found. Create/activate the USD '
                    'currency before running the supplier preview.'))
            cur_rec = env_sudo['res.currency'].browse(cur_id)
            if cur_id != usd.id:
                try:
                    usd_price = cur_rec._convert(
                        price, usd, plan.company_id, buy_date, round=False)
                except Exception as exc:
                    _logger.warning(
                        'Planning last-buy: USD conversion failed for '
                        'product %s on %s: %s; flagged, not silent.',
                        lb.get('product_id'), buy_date, exc)
                    usd_price = False
                    _fx_failed = True
        if _fx_failed:
            _fx_msg = '[FX] %s' % self.env._(
                'Rate unavailable - price could not be verified.')
            _cur_note = (line.note or '') if line else ''
            if '[FX]' not in _cur_note:
                vals['note'] = (
                    (_cur_note + '\n' if _cur_note else '') + _fx_msg)
        elif line and line.note and '[FX]' in line.note:
            _kept = '\n'.join(
                _l for _l in (line.note or '').splitlines()
                if '[FX]' not in _l).strip()
            if _kept != (line.note or '').strip():
                vals['note'] = _kept or False
        vals.update({
            'last_price': price,
            'last_currency_id': cur_id,
            'last_uom_id': pou_id,
            'last_price_usd':
                0.0 if usd_price is False else usd_price,
            'last_date': buy_date,
            'last_company_id': lb.get('company_id') or False,
        })
        return vals

    @api.model
    def _planning_month_year(self, date_val):
        """'Sep 2025' style label, always English regardless of locale.

        @param date_val: date or 'YYYY-MM-DD' string.
        @return: str label ('' when empty).
        """
        if not date_val:
            return ''
        d = fields.Date.from_string(date_val) if isinstance(
            date_val, str) else date_val
        if hasattr(d, 'month'):
            return '%s %s' % (calendar.month_abbr[d.month], d.year)
        return ''

    @api.model
    def _planning_supply_warn(self, incoming, open_mo, net):
        """Open-supply warning for one plan line (info only).

        Incoming POs and open MOs are deliberately NOT netted (design
        decision), but when they already cover part of the net the
        buyer should consider reducing the order instead of ordering
        the full net blindly.

        @param incoming: incoming_info qty (open POs, remaining).
        @param open_mo: open_mo_info qty (MOs, to-produce minus made).
        @param net: net need qty.
        @return: warning string, or '' when nothing covers the net.
        """
        try:
            _cover = float(incoming or 0.0) + float(open_mo or 0.0)
            _net = float(net or 0.0)
        except (TypeError, ValueError):
            return ''
        if _net > 0 and _cover > 0:
            return self.env._(
                'Incoming %(inc)s + open MO %(mo)s cover part of net '
                '%(net)s; consider reducing the order.') % {
                    'inc': '%g' % float(incoming or 0.0),
                    'mo': '%g' % float(open_mo or 0.0),
                    'net': '%g' % _net,
                }
        return ''

    @api.model
    def _plan_summary(self, env_sudo, plan, ovr_map=None):
        """Full JSON-serializable summary of the plan state.

        Route groups + supplier breakdown + retained kit cards.

        @param env_sudo: sudo environment.
        @param plan: planning plan record.
        @param ovr_map: optional pre-fetched price-overrides map
            (saves one search_read per call when the caller has it).
        @return: summary dict.
        """
        groups = {}
        _sum_ovr = ovr_map if ovr_map is not None \
            else _planning_price_overrides(env_sudo)
        for line in plan.line_ids:
            key = line.route_type or 'unknown'
            g = groups.setdefault(key, {'route': key, 'lines': [],
                                        'cost': 0.0, 'count': 0})
            _src, _src_man = self._planning_source_label(
                env_sudo,
                line.last_company_id.id if line.last_company_id else False,
                line.product_id.id, _sum_ovr)
            val = {
                'line_id': line.id,
                'product_id': line.product_id.id,
                'code': line.product_id.default_code or '',
                'name': line.product_id.name or '',
                'level': line.level,
                'gross': line.gross_qty,
                'stock_tr': line.stock_tr,
                'reserved_tr': line.reserved_tr,
                'avail_tr': line.avail_tr,
                'stock_us': line.stock_us,
                'reserved_us': line.reserved_us,
                'avail_us': line.avail_us,
                'incoming_info': line.incoming_info,
                'open_mo_info': line.open_mo_info,
                'supply_warn': self._planning_supply_warn(
                    line.incoming_info, line.open_mo_info,
                    line.net_qty),
                'net': line.net_qty,
                'order_qty': line.order_qty,
                'uom': _planning_uom_en(
                    line.uom_id.name if line.uom_id else ''),
                'seller': line.seller_id.display_name
                if line.seller_id else '',
                'price': line.unit_price,
                'subtotal': line.subtotal,
                'last_price': line.last_price,
                'last_currency': line.last_currency_id.name
                if line.last_currency_id else '',
                'last_uom': _planning_uom_en(
                    line.last_uom_id.name if line.last_uom_id else ''),
                'last_usd': line.last_price_usd,
                'corrected_usd': float(
                    _sum_ovr.get(
                        line.product_id.id, {}).get('price') or 0.0),
                'eff_usd': float(
                    _sum_ovr.get(
                        line.product_id.id, {}).get('price') or 0.0)
                or float(line.last_price_usd or 0.0),
                'last_date': self._planning_month_year(line.last_date),
                'last_company': _src,
                'last_company_manual': _src_man,
                'unit_usd': line.rolled_usd,
                'rolled_usd': line.rolled_total_usd,
                'rolled_try': line.rolled_try,
                'rolled_total_try': line.rolled_total_try,
                'scratch_usd': line.scratch_unit_usd,
                'scratch_total_usd': line.scratch_total_usd,
                'warn': line.min_qty_warn or '',
                'note': line.note or '',
            }
            g['lines'].append(val)
            g['cost'] += line.subtotal or 0.0
            g['count'] += 1
        suppliers = {}
        for line in plan.line_ids.filtered(
                lambda l: (l.order_qty or 0) > 0
                and (l.route_type or 'unknown') in (
                    'buy', 'subcontract', 'unknown')):
            sid = line.seller_id.id if line.seller_id else 0
            s = suppliers.setdefault(
                sid, {'seller_id': sid,
                      'seller_name': line.seller_id.display_name
                       if line.seller_id else self.env._('No supplier'),
                      'lines': [], 'cost': 0.0})
            _s_src, _s_src_man = self._planning_source_label(
                env_sudo,
                line.last_company_id.id if line.last_company_id else False,
                line.product_id.id, _sum_ovr)
            s['lines'].append({
                'product_id': line.product_id.id,
                'code': line.product_id.default_code or '',
                'name': line.product_id.name or '',
                'order_qty': line.order_qty,
                'price': line.unit_price,
                'subtotal': line.subtotal,
                'last_price': line.last_price,
                'last_currency': line.last_currency_id.name
                if line.last_currency_id else '',
                'last_uom': _planning_uom_en(
                    line.last_uom_id.name if line.last_uom_id else ''),
                'last_usd': line.last_price_usd,
                'last_date': self._planning_month_year(line.last_date),
                'last_company': _s_src,
                'last_company_manual': _s_src_man,
                'unit_usd': line.rolled_usd,
                'rolled_usd': line.rolled_total_usd,
                'scratch_usd': line.scratch_unit_usd,
                'scratch_total_usd': line.scratch_total_usd,
                'warn': line.min_qty_warn or '',
            })
            s['cost'] += line.subtotal or 0.0
        _kit_of = {}
        try:
            for _kit in _planning_find_kit_boms(env_sudo):
                for _bl in _kit['bom'].bom_line_ids:
                    _kit_of.setdefault(_bl.product_id.id, _kit['key'])
        except Exception:
            _kit_of = {}
        _ret_kits = {}
        _ret_total = 0.0
        _ret_total_try = 0.0
        for line in plan.line_ids:
            _pid = line.product_id.id
            if _pid not in _kit_of:
                continue
            try:
                _rv = float(line.retained_total_usd or 0.0)
            except (TypeError, ValueError):
                _rv = 0.0
            try:
                _rt = float(line.retained_total_try or 0.0)
            except (TypeError, ValueError):
                _rt = 0.0
            _kk = _kit_of[_pid]
            _rk = _ret_kits.setdefault(
                _kk, {'key': _kk, 'retained_usd': 0.0,
                      'retained_try': 0.0})
            _rk['retained_usd'] += _rv
            _rk['retained_try'] += _rt
            _ret_total += _rv
            _ret_total_try += _rt
        return {
            'plan_id': plan.id,
            'name': plan.name,
            'slot': plan.slot if isinstance(plan.slot, int) else -1,
            'slot_note': plan.note or '',
            'state': plan.state,
            'release_state': getattr(plan, 'release_state', 'draft'),
            'can_create_docs': bool(_planning_can_create_docs(self)),
            'total_cost': plan.total_cost,
            'groups': groups,
            'suppliers': list(suppliers.values()),
            'retained_kits': list(_ret_kits.values()),
            'retained_total_usd': round(_ret_total, 2),
            'retained_total_try': round(_ret_total_try, 2),
        }

    @api.model
    def get_startup_tree(self):
        """Latest slot plan with its saved Needed values (or fresh).

        Prefers the most recently written slot plan; falls back to the
        latest legacy plan (bound to slot 0), else creates slot 0.

        @return: same dict as get_tree_with_cost + slots/active_slot.
        """
        env_sudo = _planning_env_sudo(self)
        plan = env_sudo['matiamobility.planning.plan'].search(
            [('slot', '>=', 0)], order='write_date desc, id desc',
            limit=1)
        if not plan:
            plan = env_sudo['matiamobility.planning.plan'].search(
                [], order='id desc', limit=1)
            if plan and getattr(plan, 'release_state', 'draft') == \
                    'draft' and not isinstance(plan.slot, int):
                try:
                    plan.write({'slot': 0})
                except Exception as exc:
                    _logger.warning(
                        'Planning startup: slot bind failed for plan %s: '
                        '%s', plan.name, exc)
        if not plan:
            plan = self._planning_create_slot_plan(env_sudo, 0)
        res = self.get_tree_with_cost(plan.id)
        res['slots'] = self.get_slot_list()['slots']
        res['active_slot'] = plan.slot if isinstance(
            plan.slot, int) else 0
        return res
