# -*- coding: utf-8 -*-
"""Plan tree UI: targets, kit groups, lazy sub-BOM with cost (19).

Kaynak: matia (Odoo 15) ``matia.procurement.plan`` 3b dilimi.
``_inherit`` ile ayni modele eklenir. ``get_full_tree`` /
``search_tree`` / supplier ozeti / MO acma / fiyat gorunumu / override
CRUD sonraki dilimlerde.
"""
import json
import logging
import math

from odoo import api, fields, models, _
from odoo.exceptions import UserError

from .procurement_helpers import (
    _PLANNING_MAX_LEVEL,
    _planning_browse_plan,
    _planning_clean_int_targets,
    _planning_company_ids,
    _planning_env_sudo,
    _planning_find_kit_boms,
    _planning_fx_unverified,
    _planning_last_buy_scope,
    _planning_load_pools,
    _planning_norm_bom_qty,
    _planning_parse_targets,
    _planning_price_overrides,
    _planning_resolve_bom,
    _planning_scoped_avail,
    _planning_stock_split,
    _planning_uom_en,
)


_logger = logging.getLogger(__name__)


class MatiamobilityPlanningTree(models.Model):
    """Capacity-style tree groups for the preview plan."""

    _inherit = 'matiamobility.planning.plan'

    @api.model
    def set_targets_and_rebuild(self, plan_id, targets, force=False):
        """Save Needed numbers on the plan and rebuild the tree.

        Only positive quantities are kept; missing rows mean 0.

        @param plan_id: plan to update.
        @param targets: {product_id: qty} Needed numbers from the client.
        @param force: True skips the cached view (Rebuild button).
        @return: same dict as get_tree_with_cost.
        """
        env_sudo = _planning_env_sudo(self)
        plan = _planning_browse_plan(env_sudo, plan_id)
        if not plan.exists():
            raise UserError(self.env._('Plan not found.'))
        # Whole devices only: fractions raise instead of truncating.
        clean = _planning_clean_int_targets(targets, env_sudo)
        if getattr(plan, 'release_state', 'draft') in (
                'released', 'closed'):
            raise UserError(self.env._(
                'Plan is released and locked. Open it for revision '
                'first, then rebuild.'))
        try:
            plan.write({'target_json': json.dumps(clean)})
        except UserError:
            raise
        except Exception as exc:
            _logger.warning(
                'Planning set_targets failed for plan %s: %s',
                plan.name, exc)
            raise UserError(self.env._(
                'Could not save the Needed numbers. Please try again.'))
        return self.get_tree_with_cost(plan.id, force=bool(force))

    @api.model
    def get_tree_with_cost(self, plan_id, force=False):
        """Explode + net + suppliers, then return capacity-style groups.

        Groups are the 4 kit BOMs in Base/Outdoor/Seat/Screws order;
        items are ALL of the kit's top products (level 0). Children
        load lazily via get_sub_bom_cost.

        @param plan_id: plan ID.
        @param force: True skips the cached view (full rebuild).
        @return: summary dict plus 'tree_groups' and 'targets'.
        """
        env_sudo = _planning_env_sudo(self)
        plan = _planning_browse_plan(env_sudo, plan_id)
        if not plan.exists():
            raise UserError(self.env._('Plan not found.'))
        try:
            targets = _planning_parse_targets(
                json.loads(plan.target_json or '{}'), float)
        except ValueError:
            targets = {}
        if not targets and not plan.line_ids:
            summary = self._plan_summary(env_sudo, plan)
            summary['kits'] = []
            summary['scratch_total_usd'] = 0.0
            summary['scratch_total_try'] = 0.0
            cache_used = False
        elif not force and plan.line_ids and (plan.built_target_json or '') == (
                plan.target_json or ''):
            _cached_ovr = _planning_price_overrides(env_sudo)
            summary = self._plan_summary(env_sudo, plan, _cached_ovr)
            kits = self._kits_from_stored(env_sudo, plan, {
                str(k): v for k, v in targets.items()})
            summary['kits'] = kits['kits']
            summary['scratch_total_usd'] = kits['total']
            summary['scratch_total_try'] = kits['total_try']
            # Stored snapshot: stock/avail columns reflect the explode
            # moment, not live stock (lineless products always read
            # live). Front-ends should label this vintage until the
            # cache is invalidated on stock-affecting inputs.
            cache_used = True
        else:
            self.action_explode_and_net(plan.id)
            summary = self.action_assign_suppliers(plan.id)
            cache_used = False
        summary['cache_used'] = cache_used
        line_by_pid = {}
        for line in plan.line_ids:
            line_by_pid.setdefault(line.product_id.id, line)
        kit_cfgs = _planning_find_kit_boms(env_sudo)
        top_pids = set(targets)
        for kit in kit_cfgs:
            for bl in kit['bom'].bom_line_ids:
                top_pids.add(bl.product_id.id)
        prod_by_id = {}
        if top_pids:
            for pr in env_sudo['product.product'].browse(
                    list(top_pids)).read(
                    ['default_code', 'name', 'display_name', 'uom_id',
                     'product_tmpl_id']):
                prod_by_id[pr['id']] = pr
        bom_by_tmpl = {}
        variant_bom_by_pid = {}
        tmpl_ids = [p.get('product_tmpl_id', [0])[0]
                    for p in prod_by_id.values()
                    if p.get('product_tmpl_id')]
        if tmpl_ids:
            for b in env_sudo['mrp.bom'].search(
                    [('active', '=', True),
                     ('product_tmpl_id', 'in', list(set(tmpl_ids)))]):
                if b.product_id:
                    variant_bom_by_pid.setdefault(b.product_id.id, b)
                else:
                    bom_by_tmpl.setdefault(b.product_tmpl_id.id, b)
        missing_tmpls = set()
        for kit in kit_cfgs:
            for bl in kit['bom'].bom_line_ids:
                _t = bl.product_id.product_tmpl_id.id
                if bl.product_id.id not in variant_bom_by_pid \
                        and _t not in bom_by_tmpl:
                    missing_tmpls.add(_t)
        extra_bom_tmpls = set()
        if missing_tmpls:
            for b in env_sudo['mrp.bom'].search(
                    [('active', '=', True),
                     ('product_tmpl_id', 'in', list(missing_tmpls))]):
                extra_bom_tmpls.add(b.product_tmpl_id.id)
        tree_groups = []
        _lineless_pids = set()
        for _kit in kit_cfgs:
            for _bl in _kit['bom'].bom_line_ids:
                if _bl.product_id.id not in line_by_pid:
                    _lineless_pids.add(_bl.product_id.id)
        _live_split = _planning_stock_split(
            env_sudo, list(_lineless_pids)) if _lineless_pids else {}
        _tree_ovr = _planning_price_overrides(env_sudo)
        pool_map, _, _, _, use_notes, par_n = \
            _planning_load_pools(plan.producible_json)
        for kit in kit_cfgs:
            key = kit['key']
            bom = kit['bom']
            items = []
            for bl in bom.bom_line_ids:
                pid = bl.product_id.id
                pr = prod_by_id.get(pid, {})
                line = line_by_pid.get(pid)
                tmpl_id = bl.product_id.product_tmpl_id.id
                has_bom = pid in variant_bom_by_pid \
                    or tmpl_id in bom_by_tmpl \
                    or tmpl_id in extra_bom_tmpls
                if line:
                    a_tr = line.avail_tr
                    a_us = line.avail_us
                    s_tr = line.stock_tr
                    r_tr = line.reserved_tr
                    s_us = line.stock_us
                    r_us = line.reserved_us
                else:
                    _oht, _rst, _ohu, _rsu = _live_split.get(
                        pid, (0.0, 0.0, 0.0, 0.0))
                    s_tr = max(0.0, _oht)
                    r_tr = max(0.0, _rst)
                    s_us = max(0.0, _ohu)
                    r_us = max(0.0, _rsu)
                    a_tr = max(0.0, s_tr - r_tr)
                    a_us = max(0.0, s_us - r_us)
                avail, _other = _planning_scoped_avail(
                    pid, _tree_ovr, s_tr, r_tr, s_us, r_us)
                need = float(targets.get(pid, 0) or 0)
                _pool = pool_map.get(pid, avail)
                _pn = par_n.get(pid, 1)
                _t_src, _t_src_man = self._planning_source_label(
                    env_sudo,
                    line.last_company_id.id
                    if line and line.last_company_id else False,
                    pid, _tree_ovr)
                items.append({
                    'product_id': pid,
                    'code': bl.product_id.default_code or '',
                    'name': bl.product_id.name or '',
                    'display': pr.get('display_name')
                    or bl.product_id.display_name,
                    'bom_qty': float(bl.product_qty or 1.0),
                    'uom': _planning_uom_en(
                        bl.product_uom_id.name
                        if bl.product_uom_id else (
                            pr.get('uom_id', [0, ''])[1]
                            if pr.get('uom_id') else '')),
                    'has_bom': bool(has_bom),
                    'level': 0,
                    'stock_tr': s_tr,
                    'reserved_tr': r_tr,
                    'avail_tr': a_tr,
                    'stock_us': s_us,
                    'reserved_us': r_us,
                    'avail_us': a_us,
                    'avail_total': avail,
                    'gross': line.gross_qty if line else 0.0,
                    'need': need,
                    'planned': max(0.0, need - avail),
                    'producible': int(math.floor(_pool))
                    if _pool > 0 else 0,
                    'share_pct': 100.0,
                    'share_n': _pn,
                    'share_note': use_notes.get(pid, ''),
                    'net': line.net_qty if line
                    else max(0.0, need - avail),
                    'order_qty': line.order_qty if line else 0.0,
                    'seller': line.seller_id.display_name
                    if line and line.seller_id else '',
                    'last_company': _t_src,
                    'last_company_manual': _t_src_man,
                    'last_price': line.last_price if line else 0.0,
                    'last_currency':
                        line.last_currency_id.name
                        if line and line.last_currency_id else '',
                    'last_uom': _planning_uom_en(
                        line.last_uom_id.name
                        if line and line.last_uom_id else ''),
                    'last_usd': line.last_price_usd if line else 0.0,
                    'last_try': self._planning_line_try(
                        env_sudo, plan, line, _tree_ovr),
                    'corrected_usd': float(
                        _tree_ovr.get(pid, {}).get('price') or 0.0),
                    'eff_usd': float(
                        _tree_ovr.get(pid, {}).get('price') or 0.0)
                    or (line.last_price_usd if line else 0.0),
                    'last_date': self._planning_month_year(
                        line.last_date) if line else '',
                    'rolled_try': line.rolled_try if line else 0.0,
                    'rolled_total_try':
                        line.rolled_total_try if line else 0.0,
                    'rolled_usd': line.rolled_usd if line else 0.0,
                    'rolled_total_usd':
                        line.rolled_total_usd if line else 0.0,
                    'retained_total_usd':
                        line.retained_total_usd if line else 0.0,
                    'retained_total_try':
                        line.retained_total_try if line else 0.0,
                    'scratch_usd':
                        line.scratch_unit_usd if line else 0.0,
                    'scratch_total_usd':
                        line.scratch_total_usd if line else 0.0,
                    'subtotal': line.subtotal if line else 0.0,
                    'incoming_info': line.incoming_info if line else 0.0,
                    'open_mo_info': line.open_mo_info if line else 0.0,
                    'top_breakdown': '',
                    'warn': line.min_qty_warn if line else '',
                })
            items.sort(key=lambda r: (r['code'] or '', r['name'] or ''))
            tree_groups.append({
                'key': key,
                'title': dict(base='Base', screws='Screws',
                              outdoor='Outdoor', seat='Seat').get(key, key),
                'bom_name': bom.product_tmpl_id.name or key,
                'badge': key,
                'count': len(items),
                'items': items,
            })
        _order = {'base': 0, 'outdoor': 1, 'seat': 2, 'screws': 3}
        tree_groups.sort(key=lambda g: _order.get(g['key'], 99))
        summary['tree_groups'] = tree_groups
        summary['targets'] = {str(k): v for k, v in targets.items()}
        contrib = self._planning_need_per_top(env_sudo, plan)
        code_by_pid = {}
        if contrib:
            all_p = set(contrib) | {t for v in contrib.values()
                                    for t in v}
            for pr in env_sudo['product.product'].browse(
                    list(all_p)).read(['default_code', 'name']):
                code_by_pid[pr['id']] = pr.get('default_code') or pr.get(
                    'name') or str(pr['id'])
        for g in tree_groups:
            for it in g['items']:
                it['top_breakdown'] = self._planning_format_breakdown(
                    contrib.get(it['product_id'], {}), code_by_pid)
        if 'groups' in summary:
            for _rk, grp in summary['groups'].items():
                for ln in grp.get('lines', []):
                    ln['top_breakdown'] = self._planning_format_breakdown(
                        contrib.get(ln.get('product_id'), {}), code_by_pid)
                    if ln.get('product_id') in line_by_pid:
                        _l = line_by_pid[ln['product_id']]
                        ln['last_try'] = self._planning_line_try(
                            env_sudo, plan, _l, _tree_ovr)
        return summary

    @api.model
    def _planning_override_try(self, env_sudo, plan, price_usd):
        """Manual USD override converted to the plan currency.

        A manual price has no purchase date, so today's USD rate is used.

        @param env_sudo: sudo environment.
        @param plan: planning plan record (or False).
        @param price_usd: manual USD unit price.
        @return: price in the plan currency, or False when the rate is
            unavailable (never a silent 0.0).
        """
        if not price_usd:
            return 0.0
        if not plan or not plan.exists() or not plan.currency_id:
            return float(price_usd)
        usd = env_sudo['res.currency'].search(
            [('name', '=', 'USD')], limit=1)
        if not usd or plan.currency_id.id == usd.id:
            return float(price_usd)
        try:
            return usd._convert(
                float(price_usd), plan.currency_id,
                plan.company_id, fields.Date.today())
        except Exception as exc:
            _logger.warning(
                'Planning override TRY: USD conversion failed '
                'for manual price %s: %s; flagged, not silent.',
                price_usd, exc)
            return False

    @api.model
    def _planning_line_try(self, env_sudo, plan, line, overrides=None):
        """Last-buy price converted to TRY at the buy-date rate.

        A manual USD override wins (converted at today's rate).

        @param env_sudo: sudo environment.
        @param plan: planning plan record.
        @param line: planning plan line (or False).
        @param overrides: optional price-overrides map.
        @return: float TRY price, or False when the FX conversion
            failed (never a silent 0.0; JSON/JS carry it unpriced).
        """
        if not line:
            return 0.0
        _ovm = overrides if overrides is not None \
            else _planning_price_overrides(
                env_sudo, [line.product_id.id])
        _ov = _ovm.get(line.product_id.id, {})
        if float(_ov.get('price') or 0.0) > 0:
            return self._planning_override_try(
                env_sudo, plan, float(_ov['price']))
        if not (line.last_price or 0.0):
            return 0.0
        cur = line.last_currency_id
        if not cur or cur.id == plan.currency_id.id:
            return float(line.last_price or 0.0)
        buy_date = line.last_date or fields.Date.today()
        try:
            return cur._convert(
                float(line.last_price or 0.0), plan.currency_id,
                plan.company_id, buy_date)
        except Exception as exc:
            _logger.warning(
                'Planning line TRY: conversion failed for line %s '
                '(product %s): %s; flagged, not silent.',
                line.id if line else '?',
                line.product_id.display_name if line else '?',
                exc)
            return False

    @api.model
    def _planning_need_per_top(self, env_sudo, plan):
        """Re-explode targets tracking per-top contribution.

        @param env_sudo: sudo environment.
        @param plan: planning plan record (target_json source).
        @return: {part_pid: {top_pid: gross_qty}}.
        """
        try:
            targets = _planning_parse_targets(
                json.loads(plan.target_json or '{}'), float)
        except ValueError:
            return {}
        if not targets:
            return {}
        Product = env_sudo['product.product']
        Bom = env_sudo['mrp.bom']
        bom_cache = {}
        _np_ovr = _planning_price_overrides(env_sudo)
        _np_co = _planning_last_buy_scope(env_sudo, _np_ovr)
        _np_rbom = {}
        # Bulk product/template map: one read for the whole walk
        # instead of browse+exists per visited node.
        _all_pids = set(targets)
        _tmpl_of = {}
        for pr in Product.browse(list(_all_pids)).read(
                ['product_tmpl_id']):
            _t = pr.get('product_tmpl_id')
            _tmpl_of[pr['id']] = _t[0] if _t else False

        def _bom_of(pid):
            """BOM honoring the manual location, else legacy pick.

            @param pid: product id.
            @return: mrp.bom record (or False).
            """
            tid = _tmpl_of.get(pid)
            if not tid:
                try:
                    prod = Product.browse(pid)
                    if not prod.exists():
                        return False
                    tid = prod.product_tmpl_id.id
                    _tmpl_of[pid] = tid
                except Exception:
                    return False
            if _np_co.get(pid):
                return _planning_resolve_bom(
                    env_sudo, pid, tid, overrides=_np_ovr,
                    cache=_np_rbom)
            if tid not in bom_cache:
                b = Bom.search(
                    [('active', '=', True),
                     ('product_tmpl_id', '=', tid),
                     ('product_id', '=', pid)], limit=1, order='id')
                if not b:
                    b = Bom.search(
                        [('active', '=', True),
                         ('product_tmpl_id', '=', tid)],
                        limit=1, order='id')
                bom_cache[tid] = b
            return bom_cache[tid]

        contrib = {}
        stack = [(top, float(qty), top, 0)
                 for top, qty in targets.items()]
        guard = 0
        while stack:
            guard += 1
            if guard > 60000:
                break
            pid, mult, top, level = stack.pop()
            if level > _PLANNING_MAX_LEVEL:
                continue
            bom = _bom_of(pid)
            if not bom:
                contrib.setdefault(pid, {}).setdefault(top, 0.0)
                contrib[pid][top] += mult
                continue
            if bom.type == 'phantom':
                if pid in targets:
                    contrib.setdefault(pid, {}).setdefault(top, 0.0)
                    contrib[pid][top] += mult
                for bl in bom.bom_line_ids:
                    stack.append((bl.product_id.id,
                                  mult * _planning_norm_bom_qty(bl),
                                  top, level))
                continue
            contrib.setdefault(pid, {}).setdefault(top, 0.0)
            contrib[pid][top] += mult
            for bl in bom.bom_line_ids:
                stack.append((bl.product_id.id,
                              mult * _planning_norm_bom_qty(bl),
                              top, level + 1))
        return contrib

    @api.model
    def _planning_format_breakdown(self, per_top, code_by_pid):
        """'CODExqty, ...' short string (max 5 entries + '+N more').

        @param per_top: {top_pid: qty}.
        @param code_by_pid: {pid: code}.
        @return: str.
        """
        if not per_top:
            return ''
        parts = []
        for top, qty in sorted(per_top.items(),
                               key=lambda kv: -kv[1])[:5]:
            code = code_by_pid.get(top, str(top))
            q = int(qty) if float(qty).is_integer() else round(qty, 2)
            parts.append('%s×%s' % (code, q))
        s = ', '.join(parts)
        if len(per_top) > 5:
            s += ' +%s more' % (len(per_top) - 5)
        return s

    @api.model
    def _planning_sub_items(self, env_sudo, plan, parent_pid, mult, bom,
                            split, snap_by_pid, last_buy, bom_tmpls, usd,
                            pool, ancestors=None, overrides=None):
        """Child rows for one parent BOM (shared single/bulk helper).

        Same row shape for the single lazy path and the bulk full-tree
        walk so the two paths cannot drift apart.

        @param env_sudo: sudo environment.
        @param plan: planning plan record (or False).
        @param parent_pid: parent product ID.
        @param mult: parent net multiplier.
        @param bom: mrp.bom record of the parent.
        @param split: {pid: (oh_tr, rs_tr, oh_us, rs_us)} raw stock.
        @param snap_by_pid: {pid: plan line} snapshot lines.
        @param last_buy: {pid: last-buy dict}.
        @param bom_tmpls: set of template IDs that have a BOM.
        @param usd: USD currency record (or False).
        @param pool: (branch_map, share_map, use_notes) lookups.
        @param ancestors: optional set of path pid ints (cycle flag).
        @param overrides: optional price-overrides map.
        @return: list of row dicts, code/name sorted.
        """
        branch_map, share_map, use_notes = pool
        _ov_map = overrides if overrides is not None else {}
        items = []
        for bl in bom.bom_line_ids:
            cp = bl.product_id
            pid = cp.id
            _t = split.get(pid, (0.0, 0.0, 0.0, 0.0))
            oh = max(0.0, _t[0] or 0.0)
            rs = max(0.0, _t[1] or 0.0)
            oh_u = max(0.0, _t[2] or 0.0)
            rs_u = max(0.0, _t[3] or 0.0)
            avail, _other = _planning_scoped_avail(
                pid, _ov_map, oh, rs, oh_u, rs_u)
            bqty = _planning_norm_bom_qty(bl)
            line = snap_by_pid.get(pid)
            if line:
                lp = float(line.last_price or 0.0)
                lcur = line.last_currency_id.name \
                    if line.last_currency_id else ''
                luom = _planning_uom_en(
                    line.last_uom_id.name if line.last_uom_id else '')
                lusd = float(line.last_price_usd or 0.0)
                ltry = self._planning_line_try(
                    env_sudo, plan, line, _ov_map)
                ldate = self._planning_month_year(line.last_date)
                rtry = float(line.rolled_try or 0.0)
                rusd = float(line.rolled_usd or 0.0)
                seller = line.seller_id.display_name \
                    if line.seller_id else ''
                lcompany, _lcompany_man = self._planning_source_label(
                    env_sudo,
                    line.last_company_id.id
                    if line.last_company_id else False,
                    pid, _ov_map)
                _fx_bad = bool(_planning_fx_unverified(
                    line, usd.id if usd else False))
            else:
                lb = last_buy.get(pid, {})
                lp = float(lb.get('price_unit') or 0.0)
                cur = lb.get('currency_id')
                lcur = cur[1] if cur else ''
                pou = lb.get('product_uom')
                luom = _planning_uom_en(pou[1] if pou else '')
                buy_dt = lb.get('buy_dt')
                buy_date = buy_dt.date() if buy_dt else False
                lusd, ltry = lp, lp
                _fx_bad = False
                if cur and buy_date:
                    cur_rec = env_sudo['res.currency'].browse(cur[0])
                    if plan and plan.exists():
                        comp = plan.company_id
                    else:
                        _tr, _us = _planning_company_ids(env_sudo)
                        comp = env_sudo['res.company'].browse(
                            _tr or _us or False)
                    try:
                        if usd and cur[0] != usd.id:
                            lusd = cur_rec._convert(
                                lp, usd, comp, buy_date, round=False)
                        ltry = cur_rec._convert(
                            lp, comp.currency_id, comp, buy_date)
                    except Exception as exc:
                        _logger.warning(
                            'Planning tree cost: historical FX failed for '
                            'product id %s on %s, cost shown as 0.0: %s',
                            pid, buy_date, exc)
                        lusd, ltry = 0.0, False
                        _fx_bad = True
                ldate = self._planning_month_year(buy_date) \
                    if buy_date else ''
                _factor = 1.0
                try:
                    _stock_uom = cp.uom_id
                    if pou and _stock_uom and \
                            pou[0] != _stock_uom.id:
                        _pou_rec = env_sudo['uom.uom'].browse(pou[0])
                        _factor = _stock_uom._compute_quantity(
                            1.0, _pou_rec, round=False) or 1.0
                except Exception as exc:
                    _logger.warning(
                        'Planning tree cost: UoM conversion failed for '
                        'product id %s: %s; using 1.0', pid, exc)
                    _factor = 1.0
                rtry, rusd = ltry * _factor, lusd * _factor
                _lp = lb.get('partner_id')
                seller = _lp[1] if _lp else ''
                lcompany, _lcompany_man = self._planning_source_label(
                    env_sudo, lb.get('company_id'), pid, _ov_map)
            has_bom = cp.product_tmpl_id.id in bom_tmpls
            _branch = branch_map.get((parent_pid, pid))
            if _branch is None:
                _branch = int(math.floor(avail / bqty)) \
                    if bqty > 0 and avail > 0 else 0
            _sh = share_map.get((parent_pid, pid), (100.0, 1))
            _ov = _ov_map.get(pid, {})
            _corr = float(_ov.get('price') or 0.0)
            if _corr > 0 and not line:
                lusd = _corr
                ltry = self._planning_override_try(env_sudo, plan, _corr)
                rtry, rusd = ltry, lusd
            _row = {
                'product_id': pid,
                'code': cp.default_code or '',
                'name': cp.name or '',
                'bom_qty': bqty,
                'gross': bqty * mult,
                'planned': bqty * mult,
                'net': max(0.0, bqty * mult - avail),
                'uom': _planning_uom_en(
                    cp.uom_id.name
                    if cp.uom_id else (
                        bl.product_uom_id.name
                        if bl.product_uom_id else '')),
                'has_bom': has_bom,
                'stock_tr': oh,
                'reserved_tr': rs,
                'avail_tr': max(0.0, oh - rs),
                'stock_us': oh_u,
                'reserved_us': rs_u,
                'avail_us': max(0.0, oh_u - rs_u),
                'avail_total': avail,
                'producible': _branch,
                'share_pct': _sh[0],
                'share_n': _sh[1],
                'share_note': use_notes.get(pid, ''),
                'seller': seller,
                'last_company': lcompany,
                'last_company_manual': _lcompany_man,
                'last_price': lp,
                'last_currency': lcur,
                'last_uom': luom,
                'last_usd': lusd,
                'last_try': ltry,
                'last_date': ldate,
                'fx_unverified': _fx_bad,
                'rolled_try': rtry,
                'rolled_usd': rusd,
                'scratch_usd': line.scratch_unit_usd if line else rusd,
                'scratch_total_usd':
                    line.scratch_total_usd if line else 0.0,
                'corrected_usd': _corr,
                'eff_usd': _corr if _corr > 0 else lusd,
            }
            if ancestors and pid in ancestors:
                _row['_is_cycle'] = True
            items.append(_row)
        items.sort(key=lambda r: (r['code'] or '', r['name'] or ''))
        return items

    @api.model
    def get_sub_bom_cost(self, product_id, parent_qty=1.0, plan_id=False):
        """Children of one product with TR+US avail + cost snapshot.

        Capacity-style lazy expansion for the procurement tree.

        @param product_id: parent product ID.
        @param parent_qty: parent multiplier (usage per top unit).
        @param plan_id: optional plan (uses its line snapshots first).
        @return: {'items': [...]}.
        """
        env_sudo = _planning_env_sudo(self)
        try:
            _pid = int(product_id)
        except (TypeError, ValueError):
            raise UserError(self.env._('Invalid product.'))
        if isinstance(product_id, bool) or _pid <= 0:
            raise UserError(self.env._('Invalid product.'))
        prod = env_sudo['product.product'].browse(_pid)
        if not prod.exists():
            raise UserError(self.env._('Product not found.'))
        bom = env_sudo['mrp.bom'].search(
            [('active', '=', True),
             ('product_tmpl_id', '=', prod.product_tmpl_id.id),
             ('product_id', '=', prod.id)], limit=1, order='id')
        if not bom:
            bom = env_sudo['mrp.bom'].search(
                [('active', '=', True),
                 ('product_tmpl_id', '=', prod.product_tmpl_id.id)],
                limit=1, order='id')
        _sub_ovr = _planning_price_overrides(env_sudo, pids=[prod.id])
        if _planning_last_buy_scope(env_sudo, _sub_ovr).get(prod.id):
            _sub_bom = _planning_resolve_bom(
                env_sudo, prod.id, prod.product_tmpl_id.id,
                overrides=_sub_ovr)
            if _sub_bom:
                bom = _sub_bom
        if not bom:
            return {'items': []}
        if parent_qty is None:
            mult = 1.0
        else:
            try:
                mult = float(parent_qty)
            except (TypeError, ValueError):
                mult = 1.0
        child_ids = [bl.product_id.id for bl in bom.bom_line_ids]
        split = _planning_stock_split(env_sudo, child_ids)
        snap = {}
        plan = _planning_browse_plan(env_sudo, plan_id) if plan_id \
            else False
        _pool_map, branch_map, share_map, _, use_notes, _ = \
            _planning_load_pools(plan.producible_json if plan else '')
        if plan and plan.exists():
            for line in plan.line_ids.filtered(
                    lambda l: l.product_id.id in child_ids):
                snap[line.product_id.id] = line
        missing = [c for c in child_ids if c not in snap]
        usd = env_sudo['res.currency'].search(
            [('name', '=', 'USD')], limit=1)
        overrides = _planning_price_overrides(
            env_sudo, pids=[prod.id] + child_ids)
        last_buy = self._planning_last_buys(
            env_sudo, missing,
            _planning_last_buy_scope(env_sudo, overrides))
        child_tmpls = {bl.product_id.product_tmpl_id.id
                       for bl in bom.bom_line_ids}
        bom_tmpls = set()
        if child_tmpls:
            for b in env_sudo['mrp.bom'].search(
                    [('active', '=', True),
                     ('product_tmpl_id', 'in', list(child_tmpls))]):
                bom_tmpls.add(b.product_tmpl_id.id)
        items = self._planning_sub_items(
            env_sudo, plan, prod.id, mult, bom, split, snap, last_buy,
            bom_tmpls, usd, (branch_map, share_map, use_notes),
            overrides=overrides)
        return {'items': items}
