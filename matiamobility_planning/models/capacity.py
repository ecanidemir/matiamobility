# -*- coding: utf-8 -*-
"""Capacity planning service (Odoo 19 rewrite, Faz 1).

Kaynak: matia (Odoo 15) ``matia.stock.planning`` (1046 satir).
19 degisiklikleri: hardcoded ``preferred_id``/sirket ID YOK (isim + depo
u petiyle dinamik cozum), ``_mpp_*`` helper'lari bu dosyaya gomulu
(procurement Faz 2'ye bagimlilik yok), ``fields.Datetime.now()``,
``complete_name`` fallback'li. Stored field YOK.
"""
import logging
import math

from odoo import api, fields, models, _
from odoo.exceptions import UserError


_logger = logging.getLogger(__name__)


# UoM display names are stored in the DB language (TR). UI is English-only.
_UOM_NAME_MAP = {
    'Adet': 'Units',
    'adet': 'Units',
    'Birim': 'Units',
    'birim': 'Units',
    'Kg': 'kg',
    'Metre': 'm',
    'metre': 'm',
    'Paket': 'Pack',
    'paket': 'Pack',
    'Set': 'Set',
    'Takım': 'Set',
    'takım': 'Set',
}

# Float-noise guard for display-only requirement math.
_MSP_FLOAT_EPS = 1e-9

# Kit BOMs: name-only resolution (15'teki preferred_id 19'da tutmaz).
_CAP_KIT_BOMS = [
    {'key': 'base', 'title': 'TekRMD Common Parts v2 (Base)',
     'badge': 'Base', 'color_class': 'badge-primary',
     'names': ['TekRMD Common Parts v2', 'TekRMD Common Parts']},
    {'key': 'outdoor', 'title': 'TekRMD Outdoor Parts (Outdoor)',
     'badge': 'Outdoor', 'color_class': 'badge-success',
     'names': ['TekRMD Outdoor Parts']},
    {'key': 'seat', 'title': 'TekRMD Seat Parts (Seat)',
     'badge': 'Seat', 'color_class': 'badge-warning',
     'names': ['TekRMD Seat Parts']},
    {'key': 'screws', 'title': 'TekRMD Common Screws',
     'badge': 'Screws', 'color_class': 'badge-secondary',
     'names': ['TekRMD Common Screws']},
]

_CAP_MAX_LEVEL = 10


def _disp_qty(qty):
    """Compact display quantity (int when whole, else 2 decimals).

    @param qty: numeric quantity.
    @return: int or rounded float for display.
    """
    qty = float(qty or 0.0)
    return int(qty) if qty.is_integer() else round(qty, 2)


def _uom_en(name):
    """Translate a DB-language UoM name to English for the UI.

    @param name: raw UoM name.
    @return: English display name.
    """
    if not name:
        return 'Units'
    key = name.strip()
    return _UOM_NAME_MAP.get(name, _UOM_NAME_MAP.get(key, name))


def _msp_company_stock(env_sudo, product_ids, loc_ids):
    """Single read_group for one company's stock locations.

    @param env_sudo: sudo env with allowed_company_ids set.
    @param product_ids: product.product ids.
    @param loc_ids: stock.location ids for this company scope.
    @return: (stock, reserved) dicts keyed by product id.
    """
    stock, reserved = {}, {}
    if product_ids and loc_ids:
        for sq in env_sudo['stock.quant'].read_group(
            [('product_id', 'in', list(product_ids)),
             ('location_id', 'in', list(loc_ids))],
            ['product_id', 'quantity', 'reserved_quantity'],
            ['product_id'],
            lazy=False,
        ):
            pid = sq['product_id'][0]
            stock[pid] = float(sq.get('quantity') or 0.0)
            reserved[pid] = float(sq.get('reserved_quantity') or 0.0)
    return stock, reserved


def _msp_clamped_avail(tr_stock, tr_res, us_stock, us_res):
    """Combined unreserved avail with per-company clamp.

    A negative avail in one company never eats the other company's stock.

    @return: max(0, tr-tr_res) + max(0, us-us_res).
    """
    return (max(0.0, float(tr_stock or 0.0) - float(tr_res or 0.0))
            + max(0.0, float(us_stock or 0.0) - float(us_res or 0.0)))


def _msp_sanitize_targets(targets):
    """Sanitize dynamic target columns (positive ints, max 3).

    Bool/float/string inputs are rejected (15 used isdigit).

    @param targets: raw payload list.
    @return: list of up to 3 positive ints.
    """
    out = []
    for val in targets or []:
        if isinstance(val, bool) or not str(val).isdigit():
            continue
        num = int(val)
        if num > 0 and num not in out:
            out.append(num)
        if len(out) >= 3:
            break
    return out


def _msp_needed_gross(bom_qty, avail_qty, target=20.0):
    """Gross requirement for a fixed device target.

    @param bom_qty: usage per device.
    @param avail_qty: clamped available quantity.
    @param target: device count.
    @return: 0 when covered, else ceil(need - eps).
    """
    need = (float(target) * float(bom_qty or 0.0)) - float(avail_qty or 0.0)
    if need <= 0:
        return 0
    return int(math.ceil(need - _MSP_FLOAT_EPS))


def _cap_sudo_env(self):
    """Multi-company sudo env (all companies, archived included).

    @param self: model recordset.
    @return: sudo environment.
    """
    all_company_ids = self.env['res.company'].with_context(
        active_test=False).sudo().search([]).ids
    return self.with_context(
        allowed_company_ids=all_company_ids,
        active_test=False,
    ).sudo().env


def _cap_company_ids(env_sudo):
    """Resolve TR/US company ids without hardcoding.

    Order: warehouse code (WHTR/WHUS) -> country code (TR/US) ->
    first two companies by id. Never raises; falls back to (False, False).
    Sonuc istek-basina degil, veritabani-basina onbelleklenir (sirketler
    statiktir; restart temizler).

    @param env_sudo: sudo environment.
    @return: (tr_id, us_id).
    """
    key = env_sudo.cr.dbname
    cached = _TR_US_CACHE.get(key)
    if cached is not None:
        return cached
    tr_id, us_id = _cap_company_ids_uncached(env_sudo)
    _TR_US_CACHE[key] = (tr_id, us_id)
    return tr_id, us_id


_TR_US_CACHE = {}


def _cap_company_ids_uncached(env_sudo):
    """Uncached company resolution (see _cap_company_ids).

    @param env_sudo: sudo environment.
    @return: (tr_id, us_id).
    """
    tr_id, us_id = False, False
    try:
        for wh in env_sudo['stock.warehouse'].search([]):
            code = (wh.code or '').strip().upper()
            cid = wh.company_id.id if wh.company_id else False
            if code == 'WHTR' and not tr_id:
                tr_id = cid
            elif code == 'WHUS' and not us_id:
                us_id = cid
    except Exception as exc:
        _logger.warning(
            'Planning company resolution: warehouse lookup failed: %s; '
            'falling back to country/first-companies.', exc)
    if not (tr_id and us_id):
        try:
            for co in env_sudo['res.company'].search([]):
                ccode = ''
                try:
                    ccode = (co.country_id.code or '').upper()
                except Exception:
                    ccode = ''
                if ccode == 'TR' and not tr_id:
                    tr_id = co.id
                elif ccode == 'US' and not us_id:
                    us_id = co.id
        except Exception as exc:
            _logger.warning(
                'Planning company resolution: company lookup failed: '
                '%s; falling back to first companies.', exc)
    if not (tr_id and us_id):
        try:
            ids = env_sudo['res.company'].with_context(
                active_test=False).sudo().search([], order='id').ids
            if not tr_id and len(ids) >= 1:
                tr_id = ids[0]
            if not us_id and len(ids) >= 2:
                us_id = ids[1]
        except Exception as exc:
            _logger.warning(
                'Planning company resolution: fallback lookup failed: '
                '%s.', exc)
    if not (tr_id and us_id):
        _logger.warning(
            'Planning company resolution fell through to (tr=%s, us=%s); '
            'stock scopes may be empty and netting may over-order.',
            tr_id, us_id)
    return tr_id, us_id


def _loc_cname(loc):
    """Location display path with fallback.

    @param loc: stock.location record.
    @return: complete_name or name.
    """
    try:
        return loc.complete_name or loc.name or ''
    except Exception:
        try:
            return loc.name or ''
        except Exception:
            return ''


_LOC_CACHE = {}
_LOC_CACHE_TIME = {}
# Scope cache lifetime (seconds). Locations/warehouses change rarely;
# a short TTL bounds staleness without a restart (process-global
# memo would otherwise hide new locations until the worker recycles).
_LOC_CACHE_TTL = 300.0


def _cap_stock_scopes(env_sudo, include_tr=True, include_usa=True):
    """TR/US stock + NCR location ids, memoized per request scope.

    Same classification as the inline loops it replaces (WHTR/WHUS
    name match or resolved company id; NCR split out; only
    WHTR/Stock* / WHUS/Stock* count as stock).

    @param env_sudo: sudo environment.
    @param include_tr: include TR scopes.
    @param include_usa: include USA scopes.
    @return: (tr_stock, usa_stock, tr_ncr, usa_ncr) id lists.
    """
    key = (env_sudo.cr.dbname, bool(include_tr), bool(include_usa))
    cached = _LOC_CACHE.get(key)
    if cached is not None:
        try:
            import time as _time
            if _time.monotonic() - _LOC_CACHE_TIME.get(key, 0.0) \
                    < _LOC_CACHE_TTL:
                return cached
        except Exception:
            return cached
    tr_id, us_id = _cap_company_ids(env_sudo)
    tr_stock, usa_stock, tr_ncr, usa_ncr = [], [], [], []
    for loc in env_sudo['stock.location'].search(
            [('usage', '=', 'internal')]):
        cname = _loc_cname(loc)
        try:
            cid = loc.company_id.id if loc.company_id else False
        except Exception:
            cid = False
        is_ncr = 'NCR' in cname
        if 'WHTR' in cname or (tr_id and cid == tr_id):
            if is_ncr:
                if include_tr:
                    tr_ncr.append(loc.id)
            elif cname.startswith('WHTR/Stock') and include_tr:
                tr_stock.append(loc.id)
        elif 'WHUS' in cname or (us_id and cid == us_id):
            if is_ncr:
                if include_usa:
                    usa_ncr.append(loc.id)
            elif cname.startswith('WHUS/Stock') and include_usa:
                usa_stock.append(loc.id)
    out = (tr_stock, usa_stock, tr_ncr, usa_ncr)
    if len(_LOC_CACHE) > 32:
        _LOC_CACHE.clear()
        _LOC_CACHE_TIME.clear()
    _LOC_CACHE[key] = out
    try:
        import time as _time
        _LOC_CACHE_TIME[key] = _time.monotonic()
    except Exception:
        pass
    return out


def _cap_tmpl_ids_by_name(env_sudo, name, operator='='):
    """product.template ids by name (Odoo 19 JSON-translation safe).

    A direct ``('product_tmpl_id.name', ...)`` domain on mrp.bom
    generates invalid SQL in Odoo 19 (translated ``name`` is JSONB;
    the join path emits a raw ``IN ('text')`` against jsonb and
    Postgres raises ``invalid input syntax for type json``). Resolving
    template ids first with a direct ``name`` search (which the ORM
    translates correctly) and then using ``product_tmpl_id in ids``
    avoids the broken path.

    @param env_sudo: sudo environment.
    @param name: template name to look up.
    @param operator: '=' or 'ilike'.
    @return: list of template ids (possibly empty).
    """
    try:
        return env_sudo['product.template'].search(
            [('name', operator, name)], limit=50).ids
    except Exception as exc:
        _logger.warning('planning template lookup failed for %r: %s',
                        name, exc)
        return []


def _cap_find_kit_boms(env_sudo):
    """Find the 4 kit BOMs by template name (active only).

    @param env_sudo: sudo environment.
    @return: [{'key', 'bom'}] list in display order.
    """
    found = []
    Bom = env_sudo['mrp.bom']
    for cfg in _CAP_KIT_BOMS:
        bom = False
        for n in cfg['names']:
            tids = _cap_tmpl_ids_by_name(env_sudo, n, '=')
            if not tids:
                continue
            bom = Bom.search([
                ('active', '=', True),
                ('product_tmpl_id', 'in', tids),
            ], limit=1, order='id')
            if bom:
                break
        if not bom:
            for n in cfg['names']:
                tids = _cap_tmpl_ids_by_name(env_sudo, n, 'ilike')
                bom = Bom.search([
                    ('active', '=', True),
                    '|',
                    ('product_tmpl_id', 'in', tids),
                    ('code', 'ilike', n),
                ], limit=1, order='id')
                if bom:
                    break
        if bom:
            found.append({'key': cfg['key'], 'bom': bom})
    return found


def _cap_price_overrides(env_sudo, pids=None):
    """Manual price/location overrides, keyed by product ID.

    Yeni model adiyla okur, 15 arsiv adina duser; tablo yoksa bos doner.

    @param env_sudo: sudo environment.
    @param pids: optional product ID list (None = all rows).
    @return: {pid: {'price': float, 'location': 'tr'/'us'/False}}.
    """
    res = {}
    try:
        dom = [('product_id', 'in', list(pids))] if pids else []
        rows = env_sudo[
            'matiamobility.planning.price.override'].search_read(
                dom, ['product_id', 'corrected_price_usd', 'location'])
    except Exception:
        try:
            dom = [('product_id', 'in', list(pids))] if pids else []
            rows = env_sudo[
                'matia.procurement.price.override'].search_read(
                    dom, ['product_id', 'corrected_price_usd', 'location'])
        except Exception:
            return res
    for row in rows or []:
        pp = row.get('product_id')
        if not pp:
            continue
        res[pp[0]] = {
            'price': float(row.get('corrected_price_usd') or 0.0),
            'location': row.get('location') or False,
        }
    return res


def _cap_last_buy_scope(env_sudo, ovr_map):
    """Per-product company scope from manual locations.

    @param env_sudo: sudo environment (company ids resolved here).
    @param ovr_map: _cap_price_overrides() map.
    @return: {pid: res.company ID} for rows with a location.
    """
    tr_id, us_id = _cap_company_ids(env_sudo)
    comp = {'tr': tr_id, 'us': us_id}
    return {pid: comp[o.get('location')]
            for pid, o in (ovr_map or {}).items()
            if o.get('location') in comp and comp[o.get('location')]}


def _cap_resolve_bom(env_sudo, pid, tmpl_id, overrides=None, cache=None):
    """Single BOM for a product, honoring the manual location.

    Without a location the legacy searches run unchanged (variant first,
    then template). With a location, the same company's BOM wins first.
    Only normal BOMs are considered: capacity load comes from operations,
    which subcontract BOMs never carry.

    @param env_sudo: sudo environment.
    @param pid: product.product ID.
    @param tmpl_id: product.template ID.
    @param overrides: _cap_price_overrides() map (optional).
    @param cache: {(tmpl_id, pid, company): bom_id or False} dict.
    @return: mrp.bom recordset (empty when no BOM exists).
    """
    Bom = env_sudo['mrp.bom']
    co = None
    if overrides:
        loc = (overrides.get(pid) or {}).get('location')
        tr_id, us_id = _cap_company_ids(env_sudo)
        co = {'tr': tr_id, 'us': us_id}.get(loc)
    ckey = (tmpl_id, pid or 0, co or 0)
    if cache is not None and ckey in cache:
        bid = cache[ckey]
        return Bom.browse(bid) if bid else Bom
    bom = Bom
    if co:
        bom = Bom.search([
            ('product_id', '=', pid),
            ('company_id', '=', co),
            ('type', '=', 'normal'),
            ('active', '=', True),
        ], limit=1, order='id')
        if not bom and tmpl_id:
            bom = Bom.search([
                ('product_tmpl_id', '=', tmpl_id),
                ('product_id', '=', False),
                ('company_id', '=', co),
                ('type', '=', 'normal'),
                ('active', '=', True),
            ], limit=1, order='id')
    if not bom and pid:
        bom = Bom.search([
            ('active', '=', True),
            ('type', '=', 'normal'),
            ('product_id', '=', pid),
        ], limit=1, order='id')
    if not bom and tmpl_id:
        bom = Bom.search([
            ('active', '=', True),
            ('product_id', '=', False),
            ('product_tmpl_id', '=', tmpl_id),
            ('type', '=', 'normal'),
        ], limit=1, order='id')
    if not bom and tmpl_id:
        bom = Bom.search([
            ('active', '=', True),
            ('product_tmpl_id', '=', tmpl_id),
            ('type', '=', 'normal'),
        ], limit=1, order='id')
    if cache is not None:
        cache[ckey] = bom.id if bom else False
    return bom


def _cap_search_kit_forest(env_sudo, query, cap=100):
    """Walk the 4 kit BOM forests and return code/name matches.

    @param env_sudo: sudo environment.
    @param query: raw search text (min 2 chars, else empty result).
    @param cap: max matches returned.
    @return: {'matches': [...], 'total': int}.
    """
    q = (query or '').strip().lower()
    cap = max(1, int(cap or 100))
    if len(q) < 2:
        return {'matches': [], 'total': 0}
    kit_cfgs = _cap_find_kit_boms(env_sudo)
    group_title = {'base': env_sudo._('Base'), 'screws': env_sudo._('Screws'),
                   'outdoor': env_sudo._('Outdoor'), 'seat': env_sudo._('Seat')}
    matches = []
    prod_cache = {}
    bom_cache = {}
    for_ovr = _cap_price_overrides(env_sudo)
    for_co = _cap_last_buy_scope(env_sudo, for_ovr)
    for_rbom = {}

    def _info(pid):
        if pid in prod_cache:
            return prod_cache[pid]
        info = {'code': '', 'name': ''}
        try:
            pr = env_sudo['product.product'].browse(pid)
            if pr.exists():
                info = {'code': pr.default_code or '',
                        'name': pr.name or ''}
        except Exception:
            info = {'code': '', 'name': ''}
        prod_cache[pid] = info
        return info

    def _kids_bom(pid):
        if pid in bom_cache:
            return bom_cache[pid]
        bom = False
        try:
            prod = env_sudo['product.product'].browse(pid)
            if prod.exists():
                if for_co.get(prod.id):
                    bom = _cap_resolve_bom(
                        env_sudo, prod.id, prod.product_tmpl_id.id,
                        overrides=for_ovr, cache=for_rbom)
                if not bom:
                    bom = env_sudo['mrp.bom'].search([
                        ('active', '=', True),
                        ('type', '=', 'normal'),
                        ('product_tmpl_id', '=',
                         prod.product_tmpl_id.id),
                        ('product_id', '=', prod.id),
                    ], limit=1, order='id')
                if not bom:
                    bom = env_sudo['mrp.bom'].search([
                        ('active', '=', True),
                        ('type', '=', 'normal'),
                        ('product_tmpl_id', '=',
                         prod.product_tmpl_id.id),
                    ], limit=1, order='id')
        except Exception:
            bom = False
        bom_cache[pid] = bom
        return bom

    def _hit(pid):
        info = _info(pid)
        return q in (info['code'] or '').lower() or \
            q in (info['name'] or '').lower()

    def _walk(pid, ancestors, depth, ctx):
        if len(matches) >= cap or depth > _CAP_MAX_LEVEL or \
                pid in ancestors:
            return
        bom = _kids_bom(pid)
        if not bom:
            return
        for bl in bom.bom_line_ids:
            cpid = bl.product_id.id
            chain = ancestors + [pid]
            if _hit(cpid):
                cinfo = _info(cpid)
                trail = []
                for apid in chain + [cpid]:
                    ainfo = _info(apid)
                    trail.append({'code': ainfo['code'],
                                  'name': ainfo['name']})
                matches.append({
                    'product_id': cpid,
                    'code': cinfo['code'],
                    'name': cinfo['name'],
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
            for bl in kit['bom'].bom_line_ids:
                tpid = bl.product_id.id
                tinfo = _info(tpid)
                if _hit(tpid):
                    matches.append({
                        'product_id': tpid,
                        'code': tinfo['code'],
                        'name': tinfo['name'],
                        'level': 0,
                        'group_key': gkey,
                        'group_title': group_title.get(gkey, gkey),
                        'top_pid': tpid,
                        'top_code': tinfo['code'],
                        'top_name': tinfo['name'],
                        'path_ids': [tpid],
                        'trail': [{'code': tinfo['code'],
                                   'name': tinfo['name']}],
                    })
                _walk(tpid, [], 0, {
                    'group_key': gkey,
                    'group_title': group_title.get(gkey, gkey),
                    'top_pid': tpid,
                    'top_code': tinfo['code'],
                    'top_name': tinfo['name'],
                })
                if len(matches) >= cap:
                    break
            if len(matches) >= cap:
                break
    except Exception as exc:
        _logger.warning('capacity search_kit_forest failed for %r: %s',
                        query, exc)
    return {'matches': matches, 'total': len(matches)}


class MatiamobilityPlanningCapacity(models.AbstractModel):
    """Stateless capacity service for TekRMD device families."""

    _name = 'matiamobility.planning.capacity'
    _description = 'Matia Device and Stock Capacity Planning (19)'

    @api.model
    def search_tree(self, query):
        """Full-forest code/name search over the 4 kit BOMs.

        @param query: raw search text (min 2 chars).
        @return: {'matches': [...], 'total': int}.
        """
        if query is not None and not isinstance(query, str):
            raise UserError(self.env._('Invalid search text.'))
        env_sudo = _cap_sudo_env(self)
        return _cap_search_kit_forest(env_sudo, query)

    @api.model
    def get_capacity_planning_data(self, include_tr=True, include_usa=True,
                                   dynamic_targets=None):
        """Available stock and producible device capacity per kit family.

        TR/USA location filtering (NCR excluded from stock, reported
        separately), per-company clamped avail, 20-device need + up to 3
        dynamic target columns, group + overall bottlenecks.

        @param include_tr: include TR (WHTR) stock scope.
        @param include_usa: include USA (WHUS) stock scope.
        @param dynamic_targets: up to 3 extra device-quantity columns.
        @return: groups/items/summary dict.
        """
        if not include_tr and not include_usa:
            raise UserError(
                self.env._("At least one location (TR or USA) must be selected!"))
        dynamic_targets = _msp_sanitize_targets(dynamic_targets)
        env_sudo = _cap_sudo_env(self)
        tr_stock_locs, usa_stock_locs, tr_ncr_locs, usa_ncr_locs = \
            _cap_stock_scopes(env_sudo, include_tr, include_usa)

        selected_ncr_ids = []
        selected_ncr_ids.extend(tr_ncr_locs)
        selected_ncr_ids.extend(usa_ncr_locs)

        all_product_ids = set()
        groups_data = []
        kit_boms = {
            k['key']: k['bom'] for k in _cap_find_kit_boms(env_sudo)}
        for cfg in _CAP_KIT_BOMS:
            bom = kit_boms.get(cfg['key'], False)
            lines_list = []
            if bom:
                bom_lines = bom.bom_line_ids
                tmpl_ids = list(
                    {l.product_id.product_tmpl_id.id for l in bom_lines})
                tmpl_with_bom = set()
                if tmpl_ids:
                    for br in env_sudo['mrp.bom'].search_read(
                        [('product_tmpl_id', 'in', tmpl_ids),
                         ('active', '=', True)],
                        ['product_tmpl_id'],
                    ):
                        t = br.get('product_tmpl_id')
                        if t:
                            tmpl_with_bom.add(t[0])
                for line in bom_lines:
                    p = line.product_id
                    all_product_ids.add(p.id)
                    try:
                        uom_name = line.product_uom_id.name or 'Units'
                    except Exception:
                        uom_name = 'Units'
                    lines_list.append({
                        'product_id': p.id,
                        'product_code': p.default_code or '',
                        'product_name': p.name or '',
                        'display_name': p.display_name or p.name,
                        'bom_qty': line.product_qty or 1.0,
                        'uom_name': _uom_en(uom_name),
                        'has_bom': p.product_tmpl_id.id in tmpl_with_bom,
                    })
            groups_data.append({
                'key': cfg['key'],
                'title': self.env._(cfg['title']),
                'badge': self.env._(cfg['badge']),
                'color_class': cfg['color_class'],
                'bom_id': bom.id if bom else False,
                'bom_name': bom.display_name if bom else self.env._(cfg['title']),
                'items': lines_list,
            })

        sel_tr = tr_stock_locs if include_tr else []
        sel_us = usa_stock_locs if include_usa else []
        tr_stock, tr_reserved = _msp_company_stock(
            env_sudo, all_product_ids, sel_tr)
        us_stock, us_reserved = _msp_company_stock(
            env_sudo, all_product_ids, sel_us)
        product_stock = {pid: 0.0 for pid in all_product_ids}
        product_reserved = {pid: 0.0 for pid in all_product_ids}
        for pid in all_product_ids:
            product_stock[pid] = (tr_stock.get(pid, 0.0)
                                  + us_stock.get(pid, 0.0))
            product_reserved[pid] = (tr_reserved.get(pid, 0.0)
                                     + us_reserved.get(pid, 0.0))
        product_ncr = {pid: 0.0 for pid in all_product_ids}
        if selected_ncr_ids:
            ncr_quants = env_sudo['stock.quant'].read_group(
                [('product_id', 'in', list(all_product_ids)),
                 ('location_id', 'in', selected_ncr_ids)],
                ['product_id', 'quantity'],
                ['product_id'],
                lazy=False,
            )
            for nq in ncr_quants:
                pid = nq['product_id'][0]
                product_ncr[pid] = float(nq.get('quantity') or 0.0)

        overall_min_devices = 999999
        overall_bottleneck_product = "-"
        for grp in groups_data:
            grp_min_devices = 999999 if grp['items'] else 0
            grp_bottleneck_product = "-"
            for item in grp['items']:
                pid = item['product_id']
                b_qty = item['bom_qty']
                s_qty = product_stock.get(pid, 0.0)
                r_qty = product_reserved.get(pid, 0.0)
                n_qty = product_ncr.get(pid, 0.0)
                avail_qty = _msp_clamped_avail(
                    tr_stock.get(pid, 0.0), tr_reserved.get(pid, 0.0),
                    us_stock.get(pid, 0.0), us_reserved.get(pid, 0.0))
                if b_qty > 0:
                    max_dev = math.floor(max(0.0, avail_qty) / b_qty)
                else:
                    max_dev = 0
                req_20_val = _msp_needed_gross(b_qty, avail_qty, 20.0)
                req_20_status = 'OK' if req_20_val == 0 else 'NEED'
                dynamic_needs = {}
                for target in dynamic_targets:
                    c_val = _msp_needed_gross(b_qty, avail_qty, target)
                    dynamic_needs[str(target)] = {
                        'status': 'OK' if c_val == 0 else 'NEED',
                        'val': c_val,
                        'text': 'OK' if c_val == 0 else str(c_val),
                    }
                s_clean = float(s_qty or 0.0)
                r_clean = float(r_qty or 0.0)
                n_clean = float(n_qty or 0.0)
                item['stock_qty'] = _disp_qty(s_clean)
                item['reserved_qty'] = _disp_qty(r_clean)
                item['avail_qty'] = _disp_qty(max(0.0, avail_qty))
                item['ncr_qty'] = _disp_qty(n_clean)
                item['max_devices'] = max_dev
                item['req_20_status'] = req_20_status
                item['req_20_val'] = req_20_val
                item['req_20_text'] = ('OK' if req_20_status == 'OK'
                                       else str(req_20_val))
                item['dynamic_needs'] = dynamic_needs
                if max_dev < grp_min_devices:
                    grp_min_devices = max_dev
                    grp_bottleneck_product = (
                        "%s (%s %s)" % (item['display_name'],
                                        item['avail_qty'],
                                        item['uom_name']))
                if max_dev < overall_min_devices:
                    overall_min_devices = max_dev
                    overall_bottleneck_product = (
                        "%s (%s %s)" % (item['display_name'],
                                        item['avail_qty'],
                                        item['uom_name']))
            grp['min_devices'] = (grp_min_devices
                                  if grp_min_devices != 999999 else 0)
            grp['bottleneck_product'] = grp_bottleneck_product
        if overall_min_devices == 999999:
            overall_min_devices = 0
        return {
            'groups': groups_data,
            'dynamic_targets': dynamic_targets,
            'include_tr': include_tr,
            'include_usa': include_usa,
            'summary': {
                'overall_min_devices': overall_min_devices,
                'overall_bottleneck': overall_bottleneck_product,
                'total_products': len(all_product_ids),
                'tr_locations_count': len(tr_stock_locs),
                'usa_locations_count': len(usa_stock_locs),
            },
        }

    @api.model
    def get_sub_bom_details(self, product_id, parent_bom_qty=1.0,
                            dynamic_targets=None, include_tr=True,
                            include_usa=True, parent_req_20=None,
                            parent_dynamic_needs=None):
        """Sub-assembly BOM components with stock levels.

        With parent net shortage known, child need is dependent demand:
        ``max(0, parent_need * sub_qty - avail_child)``. Otherwise falls
        back to the legacy gross formula.

        @param product_id: parent (sub-assembly) product id.
        @param parent_bom_qty: qty of this parent used per one device.
        @param parent_req_20: NET parent shortage for 20-device target.
        @param parent_dynamic_needs: {str(target): net parent need}.
        @return: dict with has_bom, items, min_producible.
        """
        env_sudo = _cap_sudo_env(self)
        product = env_sudo['product.product'].browse(product_id)
        if not product.exists():
            return {'has_bom': False, 'message': self.env._('Product not found')}
        dynamic_targets = _msp_sanitize_targets(dynamic_targets)
        if parent_bom_qty is None:
            parent_bom_qty = 1.0
        else:
            try:
                parent_bom_qty = float(parent_bom_qty)
            except (TypeError, ValueError):
                parent_bom_qty = 1.0
        if parent_req_20 is None:
            parent_need_20 = None
        else:
            try:
                parent_need_20 = max(0.0, float(parent_req_20 or 0.0))
            except (TypeError, ValueError):
                parent_need_20 = None
        parent_dyn = {}
        if isinstance(parent_dynamic_needs, dict):
            for k, v in parent_dynamic_needs.items():
                try:
                    parent_dyn[str(k)] = max(0.0, float(v or 0.0))
                except (TypeError, ValueError):
                    continue

        bom = env_sudo['mrp.bom'].search([
            ('active', '=', True),
            ('product_id', '=', product.id),
        ], limit=1, order='id')
        if not bom:
            bom = env_sudo['mrp.bom'].search([
                ('active', '=', True),
                ('product_id', '=', False),
                ('product_tmpl_id', '=', product.product_tmpl_id.id),
            ], limit=1, order='id')
        if not bom:
            bom = env_sudo['mrp.bom'].search([
                ('active', '=', True),
                ('product_tmpl_id', '=', product.product_tmpl_id.id),
            ], limit=1, order='id')
        ovr = _cap_price_overrides(env_sudo, pids=[product.id])
        if _cap_last_buy_scope(env_sudo, ovr).get(product.id):
            located = _cap_resolve_bom(
                env_sudo, product.id, product.product_tmpl_id.id,
                overrides=ovr)
            if located:
                bom = located
        if not bom:
            return {'has_bom': False,
                    'product_name': product.display_name,
                    'message': self.env._('No BOM defined for this product')}

        _tr, _us, _tr_ncr, _us_ncr = _cap_stock_scopes(
            env_sudo, include_tr, include_usa)
        sel_tr_ids, sel_us_ids = _tr, _us
        selected_ncr_ids = _tr_ncr + _us_ncr

        bom_lines = bom.bom_line_ids
        tmpl_ids = list({l.product_id.product_tmpl_id.id
                         for l in bom_lines})
        tmpl_with_bom = set()
        if tmpl_ids:
            for br in env_sudo['mrp.bom'].search_read(
                [('product_tmpl_id', 'in', tmpl_ids),
                 ('active', '=', True)],
                ['product_tmpl_id'],
            ):
                t = br.get('product_tmpl_id')
                if t:
                    tmpl_with_bom.add(t[0])
        lines_list, sub_product_ids = [], set()
        for line in bom_lines:
            p = line.product_id
            sub_product_ids.add(p.id)
            try:
                sub_qty = float(line.product_qty or 1.0)
            except (TypeError, ValueError):
                sub_qty = 1.0
            effective_qty = sub_qty * parent_bom_qty
            try:
                uom_name = line.product_uom_id.name or 'Units'
            except Exception:
                uom_name = 'Units'
            lines_list.append({
                'product_id': p.id,
                'product_code': p.default_code or '',
                'product_name': p.name or '',
                'display_name': p.display_name or p.name,
                'sub_bom_qty': sub_qty,
                'parent_bom_qty': parent_bom_qty,
                'bom_qty': (int(effective_qty)
                            if float(effective_qty).is_integer()
                            else round(float(effective_qty), 3)),
                'uom_name': _uom_en(uom_name),
                'has_bom': p.product_tmpl_id.id in tmpl_with_bom,
            })

        sub_tr_stock, sub_tr_res = _msp_company_stock(
            env_sudo, sub_product_ids, sel_tr_ids)
        sub_us_stock, sub_us_res = _msp_company_stock(
            env_sudo, sub_product_ids, sel_us_ids)
        product_stock = {pid: 0.0 for pid in sub_product_ids}
        product_reserved = {pid: 0.0 for pid in sub_product_ids}
        product_ncr = {pid: 0.0 for pid in sub_product_ids}
        for pid in sub_product_ids:
            product_stock[pid] = (sub_tr_stock.get(pid, 0.0)
                                  + sub_us_stock.get(pid, 0.0))
            product_reserved[pid] = (sub_tr_res.get(pid, 0.0)
                                     + sub_us_res.get(pid, 0.0))
        if selected_ncr_ids:
            ncr_quants = env_sudo['stock.quant'].read_group(
                [('product_id', 'in', list(sub_product_ids)),
                 ('location_id', 'in', selected_ncr_ids)],
                ['product_id', 'quantity'],
                ['product_id'],
                lazy=False,
            )
            for nq in ncr_quants:
                pid = nq['product_id'][0]
                product_ncr[pid] = float(nq.get('quantity') or 0.0)

        min_producible = 999999
        bottleneck_product = "-"
        for item in lines_list:
            pid = item['product_id']
            b_qty = float(item['bom_qty'])
            sub_qty = float(item.get('sub_bom_qty') or 0.0)
            avail_qty = _msp_clamped_avail(
                sub_tr_stock.get(pid, 0.0), sub_tr_res.get(pid, 0.0),
                sub_us_stock.get(pid, 0.0), sub_us_res.get(pid, 0.0))
            max_dev = (math.floor(max(0.0, avail_qty) / b_qty)
                       if b_qty > 0 else 0)
            if parent_need_20 is not None:
                needed_20 = ((parent_need_20 * sub_qty)
                             - max(0.0, avail_qty))
            else:
                needed_20 = (20.0 * b_qty) - avail_qty
            req_20_val = 0 if needed_20 <= 0 else int(
                math.ceil(needed_20 - _MSP_FLOAT_EPS))
            dynamic_needs = {}
            for target in dynamic_targets:
                tkey = str(target)
                if tkey in parent_dyn:
                    need_t = ((parent_dyn[tkey] * sub_qty)
                              - max(0.0, avail_qty))
                else:
                    need_t = (float(target) * b_qty) - avail_qty
                c_val = 0 if need_t <= 0 else int(
                    math.ceil(need_t - _MSP_FLOAT_EPS))
                dynamic_needs[tkey] = {
                    'status': 'OK' if c_val == 0 else 'NEED',
                    'val': c_val,
                    'text': 'OK' if c_val == 0 else str(c_val),
                }
            item['stock_qty'] = _disp_qty(product_stock.get(pid, 0.0))
            item['reserved_qty'] = _disp_qty(
                product_reserved.get(pid, 0.0))
            item['avail_qty'] = _disp_qty(max(0.0, avail_qty))
            item['ncr_qty'] = _disp_qty(product_ncr.get(pid, 0.0))
            item['max_devices'] = max_dev
            item['req_20_status'] = 'OK' if req_20_val == 0 else 'NEED'
            item['req_20_val'] = req_20_val
            item['req_20_text'] = ('OK' if req_20_val == 0
                                   else str(req_20_val))
            item['dynamic_needs'] = dynamic_needs
            if max_dev < min_producible:
                min_producible = max_dev
                bottleneck_product = (
                    "%s (%s %s)" % (item['display_name'],
                                    item['avail_qty'], item['uom_name']))
        if min_producible == 999999:
            min_producible = 0
        return {
            'has_bom': True,
            'bom_id': bom.id,
            'bom_name': bom.display_name,
            'product_id': product.id,
            'product_name': product.display_name,
            'parent_bom_qty': parent_bom_qty,
            'items': lines_list,
            'min_producible': min_producible,
            'bottleneck_product': bottleneck_product,
            'total_items': len(lines_list),
        }

    @api.model
    def get_count_sheet(self, company):
        """Printable stock-count lists for one company.

        Four scope lists (tekrmd/other/ncr/spare), only stocked products
        (quantity > 0). TR page Turkish labels, US page English labels.

        @param company: 'tr' or 'us'.
        @return: page dict with scopes + lists + tekrmd rows/count.
        """
        if company is not None and not isinstance(company, str):
            raise UserError(self.env._("Count sheet company must be 'tr' or 'us'."))
        company = (company or '').strip().lower()
        if company not in ('tr', 'us'):
            raise UserError(self.env._("Count sheet company must be 'tr' or 'us'."))
        is_tr = company == 'tr'
        title = self.env._("TR Stock Count List") if is_tr else self.env._("US Stock Count List")
        file_base = 'TekRMD_TR_Count_List' if is_tr else 'TekRMD_US_Count_List'
        labels = {
            'lang': (self.env.lang or 'en_US').split('_')[0],
            'title': title,
            'print_label': self.env._("Print"),
            'excel_label': self.env._("Export Excel"),
            'no_label': self.env._("No"),
            'empty_label': self.env._("No records"),
            'file_base': file_base,
            'scope_titles': {
                'tekrmd': self.env._("Stock - TekRMD (4 BOMs)"),
                'other': self.env._("Stock - Other Parts"),
                'ncr': self.env._("NCR"),
                'spare': self.env._("Spare"),
            },
            'tekrmd_headers': [
                self.env._("Code"), self.env._("Product Name"), self.env._("Category"),
                self.env._("Warehouse Location"), self.env._("Quantity"), self.env._("Lot/Serial"),
            ],
            'plain_headers': [
                self.env._("Code"), self.env._("Product Name"), self.env._("Warehouse Location"),
                self.env._("Quantity"), self.env._("Lot/Serial"),
            ],
        }
        env_sudo = _cap_sudo_env(self)
        tr_id, us_id = _cap_company_ids(env_sudo)
        mark = 'WHTR' if is_tr else 'WHUS'
        own_company = tr_id if is_tr else us_id
        prefix = mark + '/Stock'
        stock_ids, ncr_ids, spare_ids = [], [], []
        for loc in env_sudo['stock.location'].search(
                [('usage', '=', 'internal')]):
            cname = _loc_cname(loc)
            try:
                cid = loc.company_id.id if loc.company_id else False
            except Exception:
                cid = False
            if mark not in cname and cid != own_company:
                continue
            if 'NCR' in cname:
                ncr_ids.append(loc.id)
            elif 'Spare' in cname:
                spare_ids.append(loc.id)
            elif 'Subcontract' in cname:
                continue
            elif cname.startswith(prefix):
                stock_ids.append(loc.id)
        generated = fields.Datetime.now().strftime('%Y-%m-%d %H:%M')

        def _blank_lists():
            """Four empty scope lists (same shape as the result).

            @return: list of scope dicts.
            """
            out = []
            for key in ('tekrmd', 'other', 'ncr', 'spare'):
                out.append({
                    'key': key,
                    'title': labels['scope_titles'][key],
                    'headers': list(labels['tekrmd_headers']),
                    'show_type': True,
                    'rows': [],
                    'count': 0,
                })
            return out

        def _shell(lists):
            """Wrap scope lists in the page-level result dict.

            @param lists: scope lists.
            @return: page dict.
            """
            scopes = [{'key': lst['key'], 'label': lst['title'],
                       'count': lst['count']} for lst in lists]
            tekrmd = lists[0]
            result = dict(labels)
            result.update({
                'company': company,
                'subtitle': generated,
                'generated': generated,
                'scopes': scopes,
                'lists': lists,
                'headers': tekrmd['headers'],
                'rows': tekrmd['rows'],
                'count': tekrmd['count'],
            })
            return result

        if not (stock_ids or ncr_ids or spare_ids):
            return _shell(_blank_lists())

        kits = _cap_find_kit_boms(env_sudo)
        if not kits:
            raise UserError(self.env._('No kit BOM found.'))
        Product = env_sudo['product.product']
        Bom = env_sudo['mrp.bom']
        variant_bom_cache = {}
        tmpl_bom_cache = {}
        seen = set()
        pids = set()
        stack = []
        for kit in kits:
            for bl in kit['bom'].bom_line_ids:
                stack.append((bl.product_id.id, 0, ()))
        guard = 0
        while stack:
            guard += 1
            if guard > 60000:
                raise UserError(
                    self.env._('Tree too deep/wide, explosion limited.'))
            pid, level, path = stack.pop()
            if pid in path or level > _CAP_MAX_LEVEL:
                continue
            pids.add(pid)
            if pid in seen:
                continue
            seen.add(pid)
            prod = Product.browse(pid)
            if not prod.exists():
                continue
            tmpl_id = prod.product_tmpl_id.id
            if pid in variant_bom_cache:
                bom = variant_bom_cache[pid]
            else:
                bom = Bom.search([('active', '=', True),
                                  ('product_id', '=', pid),
                                  ('company_id', '=', own_company)],
                                 limit=1, order='id')
                if not bom:
                    bom = Bom.search([('active', '=', True),
                                      ('product_id', '=', pid)],
                                     limit=1, order='id')
                if bom:
                    variant_bom_cache[pid] = bom
                else:
                    if tmpl_id not in tmpl_bom_cache:
                        tbom = Bom.search(
                            [('active', '=', True),
                             ('product_tmpl_id', '=', tmpl_id),
                             ('product_id', '=', False),
                             ('company_id', '=', own_company)],
                            limit=1, order='id')
                        if not tbom:
                            tbom = Bom.search(
                                [('active', '=', True),
                                 ('product_tmpl_id', '=', tmpl_id)],
                                limit=1, order='id')
                        tmpl_bom_cache[tmpl_id] = tbom
                    bom = tmpl_bom_cache[tmpl_id]
            if bom:
                for bl in bom.bom_line_ids:
                    stack.append(
                        (bl.product_id.id, level + 1, path + (pid,)))
        if not pids:
            return _shell(_blank_lists())

        scope_of_loc = {}
        for lid in stock_ids:
            scope_of_loc[lid] = 'stock'
        for lid in ncr_ids:
            scope_of_loc[lid] = 'ncr'
        for lid in spare_ids:
            scope_of_loc[lid] = 'spare'
        buckets = {'tekrmd': {}, 'other': {}, 'ncr': {}, 'spare': {}}
        lots = {}
        for rg in env_sudo['stock.quant'].read_group(
                [('location_id', 'in', list(scope_of_loc)),
                 ('quantity', '>', 0.0)],
                ['product_id', 'location_id', 'lot_id', 'quantity'],
                ['product_id', 'location_id', 'lot_id'], lazy=False):
            p = rg.get('product_id')
            l = rg.get('location_id')
            if not p or not l:
                continue
            qty = float(rg.get('quantity') or 0.0)
            if qty <= 0.0:
                continue
            loc_scope = scope_of_loc.get(l[0])
            if not loc_scope:
                continue
            if loc_scope == 'stock':
                key = 'tekrmd' if p[0] in pids else 'other'
            else:
                key = loc_scope
            per_loc = buckets[key].setdefault(p[0], {})
            per_loc[l[0]] = per_loc.get(l[0], 0.0) + qty
            lot = rg.get('lot_id')
            if lot:
                per_lot = lots.setdefault((key, p[0]), {})
                lot_name = str(lot[1])
                per_lot[lot_name] = per_lot.get(lot_name, 0.0) + qty

        used_loc_ids = {lid for bucket in buckets.values()
                        for loc_qty in bucket.values()
                        for lid in loc_qty}
        loc_names = {}
        if used_loc_ids:
            for loc in env_sudo['stock.location'].browse(
                    list(used_loc_ids)):
                loc_names[loc.id] = _loc_cname(loc) or ''
        all_pids = set()
        for bucket in buckets.values():
            all_pids.update(bucket)
        info = {}
        if all_pids:
            for pr in Product.browse(list(all_pids)).read(
                    ['default_code', 'name', 'uom_id', 'categ_id']):
                info[pr['id']] = pr
        # Count-list default order (user rule): category rank first,
        # then product code. Rank: Finished > Semi-Finished > Critical
        # > Commodity(Common) > Shop > Spare; anything else sorts last.
        def _categ_rank(cat_name):
            cn = (cat_name or '').lower()
            if 'semi' in cn:
                return 1
            if 'finish' in cn:
                return 0
            if 'critical' in cn:
                return 2
            if 'commod' in cn or 'common' in cn:
                return 3
            if 'shop' in cn:
                return 4
            if 'spare' in cn:
                return 5
            return 99

        lists = []
        for key in ('tekrmd', 'other', 'ncr', 'spare'):
            show_type = True
            rows = []
            for pid, loc_qty in buckets[key].items():
                pr = info.get(pid) or {}
                names = sorted({loc_names.get(lid, '')
                                for lid in loc_qty})
                names = [n for n in names if n]
                total = sum(loc_qty.values())
                total_disp = _disp_qty(total)
                uom = (pr.get('uom_id') or [False, ''])[1] or 'Units'
                if is_tr:
                    if uom == 'Units':
                        uom = 'Adet'
                else:
                    uom = _UOM_NAME_MAP.get(uom, uom)
                code = pr.get('default_code') or ''
                name = pr.get('name') or ''
                per_lot = lots.get((key, pid), {})
                if len(per_lot) == 1:
                    lot_text = next(iter(sorted(per_lot)))
                else:
                    lot_parts = []
                    for lot_name in sorted(per_lot):
                        lot_qty = per_lot[lot_name]
                        if float(lot_qty).is_integer() and int(
                                lot_qty) == 1:
                            lot_parts.append(lot_name)
                        else:
                            lot_parts.append('%s (%s)' % (
                                lot_name, _disp_qty(lot_qty)))
                    lot_text = ', '.join(lot_parts)
                row = {
                    'code': code,
                    'name': name,
                    'locs': names,
                    'qty': total_disp,
                    'uom': uom,
                    'qty_text': '%s %s' % (total_disp, uom),
                    'lots': lot_text,
                }
                if show_type:
                    categ = pr.get('categ_id')
                    cat_name = categ[1] if categ else ''
                    row['type_label'] = cat_name
                    row['categ_rank'] = _categ_rank(cat_name)
                rows.append(row)
            rows.sort(key=lambda r: (
                r.get('categ_rank', 99),
                (r['code'] or '').lower(),
                (r['name'] or '').lower()))
            for r in rows:
                r.pop('categ_rank', None)
            for idx, row in enumerate(rows, 1):
                row['no'] = idx
            lists.append({
                'key': key,
                'title': labels['scope_titles'][key],
                'headers': list(labels['tekrmd_headers']),
                'show_type': True,
                'rows': rows,
                'count': len(rows),
            })
        return _shell(lists)
