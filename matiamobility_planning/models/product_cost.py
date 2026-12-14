# -*- coding: utf-8 -*-
"""Product cost dashboard (admin-only, read + price overrides) (19).

Kaynak: matia (Odoo 15) ``matia.product.cost``. Global, plan-independent
cost page: explodes the same 4 kit BOMs, rolls bottom-up USD costs live
(corrected overrides win, otherwise the latest real purchase), and hosts
the global Prices list. Creates NO records.

19 degisiklikleri: helper/model adlari ``_planning_*`` /
``matiamobility.planning.*``, sirket cozumu dinamik (hardcoded TR=1
YOK), ``ir.property`` + kur orani okumalari fail-safe sarmalandi
(19'da alan adlari ``fields_get`` ile dogrulanacak), staging rev
isareti tasinmadi.
"""
import calendar
import logging
import math

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError

from .procurement_helpers import (
    _PLANNING_MAX_LEVEL,
    _planning_can_create_docs,
    _planning_company_ids,
    _planning_env_sudo,
    _planning_find_kit_boms,
    _planning_fx_rate,
    _planning_kit_tmpl_ids,
    _planning_last_buy_scope,
    _planning_location_routes,
    _planning_norm_bom_qty,
    _planning_price_overrides,
    _planning_product_routes,
    _planning_resolve_bom,
    _planning_search_kit_forest,
    _planning_stock_per_po_factor,
    _planning_uom_en,
)


_logger = logging.getLogger(__name__)


# Display order + titles mirror the Capacity page groups.
_MPC_GROUPS = [
    {'key': 'base', 'title': 'Base Parts'},
    {'key': 'outdoor', 'title': 'Outdoor Parts'},
    {'key': 'seat', 'title': 'Seat Parts'},
    {'key': 'screws', 'title': 'Screws'},
]

_MPC_ROUTE_LABELS = {
    'buy': 'Buy',
    'subcontract': 'Subcontract',
    'make': 'Manufacture',
    'kit': 'Kit',
}


def _mpc_month_year(date_val):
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


class MatiamobilityPlanningCost(models.AbstractModel):
    """Product cost dashboard (stateless)."""

    _name = 'matiamobility.planning.cost'
    _description = 'Matia Product Cost Dashboard (stateless, 19)'

    @api.model
    def _mpc_explode(self, env_sudo):
        """Explode the 4 kit BOMs into edges + bulk product info.

        @param env_sudo: sudo environment.
        @return: (kits, tops, children, prod_info) where tops is
            {group_key: [{'pid', 'qty', 'uom'}]} (quantities already
            converted to the product stock UoM), children is
            {pid: {child_pid: qty}}, prod_info is the bulk read dict.
        @raise UserError: when no kit BOM is found.
        """
        kits = _planning_find_kit_boms(env_sudo)
        if not kits:
            raise UserError(self.env._('No kit BOM found.'))
        Product = env_sudo['product.product']
        Bom = env_sudo['mrp.bom']
        tops = {}
        for kit in kits:
            entries = []
            for bl in kit['bom'].bom_line_ids:
                prod = bl.product_id
                raw0 = float(bl.product_qty or 0.0)
                qty = _planning_norm_bom_qty(bl) if raw0 else 0.0
                entries.append({
                    'pid': prod.id,
                    'qty': qty,
                    'uom': _planning_uom_en(
                        bl.product_uom_id.name
                        if bl.product_uom_id else ''),
                })
            tops[kit['key']] = entries
        children = {}
        bom_cache = {}
        _mpc_ovr = _planning_price_overrides(env_sudo)
        _mpc_co = _planning_last_buy_scope(env_sudo, _mpc_ovr)
        _mpc_rbom = {}
        seen = set()
        stack = []
        for entries in tops.values():
            for entry in entries:
                stack.append((entry['pid'], 0, ()))
        iter_guard = 0
        while stack:
            iter_guard += 1
            if iter_guard > 60000:
                raise UserError(
                    self.env._('Tree too deep/wide, explosion limited.'))
            pid, level, path = stack.pop()
            if pid in path or level > _PLANNING_MAX_LEVEL:
                continue
            if pid in seen:
                continue
            seen.add(pid)
            prod = Product.browse(pid)
            if not prod.exists():
                continue
            tmpl_id = prod.product_tmpl_id.id
            if tmpl_id not in bom_cache:
                bom = Bom.search([('active', '=', True),
                                  ('product_id', '=', pid)],
                                 limit=1, order='id')
                if not bom:
                    bom = Bom.search(
                        [('active', '=', True),
                         ('product_tmpl_id', '=', tmpl_id)],
                        limit=1, order='id')
                bom_cache[tmpl_id] = bom
            bom = bom_cache[tmpl_id]
            _mco = _mpc_co.get(pid)
            if _mco and (not bom or
                         (bom.company_id.id or 0) != _mco):
                _mb = _planning_resolve_bom(
                    env_sudo, pid, tmpl_id, overrides=_mpc_ovr,
                    cache=_mpc_rbom)
                if _mb:
                    bom = _mb
            if bom and bom.bom_line_ids:
                edges = children.setdefault(pid, {})
                for bl in bom.bom_line_ids:
                    cprod = bl.product_id
                    craw0 = float(bl.product_qty or 0.0)
                    qty = _planning_norm_bom_qty(bl) if craw0 else 0.0
                    edges[cprod.id] = edges.get(cprod.id, 0.0) + qty
                    stack.append(
                        (cprod.id, level + 1, path + (pid,)))
        pids = sorted(set(seen) | {
            e['pid'] for entries in tops.values() for e in entries})
        prod_info = {}
        for pr in Product.browse(pids).read(
                ['default_code', 'name', 'product_tmpl_id',
                 'uom_id']):
            prod_info[pr['id']] = pr
        return kits, tops, children, prod_info

    @api.model
    def _mpc_price_map(self, env_sudo, pids):
        """Live USD price data per product (no plan involved).

        Corrected overrides win; otherwise the latest real purchase
        converted to USD at its historical rate; make/kit products
        have no own price (0.0). Prices are per stock UoM.

        @param env_sudo: sudo environment.
        @param pids: product.product IDs.
        @return: (price_map, routes) tuple.
        """
        Mpp = env_sudo['matiamobility.planning.plan']
        overrides = _planning_price_overrides(env_sudo, list(pids or []))
        last_buy = Mpp._planning_last_buys(
            env_sudo, list(pids or []),
            _planning_last_buy_scope(env_sudo, overrides))
        usd = env_sudo['res.currency'].search(
            [('name', '=', 'USD')], limit=1)
        company = env_sudo.company
        if not company or not company.exists():
            company = env_sudo['res.company'].search(
                [], limit=1, order='id')
        # FX must be evaluated in the books of the company that owns
        # the amount (its rates live there). env_sudo.company follows
        # allowed_company_ids order and may be a company without any
        # rates (then Odoo silently falls back to 1.0 and every
        # foreign price is taken at face value). The TR company owns
        # the TCMB rates, so it is the fallback when the buy's own
        # company is unknown.
        _tr_only = _planning_company_ids(env_sudo)[0]
        fx_fallback = env_sudo['res.company'].browse(_tr_only) \
            if _tr_only else company
        if not fx_fallback.exists():
            fx_fallback = company
        routes = _planning_product_routes(env_sudo, list(pids or []))
        Product = env_sudo['product.product']
        stock_uoms = {}
        for pr in Product.browse(
                [p for p in (pids or []) if p]).read(['uom_id']):
            _u = pr.get('uom_id')
            stock_uoms[pr['id']] = _u[0] if _u else False
        _uom_cache = {}
        _fx_cache = {}
        price_map = {}
        for pid in (pids or []):
            route = routes.get(pid, 'unknown')
            lb = last_buy.get(pid, {})
            price = float(lb.get('price_unit') or 0.0)
            cur = lb.get('currency_id')
            cur_id = cur[0] if cur else False
            cur_name = cur[1] if cur else ''
            pou = lb.get('product_uom')
            pou_id = pou[0] if pou else False
            pou_name = pou[1] if pou else ''
            buy_dt = lb.get('buy_dt')
            if not buy_dt and lb.get('date_planned'):
                dp = lb['date_planned']
                buy_dt = fields.Datetime.from_string(dp) \
                    if isinstance(dp, str) else dp
            buy_date = buy_dt.date() if buy_dt \
                else fields.Date.today()
            last_usd = 0.0
            if lb and price and cur_id:
                if not usd or not usd.exists():
                    raise UserError(self.env._(
                        'USD currency not found. Create/activate the USD '
                        'currency before opening the Cost page.'))
                if cur_id != usd.id:
                    _buy_co_id = lb.get('company_id') or False
                    _fx_company = env_sudo['res.company'].browse(
                        _buy_co_id) if _buy_co_id else fx_fallback
                    if not _fx_company.exists():
                        _fx_company = fx_fallback
                    last_usd = 0.0
                    _rate = _planning_fx_rate(
                        env_sudo, cur_id, usd.id, _fx_company, buy_date,
                        _fx_cache)
                    if _rate is not False:
                        last_usd = price * _rate
                else:
                    last_usd = price
            stock_uid = stock_uoms.get(pid)
            factor = 1.0
            try:
                if stock_uid and pou_id and stock_uid != pou_id:
                    if stock_uid not in _uom_cache:
                        _uom_cache[stock_uid] = env_sudo[
                            'uom.uom'].browse(stock_uid)
                    if pou_id not in _uom_cache:
                        _uom_cache[pou_id] = env_sudo[
                            'uom.uom'].browse(pou_id)
                    stock = _uom_cache[stock_uid]
                    pou_rec = _uom_cache[pou_id]
                    if stock.exists() and pou_rec.exists():
                        factor = stock._compute_quantity(
                            1.0, pou_rec, round=False) or 1.0
            except Exception:
                factor = 1.0
            last_usd_stock = last_usd * factor
            ovr = overrides.get(pid, {})
            corr = float(ovr.get('price') or 0.0)
            own = 0.0
            if route not in ('make', 'kit'):
                own = corr if corr > 0 else last_usd_stock
            _pp = lb.get('partner_id')
            price_map[pid] = {
                'own_usd': own,
                'last_price': price,
                'last_currency': cur_name,
                'last_usd': last_usd_stock,
                'last_date': _mpc_month_year(buy_date)
                if lb else '',
                'seller': _pp[1] if _pp else '',
                'last_uom': _planning_uom_en(pou_name),
                'price_factor': _planning_stock_per_po_factor(
                    env_sudo, stock_uid, pou_id or stock_uid),
                'corrected': corr,
                'location': ovr.get('location') or '',
                'effective_usd': own,
            }
        try:
            kits = _planning_find_kit_boms(env_sudo)
            kit_tmpls = _planning_kit_tmpl_ids(
                env_sudo,
                [k['bom'].product_tmpl_id.id for k in kits
                 if k['bom'].product_tmpl_id])
            tmpl_of = {}
            for pr in env_sudo['product.product'].browse(
                    [p for p in (pids or []) if p]).read(
                    ['product_tmpl_id']):
                _pt = pr.get('product_tmpl_id')
                tmpl_of[pr['id']] = _pt[0] if _pt else False
            for pid in (pids or []):
                if tmpl_of.get(pid) in kit_tmpls:
                    routes[pid] = 'kit'
                    if pid in price_map:
                        price_map[pid]['own_usd'] = 0.0
                        price_map[pid]['effective_usd'] = 0.0
        except Exception:
            pass
        return price_map, routes

    @api.model
    def _mpc_std_usd_map(self, env_sudo, pids):
        """Company-aware standard-price fallback in USD, per stock UoM.

        TR side: TR-company standard_price (TRY), converted to USD
        with the TR-company USD rate of the estimated last-change day
        (from stock valuation layers). US side: US-company
        standard_price row (already USD). 19 NOTU: ``ir.property``
        modeli YOK -> sirket bazli deger ``allowed_company_ids``
        context'i ile urunden okunur (canli dogrulandi); kur
        okumalari fail-safe sarmalidir, okunamazsa sifir doner.

        @param env_sudo: sudo environment.
        @param pids: product.product IDs.
        @return: {pid: {'std_tr_usd', 'std_tr_date', 'std_tr_latest',
            'std_us_usd', 'std_us_date'}}.
        """
        out = {}
        pids = [p for p in (pids or []) if p]
        if not pids:
            return out
        tr_id, us_id = _planning_company_ids(env_sudo)
        stds_tr, stds_us = {}, {}
        # 19 NOTU: ir.property MODELI YOK (canli fields_get). Sirket
        # bazli standard_price, allowed_company_ids context'i ile
        # dogrudan urun uzerinden okunur (canli dogrulandi).
        try:
            Product = env_sudo['product.product']
            for _cid, _bucket in ((tr_id, stds_tr),
                                  (us_id, stds_us)):
                if not _cid:
                    continue
                try:
                    _rows = Product.with_context(
                        allowed_company_ids=[_cid]).browse(
                        pids).read(['standard_price'])
                except Exception:
                    _rows = []
                for _pr in _rows:
                    try:
                        _val = float(_pr.get('standard_price') or 0.0)
                    except (TypeError, ValueError):
                        continue
                    if _val > 0:
                        _bucket[_pr['id']] = _val
        except Exception as exc:
            _logger.warning(
                'MPC standard_price property read failed: %s; '
                'standard fallback disabled.', exc)
            return {pid: {'std_tr_usd': 0.0, 'std_tr_date': '',
                          'std_tr_latest': False, 'std_us_usd': 0.0,
                          'std_us_date': ''} for pid in pids}
        live = {pid: std for pid, std in stds_tr.items()
                if std > 0}
        live_us = {pid for pid, std in stds_us.items()
                   if std > 0}
        layered = list(set(live) | live_us)
        layers = []
        if layered:
            try:
                layers = env_sudo['stock.valuation.layer'].search_read(
                    [('product_id', 'in', layered),
                     ('quantity', '>', 0)],
                    ['product_id', 'unit_cost', 'create_date',
                     'company_id'],
                    order='product_id, create_date desc, id desc')
            except Exception as exc:
                _logger.warning(
                    'MPC valuation layer read failed: %s.', exc)
                layers = []
        tr_match = {}
        us_latest = {}
        for lay in layers:
            _lp = lay.get('product_id')
            pid = _lp[0] if _lp else False
            if not pid or (pid not in live
                           and pid not in live_us):
                continue
            _lc = lay.get('company_id')
            comp = _lc[0] if _lc else False
            try:
                cost = float(lay.get('unit_cost') or 0.0)
            except (TypeError, ValueError):
                continue
            _cd = lay.get('create_date')
            dt = fields.Datetime.from_string(_cd) \
                if isinstance(_cd, str) else _cd
            if not dt:
                continue
            if us_id and comp == us_id and pid not in us_latest:
                us_latest[pid] = (cost, dt.date())
            elif tr_id and comp == tr_id and \
                    pid in live and pid not in tr_match:
                std = live[pid]
                if abs(cost - std) <= max(0.005, 1e-4 * abs(std)):
                    tr_match[pid] = dt.date()
        usd = env_sudo['res.currency'].search(
            [('name', '=', 'USD')], limit=1)
        rate_points = []
        if usd and tr_id:
            try:
                for rr in env_sudo['res.currency.rate'].search_read(
                        [('currency_id', '=', usd.id),
                         ('company_id', '=', tr_id)],
                        ['name', 'rate'], order='name desc'):
                    try:
                        _nm = rr.get('name')
                        rd = fields.Date.from_string(_nm) \
                            if isinstance(_nm, str) else _nm
                        rate_points.append(
                            (rd, float(rr.get('rate') or 0.0)))
                    except (TypeError, ValueError):
                        continue
            except Exception as exc:
                _logger.warning(
                    'MPC currency rate read failed: %s.', exc)
        rate_points.sort(key=lambda t: t[0], reverse=True)
        for pid in pids:
            std = stds_tr.get(pid, 0.0)
            tr_usd, tr_date, tr_latest = 0.0, '', False
            if std > 0 and rate_points:
                tgt = tr_match.get(pid)
                rate, rdate, tr_latest = rate_points[0][1], \
                    rate_points[0][0], True
                if tgt:
                    for (rd, rt) in rate_points:
                        if rd <= tgt:
                            rate, rdate, tr_latest = rt, rd, False
                            break
                tr_usd = std * rate
                tr_date = _mpc_month_year(rdate)
            us_usd, us_date = 0.0, ''
            if stds_us.get(pid, 0.0) > 0:
                us_usd = stds_us[pid]
                if pid in us_latest:
                    us_date = _mpc_month_year(
                        us_latest[pid][1])
            out[pid] = {'std_tr_usd': tr_usd, 'std_tr_date': tr_date,
                        'std_tr_latest': tr_latest,
                        'std_us_usd': us_usd, 'std_us_date': us_date}
        return out

    @api.model
    def _mpc_unit_map(self, children, price_map):
        """Memoized bottom-up rolled unit USD per product.

        @param children: {pid: {child_pid: qty}} edges.
        @param price_map: {pid: {'own_usd': float}}.
        @return: {pid: unit_usd}.
        """
        memo = {}

        def unit(pid, path=()):
            """Rolled unit for one product (cycle-guarded).

            @param pid: product id.
            @param path: ancestor tuple.
            @return: float.
            """
            if pid in memo:
                return memo[pid]
            if pid in path:
                return 0.0
            total = float(price_map.get(pid, {}).get(
                'own_usd') or 0.0)
            for cpid, qty in (children.get(pid) or {}).items():
                total += unit(cpid, path + (pid,)) * float(qty or 0.0)
            memo[pid] = total
            return total

        for pid in (children.keys() | price_map.keys()):
            unit(pid)
        return memo

    @api.model
    def get_cost_tree(self):
        """1-device set cost per group + combo totals (live compute).

        @return: {'groups': [...], 'combos': {...}, 'count': int}.
        """
        env_sudo = _planning_env_sudo(self)
        kits, tops, children, prod_info = self._mpc_explode(env_sudo)
        all_pids = sorted(set(children.keys()) |
                          {c for edges in children.values()
                           for c in edges} |
                          {e['pid'] for entries in tops.values()
                           for e in entries})
        price_map, _routes = self._mpc_price_map(env_sudo, all_pids)
        unit_map = self._mpc_unit_map(children, price_map)
        kit_names = {}
        for kit in kits:
            try:
                kit_names[kit['key']] = kit['bom'].display_name or ''
            except Exception:
                kit_names[kit['key']] = ''
        group_labels = {'base': self.env._('Base'), 'outdoor': self.env._('Outdoor'),
                        'seat': self.env._('Seat'), 'screws': self.env._('Screws')}
        groups = []
        totals = {}
        count = 0
        for cfg in _MPC_GROUPS:
            items = []
            set_total = 0.0
            for entry in tops.get(cfg['key'], []):
                pid = entry['pid']
                info = prod_info.get(pid, {})
                unit_usd = unit_map.get(pid, 0.0)
                ext_usd = unit_usd * float(entry['qty'] or 0.0)
                set_total += ext_usd
                count += 1
                items.append({
                    'product_id': pid,
                    'code': info.get('default_code') or '',
                    'name': info.get('name') or '',
                    'usage': float(entry['qty'] or 0.0),
                    'uom': entry.get('uom') or '',
                    'has_bom': bool(children.get(pid)),
                    'unit_usd': round(unit_usd, 4),
                    'ext_usd': round(ext_usd, 2),
                })
            items.sort(key=lambda r: (r['code'] or '', r['name'] or ''))
            set_total = round(set_total, 2)
            totals[cfg['key']] = set_total
            kit_name = kit_names.get(cfg['key']) or self.env._(cfg['title'])
            groups.append({
                'key': cfg['key'],
                'title': '%s (%s)' % (
                    kit_name, group_labels.get(cfg['key'], '')),
                'label': '%s Parts' % group_labels.get(
                    cfg['key'], ''),
                'items': items,
                'set_total': set_total,
            })
        base = totals.get('base', 0.0) + totals.get('screws', 0.0)
        outdoor = totals.get('outdoor', 0.0)
        seat = totals.get('seat', 0.0)
        return {
            'groups': groups,
            'combos': {
                'base': round(base, 2),
                'full': round(base + outdoor + seat, 2),
                'base_outdoor': round(base + outdoor, 2),
                'base_seat': round(base + seat, 2),
            },
            'count': count,
        }

    @api.model
    def get_sub_bom_cost(self, product_id=False, chain_qty=1.0,
                         path=False):
        """Children of one product's BOM with rolled costs.

        @param product_id: product.product ID to explode.
        @param chain_qty: accumulated parent quantity (per 1 device set).
        @param path: ancestor product IDs (cycle guard).
        @return: {'items': [...], 'count': int}.
        """
        env_sudo = _planning_env_sudo(self)
        try:
            pid = int(product_id)
        except (TypeError, ValueError):
            raise UserError(self.env._('Invalid product.'))
        try:
            chain = float(chain_qty or 1.0)
        except (TypeError, ValueError):
            chain = 1.0
        if path is None:
            path = []
        elif not isinstance(path, (list, tuple)):
            raise UserError(self.env._('Invalid path.'))
        clean_path = []
        for _p in path:
            try:
                _i = int(_p)
            except (TypeError, ValueError):
                continue
            if _i:
                clean_path.append(_i)
        path = clean_path
        _kits, tops, children, prod_info = self._mpc_explode(env_sudo)
        # Price only the requested subtree (not the whole forest):
        # unit costs below pid depend only on its descendants.
        sub_pids = {pid}
        _stack = [pid]
        while _stack:
            _cur = _stack.pop()
            for _ch in (children.get(_cur) or {}):
                if _ch not in sub_pids:
                    sub_pids.add(_ch)
                    _stack.append(_ch)
        price_map, _routes = self._mpc_price_map(
            env_sudo, sorted(sub_pids))
        unit_map = self._mpc_unit_map(children, price_map)
        uom_names = {}
        for pr in env_sudo['product.product'].browse(
                list((children.get(pid) or {}).keys())).read(
                ['uom_id']):
            _uu = pr.get('uom_id')
            uom_names[pr['id']] = _uu[1] if _uu else ''
        items = []
        for cpid, qty in (children.get(pid) or {}).items():
            info = prod_info.get(cpid, {})
            if not info:
                pr = env_sudo['product.product'].browse(cpid)
                if pr.exists():
                    info = {'default_code': pr.default_code or '',
                            'name': pr.name or ''}
            scaled = float(qty or 0.0) * chain
            unit_usd = 0.0 if cpid in path else unit_map.get(cpid, 0.0)
            items.append({
                'product_id': cpid,
                'code': info.get('default_code') or '',
                'name': info.get('name') or '',
                'usage_per_parent': float(qty or 0.0),
                'scaled_qty': scaled,
                'uom': _planning_uom_en(uom_names.get(cpid) or ''),
                'has_bom': bool(children.get(cpid)),
                'is_cycle': bool(cpid in path),
                'unit_usd': round(unit_usd, 4),
                'ext_usd': round(unit_usd * scaled, 2),
            })
        items.sort(key=lambda r: (r['code'] or '', r['name'] or ''))
        return {'items': items, 'count': len(items)}

    @api.model
    def search_tree(self, query):
        """Full-forest code/name search over the 4 kit BOMs (Cost tab).

        @param query: raw search text (min 2 chars).
        @return: {'matches': [...], 'total': int}.
        """
        env_sudo = _planning_env_sudo(self)
        return _planning_search_kit_forest(env_sudo, query)

    @api.model
    def get_prices(self):
        """Every product in the 4 kit BOMs, plan-independent.

        @return: {'items': [...], 'count': int, 'override_count': int}.
        """
        env_sudo = _planning_env_sudo(self)
        kits, tops, children, prod_info = self._mpc_explode(env_sudo)
        pids = sorted(set(children.keys()) |
                      {c for edges in children.values()
                       for c in edges} |
                      {e['pid'] for entries in tops.values()
                       for e in entries})
        Product = env_sudo['product.product']
        for kit in kits:
            kbom = kit['bom']
            kpid = kbom.product_id.id if kbom.product_id else False
            if not kpid and kbom.product_tmpl_id:
                kvar = Product.search(
                    [('product_tmpl_id', '=',
                      kbom.product_tmpl_id.id)], limit=1, order='id')
                kpid = kvar.id if kvar else False
            if kpid and kpid not in pids:
                pids.append(kpid)
        for kp in Product.browse(
                [p for p in pids if p not in prod_info]).read(
                ['default_code', 'name', 'product_tmpl_id',
                 'uom_id']):
            prod_info[kp['id']] = kp
        if not pids:
            return {'items': [], 'count': 0, 'override_count': 0}
        price_map, routes = self._mpc_price_map(env_sudo, pids)
        std_map = self._mpc_std_usd_map(env_sudo, pids)
        spf_cache = {}
        loc_pending = {}
        items = []
        for pid in pids:
            info = prod_info.get(pid, {})
            pm = price_map.get(pid, {})
            route = routes.get(pid, 'unknown')
            _pu = info.get('uom_id')
            _ppu = _pu
            stock_uid = _pu[0] if _pu else False
            po_uid = _ppu[0] if _ppu else stock_uid
            price_uom_txt = _planning_uom_en(
                _ppu[1] if _ppu and len(_ppu) > 1 else '')
            uom_txt = _planning_uom_en(
                _pu[1] if _pu and len(_pu) > 1 else '')
            corr = float(pm.get('corrected') or 0.0)
            lusd = float(pm.get('last_usd') or 0.0)
            eff = corr if corr > 0 else lusd
            spf_key = (stock_uid, po_uid)
            if spf_key not in spf_cache:
                spf_cache[spf_key] = _planning_stock_per_po_factor(
                    env_sudo, stock_uid, po_uid) or 1.0
            spfactor = spf_cache[spf_key]
            corr_disp = corr * spfactor if corr and spfactor \
                else corr
            std = std_map.get(pid, {})
            loc = (pm.get('location') or '').lower()
            std_usd, std_date, std_latest = 0.0, '', False
            std_needs_loc = False
            if loc == 'us':
                std_usd = float(std.get('std_us_usd') or 0.0)
                std_date = std.get('std_us_date') or ''
            elif loc == 'tr':
                std_usd = float(std.get('std_tr_usd') or 0.0)
                std_date = std.get('std_tr_date') or ''
                std_latest = bool(std.get('std_tr_latest'))
            else:
                std_needs_loc = True
            _pt = info.get('product_tmpl_id')
            if loc in ('tr', 'us') and _pt:
                loc_pending[pid] = (_pt[0], loc)
            items.append({
                'product_id': pid,
                'code': info.get('default_code') or '',
                'name': info.get('name') or '',
                'route': route,
                'route_label': self.env._(_MPC_ROUTE_LABELS.get(
                    route, 'Unknown')),
                'seller': pm.get('seller') or '',
                'uom': uom_txt,
                'last_uom': pm.get('last_uom') or '',
                'price_uom': price_uom_txt or uom_txt,
                'price_factor': spfactor,
                'corrected_display': corr_disp,
                'last_price': float(pm.get('last_price') or 0.0),
                'last_currency': pm.get('last_currency') or '',
                'last_usd': lusd,
                'last_date': pm.get('last_date') or '',
                'std_usd': std_usd,
                'std_usd_display': std_usd * spfactor
                if std_usd else 0.0,
                'std_rate_date': std_date,
                'std_rate_latest': std_latest,
                'std_needs_location': std_needs_loc,
                'corrected': corr,
                'location': pm.get('location') or '',
                'effective_usd': eff,
                'has_override': bool(
                    corr > 0 or pm.get('location')),
            })
        if loc_pending:
            by_loc = {}
            for _pid, (_tm, _lc) in loc_pending.items():
                by_loc.setdefault(_lc, []).append(_tm)
            loc_routes = {}
            for _lc, _tms in by_loc.items():
                for _tm, _rt in _planning_location_routes(
                        env_sudo, _tms, _lc).items():
                    loc_routes[(_lc, _tm)] = _rt
            for it in items:
                _pend = loc_pending.get(it['product_id'])
                if _pend and ((
                        _pend[1], _pend[0]) in loc_routes):
                    it['route'] = loc_routes[(_pend[1], _pend[0])]
                    it['route_label'] = self.env._(_MPC_ROUTE_LABELS.get(
                        it['route'], 'Unknown'))
        items.sort(key=lambda r: (r['code'] or '', r['name'] or ''))
        return {
            'items': items,
            'count': len(items),
            'override_count': sum(
                1 for it in items if it['has_override']),
        }

    @api.model
    def reset_prices_to_usd(self, product_ids=False):
        """Copy the computed USD into corrected (multi-select reset).

        Manufactured/kit products take no corrected price and are
        reported as skipped.

        @param product_ids: product.product IDs to reset.
        @return: {'updated': int, 'skipped': [codes]}.
        """
        if not _planning_can_create_docs(self):
            raise AccessError(self.env._(
                'Only administrators can edit manual prices.'))
        env_sudo = _planning_env_sudo(self)
        pids = []
        for _p in (product_ids or []):
            try:
                pids.append(int(_p))
            except (TypeError, ValueError):
                continue
        if not pids:
            raise UserError(self.env._('No products selected.'))
        price_map, routes = self._mpc_price_map(env_sudo, pids)
        Mpp = env_sudo['matiamobility.planning.plan']
        updated = 0
        skipped = []
        Product = env_sudo['product.product']
        prod_info = {}
        for pr in Product.browse(pids).read(
                ['default_code', 'name', 'uom_id']):
            prod_info[pr['id']] = pr
        for pid in pids:
            route = routes.get(pid, 'unknown')
            info = prod_info.get(pid, {})
            pr_code = info.get('default_code') or info.get('name') \
                or str(pid)
            if route in ('make', 'kit'):
                skipped.append(pr_code)
                continue
            pm = price_map.get(pid, {})
            eff = float(pm.get('effective_usd') or 0.0)
            if eff <= 0:
                skipped.append(pr_code)
                continue
            _su = info.get('uom_id')
            _ppu = _su
            _su = _su[0] if _su else False
            _ppu = _ppu[0] if _ppu else _su
            _pf = _planning_stock_per_po_factor(
                env_sudo, _su, _ppu) or 1.0
            try:
                Mpp.save_price_override(
                    pid, eff * _pf, False)
                updated += 1
            except Exception as exc:
                _logger.warning(
                    'MPC reset skipped product %s: %s', pid, exc)
                skipped.append(pr_code)
        return {'updated': updated, 'skipped': skipped}

    @api.model
    def copy_std_to_corrected(self, product_ids=False):
        """Copy the location-side standard USD into corrected.

        @param product_ids: product.product IDs to fill.
        @return: {'updated': int, 'skipped': [codes]}.
        """
        if not _planning_can_create_docs(self):
            raise AccessError(self.env._(
                'Only administrators can edit manual prices.'))
        env_sudo = _planning_env_sudo(self)
        pids = []
        for _p in (product_ids or []):
            try:
                pids.append(int(_p))
            except (TypeError, ValueError):
                continue
        if not pids:
            raise UserError(self.env._('No products selected.'))
        price_map, routes = self._mpc_price_map(env_sudo, pids)
        std_map = self._mpc_std_usd_map(env_sudo, pids)
        Mpp = env_sudo['matiamobility.planning.plan']
        Product = env_sudo['product.product']
        prod_uoms = {}
        prod_tmpl = {}
        _code_by_pid = {}
        for pr in Product.browse(pids).read(
                ['default_code', 'name', 'uom_id',
                 'product_tmpl_id']):
            _su = pr.get('uom_id')
            _pu = _su
            prod_uoms[pr['id']] = (
                _su[0] if _su else False, _pu[0] if _pu else False)
            _pt = pr.get('product_tmpl_id')
            prod_tmpl[pr['id']] = _pt[0] if _pt else False
            _code_by_pid[pr['id']] = pr.get('default_code') or \
                pr.get('name') or str(pr['id'])
        loc_pending = {}
        for pid in pids:
            _lc = (price_map.get(pid, {}).get('location')
                   or '').lower()
            if _lc in ('tr', 'us') and prod_tmpl.get(pid):
                loc_pending[pid] = (prod_tmpl[pid], _lc)
        loc_routes = {}
        if loc_pending:
            by_loc = {}
            for _pid, (_tm, _lc) in loc_pending.items():
                by_loc.setdefault(_lc, []).append(_tm)
            tm_to_pid = {}
            for _pid, (_tm, _lc) in loc_pending.items():
                tm_to_pid.setdefault((_lc, _tm), []).append(_pid)
            for _lc, _tms in by_loc.items():
                for _tm, _rt in _planning_location_routes(
                        env_sudo, _tms, _lc).items():
                    for _pid in tm_to_pid.get((_lc, _tm), []):
                        loc_routes[_pid] = _rt
        updated = 0
        skipped = []
        spf_cache = {}
        for pid in pids:
            route = loc_routes.get(
                pid, routes.get(pid, 'unknown'))
            pr_code = _code_by_pid.get(pid) or str(pid)
            if route in ('make', 'kit'):
                skipped.append(pr_code)
                continue
            loc = (price_map.get(pid, {}).get('location')
                   or '').lower()
            side = std_map.get(pid, {})
            if loc == 'us':
                std_usd = float(side.get('std_us_usd') or 0.0)
            elif loc == 'tr':
                std_usd = float(side.get('std_tr_usd') or 0.0)
            else:
                skipped.append(pr_code)
                continue
            if std_usd <= 0:
                skipped.append(pr_code)
                continue
            _su, _pu = prod_uoms.get(pid, (False, False))
            spf_key = (_su, _pu)
            if spf_key not in spf_cache:
                spf_cache[spf_key] = _planning_stock_per_po_factor(
                    env_sudo, _su, _pu) or 1.0
            pfactor = spf_cache[spf_key]
            try:
                Mpp.save_price_override(
                    pid, std_usd * pfactor, loc)
                updated += 1
            except Exception as exc:
                _logger.warning(
                    'MPC std copy skipped product %s: %s', pid, exc)
                skipped.append(pr_code)
        return {'updated': updated, 'skipped': skipped}

    @api.model
    def import_price_overrides(self, rows=False):
        """Bulk upsert of manual prices/locations from a CSV import.

        Units: 'corrected' is per stock UoM (same as the Prices tab
        input). Use the export's 'corrected_usd_po' column verbatim
        for round-trips.

        The product is resolved by default_code only (falling back to
        product_id). Empty corrected/location means "keep stored";
        rows with both empty are skipped, not cleared.

        @param rows: list of row dicts (max 2000).
        @return: {'updated': int, 'skipped': [codes],
            'warnings': [messages], 'errors': [messages]}.
        """
        if not _planning_can_create_docs(self):
            raise AccessError(self.env._(
                'Only administrators can edit manual prices.'))
        env_sudo = _planning_env_sudo(self)
        rows = list(rows or [])
        if not rows:
            raise UserError(self.env._('No rows to import.'))
        if len(rows) > 2000:
            raise UserError(self.env._('Too many rows (max 2000).'))
        Mpp = env_sudo['matiamobility.planning.plan']
        Product = env_sudo['product.product']
        updated = 0
        skipped = []
        warnings = []
        errors = []
        parsed = []
        bulk_codes = set()
        bulk_pids = set()
        for idx, row in enumerate(rows):
            if not isinstance(row, dict):
                errors.append(self.env._('Row %d: not a mapping.') % (idx + 1))
                continue
            code = (row.get('code') or '').strip() \
                if isinstance(row.get('code'), str) else ''
            try:
                _pid = int(row.get('product_id') or 0)
            except (TypeError, ValueError):
                _pid = 0
            if not code and not _pid:
                errors.append(self.env._('Row %d: no product code.') % (idx + 1))
                continue
            parsed.append((idx, row, code, _pid))
            if code:
                bulk_codes.add(code)
            if _pid:
                bulk_pids.add(_pid)
        by_code = {}
        by_id = {}
        if bulk_codes:
            for pr in Product.search_read(
                    [('default_code', 'in', list(bulk_codes))],
                    ['default_code', 'name']):
                _cd = pr.get('default_code') or ''
                by_code.setdefault(_cd, pr)
                by_id[pr['id']] = pr
        if bulk_pids:
            for pr in Product.browse(
                    [p for p in bulk_pids if p not in by_id]).read(
                    ['default_code', 'name']):
                by_id[pr['id']] = pr
                _cd = pr.get('default_code') or ''
                if _cd and _cd not in by_code:
                    by_code[_cd] = pr
        for idx, row, code, _pid in parsed:
            pr = by_code.get(code) if code else None
            if not pr and _pid:
                pr = by_id.get(_pid)
            if not pr:
                errors.append(self.env._('Row %d: product not found (%s).') % (
                    idx + 1, code or ('id %s' % _pid)))
                continue
            prod_id = pr['id']
            row_name = (row.get('name') or '').strip() \
                if isinstance(row.get('name'), str) else ''
            db_name = (pr.get('name') or '').strip()
            if row_name and row_name != db_name:
                warnings.append(self.env._(
                    'Row %d [%s]: name mismatch, skipped '
                    '(file "%s" vs database "%s").') % (
                        idx + 1, code, row_name, db_name))
                continue
            label = pr.get('default_code') or pr.get('name') or \
                str(prod_id)
            raw_corr = row.get('corrected', '')
            corr = False
            if raw_corr is not False and raw_corr is not None \
                    and str(raw_corr).strip() != '':
                try:
                    corr = float(str(raw_corr).strip().replace(',', '.'))
                except (TypeError, ValueError):
                    errors.append(self.env._('Row %d [%s]: invalid price.') % (
                        idx + 1, label))
                    continue
                if corr < 0 or not math.isfinite(corr):
                    errors.append(self.env._('Row %d [%s]: negative price.') % (
                        idx + 1, label))
                    continue
            raw_loc = row.get('location', '')
            loc = False
            if raw_loc is not False and raw_loc is not None \
                    and str(raw_loc).strip() != '':
                loc = str(raw_loc).strip().lower()
                if loc not in ('tr', 'us'):
                    errors.append(self.env._('Row %d [%s]: invalid location.') % (
                        idx + 1, label))
                    continue
            if corr is False and loc is False:
                skipped.append(label)
                continue
            try:
                Mpp.save_price_override(prod_id, corr, loc)
                updated += 1
            except Exception as exc:
                _logger.warning(
                    'MPC import skipped product %s: %s', prod_id, exc)
                skipped.append(label)
        return {'updated': updated, 'skipped': skipped,
                'warnings': warnings, 'errors': errors[:50]}
