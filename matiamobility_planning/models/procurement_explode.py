# -*- coding: utf-8 -*-
"""Plan explosion, netting, supplier assignment and cost rollup (19).

Kaynak: matia (Odoo 15) ``matia.procurement.plan`` 2. dilim.
``_inherit`` ile ayni modele eklenir; alanlar ``procurement_plan.py``'dedir.
``_plan_summary`` / ``_last_buy_vals`` / ``_planning_write_if_changed`` /
``_planning_override_try`` ``procurement_summary.py`` ve
``procurement_tree.py``'dedir (cagri aninda cozulur).

19 degisiklikleri: helper adlari ``_planning_*``, sirket filtresi dinamik,
``detailed_type`` okunmaz (19'da yok; bu dilimde tip bilgisi kullanilmaz).
"""
import json
import logging
import math

from odoo import api, fields, models, _
from odoo.exceptions import UserError

from .procurement_helpers import (
    _PLANNING_FLOAT_EPS,
    _PLANNING_MAX_LEVEL,
    _planning_allocate_exact,
    _planning_browse_plan,
    _planning_classify_route,
    _planning_company_ids,
    _planning_edge_add,
    _planning_env_sudo,
    _planning_find_kit_boms,
    _planning_last_buy_scope,
    _planning_line_own_usd,
    _planning_line_uom_factor,
    _planning_norm_bom_qty,
    _planning_own_partner_ids,
    _planning_par_notes,
    _planning_parse_targets,
    _planning_po_cents,
    _planning_price_overrides,
    _planning_resolve_bom,
    _planning_retain_push_cents,
    _planning_scoped_avail,
    _planning_split_cents,
    _planning_stock_split,
    _planning_subcontract_tmpl_ids,
)


_logger = logging.getLogger(__name__)


class MatiamobilityPlanningExplode(models.Model):
    """Explosion + netting + rollup for the preview plan."""

    _inherit = 'matiamobility.planning.plan'

    @api.model
    def _planning_crosscheck_vs_cost(self, env_sudo, plan):
        """Cross-check plan scratch unit costs vs the Product Cost page.

        Recomputes bottom-up unit USD with the Product Cost code path
        and compares it against this plan's stored ``scratch_unit_usd``
        per kit-top product. Fail-safe: any error returns an empty
        mismatch list, so a broken check can never block a recalculate.

        @param env_sudo: sudo environment.
        @param plan: planning plan record (lines already rolled).
        @return: {'checked': int, 'mismatches': [...]}.
        """
        try:
            Mpc = env_sudo['matiamobility.planning.cost']
            _kits, tops, children, _info = Mpc._mpc_explode(env_sudo)
            top_pids = [e['pid'] for entries in tops.values()
                        for e in entries]
            if not top_pids:
                return {'checked': 0, 'mismatches': []}
            all_pids = sorted(set(children.keys()) |
                              {c for edges in children.values()
                               for c in edges} | set(top_pids))
            price_map, _routes = Mpc._mpc_price_map(env_sudo, all_pids)
            unit_map = Mpc._mpc_unit_map(children, price_map)
            line_by_pid = {}
            for line in plan.line_ids:
                line_by_pid.setdefault(line.product_id.id, line)
            codes = {}
            for pr in env_sudo['product.product'].browse(
                    top_pids).read(['default_code']):
                codes[pr['id']] = pr.get('default_code') or ''
            out = []
            for pid in top_pids:
                line = line_by_pid.get(pid)
                if not line:
                    continue
                plan_u = float(line.scratch_unit_usd or 0.0)
                cost_u = float(unit_map.get(pid) or 0.0)
                if not plan_u or not cost_u:
                    continue
                diff = abs(plan_u - cost_u)
                if diff > 0.05 and \
                        diff / max(abs(cost_u), 1e-9) > 0.005:
                    out.append({
                        'product_id': pid,
                        'code': codes.get(pid) or '',
                        'plan_usd': round(plan_u, 4),
                        'cost_usd': round(cost_u, 4),
                    })
                    _logger.warning(
                        'Planning cost cross-check: %s plan=%s vs '
                        'product-cost=%s',
                        codes.get(pid) or pid, plan_u, cost_u)
            return {'checked': len(top_pids), 'mismatches': out}
        except Exception as exc:
            _logger.warning(
                'Planning cost cross-check skipped: %s', exc,
                exc_info=True)
            return {'checked': 0, 'mismatches': []}

    @api.model
    def action_explode_and_net(self, plan_id):
        """Explode kit BOMs, net TR+US stock, write plan lines.

        Kahn topological cascade (parents first), phantom pass-through
        with own-stock netting, bottom-up producible pools (display
        only), open PO/MO info columns. Preview is repeatable: old
        lines are unlinked first.

        Guards: ancestor paths are int tuples, so the cycle check
        compares ints to ints and really fires (a string path never
        matched). Phantom children keep their parent's level on
        purpose (a phantom kit is transparent, like the tree and cost
        pages show it). Branches deeper than _PLANNING_MAX_LEVEL are
        skipped and counted into the summary warning.

        @param plan_id: plan id.
        @return: plan summary dict (with cost_check).
        """
        env_sudo = _planning_env_sudo(self)
        plan = _planning_browse_plan(env_sudo, plan_id)
        if not plan.exists():
            raise UserError(self.env._('Plan not found.'))
        if getattr(plan, 'release_state', 'draft') in (
                'released', 'closed'):
            raise UserError(self.env._(
                'Plan is released and locked. Open it for revision '
                'first, then rebuild.'))
        try:
            targets = _planning_parse_targets(
                json.loads(plan.target_json or '{}'))
        except ValueError:
            targets = {}
        if not targets:
            raise UserError(self.env._('No target quantities on the plan.'))

        Product = env_sudo['product.product']
        Bom = env_sudo['mrp.bom']

        tmpl_of = {}
        prods = Product.browse(list(targets)).read(
            ['product_tmpl_id'])
        for pr in prods:
            tmpl_of[pr['id']] = pr['product_tmpl_id'][0]

        bom_cache = {}
        variant_bom_cache = {}
        need = {}
        meta = {}
        edges = {}
        btype = {}
        stack = [(pid, float(qty), 0, ())
                 for pid, qty in targets.items()]

        tmpl_ids_to_load = set(tmpl_of.values())
        loaded_tmpls = set()
        _loc_ovr = _planning_price_overrides(env_sudo)
        _loc_co = _planning_last_buy_scope(env_sudo, _loc_ovr)
        _rbom_cache = {}

        def _load_boms(tmpl_ids):
            """Bulk-load active BOMs for templates (chunked).

            Variant-specific BOMs are keyed by product (only that
            variant may use them); template BOMs by template. A
            variant without its own BOM falls back to the template
            one — a sibling variant's BOM must never leak over.

            @param tmpl_ids: product.template IDs.
            @return: None (fills bom_cache/loaded_tmpls).
            """
            todo = [t for t in tmpl_ids if t not in loaded_tmpls]
            for i in range(0, len(todo), 200):
                chunk = todo[i:i + 200]
                for b in Bom.search(
                        [('active', '=', True),
                         ('product_tmpl_id', 'in', chunk)]):
                    if b.product_id:
                        variant_bom_cache.setdefault(b.product_id.id, b)
                    else:
                        bom_cache.setdefault(b.product_tmpl_id.id, b)
                    loaded_tmpls.add(b.product_tmpl_id.id)

        _load_boms(tmpl_ids_to_load)
        iter_guard = 0
        _cut_branches = 0
        while stack:
            iter_guard += 1
            if iter_guard > 60000:
                raise UserError(
                    self.env._('Tree too deep/wide, explosion limited.'))
            pid, mult, level, path = stack.pop()
            if level > _PLANNING_MAX_LEVEL:
                _cut_branches += 1
                continue
            tmpl_id = tmpl_of.get(pid)
            if tmpl_id is None:
                try:
                    _pr = Product.browse(pid)
                    if not _pr.exists():
                        continue
                    tmpl_id = _pr.product_tmpl_id.id
                    tmpl_of[pid] = tmpl_id
                except Exception:
                    continue
            if tmpl_id not in loaded_tmpls:
                _load_boms([tmpl_id])
            bom = variant_bom_cache.get(pid) or bom_cache.get(tmpl_id)
            _co = _loc_co.get(pid)
            if _co and (not bom or
                        (bom.company_id.id or 0) != _co):
                bom = _planning_resolve_bom(
                    env_sudo, pid, tmpl_id, overrides=_loc_ovr,
                    cache=_rbom_cache)
            if not bom:
                need[pid] = need.get(pid, 0.0) + mult
                m = meta.setdefault(pid, {'level': level,
                                          'paths': set()})
                m['level'] = min(m['level'], level)
                m['paths'].add(path)
                continue
            if bom.type == 'phantom':
                btype[pid] = 'phantom'
                if pid in targets:
                    need[pid] = need.get(pid, 0.0) + mult
                    m = meta.setdefault(pid, {'level': level,
                                              'paths': set()})
                    m['level'] = min(m['level'], level)
                    m['paths'].add(path)
                # Phantom kits are transparent: components inherit the
                # parent level (the tree and cost pages show the same),
                # but ancestors still guard against reference cycles.
                for bl in bom.bom_line_ids:
                    if bl.product_id.id in path + (pid,):
                        continue
                    _eqty = _planning_norm_bom_qty(bl)
                    _planning_edge_add(edges, pid,
                                       bl.product_id.id, _eqty)
                    stack.append((bl.product_id.id,
                                  mult * _eqty,
                                  level, path))
                continue
            need[pid] = need.get(pid, 0.0) + mult
            btype[pid] = bom.type or 'normal'
            m = meta.setdefault(pid, {'level': level, 'paths': set()})
            m['level'] = min(m['level'], level)
            m['paths'].add(path)
            child_path = path + (pid,)
            for bl in bom.bom_line_ids:
                if bl.product_id.id in child_path:
                    continue
                _eqty = _planning_norm_bom_qty(bl)
                _planning_edge_add(edges, pid,
                                   bl.product_id.id, _eqty)
                stack.append((bl.product_id.id,
                              mult * _eqty,
                              level + 1, child_path))

        if not need:
            raise UserError(self.env._('Explosion returned no products.'))

        pids = list(need)
        all_net_pids = set(need) | set(edges)
        for _ep, _ech in edges.items():
            all_net_pids.update(_ech)
        split = _planning_stock_split(env_sudo, list(all_net_pids))
        onhand, reserv = {}, {}
        onhand_us, reserv_us = {}, {}
        for _pid, (_oht, _rst, _ohu, _rsu) in split.items():
            onhand[_pid] = max(0.0, _oht)
            reserv[_pid] = max(0.0, _rst)
            onhand_us[_pid] = max(0.0, _ohu)
            reserv_us[_pid] = max(0.0, _rsu)

        avail_map = {}
        for _ap in all_net_pids:
            _scoped, _other = _planning_scoped_avail(
                _ap, _loc_ovr, onhand.get(_ap, 0.0),
                reserv.get(_ap, 0.0), onhand_us.get(_ap, 0.0),
                reserv_us.get(_ap, 0.0))
            avail_map[_ap] = _scoped
        demand = {pid: 0.0 for pid in all_net_pids}
        for pid, qty in targets.items():
            if pid in demand:
                demand[pid] += float(qty)
        indeg = {pid: 0 for pid in all_net_pids}
        for _pp, _ch in edges.items():
            if _pp not in indeg:
                continue
            for _cc in _ch:
                if _cc in indeg:
                    indeg[_cc] += 1
        _queue = [pid for pid in all_net_pids if indeg[pid] == 0]
        topo = []
        while _queue:
            _p = _queue.pop(0)
            topo.append(_p)
            for _c in edges.get(_p, {}):
                if _c not in indeg:
                    continue
                indeg[_c] -= 1
                if indeg[_c] == 0:
                    _queue.append(_c)
        for _p in all_net_pids:
            if _p not in topo:
                topo.append(_p)
        net_map = {}
        contrib = {}
        for _p in topo:
            _d = demand.get(_p, 0.0)
            if btype.get(_p) == 'phantom':
                # A phantom kit is never stocked as a pool unit
                # (pool_map _own stays 0 below), but its own on-hand
                # is real stock: net it like any other product so its
                # components are not over-ordered.
                _n = max(0.0, _d - avail_map.get(_p, 0.0))
            else:
                _n = _d - avail_map.get(_p, 0.0)
                if _n < 0:
                    _n = 0.0
            net_map[_p] = _n
            for _c, _q in edges.get(_p, {}).items():
                if _c in demand:
                    try:
                        _add = _n * float(_q or 0.0)
                    except (TypeError, ValueError):
                        continue
                    demand[_c] += _add
                    contrib[(_p, _c)] = contrib.get(
                        (_p, _c), 0.0) + _add

        pool_map, branch_map = {}, {}
        for _x in reversed(topo):
            _kids = edges.get(_x, {}) or {}
            _own = 0.0 if btype.get(_x) == 'phantom' else \
                avail_map.get(_x, 0.0)
            if not _kids:
                pool_map[_x] = _own
                continue
            _mins = []
            for _c, _q in _kids.items():
                try:
                    _usage = float(_q or 0.0)
                except (TypeError, ValueError):
                    continue
                _inflow = demand.get(_c, 0.0)
                if _inflow > 0 and _usage > 0:
                    _share = pool_map.get(_c, 0.0) * contrib.get(
                        (_x, _c), 0.0) / _inflow
                else:
                    _share = 0.0
                _b = int(math.floor(_share / _usage)) \
                    if _usage > 0 and _share > 0 else 0
                branch_map[(_x, _c)] = _b
                _mins.append(_b)
            pool_map[_x] = _own + min(_mins) if _mins else _own

        _by_child = {}
        for _pp, _ch in edges.items():
            for _cc, _q in _ch.items():
                try:
                    _u = float(_q or 0.0)
                except (TypeError, ValueError):
                    continue
                if _u > 0:
                    _by_child.setdefault(_cc, []).append((_pp, _u))
        _done_kids = set()
        for _x in reversed(topo):
            for _cc in (edges.get(_x, {}) or {}):
                if _cc in _done_kids:
                    continue
                _done_kids.add(_cc)
                _cpool = pool_map.get(_cc, 0.0)
                _inflow = demand.get(_cc, 0.0)
                _plist = _by_child.get(_cc, [])
                if _cpool > 0 and _inflow > 0 and _plist:
                    _pin = []
                    for (_pp, _u) in _plist:
                        _pin.append({
                            'id': _pp,
                            'size': _u,
                            'ideal_mm': _cpool * contrib.get(
                                (_pp, _cc), 0.0) / _inflow,
                        })
                    _res = _planning_allocate_exact(max(0.0, _cpool),
                                                    _pin)
                    for _pp, _cnt in _res['allocation'].items():
                        try:
                            _cnt = int(_cnt)
                        except (TypeError, ValueError):
                            _cnt = 0
                        branch_map[(_pp, _cc)] = _cnt
            _own2 = 0.0 if btype.get(_x) == 'phantom' else \
                avail_map.get(_x, 0.0)
            _kids2 = edges.get(_x, {}) or {}
            _mins2 = [branch_map.get((_x, _c2), 0) for _c2 in _kids2]
            pool_map[_x] = _own2 + min(_mins2) if _mins2 else _own2

        share_map, driver_map = {}, {}
        _par_count = {}
        for (_pp, _cc), _ct in contrib.items():
            if _ct > 0:
                _par_count[_cc] = _par_count.get(_cc, 0) + 1
        for (_pp, _cc) in branch_map:
            _inflow = demand.get(_cc, 0.0)
            _pct = 100.0 * contrib.get((_pp, _cc), 0.0) / _inflow \
                if _inflow > 0 else 0.0
            share_map[(_pp, _cc)] = (round(_pct, 1),
                                     _par_count.get(_cc, 1))
        for _pp, _ch in edges.items():
            _best, _best_c = None, None
            for _cc in _ch:
                _b = branch_map.get((_pp, _cc))
                if _b is None:
                    continue
                if _best is None or _b < _best:
                    _best, _best_c = _b, _cc
            if _best_c is not None:
                driver_map[_pp] = _best_c

        _tr_id, _us_id = _planning_company_ids(env_sudo)
        _co_ids = [i for i in (_tr_id, _us_id) if i]
        incoming, mo_out = {}, {}
        _po_dom = [('state', '=', 'purchase')]
        if _co_ids:
            _po_dom = [('company_id', 'in', _co_ids)] + _po_dom
        po_ids = env_sudo['purchase.order'].search(_po_dom)
        if po_ids:
            for g in env_sudo['purchase.order.line'].read_group(
                    [('order_id', 'in', po_ids.ids),
                     ('product_id', 'in', pids)],
                    ['product_id', 'product_qty', 'qty_received'],
                    ['product_id']):
                if g.get('product_id'):
                    _rem = float(g.get('product_qty') or 0.0) - float(
                        g.get('qty_received') or 0.0)
                    if _rem > 0:
                        incoming[g['product_id'][0]] = _rem
        _mo_dom = [('state', 'in', ['confirmed', 'progress', 'to_close'])]
        if _co_ids:
            _mo_dom = [('company_id', 'in', _co_ids)] + _mo_dom
        mo_ids = env_sudo['mrp.production'].search(_mo_dom)
        if mo_ids:
            for _mo in env_sudo['mrp.production'].search_read(
                    [('id', 'in', mo_ids.ids)],
                    ['product_id', 'product_qty', 'qty_produced']):
                _mpid = (_mo.get('product_id') or [False])[0]
                if not _mpid:
                    continue
                _mrem = float(_mo.get('product_qty') or 0.0) - float(
                    _mo.get('qty_produced') or 0.0)
                if _mrem > 0:
                    mo_out[_mpid] = mo_out.get(_mpid, 0.0) + _mrem

        prod_info = {}
        for pr in Product.browse(pids).read([
                'default_code', 'name', 'display_name', 'uom_id',
                'route_ids', 'purchase_ok',
                'product_tmpl_id']):
            prod_info[pr['id']] = pr
        _missing_codes = [pid for pid in edges if pid not in prod_info]
        if _missing_codes:
            for pr in Product.browse(_missing_codes).read(
                    ['default_code']):
                prod_info[pr['id']] = pr
        _codes = {}
        for _pid in edges:
            _codes[_pid] = (prod_info.get(_pid, {}) or {}).get(
                'default_code') or ('id%s' % _pid)
        # UoM rounding per line unit: divisible units (kg/m) keep
        # decimals, unit-like units keep the ceil below.
        _uom_rounding = {}
        _uom_ids = list({
            (pr.get('uom_id') or [False])[0]
            for pr in prod_info.values()
            if (pr.get('uom_id') or [False])[0]
        })
        if _uom_ids:
            try:
                for _ur in env_sudo['uom.uom'].browse(
                        _uom_ids).read(['rounding']):
                    try:
                        _uom_rounding[_ur['id']] = float(
                            _ur.get('rounding') or 0.0)
                    except (TypeError, ValueError):
                        continue
            except Exception:
                _uom_rounding = {}
        _par_notes = _planning_par_notes(_par_count, contrib, edges,
                                         _codes)
        route_names = {}
        all_route_ids = set()
        for pr in prod_info.values():
            all_route_ids.update(pr.get('route_ids') or [])
        if all_route_ids:
            for r in env_sudo['stock.route'].with_context(
                    lang='en_US').browse(
                    list(all_route_ids)).read(['name']):
                route_names[r['id']] = r['name']
        _sub_tmpls = _planning_subcontract_tmpl_ids(
            env_sudo,
            [pr.get('product_tmpl_id')[0] for pr in prod_info.values()
             if pr.get('product_tmpl_id')])

        try:
            plan.line_ids.unlink()
        except Exception as exc:
            _logger.warning(
                'Planning explode: line cleanup failed for plan %s (%s): '
                '%s', plan.name, plan.id, exc)
            raise UserError(self.env._(
                'Rebuild failed before writing lines. The previous lines '
                'were kept. Please try again.'))
        lines = []
        for pid, gross in need.items():
            info = prod_info.get(pid, {})
            oh = max(0.0, onhand.get(pid, 0.0))
            rs = max(0.0, reserv.get(pid, 0.0))
            oh_u = max(0.0, onhand_us.get(pid, 0.0))
            rs_u = max(0.0, reserv_us.get(pid, 0.0))
            avail, _other = _planning_scoped_avail(
                pid, _loc_ovr, oh, rs, oh_u, rs_u)
            netf = net_map.get(pid, max(0.0, gross - avail))
            uom = info.get('uom_id') or False
            _rd = _uom_rounding.get(uom[0]) if uom else 0.0
            if netf <= 0:
                net_qty = 0
            elif _rd and _rd < 1.0:
                # Divisible unit (kg/m): round the net UP to the UoM
                # precision instead of whole units. Rounding up never
                # orders less than the net need.
                net_qty = round(
                    int(math.ceil(
                        (netf - _PLANNING_FLOAT_EPS) / _rd)) * _rd,
                    9)
            else:
                net_qty = int(math.ceil(netf - _PLANNING_FLOAT_EPS))
            rnames = [route_names.get(rid, '')
                      for rid in (info.get('route_ids') or [])]
            _tmpl = info.get('product_tmpl_id')
            route = _planning_classify_route(
                rnames, info.get('purchase_ok'),
                bool(_tmpl and _tmpl[0] in _sub_tmpls))
            lines.append({
                'plan_id': plan.id,
                'product_id': pid,
                'level': meta.get(pid, {}).get('level', 0),
                'gross_qty': gross,
                'stock_tr': oh,
                'reserved_tr': rs,
                'avail_tr': max(0.0, oh - rs),
                'stock_us': oh_u,
                'reserved_us': rs_u,
                'avail_us': max(0.0, oh_u - rs_u),
                'incoming_info': incoming.get(pid, 0.0),
                'open_mo_info': mo_out.get(pid, 0.0),
                'net_qty': net_qty,
                'order_qty': net_qty,
                'uom_id': uom[0] if uom else False,
                'route_type': route,
            })
        try:
            env_sudo['matiamobility.planning.line'].create(lines)
        except Exception as exc:
            _logger.warning(
                'Planning explode: line rebuild failed for plan %s (%s): '
                '%s', plan.name, plan.id, exc)
            raise UserError(self.env._(
                'Rebuild failed while writing lines. The previous lines '
                'were kept (transaction rolled back). Please try again.'))
        plan.edge_json = json.dumps(
            {str(p): {str(c): q for c, q in ch.items()}
             for p, ch in edges.items()})
        plan.producible_json = json.dumps({
            'pool': {str(k): v for k, v in pool_map.items()},
            'branch': {'%s>%s' % (p, c): v
                       for (p, c), v in branch_map.items()},
            'share': {'%s>%s' % (p, c): [pct, n]
                      for (p, c), (pct, n) in share_map.items()},
            'driver': {str(p): c for p, c in driver_map.items()},
            'par_n': {str(k): v for k, v in _par_count.items()
                      if v > 1},
            'par_note': {str(k): v for k, v in _par_notes.items()},
        })
        plan.state = 'calculated'
        plan.built_target_json = plan.target_json
        summary = self._plan_summary(env_sudo, plan)
        summary['cost_check'] = self._planning_crosscheck_vs_cost(
            env_sudo, plan)
        # Depth-cut branches are silent in the tree; surface the count
        # and a ready sentence so a deep BOM cannot lose quantities
        # unnoticed.
        summary['level_cut'] = {
            'branches': int(_cut_branches),
            'max_level': int(_PLANNING_MAX_LEVEL),
            'message': self.env._('Tree depth limit: %(n)s branch(es) deeper '
                         'than %(levels)s levels were skipped. Refine '
                         'the tree or the quantities may be '
                         'incomplete.') % {
                             'n': int(_cut_branches),
                             'levels': int(_PLANNING_MAX_LEVEL),
                         } if _cut_branches else '',
        }
        return summary

    @api.model
    def _planning_price_in_plan_currency(self, env_sudo, plan, price,
                                         cur_id, label):
        """Convert a price to the plan currency (fail-fast, clear msg).

        @param env_sudo: sudo environment.
        @param plan: planning plan record.
        @param price: amount in the source currency.
        @param cur_id: source res.currency id (False = plan currency).
        @param label: product label for the error message.
        @return: price in plan.currency_id.
        """
        if not cur_id or not plan.currency_id \
                or cur_id == plan.currency_id.id:
            return float(price or 0.0)
        cur_rec = env_sudo['res.currency'].browse(cur_id)
        try:
            return cur_rec._convert(
                float(price or 0.0), plan.currency_id,
                plan.company_id, fields.Date.today())
        except Exception as exc:
            _logger.warning(
                'Planning supplier preview: FX %s -> %s failed: %s',
                cur_rec.name,
                plan.currency_id.name if plan.currency_id else '?',
                exc)
            raise UserError(self.env._(
                'Currency conversion failed for %s: no usable rate '
                'from %s to %s. Set the rate and run supplier '
                'preview again.') % (
                    label, cur_rec.name, plan.currency_id.name))

    @api.model
    def _planning_supplier_inputs(self, env_sudo, buy_pids):
        """Bulk seller/last-buy lookups for supplier picking.

        Shared by supplier assignment and the release preview so both
        see the same seller and the same minimum quantity.

        @param env_sudo: sudo environment.
        @param buy_pids: product IDs to load.
        @return: dict with tmpl_map, seller_map, last_buy,
            order_dates, usd, own_partners.
        """
        Supplier = env_sudo['product.supplierinfo']
        _prev_ovr = _planning_price_overrides(env_sudo, buy_pids)
        last_buy = self._planning_last_buys(
            env_sudo, buy_pids,
            _planning_last_buy_scope(env_sudo, _prev_ovr))
        order_dates = {}
        for _lb in last_buy.values():
            if _lb.get('order_id') and _lb.get('buy_dt') is not None:
                order_dates[_lb['order_id']] = _lb['buy_dt']
        usd = env_sudo['res.currency'].search(
            [('name', '=', 'USD')], limit=1)
        tmpl_map = {}
        if buy_pids:
            for pr in env_sudo['product.product'].browse(
                    list(buy_pids)).read(
                    ['product_tmpl_id', 'seller_ids', 'uom_id']):
                tmpl_map[pr['id']] = pr
        tmpl_ids = list({
            t[0] for t in (
                pr.get('product_tmpl_id')
                for pr in tmpl_map.values()) if t})
        seller_map = {}
        own_partners = _planning_own_partner_ids(env_sudo)
        if tmpl_ids:
            for s in Supplier.search_read([
                    ('product_tmpl_id', 'in', tmpl_ids),
            ], ['product_tmpl_id', 'partner_id', 'price', 'min_qty',
                'currency_id', 'product_uom_id', 'sequence']):
                _sn = s.get('partner_id')
                _sid = _sn[0] if _sn else False
                if _sid and _sid in own_partners:
                    continue
                _st = s.get('product_tmpl_id')
                seller_map.setdefault(
                    _st[0] if _st else 0, []).append(s)
        return {
            'tmpl_map': tmpl_map,
            'seller_map': seller_map,
            'last_buy': last_buy,
            'order_dates': order_dates,
            'usd': usd,
            'own_partners': own_partners,
        }

    @api.model
    def _planning_pick_seller(self, env_sudo, plan, line, data):
        """Seller pick for one plan line (price in plan currency).

        Real purchase history wins (own-company vendors excluded);
        otherwise the cheapest pricelist seller. The minimum quantity
        comes from the picked seller record. Buying UoM vs line UoM
        and currency conversions match the preview math.

        @param env_sudo: sudo environment.
        @param plan: planning plan record.
        @param line: planning plan line record.
        @param data: _planning_supplier_inputs() dict.
        @return: {'seller_pid', 'price', 'min_qty'} (min_qty 0/False
            when the seller sets none).
        """
        tmpl_map = data.get('tmpl_map', {})
        seller_map = data.get('seller_map', {})
        last_buy = data.get('last_buy', {})
        usd = data.get('usd')
        own_partners = data.get('own_partners', set())
        pid = line.product_id.id
        pr = tmpl_map.get(pid, {})
        lb = dict(last_buy.get(pid, {}) or {})
        lp = lb.get('partner_id')
        _tmpl = pr.get('product_tmpl_id')
        sellers = seller_map.get(_tmpl[0] if _tmpl else 0, [])
        if lp and lp[0] in own_partners:
            lb = {}
            lp = False
        if lp:
            seller_pid = lp[0]
            price = float(lb.get('price_unit') or 0.0)
            pou = lb.get('product_uom')
            if pou and line.uom_id and pou[0] != line.uom_id.id:
                try:
                    pou_rec = env_sudo['uom.uom'].browse(pou[0])
                    price = line.uom_id._compute_quantity(
                        1.0, pou_rec, round=False) * price \
                        if price else 0.0
                except Exception as exc:
                    _logger.warning(
                        'Planning supplier preview: UoM conversion '
                        'failed for %s, using PO-line price as-is: %s',
                        line.product_id.display_name, exc)
                    price = float(lb.get('price_unit') or 0.0)
            cur = lb.get('currency_id')
            price = self._planning_price_in_plan_currency(
                env_sudo, plan, price,
                cur[0] if cur else False,
                line.product_id.display_name)
            cand = [s for s in sellers
                    if (s.get('partner_id') or [0])[0] == lp[0]]
            min_qty = cand[0].get('min_qty') if cand else False
            return {'seller_pid': seller_pid, 'price': price,
                    'min_qty': min_qty}
        if sellers:
            seller = sorted(
                sellers,
                key=lambda s: (s.get('sequence') or 99,
                               s['price']))[0]
            price = float(seller['price'] or 0.0)
            s_uom = seller.get('product_uom_id')
            if s_uom and line.uom_id and s_uom[0] != line.uom_id.id:
                s_uom_rec = env_sudo['uom.uom'].browse(s_uom[0])
                price = line.uom_id._compute_quantity(
                    1.0, s_uom_rec, round=False) * price \
                    if price else 0.0
            seller_cur = seller.get('currency_id')
            price = self._planning_price_in_plan_currency(
                env_sudo, plan, price,
                seller_cur[0] if seller_cur else False,
                line.product_id.display_name)
            seller_pid = (seller.get('partner_id') or [False])[0]
            return {'seller_pid': seller_pid, 'price': price,
                    'min_qty': seller.get('min_qty')}
        return {'seller_pid': False, 'price': 0.0, 'min_qty': False}

    @api.model
    def _planning_min_choice_map(self, env_sudo, plan):
        """Minimum-quantity outlook per buy/subcontract line.

        Same seller pick as supplier assignment, compared against the
        coverage remainder (not the gross order): a line is below-min
        when 0 < remainder < seller minimum. Used by the release
        preview grouping and by RFQ grouping for round/split choices.

        @param env_sudo: sudo environment.
        @param plan: planning plan record.
        @return: {plan_line_id: {'min_qty', 'rem'}} (min_qty 0/False
            when the seller sets none).
        """
        cov = self._rfq_coverage_map(env_sudo, plan)
        eligible = plan.line_ids.filtered(
            lambda l: (l.route_type or 'unknown') in (
                'buy', 'subcontract')
            and (l.order_qty or 0.0) > 0)
        if not eligible:
            return {}
        try:
            data = self._planning_supplier_inputs(
                env_sudo, eligible.mapped('product_id').ids)
        except Exception:
            return {}
        out = {}
        for line in eligible:
            try:
                pick = self._planning_pick_seller(
                    env_sudo, plan, line, data)
            except Exception:
                continue
            try:
                _mq = float(pick.get('min_qty') or 0.0)
            except (TypeError, ValueError):
                _mq = 0.0
            _rem = float((cov.get(line.id) or {}).get(
                'remaining', line.order_qty) or 0.0)
            out[line.id] = {'min_qty': _mq, 'rem': _rem}
        return out

    @api.model
    def action_assign_suppliers(self, plan_id):
        """Assign sellers + snapshot last-buy prices on buy lines.

        Real purchase history wins (own-company vendors excluded);
        otherwise the cheapest pricelist seller. Writes plan lines only;
        then rolls up costs and returns the summary.

        @param plan_id: plan id.
        @return: plan summary dict (with kits/scratch totals).
        """
        env_sudo = _planning_env_sudo(self)
        plan = _planning_browse_plan(env_sudo, plan_id)
        if not plan.exists():
            raise UserError(self.env._('Plan not found.'))
        if getattr(plan, 'release_state', 'draft') in (
                'released', 'closed'):
            raise UserError(self.env._(
                'Plan is released and locked. Open it for revision '
                'first, then recalculate suppliers.'))

        cost_lines = plan.line_ids.filtered(
            lambda l: l.route_type in ('buy', 'subcontract')
            and (l.gross_qty or 0) > 0)
        buy_pids = cost_lines.mapped('product_id').ids
        data = self._planning_supplier_inputs(env_sudo, buy_pids)
        last_buy = data['last_buy']
        order_dates = data['order_dates']
        usd = data['usd']

        for line in cost_lines:
            pid = line.product_id.id
            lb = last_buy.get(pid, {})
            vals = self._last_buy_vals(
                env_sudo, plan, usd, lb, order_dates, line)
            if line.route_type not in ('buy', 'subcontract'):
                self._planning_write_if_changed(line, vals)
                continue
            pick = self._planning_pick_seller(
                env_sudo, plan, line, data)
            seller_pid = pick['seller_pid']
            price = pick['price']
            warn = ''
            if seller_pid and pick.get('min_qty') \
                    and (line.order_qty or 0) > 0 \
                    and line.order_qty < pick['min_qty']:
                warn = self.env._('Min. order %s') % pick['min_qty']
            if not seller_pid:
                vals['note'] = self.env._('No supplier (no seller defined).')
                self._planning_write_if_changed(line, vals)
                continue
            vals.update({
                'seller_id': seller_pid,
                'unit_price': price,
                'min_qty_warn': warn,
            })
            if line.route_type in ('buy', 'subcontract'):
                vals['subtotal'] = price * float(line.order_qty or 0.0)
            self._planning_write_if_changed(line, vals)
        plan.state = 'supplier_review'
        rollup = self._compute_rollup(env_sudo, plan)
        summary = self._plan_summary(env_sudo, plan)
        summary['kits'] = rollup['kits']
        summary['scratch_total_usd'] = rollup['total']
        summary['scratch_total_try'] = rollup.get('total_try', 0.0)
        return summary

    @api.model
    def _aggregate_kits(self, env_sudo, targets, unit_usd, unit_try):
        """Kit totals from entry quantities (members only).

        @param env_sudo: sudo environment.
        @param targets: {str(pid): qty} entry quantities.
        @param unit_usd: callable(pid) -> rolled USD per unit.
        @param unit_try: callable(pid) -> rolled TRY per unit.
        @return: {'kits': [...], 'total': grand_usd,
            'total_try': grand_try}.
        """
        kit_of = {}
        kit_names = {}
        for kit in _planning_find_kit_boms(env_sudo):
            key = kit['key']
            kit_names[key] = kit['bom'].product_tmpl_id.name or key
            for bl in kit['bom'].bom_line_ids:
                kit_of.setdefault(bl.product_id.id, key)
        kits = {}
        grand = 0.0
        grand_try = 0.0
        for pid_str, tq in (targets or {}).items():
            try:
                pid = int(pid_str)
                tqf = float(tq or 0)
            except (TypeError, ValueError):
                continue
            if tqf <= 0:
                continue
            ext = unit_usd(pid) * tqf
            grand += ext
            grand_try += unit_try(pid) * tqf
            key = kit_of.get(pid, 'other')
            k = kits.setdefault(
                key, {'key': key,
                      'name': kit_names.get(key, 'Other'),
                      'cost': 0.0, 'cost_try': 0.0, 'count': 0})
            k['cost'] += ext
            k['cost_try'] += unit_try(pid) * tqf
            k['count'] += 1
        return {'kits': list(kits.values()), 'total': grand,
                'total_try': grand_try}

    @api.model
    def _planning_net_costs(self, env_sudo, plan, children, line_by_pid,
                            own_usd, own_try):
        """Bottom-up NET (stock-netted gap) costs per plan line.

        Same cascade rules as action_explode_and_net; retained/pushed
        cent buckets telescope to the flat PO-value total.

        @param env_sudo: sudo environment.
        @param plan: planning plan record.
        @param children: {parent pid: {child pid: qty}}.
        @param line_by_pid: {pid: plan line}.
        @param own_usd: callable(pid) -> own USD per line UoM.
        @param own_try: callable(pid) -> own TRY per line UoM.
        @return: (net_usd, net_try, retained_usd, retained_try) dicts.
        """
        try:
            targets = _planning_parse_targets(
                json.loads(plan.target_json or '{}'), float)
        except ValueError:
            targets = {}
        want = {}
        for pid, qty in targets.items():
            want[pid] = want.get(pid, 0.0) + qty
        _cost_ovr = _planning_price_overrides(
            env_sudo, list(line_by_pid))
        avail_map = {}
        for pid, line in line_by_pid.items():
            _scoped, _other = _planning_scoped_avail(
                pid, _cost_ovr, line.avail_tr, 0.0,
                line.avail_us, 0.0)
            avail_map[pid] = _scoped
        all_pids = set(line_by_pid) | set(children)
        for ch in children.values():
            all_pids.update(ch)
        btype = {}
        try:
            tmpl_of = {}
            for pr in env_sudo['product.product'].browse(
                    list(all_pids)).read(['product_tmpl_id']):
                tmpl_of[pr['id']] = pr['product_tmpl_id'][0]
            bom_cache = {}
            variant_bom_cache = {}
            for b in env_sudo['mrp.bom'].search(
                    [('active', '=', True),
                     ('product_tmpl_id', 'in', list(set(
                        tmpl_of.values())))]):
                if b.product_id:
                    variant_bom_cache.setdefault(b.product_id.id, b)
                else:
                    bom_cache.setdefault(b.product_tmpl_id.id, b)
            _nc_ovr = _planning_price_overrides(env_sudo)
            _nc_co = _planning_last_buy_scope(env_sudo, _nc_ovr)
            _nc_rbom = {}
            for pid in all_pids:
                b = variant_bom_cache.get(pid) or bom_cache.get(
                    tmpl_of.get(pid))
                _co = _nc_co.get(pid)
                if _co and (not b or
                            (b.company_id.id or 0) != _co):
                    b = _planning_resolve_bom(
                        env_sudo, pid, tmpl_of.get(pid),
                        overrides=_nc_ovr, cache=_nc_rbom)
                if b:
                    btype[pid] = b.type
        except Exception as exc:
            _logger.warning(
                'Planning net cost: BOM types unread, phantom rule '
                'skipped: %s', exc)
        demand = {pid: 0.0 for pid in all_pids}
        for pid, qty in want.items():
            if pid in demand:
                demand[pid] += qty
        indeg = {pid: 0 for pid in all_pids}
        for pp, ch in children.items():
            if pp not in indeg:
                continue
            for cc in ch:
                if cc in indeg:
                    indeg[cc] += 1
        queue = [pid for pid in all_pids if indeg[pid] == 0]
        topo = []
        while queue:
            p = queue.pop(0)
            topo.append(p)
            for c in children.get(p, {}):
                if c not in indeg:
                    continue
                indeg[c] -= 1
                if indeg[c] == 0:
                    queue.append(c)
        for p in all_pids:
            if p not in topo:
                topo.append(p)
        net_map, contrib = {}, {}
        for p in topo:
            d = demand.get(p, 0.0)
            if btype.get(p) == 'phantom':
                # Same rule as the explode cascade: own on-hand is
                # real stock, net it; the pool share stays 0.
                n = max(0.0, d - avail_map.get(p, 0.0))
            else:
                n = d - avail_map.get(p, 0.0)
                if n < 0:
                    n = 0.0
            net_map[p] = n
            for c, q in children.get(p, {}).items():
                if c in demand:
                    try:
                        add = n * float(q or 0.0)
                    except (TypeError, ValueError):
                        continue
                    demand[c] += add
                    contrib[(p, c)] = contrib.get((p, c), 0.0) + add
        net_u, net_t = {}, {}
        ret_u, ret_t = {}, {}
        share_u, share_t = {}, {}
        for p in reversed(topo):
            line = line_by_pid.get(p)
            order = float(line.order_qty or 0.0) if line else 0.0
            try:
                own_unit_u = float(own_usd(p) or 0.0)
            except Exception:
                own_unit_u = 0.0
            try:
                own_unit_t = float(own_try(p) or 0.0)
            except Exception:
                own_unit_t = 0.0
            own_uc = _planning_po_cents(own_unit_u, order)
            own_tc = _planning_po_cents(own_unit_t, order)
            sub_uc = 0
            sub_tc = 0
            for c in children.get(p, {}):
                sub_uc += share_u.get((p, c), 0)
                sub_tc += share_t.get((p, c), 0)
            net_uc = own_uc + sub_uc
            net_tc = own_tc + sub_tc
            net_u[p] = net_uc / 100.0
            net_t[p] = net_tc / 100.0
            _pars = [pp for pp, ch in children.items() if p in ch]
            _push_w = 0.0
            for pp in _pars:
                try:
                    _push_w += float(contrib.get((pp, p), 0.0))
                except (TypeError, ValueError):
                    continue
            if btype.get(p) == 'phantom' and p not in want:
                _want_w = 0.0
            else:
                try:
                    _want_w = float(want.get(p, 0.0))
                except (TypeError, ValueError):
                    _want_w = 0.0
            _ret_uc, _push_uc = _planning_retain_push_cents(
                net_uc, _want_w, _push_w)
            _ret_tc, _push_tc = _planning_retain_push_cents(
                net_tc, _want_w, _push_w)
            ret_u[p] = _ret_uc / 100.0
            ret_t[p] = _ret_tc / 100.0
            _wu = [(pp, contrib.get((pp, p), 0.0)) for pp in _pars]
            _wu = [(pp, w) for pp, w in _wu if w > 0]
            if _wu and _push_uc > 0:
                for pp, _s in _planning_split_cents(
                        _push_uc, _wu).items():
                    share_u[(pp, p)] = _s
            _wt = [(pp, contrib.get((pp, p), 0.0)) for pp in _pars]
            _wt = [(pp, w) for pp, w in _wt if w > 0]
            if _wt and _push_tc > 0:
                for pp, _s in _planning_split_cents(
                        _push_tc, _wt).items():
                    share_t[(pp, p)] = _s
        return net_u, net_t, ret_u, ret_t

    @api.model
    def _compute_rollup(self, env_sudo, plan):
        """Bottom-up NET + scratch USD/TRY costs.

        Two cost bases per line: scratch (zero-from-scratch, stock
        ignored) and net (stock-netted gap via _planning_net_costs).
        No operation costing: make/phantom nodes contribute only
        their children's cost.

        @param env_sudo: sudo environment.
        @param plan: planning plan record.
        @return: {'kits': [...], 'total': grand_usd, ...}.
        """
        try:
            edges = json.loads(plan.edge_json or '{}')
        except ValueError:
            edges = {}
        children = {}
        if not isinstance(edges, dict):
            edges = {}
        for p, ch in edges.items():
            if not isinstance(ch, dict):
                continue
            try:
                children[int(p)] = {int(c): float(q)
                                    for c, q in ch.items()}
            except (TypeError, ValueError, AttributeError):
                continue
        line_by_pid = {}
        for line in plan.line_ids:
            line_by_pid.setdefault(line.product_id.id, line)
        _roll_ovr = _planning_price_overrides(
            env_sudo, list(line_by_pid))

        memo_usd = {}
        memo_try = {}
        visiting_usd = set()
        visiting_try = set()

        def _own_usd(pid):
            """Own USD per line UoM (single price rule).

            @param pid: product id.
            @return: float.
            """
            return _planning_line_own_usd(line_by_pid.get(pid),
                                          _roll_ovr)

        def _own_try(pid):
            """Own TRY per line UoM (override wins, else last-buy).

            @param pid: product id.
            @return: float, or False when the FX conversion failed
                (never a silent 0.0; callers carry it unpriced).
            """
            _ov = _roll_ovr.get(pid, {})
            line = line_by_pid.get(pid)
            if float(_ov.get('price') or 0.0) > 0 and (
                    not line or line.route_type != 'make'):
                return self._planning_override_try(
                    env_sudo, plan, float(_ov['price']))
            if not line or line.route_type not in (
                    'buy', 'subcontract', 'unknown'):
                return 0.0
            price = float(line.last_price or 0.0) * \
                _planning_line_uom_factor(line)
            if not price:
                return 0.0
            cur = line.last_currency_id
            if not cur or cur.id == plan.currency_id.id:
                return price
            buy_date = line.last_date or fields.Date.today()
            try:
                return cur._convert(
                    price, plan.currency_id, plan.company_id, buy_date)
            except Exception as exc:
                _logger.warning(
                    'Planning rollup: TRY conversion failed for '
                    'product %s (%s -> %s): %s; flagged, not silent.',
                    pid, cur.name,
                    plan.currency_id.name if plan.currency_id else '?',
                    exc)
                return False

        def _unit_usd(pid):
            """Scratch USD unit (own + children), memoized.

            @param pid: product id.
            @return: float.
            """
            if pid in memo_usd:
                return memo_usd[pid]
            if pid in visiting_usd:
                return 0.0
            visiting_usd.add(pid)
            total = _own_usd(pid)
            for c, q in children.get(pid, {}).items():
                total += _unit_usd(c) * (q or 0.0)
            visiting_usd.discard(pid)
            memo_usd[pid] = total
            return total

        def _unit_try(pid):
            """Scratch TRY unit (own + children), memoized.

            @param pid: product id.
            @return: float.
            """
            if pid in memo_try:
                return memo_try[pid]
            if pid in visiting_try:
                return 0.0
            visiting_try.add(pid)
            total = _own_try(pid)
            for c, q in children.get(pid, {}).items():
                total += _unit_try(c) * (q or 0.0)
            visiting_try.discard(pid)
            memo_try[pid] = total
            return total

        net_u, net_t, ret_u, ret_t = self._planning_net_costs(
            env_sudo, plan, children, line_by_pid, _own_usd, _own_try)
        for pid, line in line_by_pid.items():
            unit_u = _unit_usd(pid)
            unit_t = _unit_try(pid)
            nqty = float(line.net_qty or 0.0)
            ncu = net_u.get(pid, 0.0)
            nct = net_t.get(pid, 0.0)
            self._planning_write_if_changed(line, {
                'scratch_unit_usd': unit_u,
                'scratch_total_usd':
                    unit_u * float(line.gross_qty or 0.0),
                'scratch_unit_try':
                    0.0 if unit_t is False else unit_t,
                'scratch_total_try':
                    (0.0 if unit_t is False else unit_t)
                    * float(line.gross_qty or 0.0),
                'rolled_usd': (ncu / nqty) if nqty > 0 else 0.0,
                'rolled_total_usd': ncu,
                'rolled_try': (nct / nqty) if nqty > 0 else 0.0,
                'rolled_total_try': nct,
                'retained_total_usd': ret_u.get(pid, 0.0),
                'retained_total_try': ret_t.get(pid, 0.0),
            })

        try:
            targets = json.loads(plan.target_json or '{}')
        except ValueError:
            targets = {}
        return self._aggregate_kits(env_sudo, targets, _unit_usd,
                                    _unit_try)
