# -*- coding: utf-8 -*-
"""Shared helpers for the procurement plan / cost pages (Odoo 19).

Kaynak: matia (Odoo 15) ``matia_procurement_plan.py`` modul-seviye
helper'lari. 19 degisiklikleri:

- Hardcoded sirket ID (TR=1/US=2) YOK -> depo kodu / ulke / sira ile
  dinamik cozum (``_planning_company_ids``).
- Hardcoded kit BOM ``preferred_id`` YOK -> sadece isimle cozum.
- ``uom.category`` / ``category_id`` YOK (19'da model kaldirildi) ->
  dogrudan ``_compute_quantity`` denemesi, hata da raw qty.
- ``_sql_constraints`` yok (model dosyalarinda ``models.Constraint``).
- ``_mpp_load_pools`` hata yolundaki 5'li donus 6'li duzeltildi.
"""
import json
import logging
import math

from .capacity import _cap_company_ids as _planning_company_ids
from .capacity import _cap_search_kit_forest as _planning_search_kit_forest
from .capacity import _cap_tmpl_ids_by_name as _planning_tmpl_ids_by_name


_logger = logging.getLogger(__name__)


# UoM factor cache: (stock_uid, po_uid) -> factor. UoM factors are
# static master data; a server restart clears the cache.
_SPF_CACHE = {}


# Float-noise guard for display-only requirement math: e.g. 20 * 0.3 can
# evaluate to 6.000000000001, which would push math.ceil one unit up.
_PLANNING_FLOAT_EPS = 1e-9


# Kit BOMs: name-only resolution (15'teki preferred_id 19'da tutmaz).
# Order is the display order: Base, Outdoor, Seat, Screws last.
_PLANNING_KIT_BOMS = [
    {'key': 'base',
     'names': ['TekRMD Common Parts v2', 'TekRMD Common Parts']},
    {'key': 'outdoor',
     'names': ['TekRMD Outdoor Parts']},
    {'key': 'seat',
     'names': ['TekRMD Seat Parts']},
    {'key': 'screws',
     'names': ['TekRMD Common Screws']},
]

_PLANNING_MAX_LEVEL = 10

# Study slots: the Plan tab stores up to 10 named studies (slot 0..9).
_PLANNING_SLOT_COUNT = 10

# UoM display names are stored in the DB language (TR). The preview UI
# is English-only, so raw names like 'Adet' must never reach the client.
_PLANNING_UOM_NAME_MAP = {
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
    'Takim': 'Set',
    'takim': 'Set',
}


def _planning_uom_en(name):
    """English UoM label for the preview UI.

    @param name: raw uom.uom name from the DB (may be Turkish).
    @return: mapped English name, or the input unchanged when unknown.
    """
    if not name:
        return ''
    return _PLANNING_UOM_NAME_MAP.get(name, name)


def _planning_own_partner_ids(env_sudo):
    """Partner IDs of our own companies (never valid sellers).

    Inter-company POs list Matia TR/US as the vendor; the preview must
    skip those lines and use the latest purchase from a real supplier.

    @param env_sudo: sudo environment.
    @return: set of res.partner ids belonging to any company.
    """
    try:
        comps = env_sudo['res.company'].with_context(
            active_test=False).sudo().search_read([], ['partner_id'])
    except Exception:
        return set()
    own = set()
    for comp in comps or []:
        _p = comp.get('partner_id')
        if _p:
            own.add(_p[0] if isinstance(_p, (list, tuple)) else _p)
    return own


def _planning_require_internal(self):
    """Refuse portal/share callers before any sudo elevation.

    All RPC entry points funnel through `_planning_env_sudo`;
    checking here (on the CALLER env, never the sudo env) closes
    every sudo method to non-internal users at a single point.

    @param self: model recordset (caller env).
    @raise AccessError: caller is not an internal user.
    """
    from odoo.exceptions import AccessError as _AE
    if not self.env.user.has_group('base.group_user'):
        raise _AE('Internal users only.')


def _planning_env_sudo(self):
    """Sudo env covering all companies.

    @param self: model recordset.
    @return: sudo environment.
    """
    _planning_require_internal(self)
    all_company_ids = self.env['res.company'].with_context(
        active_test=False).sudo().search([]).ids
    return self.with_context(
        allowed_company_ids=all_company_ids,
        active_test=False,
    ).sudo().env


def _planning_can_create_docs(model):
    """True when the calling user may create RFQs/MOs (admins only).

    MUST be evaluated on the caller's own env (self.env), never on the
    sudo env: sudo would report the admin result for everybody.

    @param model: any recordset of this module, caller env.
    @return: True for base.group_system members, else False.
    """
    return bool(model.env.user.has_group('base.group_system'))


def _planning_line_uom_factor(line):
    """Factor converting a price per PO UoM to price per line UoM.

    @param line: procurement plan line record.
    @return: float factor (fail-safe 1.0).
    """
    try:
        last_uom = line.last_uom_id
        line_uom = line.uom_id
        if not last_uom or not line_uom:
            return 1.0
        if last_uom.id == line_uom.id:
            return 1.0
        return line_uom._compute_quantity(
            1.0, last_uom, round=False) or 1.0
    except Exception as exc:
        _logger.warning(
            'Planning UoM factor failed for line %s: %s; using 1.0',
            getattr(line, 'id', '?'), exc)
        return 1.0


def _planning_line_own_usd(line, ovr_map):
    """Effective own USD per line UoM (single price rule).

    THE price rule shared by the Plan totals and the supplier summary:
    a manual corrected USD price wins (never on manufactured lines),
    else the last-buy USD snapshot normalized to the line UoM, else 0.0.

    @param line: procurement plan line record (or False).
    @param ovr_map: _planning_price_overrides() map (or {}).
    @return: float own USD per line UoM.
    """
    _ov = (ovr_map or {}).get(
        line.product_id.id, {}) if line else {}
    try:
        _oprice = float(_ov.get('price') or 0.0)
    except (TypeError, ValueError):
        _oprice = 0.0
    if _oprice > 0 and (not line or line.route_type != 'make'):
        return _oprice
    if line and line.route_type in (
            'buy', 'subcontract', 'unknown'):
        try:
            return float(line.last_price_usd or 0.0) * \
                _planning_line_uom_factor(line)
        except (TypeError, ValueError):
            return 0.0
    return 0.0


def _planning_po_cents(own_per_unit, qty):
    """PO-value cents for one line (single rounding rule).

    Round-half-even to 2 decimals, then integer cents.

    @param own_per_unit: effective own USD per line UoM.
    @param qty: order quantity in the line UoM.
    @return: int cents.
    """
    try:
        _dollars = round(
            float(own_per_unit or 0.0) * float(qty or 0.0), 2)
    except (TypeError, ValueError):
        return 0
    return int(round(_dollars * 100))


def _planning_split_cents(total_cents, weights):
    """Split integer cents across parents, summing EXACTLY to total.

    Largest-remainder on contribution weights (ties by parent id).

    @param total_cents: int cents to distribute (>= 0).
    @param weights: [(parent id, contribution float)].
    @return: {parent id: int cents}.
    """
    _items = [(pp, float(w or 0.0)) for pp, w in (weights or [])]
    _items = [(pp, w) for pp, w in _items if w > 0]
    if not _items or total_cents <= 0:
        return {pp: 0 for pp, _w in _items}
    _tot = sum(w for _pp, w in _items)
    if _tot <= 0:
        return {pp: 0 for pp, _w in _items}
    _base = {}
    _frac = []
    _assigned = 0
    for pp, w in _items:
        _exact = total_cents * w / _tot
        _b = int(math.floor(_exact))
        _base[pp] = _b
        _assigned += _b
        _frac.append((_exact - _b, pp))
    _frac.sort(key=lambda r: (-r[0], r[1]))
    _left = total_cents - _assigned
    _i = 0
    while _left > 0 and _frac:
        _base[_frac[_i % len(_frac)][1]] += 1
        _left -= 1
        _i += 1
    return _base


def _planning_retain_push_cents(net_cents, want_w, push_w):
    """Split net cents into (retained, pushed) want/push buckets.

    @param net_cents: int net cents of the row.
    @param want_w: entry-demand weight (retained side).
    @param push_w: total parent-contribution weight (pushed side).
    @return: (retained cents, pushed cents).
    """
    try:
        _net = int(net_cents or 0)
    except (TypeError, ValueError):
        return (0, 0)
    try:
        _w = float(want_w or 0.0)
        _p = float(push_w or 0.0)
    except (TypeError, ValueError):
        _w, _p = 0.0, 0.0
    _tot = _w + _p
    if _net <= 0 or _tot <= 0:
        return (_net if _net > 0 else 0, 0)
    _exact_r = _net * _w / _tot
    _exact_p = _net * _p / _tot
    _fr = int(math.floor(_exact_r))
    _fp = int(math.floor(_exact_p))
    _left = _net - _fr - _fp
    if _left > 0:
        if (_exact_p - _fp) > (_exact_r - _fr):
            _fp += _left
        else:
            _fr += _left
    return (_fr, _fp)


def _planning_stock_per_po_factor(env_sudo, stock_uom_id, po_uom_id):
    """Stock-UoM units per one purchase-UoM unit (fail-safe 1.0).

    @param env_sudo: sudo environment.
    @param stock_uom_id: uom.uom id of the stock/line unit.
    @param po_uom_id: uom.uom id of the purchase (commercial) unit.
    @return: float factor.
    """
    if not stock_uom_id or not po_uom_id:
        return 1.0
    if stock_uom_id == po_uom_id:
        return 1.0
    key = (stock_uom_id, po_uom_id)
    cached = _SPF_CACHE.get(key)
    if cached is not None:
        return cached
    try:
        Uom = env_sudo['uom.uom']
        stock = Uom.browse(stock_uom_id)
        pou = Uom.browse(po_uom_id)
        if not stock.exists() or not pou.exists():
            return 1.0
        factor = float(pou._compute_quantity(
            1.0, stock, round=False)) or 1.0
    except Exception:
        return 1.0
    _SPF_CACHE[key] = factor
    return factor


def _planning_fx_rate(env_sudo, cur_id, to_id, company, day, cache):
    """Historical FX rate with a per-call cache.

    ``_convert`` is linear in the amount (with round=False), so one
    rate lookup per (currency, day, company) serves the whole loop
    exactly. The company is part of the key: rates are stored
    per-company and a rate computed for one company must never be
    reused for another.

    @param env_sudo: sudo environment.
    @param cur_id: source currency id.
    @param to_id: target currency id.
    @param company: res.company record (rate context).
    @param day: date for the historical rate.
    @param cache: dict reused across the loop.
    @return: float rate, or False when no usable rate exists (never a
        silent 0.0: callers carry False like an unpriced line).
    """
    _co_id = getattr(company, 'id', company) or False
    key = (cur_id, to_id, _co_id, str(day))
    rate = cache.get(key)
    if rate is None:
        try:
            cur_rec = env_sudo['res.currency'].browse(cur_id)
            to_rec = env_sudo['res.currency'].browse(to_id)
            rate = float(cur_rec._convert(
                1.0, to_rec, company, day, round=False))
        except Exception:
            rate = False
        cache[key] = rate
    return rate


def _planning_fx_unverified(line, usd_id):
    """True when a non-USD last price has no verified USD value.

    Read-time detector for the never-silent-0 policy: a positive last
    price in a foreign currency with a zero USD snapshot means the
    historical conversion failed (a genuine conversion can never
    yield exactly 0.0 from a positive amount).

    @param line: planning plan line record.
    @param usd_id: USD res.currency id (or False when USD is missing).
    @return: bool.
    """
    try:
        price = float(line.last_price or 0.0)
    except (TypeError, ValueError):
        return False
    if price <= 0:
        return False
    cur = line.last_currency_id
    if not cur:
        return False
    if usd_id and cur.id == usd_id:
        return False
    try:
        return not float(line.last_price_usd or 0.0) > 0
    except (TypeError, ValueError):
        return True


def _planning_norm_bom_qty(bl):
    """BOM-line qty expressed in the child's stock UoM (fail-safe raw).

    19 NOTU: 15'teki ``category_id`` kontrolu YOK (19'da
    ``uom.category`` kaldirildi); dogrudan ``_compute_quantity``
    denenir, olmazsa raw qty kullanilir.

    @param bl: mrp.bom.line record.
    @return: float qty in the child stock UoM.
    """
    try:
        raw = float(bl.product_qty or 1.0)
    except (TypeError, ValueError):
        return 1.0
    try:
        line_uom = bl.product_uom_id
        stock_uom = bl.product_id.uom_id
        if not line_uom or not stock_uom:
            return raw
        if line_uom.id == stock_uom.id:
            return raw
        return line_uom._compute_quantity(
            raw, stock_uom, round=False) or raw
    except Exception as exc:
        _logger.warning(
            'Planning UoM: normalizing BOM line %s failed: %s; '
            'using raw qty',
            getattr(bl, 'id', '?'), exc)
        return raw


def _planning_tr_stock_locs(env_sudo):
    """WHTR/Stock% internal locations (excluding NCR).

    @param env_sudo: sudo environment.
    @return: (stock_ids, ncr_ids).
    """
    tr_id, _us_id = _planning_company_ids(env_sudo)
    locs = env_sudo['stock.location'].search([('usage', '=', 'internal')])
    stock, ncr = [], []
    for loc in locs:
        try:
            cname = loc.complete_name or loc.name or ''
        except Exception:
            cname = ''
        try:
            cid = loc.company_id.id if loc.company_id else False
        except Exception:
            cid = False
        if 'WHTR' in cname or (tr_id and cid == tr_id):
            if 'NCR' in cname:
                ncr.append(loc.id)
            elif cname.startswith('WHTR/Stock'):
                stock.append(loc.id)
    return stock, ncr


def _planning_us_stock_locs(env_sudo):
    """WHUS/Stock% internal locations (excluding NCR).

    @param env_sudo: sudo environment.
    @return: stock_ids list.
    """
    _tr_id, us_id = _planning_company_ids(env_sudo)
    locs = env_sudo['stock.location'].search([('usage', '=', 'internal')])
    stock = []
    for loc in locs:
        try:
            cname = loc.complete_name or loc.name or ''
        except Exception:
            cname = ''
        try:
            cid = loc.company_id.id if loc.company_id else False
        except Exception:
            cid = False
        if ('WHUS' in cname or (us_id and cid == us_id)) \
                and 'NCR' not in cname \
                and cname.startswith('WHUS/Stock'):
            stock.append(loc.id)
    return stock


def _planning_stock_split(env_sudo, pids):
    """TR + US on-hand/reserved per product (NCR excluded, both sides).

    @param env_sudo: sudo environment.
    @param pids: product IDs.
    @return: {pid: (oh_tr, rs_tr, oh_us, rs_us)} floats.
    """
    res = {}
    pids = [p for p in (pids or []) if p]
    if not pids:
        return res
    tr_locs = _planning_tr_stock_locs(env_sudo)[0]
    us_locs = _planning_us_stock_locs(env_sudo)
    if not (tr_locs or us_locs):
        _logger.warning(
            'Planning stock split: no TR/US stock locations resolved '
            'for %d product(s); avail falls back to 0 (over-order '
            'risk).', len(pids))
    if tr_locs:
        for sq in env_sudo['stock.quant'].read_group(
                [('product_id', 'in', pids),
                 ('location_id', 'in', tr_locs)],
                ['product_id', 'quantity', 'reserved_quantity'],
                ['product_id']):
            pid = sq['product_id'][0]
            cur = res.setdefault(pid, [0.0, 0.0, 0.0, 0.0])
            cur[0] = float(sq.get('quantity') or 0.0)
            cur[1] = float(sq.get('reserved_quantity') or 0.0)
    if us_locs:
        for sq in env_sudo['stock.quant'].read_group(
                [('product_id', 'in', pids),
                 ('location_id', 'in', us_locs)],
                ['product_id', 'quantity', 'reserved_quantity'],
                ['product_id']):
            pid = sq['product_id'][0]
            cur = res.setdefault(pid, [0.0, 0.0, 0.0, 0.0])
            cur[2] = float(sq.get('quantity') or 0.0)
            cur[3] = float(sq.get('reserved_quantity') or 0.0)
    return {pid: tuple(v) for pid, v in res.items()}


def _planning_scoped_avail(pid, ovr_map, oh_tr, rs_tr, oh_us, rs_us):
    """Company-scoped free stock for netting (pool or single side).

    The manual Prices location doubles as the netting scope: a TR
    located product nets only TR free stock (US stays visible as
    info), a US located product nets only US free stock, and a
    location-less product keeps the pooled behaviour.

    @param pid: product.product ID.
    @param ovr_map: _planning_price_overrides() map (or {}).
    @param oh_tr: TR on-hand qty.
    @param rs_tr: TR reserved qty.
    @param oh_us: US on-hand qty.
    @param rs_us: US reserved qty.
    @return: (scoped, other) free qtys; other is info-only, never netted.
    """
    try:
        _free_tr = max(0.0, float(oh_tr or 0.0) - float(rs_tr or 0.0))
    except (TypeError, ValueError):
        _free_tr = 0.0
    try:
        _free_us = max(0.0, float(oh_us or 0.0) - float(rs_us or 0.0))
    except (TypeError, ValueError):
        _free_us = 0.0
    _loc = (ovr_map or {}).get(pid, {}).get('location')
    if _loc == 'tr':
        return _free_tr, _free_us
    if _loc == 'us':
        return _free_us, _free_tr
    return _free_tr + _free_us, 0.0


def _planning_allocate_score(items, counts):
    """Score one count vector against the ideal millimetres.

    @param items: [(pid, size_mm, ideal_mm)] ID-sorted, size > 0.
    @param counts: [units] parallel to items.
    @return: (used_mm, penalty, over_cap).
    """
    used = 0
    penalty = 0.0
    over = []
    for (_pid, _size, _ideal), _n in zip(items, counts):
        _mm = _n * _size
        used += _mm
        if _ideal > 0.0:
            _d = (_mm - _ideal) / _ideal
            penalty += _d * _d
        elif _mm > 0:
            penalty += float(_mm) * float(_mm)
        if _n > int(math.ceil(_ideal / _size - 1e-9)):
            over.append(_pid)
    return used, penalty, over


def _planning_allocate_fallback(total, items, caps):
    """Largest-remainder handout (pre-exact policy), same result shape.

    @param total: pool mm (int, >= 0).
    @param items: [(pid, size_mm, ideal_mm)] ID-sorted, size > 0.
    @param caps: [max units] parallel to items.
    @return: same dict shape as _planning_allocate_exact.
    """
    quotas = [_ideal / _size for (_pid, _size, _ideal) in items]
    counts = []
    for (_q, _cap, (_pid, _size, _ideal)) in zip(quotas, caps, items):
        _n = int(math.floor(_q)) if _q > 0 else 0
        counts.append(min(max(0, _n), _cap, total // _size))
    if total - sum(n * s for n, (_p, s, _i) in zip(counts, items)) > 0:
        order = sorted(
            range(len(items)),
            key=lambda i: (-(quotas[i] - math.floor(quotas[i])),
                           -items[i][2]))
        for _i in order:
            while counts[_i] < caps[_i] and \
                    total - sum(n * s for n, (_p, s, _ii)
                                in zip(counts, items)) >= items[_i][1]:
                counts[_i] += 1
    used, penalty, over = _planning_allocate_score(items, counts)
    return {'allocation': {pid: n for (pid, _s, _i), n in
                           zip(items, counts)},
            'used_mm': used, 'waste_mm': total - used,
            'penalty': penalty, 'over_cap': over}


def _planning_allocate_exact(total_stock, parents, waste_band=0, slack=1,
                             ops_budget=2000000):
    """Split one shared pool by exact bounded enumeration (display only).

    @param total_stock: shared pool in mm (float ok, rounded to int).
    @param parents: [{'id': pid, 'size': usage_mm, 'ideal_mm': fair mm}].
    @param waste_band: tie-zone width in mm (default 0).
    @param slack: extra units above ceil(ideal / size) allowed.
    @param ops_budget: max combos * parents for the exact search.
    @return: {'allocation': {pid: int}, 'used_mm': int,
        'waste_mm': int, 'penalty': float, 'over_cap': [pid]}.
    """
    try:
        total = max(0, int(round(float(total_stock or 0.0))))
    except (TypeError, ValueError):
        total = 0
    try:
        band = max(0, int(waste_band))
    except (TypeError, ValueError):
        band = 200
    try:
        slack = max(0, int(slack or 0))
    except (TypeError, ValueError):
        slack = 0
    items = []
    for _p in parents or []:
        try:
            _pid = _p.get('id')
            _size = int(round(float(_p.get('size') or 0.0)))
            _ideal = float(_p.get('ideal_mm') or 0.0)
        except (TypeError, ValueError, AttributeError):
            continue
        if _pid is None or _size <= 0:
            continue
        items.append((_pid, _size, max(0.0, _ideal)))
    try:
        items.sort(key=lambda r: r[0])
    except TypeError:
        items.sort(key=lambda r: str(r[0]))
    empty = {pid: 0 for (pid, _s, _i) in items}
    if not items or total <= 0:
        return {'allocation': empty, 'used_mm': 0, 'waste_mm': total,
                'penalty': 0.0, 'over_cap': []}
    caps = []
    for (_pid, _size, _ideal) in items:
        _cap = int(math.ceil(_ideal / _size - 1e-9)) + slack
        caps.append(min(max(0, _cap), total // _size))
    combos = 1
    for _c in caps:
        combos *= (_c + 1)
        if combos * len(items) > ops_budget:
            return _planning_allocate_fallback(total, items, caps)
    sizes = [_s for (_p, _s, _i) in items]
    counts = [0] * len(items)
    best_in = None
    best_out = None

    def _walk(_i, _used):
        """Depth-first count enumeration with over-use pruning."""
        nonlocal best_in, best_out
        if _i >= len(items):
            _used_l, _pen_l, _over_l = _planning_allocate_score(
                items, counts)
            _waste = total - _used_l
            if _waste <= band:
                if best_in is None or _pen_l < best_in[0]:
                    best_in = (_pen_l, list(counts))
            elif best_out is None or (_waste, _pen_l) < (
                    best_out[0], best_out[1]):
                best_out = (_waste, _pen_l, list(counts))
            return
        for _n in range(caps[_i] + 1):
            _nu = _used + _n * sizes[_i]
            if _nu > total:
                break
            counts[_i] = _n
            _walk(_i + 1, _nu)
        counts[_i] = 0

    _walk(0, 0)
    _final = best_in[1] if best_in is not None else best_out[2]
    used, penalty, over = _planning_allocate_score(items, _final)
    return {'allocation': {pid: n for (pid, _s, _i), n in
                           zip(items, _final)},
            'used_mm': used, 'waste_mm': total - used,
            'penalty': penalty, 'over_cap': over}


def _planning_par_notes(par_count, contrib, edges, codes):
    """Build short 'used elsewhere' tooltips for shared children.

    @param par_count: {child id: distinct net-contributing parents}.
    @param contrib: {(parent id, child id): net units pushed}.
    @param edges: {parent id: {child id: usage qty}}.
    @param codes: {product id: short ASCII code for display}.
    @return: {child id: 'Also used in: CODE xQTY, ...'}.
    """
    notes = {}
    for _cc, _n in (par_count or {}).items():
        try:
            _ok = int(_n) > 1
        except (TypeError, ValueError):
            continue
        if not _ok:
            continue
        _rows = []
        for (_pp, _c2), _ct in (contrib or {}).items():
            if _c2 != _cc:
                continue
            try:
                _pushed = float(_ct or 0.0)
            except (TypeError, ValueError):
                continue
            if _pushed <= 0:
                continue
            try:
                _q = float((edges.get(_pp, {}) or {}).get(_cc, 0.0))
            except (TypeError, ValueError):
                _q = 0.0
            _qi = int(_q)
            _qs = str(_qi) if _q == _qi else str(round(_q, 2))
            _code = codes.get(_pp) or ('id%s' % _pp)
            _rows.append((_code, '%s x%s' % (_code, _qs)))
        if not _rows:
            continue
        _rows.sort(key=lambda r: r[0])
        _segs = [r[1] for r in _rows[:10]]
        if len(_rows) > 10:
            _segs.append('+%s more' % (len(_rows) - 10))
        notes[_cc] = ('Also used in: ' + ', '.join(
            _segs)).replace('"', "'")
    return notes


def _planning_load_pools(pool_json):
    """Parse a stored bottom-up producible snapshot.

    @param pool_json: content of producible_json.
    @return: (pool, branch, share, driver, notes, par_n). Unparseable
        input yields empty dicts so callers fall back to the legacy
        own-stock formula.
    """
    try:
        data = json.loads(pool_json or '{}')
    except ValueError:
        return {}, {}, {}, {}, {}, {}
    pool = {}
    try:
        for _k, _v in (data.get('pool') or {}).items():
            pool[int(_k)] = float(_v)
    except (TypeError, ValueError):
        pass
    branch = {}
    for _k, _v in (data.get('branch') or {}).items():
        try:
            _p, _c = str(_k).split('>')
            branch[(int(_p), int(_c))] = int(_v)
        except (TypeError, ValueError):
            continue
    share = {}
    for _k, _v in (data.get('share') or {}).items():
        try:
            _p, _c = str(_k).split('>')
            _pct, _n = list(_v)[:2]
            share[(int(_p), int(_c))] = (float(_pct), int(_n))
        except (TypeError, ValueError):
            continue
    driver = {}
    for _k, _v in (data.get('driver') or {}).items():
        try:
            driver[int(_k)] = int(_v)
        except (TypeError, ValueError):
            continue
    notes = {}
    for _k, _v in (data.get('par_note') or {}).items():
        try:
            notes[int(_k)] = str(_v)
        except (TypeError, ValueError):
            continue
    par_n = {}
    for _k, _v in (data.get('par_n') or {}).items():
        try:
            par_n[int(_k)] = int(_v)
        except (TypeError, ValueError):
            continue
    return pool, branch, share, driver, notes, par_n


def _planning_find_kit_boms(env_sudo):
    """Find the 4 kit BOMs by template name (active only).

    @param env_sudo: sudo environment.
    @return: [{'key', 'bom'}] list in display order.
    """
    found = []
    for cfg in _PLANNING_KIT_BOMS:
        bom = False
        for n in cfg['names']:
            tids = _planning_tmpl_ids_by_name(env_sudo, n, '=')
            if not tids:
                continue
            bom = env_sudo['mrp.bom'].search(
                [('active', '=', True),
                 ('product_tmpl_id', 'in', tids)],
                limit=1, order='id')
            if bom:
                break
        if not bom:
            for n in cfg['names']:
                tids = _planning_tmpl_ids_by_name(env_sudo, n, 'ilike')
                bom = env_sudo['mrp.bom'].search([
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


def _planning_browse_plan(env_sudo, plan_id):
    """Browse one planning plan with validated reference (fail-fast).

    @param env_sudo: sudo environment.
    @param plan_id: database id (int-like; bool/None/'' rejected).
    @return: plan record.
    @raise UserError: on invalid reference or missing plan.
    """
    from odoo.exceptions import UserError as _UE
    from odoo import _ as _T
    if isinstance(plan_id, bool) or plan_id in (None, ''):
        raise _UE(_T('Invalid plan reference.'))
    try:
        pid = int(plan_id)
    except (TypeError, ValueError):
        raise _UE(_T('Invalid plan reference.'))
    if pid <= 0:
        raise _UE(_T('Invalid plan reference.'))
    plan = env_sudo['matiamobility.planning.plan'].browse(pid)
    if not plan.exists():
        raise _UE(_T('Plan not found.'))
    return plan


def _planning_parse_targets(raw, cast=int):
    """Parse a target_json payload into {pid: qty} (fail-safe).

    Non-dict payloads (null/list/string) and non-numeric rows are
    skipped instead of raising: the stored JSON may predate the
    current code or be hand-edited.

    @param raw: json.loads() result (or anything).
    @param cast: int (Needed, plan) or float caller choice.
    @return: {int pid: positive qty} dict.
    """
    if not isinstance(raw, dict):
        return {}
    out = {}
    for _k, _v in raw.items():
        try:
            _pid = int(_k)
            _qty = cast(_v)
        except (TypeError, ValueError):
            continue
        if _pid > 0 and _qty > 0:
            out[_pid] = _qty
    return out


def _planning_edge_add(edges, parent_pid, child_pid, qty):
    """First-wins edge insert with a conflict log.

    The explosion can reach the same (parent, child) pair through
    several paths; every path resolves the same parent BOM, so the
    quantity is identical and the first insert wins. When it is not
    (two BOM revisions resolving differently), the conflict is logged
    and the first value is kept: quantities never change silently.

    @param edges: {parent pid: {child pid: qty per parent unit}}.
    @param parent_pid: parent product id.
    @param child_pid: child product id.
    @param qty: BOM quantity per parent unit.
    @return: True when the edge was (first) inserted, False when an
        identical edge already existed or a conflict kept the old one.
    """
    try:
        _q = float(qty or 0.0)
    except (TypeError, ValueError):
        return False
    _kids = edges.setdefault(parent_pid, {})
    if child_pid in _kids:
        try:
            _old = float(_kids[child_pid] or 0.0)
        except (TypeError, ValueError):
            _old = 0.0
        if abs(_old - _q) > 1e-9:
            _logger.warning(
                'Planning explode: conflicting BOM qty for %s -> %s '
                '(%s vs %s); keeping the first.',
                parent_pid, child_pid, _old, _q)
        return False
    _kids[child_pid] = _q
    return True


def _planning_clean_int_targets(raw, env_sudo):
    """Needed quantities with whole-number enforcement (no truncation).

    Entry screens count devices, so fractions are rejected at entry
    with a message instead of being silently floored (int(float())
    used to turn 2.9 into 2 without telling anyone).

    @param raw: {product_id: qty} client payload (str or int keys).
    @param env_sudo: sudo environment (for the product code in the
        error message).
    @return: {str(pid): int qty} clean map.
    @raise UserError: names the first fractional product.
    """
    from odoo import _
    from odoo.exceptions import UserError

    if not isinstance(raw, dict):
        return {}
    pairs = []
    for _k, _v in raw.items():
        try:
            _pid = int(_k)
        except (TypeError, ValueError):
            continue
        try:
            _f = float(_v)
        except (TypeError, ValueError):
            continue
        if _pid > 0 and _f > 0:
            pairs.append((_pid, _f))
    bad = [(p, f) for p, f in pairs
           if abs(f - round(f)) > 1e-9]
    if bad:
        bad.sort()
        _codes = {}
        try:
            for _pr in env_sudo['product.product'].browse(
                    [p for p, _f in bad]).read(
                        ['default_code', 'name']):
                _codes[_pr['id']] = (
                    _pr.get('default_code') or _pr.get('name')
                    or str(_pr['id']))
        except Exception:
            _codes = {}
        _pid, _f = bad[0]
        raise UserError(env_sudo._(
            'Quantity for %(code)s must be a whole number '
            '(got %(qty)s). Fractions are not rounded silently.') % {
                'code': _codes.get(_pid, str(_pid)),
                'qty': ('%g' % _f),
            })
    return {str(p): int(round(f)) for p, f in pairs}


def _planning_price_overrides(env_sudo, pids=None):
    """Manual price/location overrides, keyed by product ID.

    @param env_sudo: sudo environment.
    @param pids: optional product ID list (None = all rows).
    @return: {pid: {'price': float, 'location': 'tr'/'us'/False}}.
    """
    res = {}
    model_names = ('matiamobility.planning.price.override',
                   'matia.procurement.price.override')
    rows = None
    for mname in model_names:
        try:
            dom = [('product_id', 'in', list(pids))] if pids else []
            rows = env_sudo[mname].search_read(
                dom, ['product_id', 'corrected_price_usd', 'location'])
            break
        except Exception:
            continue
    for row in rows or []:
        _pp = row.get('product_id')
        if not _pp:
            continue
        res[_pp[0]] = {
            'price': float(row.get('corrected_price_usd') or 0.0),
            'location': row.get('location') or False,
        }
    return res


def _planning_override_company(env_sudo):
    """Purchase-location codes to company IDs (dynamic).

    @param env_sudo: sudo environment.
    @return: {'tr': id, 'us': id}.
    """
    tr_id, us_id = _planning_company_ids(env_sudo)
    return {'tr': tr_id, 'us': us_id}


def _planning_last_buy_scope(env_sudo, ovr_map):
    """Per-product last-buy company scope from manual locations.

    @param env_sudo: sudo environment.
    @param ovr_map: _planning_price_overrides() map.
    @return: {pid: res.company ID} for rows with a location.
    """
    comp = _planning_override_company(env_sudo)
    return {pid: comp[o.get('location')]
            for pid, o in (ovr_map or {}).items()
            if o.get('location') in comp and comp[o.get('location')]}


def _planning_resolve_bom(env_sudo, pid, tmpl_id, overrides=None,
                           cache=None):
    """Single BOM for a product, honoring the manual location.

    Without a location the legacy searches run unchanged (variant
    first, then template). With a location, the same company's BOM
    wins first (variant, then template); otherwise the legacy search
    is the fallback so shared company-False BOMs keep working.

    @param env_sudo: sudo environment.
    @param pid: product.product ID (0/None for template-only callers).
    @param tmpl_id: product.template ID.
    @param overrides: _planning_price_overrides() map (optional).
    @param cache: {(tmpl_id, pid, company): bom_id or False} dict.
    @return: mrp.bom recordset (empty when no BOM exists).
    """
    Bom = env_sudo['mrp.bom']
    co = None
    if overrides:
        loc = (overrides.get(pid) or {}).get('location')
        co = _planning_override_company(env_sudo).get(loc)
    ckey = (tmpl_id, pid or 0, co or 0)
    if cache is not None and ckey in cache:
        bid = cache[ckey]
        return Bom.browse(bid) if bid else Bom
    bom = Bom
    if co:
        bom = Bom.search([
            ('product_id', '=', pid),
            ('company_id', '=', co),
            ('active', '=', True),
        ], limit=1, order='id')
        if not bom and tmpl_id:
            bom = Bom.search([
                ('product_tmpl_id', '=', tmpl_id),
                ('product_id', '=', False),
                ('company_id', '=', co),
                ('active', '=', True),
            ], limit=1, order='id')
    if not bom and pid:
        bom = Bom.search([
            ('product_id', '=', pid),
            ('active', '=', True),
        ], limit=1, order='id')
    if not bom and tmpl_id:
        bom = Bom.search([
            ('product_tmpl_id', '=', tmpl_id),
            ('active', '=', True),
        ], limit=1, order='id')
    if cache is not None:
        cache[ckey] = bom.id if bom else False
    return bom


def _planning_kit_tmpl_ids(env_sudo, tmpl_ids):
    """Template IDs sold as kits (active phantom BOM).

    @param env_sudo: sudo environment.
    @param tmpl_ids: product.template IDs.
    @return: set of template IDs having a phantom BOM.
    """
    tids = [t for t in (tmpl_ids or []) if t]
    if not tids:
        return set()
    try:
        rows = env_sudo['mrp.bom'].search_read(
            [('product_tmpl_id', 'in', tids),
             ('active', '=', True),
             ('type', '=', 'phantom')],
            ['product_tmpl_id'])
    except Exception:
        return set()
    return {r['product_tmpl_id'][0] for r in (rows or [])
            if r.get('product_tmpl_id')}


def _planning_subcontract_tmpl_ids(env_sudo, tmpl_ids):
    """Templates owning at least one ACTIVE subcontract BOM (bulk).

    Deliberately fail-fast (no try/except): a silent empty set would
    misclassify subcontract products.

    @param env_sudo: sudo environment.
    @param tmpl_ids: product.template IDs.
    @return: set of template IDs.
    """
    tids = [t for t in (tmpl_ids or []) if t]
    if not tids:
        return set()
    out = set()
    for i in range(0, len(tids), 200):
        rows = env_sudo['mrp.bom'].search_read(
            [('product_tmpl_id', 'in', tids[i:i + 200]),
             ('active', '=', True),
             ('type', '=', 'subcontract')],
            ['product_tmpl_id'])
        out.update(r['product_tmpl_id'][0] for r in (rows or [])
                   if r.get('product_tmpl_id'))
    return out


def _planning_classify_route(route_names, purchase_ok=False,
                             has_subcontract_bom=False):
    """One product's route key (Subcontract BOM > Manufacture > ...).

    @param route_names: list of stock.route names (19 adi; 15'te
        stock.location.route idi), ALWAYS in
        source language (English): callers must read them with
        lang='en_US'.
    @param purchase_ok: fallback when no route matches.
    @param has_subcontract_bom: True when the template owns an
        active subcontract BOM; wins over every route.
    @return: 'buy' / 'subcontract' / 'make' / 'unknown'.
    """
    if has_subcontract_bom:
        return 'subcontract'
    names = [n or '' for n in (route_names or [])]
    if any('Manufacture' in n for n in names):
        return 'make'
    if any('Subcontract' in n for n in names):
        return 'subcontract'
    if any('Buy' in n for n in names):
        return 'buy'
    return 'buy' if purchase_ok else 'unknown'


def _planning_product_routes(env_sudo, pids):
    """Route keys for products (template routes).

    @param env_sudo: sudo environment.
    @param pids: product.product IDs.
    @return: {pid: route} (missing products omitted).
    """
    out = {}
    prods = env_sudo['product.product'].browse(
        [p for p in (pids or []) if p])
    tmpl_of = {}
    for pr in prods:
        if not pr.exists():
            continue
        tmpl = pr.product_tmpl_id
        tmpl_of[pr.id] = tmpl.id if tmpl else False
    sub_tmpls = _planning_subcontract_tmpl_ids(
        env_sudo, list(set(tmpl_of.values())))
    for pr in prods:
        if pr.id not in tmpl_of:
            continue
        tmpl = pr.product_tmpl_id
        out[pr.id] = _planning_classify_route(
            tmpl.route_ids.with_context(
                lang='en_US').mapped('name'),
            tmpl.purchase_ok,
            tmpl_of[pr.id] in sub_tmpls)
    return out


def _planning_company_bom_types(env_sudo, tmpl_ids, company_id):
    """Active BOM types per template visible to one company (bulk).

    Visibility mirrors Odoo sharing: company-less BOMs are shared,
    otherwise only the owning company's BOMs count.

    @param env_sudo: sudo environment.
    @param tmpl_ids: product.template IDs.
    @param company_id: res.company ID.
    @return: {tmpl_id: set(types)}.
    """
    tids = [t for t in (tmpl_ids or []) if t]
    out = {}
    if not tids or not company_id:
        return out
    for i in range(0, len(tids), 200):
        rows = env_sudo['mrp.bom'].search_read(
            [('product_tmpl_id', 'in', tids[i:i + 200]),
             ('active', '=', True),
             ('company_id', 'in', [False, company_id])],
            ['product_tmpl_id', 'type'])
        for r in rows or []:
            _pt = r.get('product_tmpl_id')
            if _pt:
                out.setdefault(_pt[0], set()).add(r.get('type'))
    return out


def _planning_company_seller_tmpls(env_sudo, tmpl_ids, company_id):
    """Templates with a seller line visible to one company (bulk).

    @param env_sudo: sudo environment.
    @param tmpl_ids: product.template IDs.
    @param company_id: res.company ID.
    @return: set of template IDs.
    """
    tids = [t for t in (tmpl_ids or []) if t]
    out = set()
    if not tids or not company_id:
        return out
    for i in range(0, len(tids), 200):
        rows = env_sudo['product.supplierinfo'].search_read(
            [('product_tmpl_id', 'in', tids[i:i + 200]),
             ('company_id', 'in', [False, company_id])],
            ['product_tmpl_id'])
        out.update(r['product_tmpl_id'][0] for r in (rows or [])
                   if r.get('product_tmpl_id'))
    return out


def _planning_location_routes(env_sudo, tmpl_ids, location):
    """Per-location route overrides for templates (bulk).

    Only when a location is set: company-visible evidence decides.
    Templates with no company-visible evidence return NO entry.

    @param env_sudo: sudo environment.
    @param tmpl_ids: product.template IDs.
    @param location: 'tr' / 'us' (anything else -> {}).
    @return: {tmpl_id: route} (only overridden templates).
    """
    company_id = _planning_override_company(env_sudo).get(
        (location or '').lower())
    tids = [t for t in (tmpl_ids or []) if t]
    if not company_id or not tids:
        return {}
    bom_types = _planning_company_bom_types(env_sudo, tids, company_id)
    seller_tmpls = _planning_company_seller_tmpls(
        env_sudo, tids, company_id)
    out = {}
    for tmpl in env_sudo['product.template'].browse(tids):
        if not tmpl.exists():
            continue
        names = tmpl.route_ids.with_context(
            lang='en_US').mapped('name') or []
        types = bom_types.get(tmpl.id, set())
        if 'subcontract' in types:
            out[tmpl.id] = 'subcontract'
            continue
        if 'normal' in types and any(
                'Manufacture' in (n or '') for n in names):
            out[tmpl.id] = 'make'
            continue
        if tmpl.id in seller_tmpls and (
                any('Buy' in (n or '') for n in names)
                or tmpl.purchase_ok):
            out[tmpl.id] = 'buy'
    return out
