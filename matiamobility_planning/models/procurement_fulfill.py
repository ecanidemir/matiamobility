# -*- coding: utf-8 -*-
"""Plan fulfillment: full tree, search, supplier summary, MO creation (19).

RFQ creation lives in ``procurement_rfq.py``; release in
``procurement_release.py``. ``line.purchase_order_id`` /
``plan.purchase_order_ids`` are defined by the RFQ extension.
"""
import json
import logging
import math
from collections import deque

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError

from .procurement_helpers import (
    _PLANNING_MAX_LEVEL,
    _planning_browse_plan,
    _planning_can_create_docs,
    _planning_env_sudo,
    _planning_find_kit_boms,
    _planning_fx_unverified,
    _planning_last_buy_scope,
    _planning_line_own_usd,
    _planning_load_pools,
    _planning_override_company,
    _planning_parse_targets,
    _planning_po_cents,
    _planning_price_overrides,
    _planning_resolve_bom,
    _planning_scoped_avail,
    _planning_stock_split,
    _planning_uom_en,
)


_logger = logging.getLogger(__name__)


def _mo_covers_line(mo, line):
    """True when an existing MO covers the plan line's need.

    Fail-safe False (safe direction = never auto-close the need):
    when UoMs are missing or the conversion fails, the comparison
    itself is unverifiable, so the caller must NOT relink.

    @param mo: mrp.production record.
    @param line: planning plan line record.
    @return: (covers, unresolvable) tuple; unresolvable is True when
        the UoM comparison itself failed and a human should check.
    """
    try:
        need = float(line.order_qty or 0.0)
        if not need:
            return (True, False)
        if line.uom_id and mo.product_uom_id \
                and line.uom_id.id != mo.product_uom_id.id:
            need = line.uom_id._compute_quantity(
                need, mo.product_uom_id)
        return (float(mo.product_qty or 0.0) >= need - 1e-9, False)
    except Exception:
        return (False, True)


class MatiamobilityPlanningFulfill(models.Model):
    """Fulfillment views + MO creation for the preview plan."""

    _inherit = 'matiamobility.planning.plan'

    @api.model
    def get_full_tree(self, plan_id, top_nets=None, max_depth=10,
                      cap=2000):
        """Expand the whole forest in ONE RPC for Expand All.

        Same rows as get_sub_bom_cost per parent (shared
        _planning_sub_items), same net rule, same uid scheme.

        @param plan_id: plan ID.
        @param top_nets: optional {level-0 uid: net} from the client.
        @param max_depth: max parent depth to expand.
        @param cap: max parents to expand.
        @return: {'trees': {parent_uid: [items]}, 'count': int,
            'capped': bool}.
        """
        env_sudo = _planning_env_sudo(self)
        plan = False
        if plan_id:
            try:
                _pid = int(plan_id)
            except (TypeError, ValueError):
                raise UserError(self.env._('Invalid plan reference.'))
            _plan = env_sudo['matiamobility.planning.plan'].browse(
                _pid)
            if _plan.exists():
                plan = _plan
        try:
            max_depth = int(max_depth)
        except (TypeError, ValueError):
            max_depth = 10
        try:
            cap = int(cap)
        except (TypeError, ValueError):
            cap = 2000
        max_depth = max(0, min(max_depth, _PLANNING_MAX_LEVEL))
        cap = max(0, min(cap, 5000))
        if not isinstance(top_nets, dict):
            top_nets = {}
        targets = {}
        if plan and plan.exists():
            try:
                targets = _planning_parse_targets(
                    json.loads(plan.target_json or '{}'), float)
            except ValueError:
                targets = {}
        kit_cfgs = _planning_find_kit_boms(env_sudo)
        bom_cache = {}
        _full_ovr = _planning_price_overrides(env_sudo)
        _full_co = _planning_last_buy_scope(env_sudo, _full_ovr)
        _full_rbom = {}

        def _kids_bom(pid):
            """BOM honoring the manual location, else legacy pick.

            @param pid: product id.
            @return: mrp.bom record (or False).
            """
            if pid in bom_cache:
                return bom_cache[pid]
            bom = False
            try:
                prod = env_sudo['product.product'].browse(int(pid))
                if prod.exists():
                    if _full_co.get(prod.id):
                        bom = _planning_resolve_bom(
                            env_sudo, prod.id,
                            prod.product_tmpl_id.id,
                            overrides=_full_ovr, cache=_full_rbom)
                    if not bom:
                        bom = env_sudo['mrp.bom'].search(
                            [('active', '=', True),
                             ('product_tmpl_id', '=',
                              prod.product_tmpl_id.id),
                             ('product_id', '=', prod.id)], limit=1,
                            order='id')
                    if not bom:
                        bom = env_sudo['mrp.bom'].search(
                            [('active', '=', True),
                             ('product_tmpl_id', '=',
                              prod.product_tmpl_id.id)], limit=1,
                            order='id')
            except Exception:
                bom = False
            bom_cache[pid] = bom
            return bom

        nodes = []
        queue = deque()
        for kit in kit_cfgs:
            gkey = kit['key']
            try:
                toplines = kit['bom'].bom_line_ids
            except Exception:
                continue
            for bl in toplines:
                tpid = bl.product_id.id
                queue.append({'uid': '%s:%s' % (gkey, tpid),
                              'pid': tpid, 'level': 0, 'group': gkey,
                              'ancestors': ()})
        seen_uid = set()
        while queue and len(nodes) < cap:
            nd = queue.popleft()
            if nd['uid'] in seen_uid:
                continue
            seen_uid.add(nd['uid'])
            bom = _kids_bom(nd['pid'])
            if not bom:
                continue
            try:
                lines = bom.bom_line_ids
            except Exception:
                continue
            nd['bom'] = bom
            nodes.append(nd)
            if not lines or nd['level'] >= max_depth:
                continue
            chain = nd['ancestors'] + (nd['pid'],)
            for bl in lines:
                cpid = bl.product_id.id
                if cpid in chain:
                    continue
                queue.append({'uid': nd['uid'] + '/' + str(cpid),
                              'pid': cpid, 'level': nd['level'] + 1,
                              'group': nd['group'],
                              'ancestors': chain})
        capped = bool(queue and len(nodes) >= cap)
        all_pids = set()
        for nd in nodes:
            all_pids.add(nd['pid'])
            for bl in nd['bom'].bom_line_ids:
                all_pids.add(bl.product_id.id)
        all_pids = list(all_pids)
        split = _planning_stock_split(env_sudo, all_pids)
        snap = {}
        if plan and plan.exists():
            _cset = set(all_pids)
            for line in plan.line_ids.filtered(
                    lambda l: l.product_id.id in _cset):
                snap[line.product_id.id] = line
        missing = [c for c in all_pids if c not in snap]
        usd = env_sudo['res.currency'].search(
            [('name', '=', 'USD')], limit=1)
        last_buy = self._planning_last_buys(
            env_sudo, missing,
            _planning_last_buy_scope(env_sudo, _full_ovr))
        tmpl_of = {}
        if all_pids:
            for pr in env_sudo['product.product'].browse(
                    all_pids).read(['product_tmpl_id']):
                _t = pr.get('product_tmpl_id')
                if _t:
                    tmpl_of[pr['id']] = _t[0]
        bom_tmpls = set()
        _tmpls = list(set(tmpl_of.values()))
        for i in range(0, len(_tmpls), 200):
            for b in env_sudo['mrp.bom'].search(
                    [('active', '=', True),
                     ('product_tmpl_id', 'in', _tmpls[i:i + 200])]):
                bom_tmpls.add(b.product_tmpl_id.id)
        _pool_map, branch_map, share_map, _pool_driver, use_notes, \
            _par_n = _planning_load_pools(
                plan.producible_json if plan else '')
        overrides = _full_ovr
        net_by_uid = {}
        for nd in nodes:
            if nd['level'] != 0:
                continue
            _v = None
            if nd['uid'] in top_nets:
                try:
                    _v = float(top_nets[nd['uid']])
                except (TypeError, ValueError):
                    _v = None
            if _v is None:
                _ln = snap.get(nd['pid'])
                if _ln:
                    try:
                        _v = float(_ln.net_qty or 0.0)
                    except (TypeError, ValueError):
                        _v = 0.0
                else:
                    _t = split.get(nd['pid'], (0.0, 0.0, 0.0, 0.0))
                    _av, _other = _planning_scoped_avail(
                        nd['pid'], _full_ovr, _t[0], _t[1],
                        _t[2], _t[3])
                    _v = max(0.0, float(targets.get(nd['pid'], 0)
                                        or 0) - _av)
            net_by_uid[nd['uid']] = _v
        trees = {}
        for nd in nodes:
            mult = net_by_uid.get(nd['uid'], 0.0)
            items = self._planning_sub_items(
                env_sudo, plan, nd['pid'], mult, nd['bom'], split,
                snap, last_buy, bom_tmpls, usd,
                (branch_map, share_map, use_notes),
                ancestors=set(nd['ancestors'] + (nd['pid'],)),
                overrides=overrides)
            trees[nd['uid']] = items
            for it in items:
                _cuid = nd['uid'] + '/' + str(it.get('product_id'))
                if _cuid in net_by_uid:
                    continue
                try:
                    _cnet = float(it.get('net') or 0.0)
                except (TypeError, ValueError):
                    _cnet = 0.0
                net_by_uid[_cuid] = _cnet
        return {'trees': trees, 'count': len(nodes), 'capped': capped}

    @api.model
    def search_tree(self, plan_id, query):
        """Search every BOM tree of the plan, return matches with parents.

        @param plan_id: plan ID.
        @param query: case-insensitive substring on code or name.
        @return: {'matches': [...], 'total': int}, capped at 100 hits.
        """
        env_sudo = _planning_env_sudo(self)
        plan = _planning_browse_plan(env_sudo, plan_id)
        if not plan.exists():
            raise UserError(self.env._('Plan not found.'))
        q = (query or '').strip().lower()
        if len(q) < 2:
            return {'matches': [], 'total': 0}
        try:
            targets = json.loads(plan.target_json or '{}')
        except ValueError:
            targets = {}
        try:
            targets = {int(k) for k, v in targets.items()
                       if float(v or 0) > 0}
        except (TypeError, ValueError):
            return {'matches': [], 'total': 0}
        kit_cfgs = _planning_find_kit_boms(env_sudo)
        group_title = {'base': 'Base', 'screws': 'Screws',
                       'outdoor': 'Outdoor', 'seat': 'Seat'}
        matches = []
        cap = 100
        prod_cache = {}
        bom_cache = {}
        _sea_ovr = _planning_price_overrides(env_sudo)
        _sea_co = _planning_last_buy_scope(env_sudo, _sea_ovr)
        _sea_rbom = {}

        def _info(pid):
            """Cached code/name for one product.

            @param pid: product id.
            @return: {'code', 'name'}.
            """
            hit = prod_cache.get(pid)
            if hit is None:
                try:
                    pr = env_sudo['product.product'].browse(int(pid))
                    hit = {'code': pr.default_code or '',
                           'name': pr.name or ''} \
                        if pr.exists() else {'code': '', 'name': ''}
                except Exception:
                    hit = {'code': '', 'name': ''}
                prod_cache[pid] = hit
            return hit

        def _kids_bom(pid):
            """BOM honoring the manual location, else legacy pick.

            @param pid: product id.
            @return: mrp.bom record (or False).
            """
            if pid in bom_cache:
                return bom_cache[pid]
            bom = False
            try:
                prod = env_sudo['product.product'].browse(int(pid))
                if prod.exists():
                    if _sea_co.get(prod.id):
                        bom = _planning_resolve_bom(
                            env_sudo, prod.id,
                            prod.product_tmpl_id.id,
                            overrides=_sea_ovr, cache=_sea_rbom)
                    if not bom:
                        bom = env_sudo['mrp.bom'].search(
                            [('active', '=', True),
                             ('product_tmpl_id', '=',
                              prod.product_tmpl_id.id),
                             ('product_id', '=', prod.id)], limit=1,
                            order='id')
                    if not bom:
                        bom = env_sudo['mrp.bom'].search(
                            [('active', '=', True),
                             ('product_tmpl_id', '=',
                              prod.product_tmpl_id.id)], limit=1,
                            order='id')
            except Exception:
                bom = False
            bom_cache[pid] = bom
            return bom

        def _hit(pid):
            """True when the query matches code or name.

            @param pid: product id.
            @return: bool.
            """
            info = _info(pid)
            return q in (info['code'] or '').lower() or \
                q in (info['name'] or '').lower()

        def _walk(pid, ancestors, depth, ctx):
            """Depth-first forest walk collecting hits.

            @param pid: current product id.
            @param ancestors: parent id list.
            @param depth: current depth.
            @param ctx: group/top context.
            @return: None (fills matches).
            """
            if len(matches) >= cap or depth > 10 or pid in ancestors:
                return
            bom = _kids_bom(pid)
            if not bom:
                return
            try:
                lines = bom.bom_line_ids
            except Exception:
                return
            for bl in lines:
                cpid = bl.product_id.id
                chain = ancestors + [pid]
                if _hit(cpid):
                    info = _info(cpid)
                    trail = []
                    for apid in chain + [cpid]:
                        ainfo = _info(apid)
                        trail.append({'code': ainfo['code'],
                                      'name': ainfo['name']})
                    matches.append({
                        'product_id': cpid,
                        'code': info['code'],
                        'name': info['name'],
                        'level': depth + 1,
                        'group_key': ctx['group_key'],
                        'group_title': ctx['group_title'],
                        'top_pid': ctx['top_pid'],
                        'top_code': ctx['top_code'],
                        'top_name': ctx['top_name'],
                        'path_ids': chain + [cpid],
                        'trail': trail,
                    })
                    if len(matches) >= cap:
                        return
                _walk(cpid, chain, depth + 1, ctx)
                if len(matches) >= cap:
                    return

        try:
            for kit in kit_cfgs:
                gkey = kit['key']
                gtitle = group_title.get(gkey, gkey)
                for bl in kit['bom'].bom_line_ids:
                    if len(matches) >= cap:
                        break
                    tpid = bl.product_id.id
                    if tpid not in targets:
                        continue
                    tinfo = _info(tpid)
                    if _hit(tpid):
                        matches.append({
                            'product_id': tpid,
                            'code': tinfo['code'],
                            'name': tinfo['name'],
                            'level': 0,
                            'group_key': gkey,
                            'group_title': gtitle,
                            'top_pid': tpid,
                            'top_code': tinfo['code'],
                            'top_name': tinfo['name'],
                            'path_ids': [tpid],
                            'trail': [{'code': tinfo['code'],
                                       'name': tinfo['name']}],
                        })
                        if len(matches) >= cap:
                            break
                    _walk(tpid, [], 0, {
                        'group_key': gkey, 'group_title': gtitle,
                        'top_pid': tpid, 'top_code': tinfo['code'],
                        'top_name': tinfo['name']})
                if len(matches) >= cap:
                    break
        except Exception as exc:
            _logger.warning('Planning search_tree failed for plan %s: %s',
                            plan_id, exc)
        return {'matches': matches, 'total': len(matches)}

    @api.model
    def _rfq_coverage_map(self, env_sudo, plan):
        """Remaining need per plan line after live RFQs/POs.

        PRODUCT-based across every live (non-cancelled) incoming
        document holding the product. The same product on several
        lines shares one pool, allocated in line-id order: the
        lowest line id consumes first. That order is stable and
        documented here, and the per-line source split below shows
        exactly which part came from where.

        Two sources feed the pool, kept separate per line:
        - 'plan': the plan's own linked POs (purchase_order_ids);
        - 'manual': any other same-product purchase line ordered on
          or after the plan was created (e.g. a hand-made PO for
          another purpose). Manual documents are tagged in the UI;
          their quantities are unchanged, only their attribution is
          now visible. Totals ('covered'/'remaining') are identical
          to the untagged computation.

        @param env_sudo: sudo environment.
        @param plan: planning plan record.
        @return: {line_id: {'covered', 'remaining', 'covered_plan',
            'covered_manual', 'covered_docs', 'manual_docs',
            'covered_total'}} in the plan line's UoM.
        """
        plan_entries = {}
        manual_entries = {}
        po_docs = {}
        linked_ids = set()

        def _add(_store, _pid, _qty, _uom, _poid, _poname):
            """Add one PO-line qty to one product pool.

            @param _store: plan_entries or manual_entries.
            @param _pid: product id.
            @param _qty: quantity.
            @param _uom: uom record.
            @param _poid: PO id.
            @param _poname: PO name.
            @return: None.
            """
            if not _pid or not _uom:
                return
            try:
                _q = float(_qty or 0.0)
            except (TypeError, ValueError):
                return
            if _q <= 0.0:
                return
            _store.setdefault(_pid, []).append([_q, _uom])
            if _poid:
                _pd = po_docs.setdefault(_pid, {'docs': [],
                                                'total': 0})
                if _poid not in [_d[0] for _d in _pd['docs']]:
                    _pd['docs'].append((_poid, _poname or '',
                                        _store is manual_entries))
                    _pd['total'] += 1

        for po in plan.purchase_order_ids:
            if po.state == 'cancel':
                continue
            linked_ids.add(po.id)
            for _pl in po.order_line:
                if _pl.display_type:
                    continue
                if not _pl.product_id:
                    continue
                # Cover with the remaining quantity: received goods are
                # already in stock, counting the ordered qty would
                # double-count them (matches explode incoming_info).
                _rem = max(
                    float(_pl.product_qty or 0.0)
                    - float(_pl.qty_received or 0.0),
                    0.0,
                )
                _add(plan_entries, _pl.product_id.id, _rem,
                     _pl.product_uom_id, po.id, po.name)
        # (comment preserved from port: manual POs found by date).
        # Scoped to the plan's products so the read stays small.
        _plan_pids = list({l.product_id.id for l in plan.line_ids
                           if l.product_id})
        if plan.create_date and _plan_pids:
            try:
                _rows = env_sudo['purchase.order.line'].search_read(
                    [('order_id.date_order', '>=', plan.create_date),
                     ('order_id.state', '!=', 'cancel'),
                     ('product_id', 'in', _plan_pids),
                     ('display_type', '=', False)],
                    ['product_id', 'product_qty', 'product_uom_id',
                     'order_id'])
            except Exception:
                _rows = []
            _uids = {_r['product_uom_id'][0] for _r in (_rows or [])
                     if _r.get('product_uom_id')}
            try:
                _uoms = {u.id: u for u in
                         env_sudo['uom.uom'].browse(list(_uids))}
            except Exception:
                _uoms = {}
            for _r in _rows or []:
                _pid = (_r.get('product_id') or [False])[0]
                _oid = (_r.get('order_id') or [False])[0]
                if not _pid or _oid in linked_ids:
                    continue
                _uom = None
                if _r.get('product_uom_id'):
                    _uom = _uoms.get(_r['product_uom_id'][0])
                _add(manual_entries, _pid, _r.get('product_qty'),
                     _uom, _oid,
                     (_r.get('order_id') or [False, ''])[1])
        res = {}
        by_product = {}
        for _line in plan.line_ids:
            by_product.setdefault(_line.product_id.id, []).append(
                _line)

        def _pool_total(_store, _pid, _pool_uom):
            """Pool sum in the pool UoM (conversion-proof)."""
            _pool = 0.0
            if _pool_uom:
                for _qty, _uom in _store.get(_pid, []):
                    try:
                        _pool += _uom._compute_quantity(
                            _qty, _pool_uom) if _uom else 0.0
                    except Exception:
                        continue
            return _pool

        for _pid, _lines in by_product.items():
            _lines = sorted(_lines, key=lambda l: l.id)
            _pool_uom = (_lines[0].uom_id
                         or _lines[0].product_id.uom_id)
            _plan_pool = _pool_total(plan_entries, _pid, _pool_uom)
            _manual_pool = _pool_total(manual_entries, _pid,
                                       _pool_uom)
            for _line in _lines:
                _order = float(_line.order_qty or 0.0)
                _take_plan = 0.0
                _take_manual = 0.0
                if _order > 1e-9 and _line.uom_id and _pool_uom:
                    try:
                        _avail_plan = _pool_uom._compute_quantity(
                            _plan_pool, _line.uom_id)
                        _avail_manual = _pool_uom._compute_quantity(
                            _manual_pool, _line.uom_id)
                    except Exception:
                        _avail_plan, _avail_manual = 0.0, 0.0
                    _take_plan = min(_order, max(_avail_plan, 0.0))
                    try:
                        _plan_pool -= _line.uom_id._compute_quantity(
                            _take_plan, _pool_uom)
                    except Exception:
                        _plan_pool = 0.0
                    _plan_pool = max(_plan_pool, 0.0)
                    _take_manual = min(_order - _take_plan,
                                       max(_avail_manual, 0.0))
                    try:
                        _manual_pool -= \
                            _line.uom_id._compute_quantity(
                                _take_manual, _pool_uom)
                    except Exception:
                        _manual_pool = 0.0
                    _manual_pool = max(_manual_pool, 0.0)
                _take_plan = max(_take_plan, 0.0)
                _take_manual = max(_take_manual, 0.0)
                _docs = [
                    {'id': _d[0], 'name': _d[1],
                     'manual': bool(_d[2])}
                    for _d in po_docs.get(_pid, {}).get('docs', [])[:5]]
                res[_line.id] = {
                    'covered': _take_plan + _take_manual,
                    'remaining': max(
                        _order - _take_plan - _take_manual, 0.0),
                    'covered_plan': _take_plan,
                    'covered_manual': _take_manual,
                    'covered_docs': _docs,
                    'manual_docs': [d['name'] for d in _docs
                                    if d['manual']],
                    'covered_total': po_docs.get(_pid, {}).get(
                        'total', 0),
                }
        return res

    @api.model
    def get_supplier_summary(self, plan_id):
        """Suppliers with PO-value estimate + production lines.

        Scope: EVERY line with order_qty > 0 and route buy/subcontract/
        unknown is listed, with or without a seller. Make lines stay in
        production scope.

        @param plan_id: plan ID.
        @return: dict with suppliers, totals, production, RFQ/MO lists.
        """
        env_sudo = _planning_env_sudo(self)
        plan = _planning_browse_plan(env_sudo, plan_id)
        if not plan.exists():
            raise UserError(self.env._('Plan not found.'))
        cov = self._rfq_coverage_map(env_sudo, plan)
        suppliers = {}
        unsourced = 0
        unpriced = 0
        unknown_total = 0.0
        unknown_count = 0
        fx_unverified = 0
        _fx_usd = env_sudo['res.currency'].search(
            [('name', '=', 'USD')], limit=1)
        _fx_usd_id = _fx_usd.id if _fx_usd else False
        _sup_ovr = _planning_price_overrides(env_sudo)
        for line in plan.line_ids.filtered(
                lambda l: (l.order_qty or 0) > 0
                and (l.route_type or 'unknown') in (
                    'buy', 'subcontract', 'unknown')):
            sid = line.seller_id.id if line.seller_id else 0
            _sov = _sup_ovr.get(line.product_id.id, {})
            _scorr = float(_sov.get('price') or 0.0)
            _oloc = _sov.get('location')
            if _oloc in _planning_override_company(env_sudo):
                cid = _planning_override_company(env_sudo)[_oloc]
            else:
                cid = line.last_company_id.id if line.last_company_id \
                    else plan.company_id.id
            key = (sid, cid)
            s = suppliers.setdefault(key, {
                'seller_id': sid,
                'seller_name': line.seller_id.display_name
                if line.seller_id else self.env._('No supplier'),
                'company_id': cid,
                'company': self._planning_company_code(env_sudo, cid),
                'line_count': 0, 'total_usd': 0.0,
                'rolled_total_usd': 0.0, 'unpriced_count': 0,
                'fx_unverified_count': 0,
                'route_types': set(), 'currency_names': set(),
                'lines': [],
            })
            s['line_count'] += 1
            _qty = float(line.order_qty or 0.0)
            _own = _planning_line_own_usd(line, _sup_ovr)
            _ptotal = _planning_po_cents(_own, _qty) / 100.0
            _rolled = float(line.rolled_usd or 0.0)
            _is_unk = (line.route_type or 'unknown') == 'unknown'
            _fx_bad = bool(_planning_fx_unverified(line, _fx_usd_id))
            _line_total = 0.0 if _is_unk else _ptotal
            if _is_unk:
                unknown_total += _ptotal
                unknown_count += 1
            else:
                s['total_usd'] += _ptotal
            s['rolled_total_usd'] += round(_rolled * _qty, 2)
            _no_price = _own <= 0
            if _no_price:
                s['unpriced_count'] += 1
                unpriced += 1
            if _fx_bad:
                s['fx_unverified_count'] += 1
                fx_unverified += 1
            if not sid:
                unsourced += 1
            s['route_types'].add(line.route_type or 'unknown')
            if line.last_currency_id:
                s['currency_names'].add(line.last_currency_id.name)
            if _scorr > 0:
                s['currency_names'].add('USD')
            s['lines'].append({
                'line_id': line.id,
                'product_id': line.product_id.id,
                'code': line.product_id.default_code or '',
                'name': line.product_id.name or '',
                'order_qty': line.order_qty,
                'covered_qty': (cov.get(line.id) or {}).get(
                    'covered', 0.0),
                'remaining_qty': (cov.get(line.id) or {}).get(
                    'remaining', _qty),
                'covered_plan_qty': (cov.get(line.id) or {}).get(
                    'covered_plan', 0.0),
                'covered_manual_qty': (cov.get(line.id) or {}).get(
                    'covered_manual', 0.0),
                'covered_docs': (cov.get(line.id) or {}).get(
                    'covered_docs', []),
                'manual_docs': (cov.get(line.id) or {}).get(
                    'manual_docs', []),
                'covered_total': (cov.get(line.id) or {}).get(
                    'covered_total', 0),
                'uom': _planning_uom_en(
                    line.uom_id.name if line.uom_id else ''),
                'route': line.route_type or 'unknown',
                'seller': line.seller_id.display_name
                if line.seller_id else '',
                'last_price': line.last_price,
                'last_currency': line.last_currency_id.name
                if line.last_currency_id else '',
                'last_usd': line.last_price_usd,
                'corrected_usd': _scorr,
                'effective_usd': _own,
                'last_date': self._planning_month_year(line.last_date),
                'rolled_usd': line.rolled_usd,
                'rolled_total_usd': round(_rolled * _qty, 2),
                'total_usd': _line_total,
                'no_seller': not bool(sid),
                'no_price': _no_price,
                'no_route': _is_unk,
                'fx_unverified': _fx_bad,
                'note': line.note or '',
                'supply_warn': self._planning_supply_warn(
                    line.incoming_info, line.open_mo_info,
                    line.net_qty),
            })
        po_by_seller = {}
        for po in plan.purchase_order_ids:
            if po.state == 'cancel':
                continue
            po_by_seller.setdefault(
                (po.partner_id.id, po.company_id.id), []).append({
                    'id': po.id, 'name': po.name, 'state': po.state,
                    'amount_total': po.amount_total,
                    'currency': po.currency_id.name
                    if po.currency_id else '',
                })
        sup_list = []
        for (sid, cid), s in sorted(
                suppliers.items(),
                key=lambda kv: ((kv[1]['seller_name'] or '').lower(),
                                kv[1]['company'] or '')):
            rfqs = po_by_seller.get((sid, cid), [])
            sup_list.append({
                'seller_id': sid,
                'seller_name': s['seller_name'],
                'company_id': cid,
                'company': s['company'],
                'rfq_label': '%s RFQ' % (
                    'TR' if s['company'] == 'TR' else 'US') if sid else '',
                'line_count': s['line_count'],
                'open_line_count': sum(
                    1 for r in s['lines']
                    if (r['remaining_qty'] or 0.0) > 1e-9),
                'covered_line_count': sum(
                    1 for r in s['lines']
                    if (r['remaining_qty'] or 0.0) <= 1e-9),
                'total_usd': round(s['total_usd'], 2),
                'rolled_total_usd': round(s['rolled_total_usd'], 2),
                'unpriced_count': s['unpriced_count'],
                'fx_unverified_count': s['fx_unverified_count'],
                'routes': sorted(s['route_types']),
                'currencies': sorted(s['currency_names']),
                'lines': sorted(
                    s['lines'],
                    key=lambda r: ((r['code'] or ''),
                                   (r['name'] or ''))),
                'rfqs': rfqs,
                'has_draft_rfq': any(
                    r['state'] == 'draft' for r in rfqs),
            })
        make_lines = plan.line_ids.filtered(
            lambda l: l.route_type == 'make'
            and (l.order_qty or 0) > 0)
        tmpl_ok = set()
        if make_lines:
            tmpl_of = {}
            for pr in env_sudo['product.product'].browse(
                    make_lines.mapped('product_id').ids).read(
                    ['product_tmpl_id']):
                tmpl_of[pr['id']] = pr['product_tmpl_id'][0]
            for b in env_sudo['mrp.bom'].search(
                    [('active', '=', True),
                     ('product_tmpl_id', 'in', list(set(
                        tmpl_of.values()))),
                     ('type', '=', 'normal')]):
                tmpl_ok.add(b.product_tmpl_id.id)
            prod_tmpl = tmpl_of
        else:
            prod_tmpl = {}
        production = []
        for line in plan.line_ids.filtered(
                lambda l: l.route_type in ('make', 'subcontract')
                and (l.order_qty or 0) > 0):
            mo = False
            if line.mo_id:
                mo = {'id': line.mo_id.id, 'name': line.mo_id.name,
                      'state': line.mo_id.state}
            po = False
            if getattr(line, 'purchase_order_id', False) and \
                    line.purchase_order_id.state != 'cancel':
                _po = line.purchase_order_id
                po = {'id': _po.id, 'name': _po.name,
                      'state': _po.state}
            production.append({
                'line_id': line.id,
                'code': line.product_id.default_code or '',
                'name': line.product_id.name or '',
                'route': line.route_type,
                'order_qty': line.order_qty,
                'uom': _planning_uom_en(
                    line.uom_id.name if line.uom_id else ''),
                'seller': line.seller_id.display_name
                if line.seller_id else '',
                'mo': mo,
                'mo_creatable': line.route_type == 'make' and not mo
                and prod_tmpl.get(line.product_id.id) in tmpl_ok,
                'po': po,
            })
        production.sort(key=lambda r: (r['route'] or '',
                                       r['code'] or '',
                                       r['name'] or ''))
        grand = sum(s['total_usd'] for s in sup_list)
        grand_rolled = sum(s['rolled_total_usd'] for s in sup_list)
        return {
            'plan_id': plan.id,
            'plan_name': plan.name,
            'state': plan.state,
            'release_state': getattr(plan, 'release_state', 'draft'),
            'released_rev': getattr(plan, 'released_rev', 0) or 0,
            'needs_revision': bool(
                getattr(plan, 'needs_revision', False)),
            'can_create_docs': _planning_can_create_docs(self),
            'suppliers': sup_list,
            'supplier_count': len({s['seller_id']
                                   for s in sup_list if s['seller_id']}),
            'grand_total_usd': round(grand, 2),
            'grand_rolled_usd': round(grand_rolled, 2),
            'unsourced_count': unsourced,
            'unpriced_count': unpriced,
            'fx_unverified_count': fx_unverified,
            'unknown_total_usd': round(unknown_total, 2),
            'unknown_count': unknown_count,
            'production': production,
            'rfq_count': len([po for po in plan.purchase_order_ids
                              if po.state != 'cancel']),
            'mo_count': len(plan.mo_ids),
            'mos': [{
                'id': m.id, 'name': m.name, 'state': m.state,
                'product': m.product_id.display_name,
            } for m in plan.mo_ids],
        }

    @api.model
    def action_create_mos(self, plan_id, line_ids=None):
        """Create draft MOs for make lines (idempotent).

        Lines already linked to an MO are skipped; lines without a
        normal-type BOM are reported, never forced.

        @param plan_id: plan ID.
        @param line_ids: optional line IDs (None = all make lines).
        @return: dict with created/relinked/skipped + fresh summary.
        """
        if not _planning_can_create_docs(self):
            raise AccessError(self.env._(
                'Only administrators can create manufacturing orders.'))
        env_sudo = _planning_env_sudo(self)
        plan = _planning_browse_plan(env_sudo, plan_id)
        if not plan.exists():
            raise UserError(self.env._('Plan not found.'))
        if getattr(plan, 'release_state', 'draft') in (
                'released', 'closed'):
            raise UserError(self.env._(
                'Plan is released and locked. Open it for revision '
                'first, then create manufacturing orders.'))
        lines = plan.line_ids.filtered(
            lambda l: l.route_type == 'make'
            and (l.order_qty or 0) > 0)
        if line_ids:
            want = set()
            for _i in line_ids:
                try:
                    want.add(int(_i))
                except (TypeError, ValueError):
                    continue
            lines = lines.filtered(lambda l: l.id in want)
        if not lines:
            raise UserError(self.env._('No make lines to manufacture.'))
        picking = env_sudo['stock.picking.type'].search([
            ('code', '=', 'mrp_operation'),
            ('company_id', '=', plan.company_id.id),
        ], limit=1, order='id')
        if not picking:
            raise UserError(self.env._(
                'No manufacturing operation type found for the plan '
                'company.'))
        # NOTE (19): procurement.group modeli 19'da YOK (canli
        # fields_get ile dogrulandi). MO'lar plana 'origin' ile baglanir;
        # grup aramasi/olusturmasi kaldirildi.
        src = picking.default_location_src_id
        if not src:
            src = env_sudo['stock.location'].search([
                ('usage', '=', 'internal'),
                ('company_id', '=', plan.company_id.id),
            ], limit=1, order='id')
        dst = picking.default_location_dest_id
        if not dst:
            dst = env_sudo['stock.location'].search([
                ('usage', '=', 'production'),
                ('company_id', '=', plan.company_id.id),
            ], limit=1, order='id')
        if not src or not dst:
            raise UserError(self.env._(
                'Manufacturing source/destination locations not found.'))
        bom_cache = {}

        def _normal_bom(pid):
            """Active normal-type BOM, variant first.

            @param pid: product id.
            @return: mrp.bom record (or False).
            """
            prod = env_sudo['product.product'].browse(pid)
            if not prod.exists():
                return False
            tid = prod.product_tmpl_id.id
            if tid not in bom_cache:
                b = env_sudo['mrp.bom'].search([
                    ('active', '=', True),
                    ('product_tmpl_id', '=', tid),
                    ('product_id', '=', pid),
                    ('type', '=', 'normal'),
                ], limit=1, order='id')
                if not b:
                    b = env_sudo['mrp.bom'].search([
                        ('active', '=', True),
                        ('product_tmpl_id', '=', tid),
                        ('type', '=', 'normal'),
                    ], limit=1, order='id')
                bom_cache[tid] = b
            return bom_cache[tid]

        created, skipped, relinked = [], [], []
        for line in lines:
            if line.mo_id:
                skipped.append({
                    'line_id': line.id,
                    'code': line.product_id.default_code or '',
                    'reason': self.env._('MO already linked: %s')
                    % line.mo_id.name,
                })
                continue
            # NOTE: relink is narrowed to the plan's own MOs
            # (plan.mo_ids). A foreign/manual MO with a coincidental
            # matching origin must never be picked up, and a done MO
            # is never a candidate. The revive cycle (unrelease ->
            # rebuild clears the line link -> release) re-binds the
            # plan's own old MO through mo_ids. No date filter: plan
            # membership is the identity, an older plan MO stays
            # valid for revive.
            existing_mo = False
            if plan.mo_ids:
                existing_mo = env_sudo['mrp.production'].search([
                    ('id', 'in', plan.mo_ids.ids),
                    ('product_id', '=', line.product_id.id),
                    ('company_id', '=', plan.company_id.id),
                    ('picking_type_id', '=', picking.id),
                    ('state', 'not in', ('cancel', 'done')),
                ], order='id desc', limit=1)
            if existing_mo:
                _covers, _uom_broken = _mo_covers_line(
                    existing_mo, line)
                if _uom_broken:
                    skipped.append({
                        'line_id': line.id,
                        'code': line.product_id.default_code or '',
                        'reason': self.env._('UoM could not be resolved, '
                                    'check manually.'),
                    })
                    continue
                if _covers:
                    try:
                        line.write({'mo_id': existing_mo.id})
                    except Exception as exc:
                        _logger.warning(
                            'Planning MO: relink write failed for line %s '
                            '(MO %s): %s', line.id, existing_mo.name, exc)
                        skipped.append({
                            'line_id': line.id,
                            'code': line.product_id.default_code or '',
                            'reason': self.env._('MO found but could not be linked.'),
                        })
                        continue
                    relinked.append({
                        'id': existing_mo.id, 'name': existing_mo.name,
                        'product': line.product_id.display_name,
                        'qty': float(line.order_qty),
                        'mo_qty': float(existing_mo.product_qty),
                    })
                    continue
            bom = _normal_bom(line.product_id.id)
            if not bom:
                skipped.append({
                    'line_id': line.id,
                    'code': line.product_id.default_code or '',
                    'reason': self.env._('No normal-type BOM found.'),
                })
                continue
            mo = False
            try:
                mo = env_sudo['mrp.production'].create({
                    'product_id': line.product_id.id,
                    'product_qty': float(line.order_qty),
                    'product_uom_id': line.uom_id.id
                    if line.uom_id else line.product_id.uom_id.id,
                    'bom_id': bom.id,
                    'picking_type_id': picking.id,
                    'location_src_id': src.id,
                    'location_dest_id': dst.id,
                    'company_id': plan.company_id.id,
                    'date_start': fields.Datetime.now(),
                    'origin': plan.name,
                })
                # NOTE (19): raw/finished moves + workorders are
                # COMPUTED (_compute_move_raw_ids /
                # _compute_move_finished_ids / _compute_workorder_ids);
                # the 15-era _onchange_* calls no longer exist.
            except Exception as exc:
                _logger.exception(
                    'Planning MO creation failed for line %s (%s).',
                    line.id, line.product_id.default_code)
                if mo:
                    try:
                        mo.unlink()
                    except Exception as _ex:
                        _logger.warning(
                            'Planning MO cleanup failed for line %s: %s',
                            line.id, _ex)
                skipped.append({
                    'line_id': line.id,
                    'code': line.product_id.default_code or '',
                    'reason': self.env._('Could not create the manufacturing '
                                'order; see server log.'),
                })
                continue
            try:
                line.write({'mo_id': mo.id})
            except Exception as exc:
                _logger.warning(
                    'Planning MO: link write failed for line %s (MO '
                    '%s): %s', line.id, mo.name, exc)
                skipped.append({
                    'line_id': line.id,
                    'code': line.product_id.default_code or '',
                    'reason': self.env._('MO created but could not be linked.'),
                })
                continue
            created.append({
                'id': mo.id, 'name': mo.name,
                'product': line.product_id.display_name,
                'qty': float(line.order_qty),
            })
        if created or relinked:
            try:
                plan.write({'mo_ids': [(4, c['id']) for c in
                                        created + relinked]})
            except Exception as exc:
                _logger.warning(
                    'Planning MO: plan link write failed for plan %s: '
                    '%s', plan.name, exc)
        return {
            'created': created,
            'relinked': relinked,
            'skipped': skipped,
            'supplier_summary': self.get_supplier_summary(plan.id),
        }
