# -*- coding: utf-8 -*-
"""Prices tab: quantity-independent overview + override CRUD (19).

Kaynak: matia (Odoo 15) ``matia.procurement.plan`` 4b dilimi.
``_inherit`` ile ayni modele eklenir. ``uom_po_id`` 19'da teyit
edilecek alanlardandir (kurulum oncesi ``fields_get`` ile dogrulanir).
"""
import logging
import math

from odoo import api, models, _
from odoo.exceptions import UserError

from .procurement_helpers import (
    _planning_browse_plan,
    _planning_env_sudo,
    _planning_find_kit_boms,
    _planning_kit_tmpl_ids,
    _planning_last_buy_scope,
    _planning_location_routes,
    _planning_price_overrides,
    _planning_product_routes,
    _planning_resolve_bom,
    _planning_stock_per_po_factor,
    _planning_subcontract_tmpl_ids,
    _planning_uom_en,
)


_logger = logging.getLogger(__name__)


class MatiamobilityPlanningPrices(models.Model):
    """Prices tab data + manual override CRUD."""

    _inherit = 'matiamobility.planning.plan'

    @api.model
    def get_price_overview(self, plan_id=False):
        """Every product in the 4 kit BOMs down to the lowest level.

        Quantity-independent: identity, automatic type from routes,
        last purchase info, stored manual overrides.

        @param plan_id: optional plan (sellers prefer its lines).
        @return: {'items': [...], 'count': int, 'override_count': int}.
        """
        env_sudo = _planning_env_sudo(self)
        plan = _planning_browse_plan(env_sudo, plan_id) if plan_id \
            else False
        if not plan or not plan.exists():
            plan = env_sudo['matiamobility.planning.plan'].search(
                [], order='id desc', limit=1)
        if not plan:
            company = env_sudo.company
            seq = env_sudo['ir.sequence'].sudo().next_by_code(
                'matiamobility.planning.plan') or _('MPP')
            try:
                plan = env_sudo['matiamobility.planning.plan'].create({
                    'name': seq,
                    'company_id': company.id,
                    'state': 'draft',
                    'target_json': '{}',
                    'currency_id': company.currency_id.id,
                })
            except Exception as exc:
                _logger.warning(
                    'Planning price-overview plan creation failed: %s',
                    exc)
                raise UserError(_(
                    'Could not create the plan. Please try again.'))
        Product = env_sudo['product.product']
        Bom = env_sudo['mrp.bom']
        kits = _planning_find_kit_boms(env_sudo)
        if not kits:
            raise UserError(_('No kit BOM found.'))
        bom_cache = {}
        _rte_ovr = _planning_price_overrides(env_sudo)
        _rte_co = _planning_last_buy_scope(env_sudo, _rte_ovr)
        _rte_rbom = {}
        seen = set()
        pids = set()
        stack = []
        for kit in kits:
            for bl in kit['bom'].bom_line_ids:
                stack.append((bl.product_id.id, 0, ()))
        iter_guard = 0
        while stack:
            iter_guard += 1
            if iter_guard > 60000:
                raise UserError(
                    _('Tree too deep/wide, explosion limited.'))
            pid, level, path = stack.pop()
            if pid in path or level > 10:
                continue
            pids.add(pid)
            if pid in seen:
                continue
            seen.add(pid)
            prod = Product.browse(pid)
            if not prod.exists():
                continue
            tmpl_id = prod.product_tmpl_id.id
            if tmpl_id not in bom_cache:
                bom = Bom.search(
                    [('active', '=', True),
                     ('product_id', '=', pid)], limit=1, order='id')
                if not bom:
                    bom = Bom.search(
                        [('active', '=', True),
                         ('product_tmpl_id', '=', tmpl_id)],
                        limit=1, order='id')
                bom_cache[tmpl_id] = bom
            bom = bom_cache[tmpl_id]
            _rco = _rte_co.get(pid)
            if _rco and (not bom or
                         (bom.company_id.id or 0) != _rco):
                _rb = _planning_resolve_bom(
                    env_sudo, pid, tmpl_id, overrides=_rte_ovr,
                    cache=_rte_rbom)
                if _rb:
                    bom = _rb
            if bom:
                for bl in bom.bom_line_ids:
                    stack.append(
                        (bl.product_id.id, level + 1, path + (pid,)))
        pids = sorted(pids)
        kit_top_pids = set()
        for kit in kits:
            kbom = kit['bom']
            kpid = kbom.product_id.id if kbom.product_id else False
            if not kpid and kbom.product_tmpl_id:
                kvar = Product.search(
                    [('product_tmpl_id', '=',
                      kbom.product_tmpl_id.id)], limit=1, order='id')
                kpid = kvar.id if kvar else False
            if kpid:
                kit_top_pids.add(kpid)
        pids = sorted(set(pids) | kit_top_pids)
        if not pids:
            return {'items': [], 'count': 0, 'override_count': 0}
        prod_info = {}
        for pr in Product.browse(pids).read(
                ['default_code', 'name', 'route_ids', 'purchase_ok',
                 'product_tmpl_id', 'uom_id', 'uom_po_id']):
            prod_info[pr['id']] = pr
        kit_tmpls = _planning_kit_tmpl_ids(
            env_sudo,
            [pr.get('product_tmpl_id')[0] for pr in prod_info.values()
             if pr.get('product_tmpl_id')]) | {
            kit['bom'].product_tmpl_id.id for kit in kits
            if kit['bom'].product_tmpl_id
            and kit['bom'].type == 'phantom'}
        route_names = {}
        all_route_ids = set()
        for pr in prod_info.values():
            all_route_ids.update(pr.get('route_ids') or [])
        if all_route_ids:
            for rdr in env_sudo['stock.location.route'].with_context(
                    lang='en_US').browse(
                    list(all_route_ids)).read(['name']):
                route_names[rdr['id']] = rdr['name']
        _sub_tmpls = _planning_subcontract_tmpl_ids(
            env_sudo,
            [pr.get('product_tmpl_id')[0] for pr in prod_info.values()
             if pr.get('product_tmpl_id')])
        line_by_pid = {}
        if plan:
            for line in plan.line_ids:
                line_by_pid.setdefault(line.product_id.id, line)
        need_last = [p for p in pids if p not in line_by_pid]
        overrides = _planning_price_overrides(env_sudo, pids)
        last_buy = self._planning_last_buys(
            env_sudo, need_last,
            _planning_last_buy_scope(env_sudo, overrides))
        order_dates = {}
        for _lb in last_buy.values():
            if _lb.get('order_id') and _lb.get('buy_dt') is not None:
                order_dates[_lb['order_id']] = _lb['buy_dt']
        usd = env_sudo['res.currency'].search(
            [('name', '=', 'USD')], limit=1)
        items = []
        _po_factor_cache = {}
        for pid in pids:
            info = prod_info.get(pid, {})
            rnames = [route_names.get(rid, '')
                      for rid in (info.get('route_ids') or [])]
            _tmpl = info.get('product_tmpl_id')
            route = _planning_classify_route(
                rnames, info.get('purchase_ok'),
                bool(_tmpl and _tmpl[0] in _sub_tmpls))
            if _tmpl and _tmpl[0] in kit_tmpls:
                route = 'kit'
            line = line_by_pid.get(pid)
            _pu = info.get('uom_id')
            _ppu = info.get('uom_po_id') or _pu
            stock_uid = _pu[0] if _pu else False
            po_uid = _ppu[0] if _ppu else stock_uid
            price_uom_txt = _planning_uom_en(
                _ppu[1] if _ppu and len(_ppu) > 1 else '')
            if line:
                seller = line.seller_id.display_name \
                    if line.seller_id else ''
                lp = float(line.last_price or 0.0)
                lcur = line.last_currency_id.name \
                    if line.last_currency_id else ''
                lusd = float(line.last_price_usd or 0.0)
                ldate = self._planning_month_year(line.last_date)
                uom_txt = _planning_uom_en(
                    line.uom_id.name if line.uom_id else '')
                if line.uom_id:
                    stock_uid = line.uom_id.id
                last_uom_txt = _planning_uom_en(
                    line.last_uom_id.name
                    if line.last_uom_id else '')
            else:
                lb = last_buy.get(pid, {})
                _pp = lb.get('partner_id')
                seller = _pp[1] if _pp else ''
                vals = self._last_buy_vals(
                    env_sudo, plan, usd, lb, order_dates) \
                    if lb else {}
                lp = float(vals.get('last_price') or 0.0)
                cur = lb.get('currency_id')
                lcur = cur[1] if cur else ''
                lusd = float(vals.get('last_price_usd') or 0.0)
                ldate = self._planning_month_year(vals.get('last_date')) \
                    if vals.get('last_date') else ''
                uom_txt = _planning_uom_en(
                    _pu[1] if _pu and len(_pu) > 1 else '')
                _pou = lb.get('product_uom')
                last_uom_txt = _planning_uom_en(
                    _pou[1] if _pou and len(_pou) > 1 else '')
            ovr = overrides.get(pid, {})
            corr = float(ovr.get('price') or 0.0)
            eff = corr if corr > 0 else lusd
            _fkey = (stock_uid, po_uid)
            if _fkey not in _po_factor_cache:
                _po_factor_cache[_fkey] = _planning_stock_per_po_factor(
                    env_sudo, stock_uid, po_uid)
            _pfactor = _po_factor_cache[_fkey] or 1.0
            corr_disp = corr * _pfactor if corr and _pfactor \
                else corr
            items.append({
                'product_id': pid,
                'code': info.get('default_code') or '',
                'name': info.get('name') or '',
                'route': route,
                'route_label': {
                    'buy': 'Buy', 'subcontract': 'Subcontract',
                    'make': 'Manufacture',
                    'kit': 'Kit'}.get(route, 'Unknown'),
                'seller': seller,
                'uom': uom_txt,
                'last_uom': last_uom_txt,
                'price_uom': price_uom_txt or uom_txt,
                'price_factor': _pfactor,
                'corrected_display': corr_disp,
                'last_price': lp,
                'last_currency': lcur,
                'last_usd': lusd,
                'last_date': ldate,
                'corrected': corr,
                'location': ovr.get('location') or '',
                'effective_usd': eff,
                'has_override': bool(corr > 0 or ovr.get('location')),
            })
        items.sort(key=lambda r: (r['code'] or '', r['name'] or ''))
        return {
            'items': items,
            'count': len(items),
            'override_count': sum(
                1 for it in items if it['has_override']),
        }

    @api.model
    def save_price_override(self, product_id, corrected_price_usd=False,
                            location=False):
        """Create or update one product override (global, all plans).

        @param product_id: product.product ID.
        @param corrected_price_usd: manual USD price per purchase UoM
            (>= 0; False keeps the stored value).
        @param location: 'tr' / 'us' / False (False keeps stored).
        @return: {'product_id', 'corrected', 'corrected_display',
            'price_uom', 'price_factor', 'location'}.
        """
        env_sudo = _planning_env_sudo(self)
        try:
            pid = int(product_id)
        except (TypeError, ValueError):
            raise UserError(_('Invalid product.'))
        prod = env_sudo['product.product'].browse(pid)
        if not prod.exists():
            raise UserError(_('Product not found.'))
        _pu = prod.uom_id
        _ppu = prod.uom_po_id or _pu
        _pf = _planning_stock_per_po_factor(
            env_sudo, _pu.id if _pu else False,
            _ppu.id if _ppu else False) or 1.0
        _puom_txt = _planning_uom_en(_ppu.name if _ppu else '') or \
            _planning_uom_en(_pu.name if _pu else '')
        vals = {}
        _input_price = False
        if corrected_price_usd is not False and corrected_price_usd \
                is not None and corrected_price_usd != '':
            try:
                price = float(corrected_price_usd)
            except (TypeError, ValueError):
                raise UserError(_('Invalid corrected price.'))
            if price < 0 or not math.isfinite(price):
                raise UserError(
                    _('Corrected price cannot be negative.'))
            _input_price = price
            vals['corrected_price_usd'] = price / _pf if _pf \
                else price
        if location is not False and location is not None:
            if not isinstance(location, str):
                raise UserError(_('Invalid location.'))
            loc = location.strip().lower()
            if loc not in ('', 'tr', 'us'):
                raise UserError(_('Invalid location.'))
            vals['location'] = loc or False
        if not vals:
            raise UserError(_('Nothing to save.'))
        Ov = env_sudo['matiamobility.planning.price.override']
        rec = Ov.search([('product_id', '=', pid)], limit=1)
        _route = _planning_product_routes(env_sudo, [pid]).get(pid)
        _tmpl = prod.product_tmpl_id
        if _tmpl and _tmpl.id in _planning_kit_tmpl_ids(
                env_sudo, [_tmpl.id]):
            _route = 'kit'
        elif _tmpl:
            _loc_code = None
            if location not in (False, None):
                _loc_code = (location or '').lower() or None
            elif rec:
                _loc_code = (rec.location or '').lower() or None
            if _loc_code in ('tr', 'us'):
                _loc_route = _planning_location_routes(
                    env_sudo, [_tmpl.id], _loc_code).get(_tmpl.id)
                if _loc_route:
                    _route = _loc_route
        if vals.get('corrected_price_usd') and _route in ('make', 'kit'):
            raise UserError(_(
                'Manufactured/kit products have no purchase price: '
                'corrected price cannot be set (their cost rolls up '
                'from the components). Location can still be set as '
                'the production site.'))
        if rec:
            try:
                rec.write(vals)
            except Exception as exc:
                _logger.warning(
                    'Planning price override save failed for product %s: '
                    '%s', pid, exc)
                raise UserError(_(
                    'Could not save the manual price for %s. Please try '
                    'again.') % (prod.default_code or prod.name))
        else:
            vals['product_id'] = pid
            try:
                rec = Ov.create(vals)
            except Exception as exc:
                _logger.warning(
                    'Planning price override create failed for product '
                    '%s: %s', pid, exc)
                raise UserError(_(
                    'Could not save the manual price for %s. Please try '
                    'again.') % (prod.default_code or prod.name))
        _stored = float(rec.corrected_price_usd or 0.0)
        return {'product_id': pid,
                'corrected': _stored,
                'corrected_display': _input_price
                if _input_price is not False
                else (_stored * _pf if _stored and _pf
                      else _stored),
                'price_uom': _puom_txt,
                'price_factor': _pf,
                'location': rec.location or ''}

    @api.model
    def bulk_save_price_overrides(self, rows=False):
        """Save many manual price/location overrides in one RPC.

        Per-row failures are collected instead of aborting the batch.
        An empty-string location clears the stored location;
        False/None keeps it. (The CSV importer uses the opposite
        convention for empty cells — "keep" — see
        `import_price_overrides`.)
        An empty-string `location` clears the stored location;
        `False`/missing keeps it. (The CSV importer uses the opposite
        convention for empty cells — "keep" — see `import_price_overrides`.)

        @param rows: list of row dicts (max 2000).
        @return: {'updated': int, 'skipped': [codes],
            'errors': [messages]}.
        """
        env_sudo = _planning_env_sudo(self)
        rows = list(rows or [])
        if not rows:
            raise UserError(_('No rows to save.'))
        if len(rows) > 2000:
            raise UserError(_('Too many rows (max 2000).'))
        pids = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            try:
                _pid = int(row.get('product_id'))
            except (TypeError, ValueError):
                continue
            if _pid > 0:
                pids.append(_pid)
        if not pids:
            raise UserError(_('No rows to save.'))
        code_of = {}
        for pr in env_sudo['product.product'].browse(pids).read(
                ['default_code', 'name']):
            code_of[pr['id']] = pr.get('default_code') or \
                pr.get('name') or str(pr['id'])
        updated = 0
        skipped = []
        errors = []
        for idx, row in enumerate(rows):
            if not isinstance(row, dict):
                errors.append('Row %d: not a mapping.' % (idx + 1))
                continue
            try:
                pid = int(row.get('product_id'))
            except (TypeError, ValueError):
                errors.append('Row %d: invalid product.' % (idx + 1))
                continue
            if pid <= 0:
                errors.append('Row %d: invalid product.' % (idx + 1))
                continue
            label = code_of.get(pid, str(pid))
            raw_corr = row.get('corrected', False)
            corr = False
            if raw_corr is not False and raw_corr is not None \
                    and str(raw_corr).strip() != '':
                try:
                    corr = float(str(raw_corr).strip())
                except (TypeError, ValueError):
                    errors.append('Row %d [%s]: invalid price.' % (
                        idx + 1, label))
                    continue
                if corr < 0 or not math.isfinite(corr):
                    errors.append('Row %d [%s]: negative price.' % (
                        idx + 1, label))
                    continue
            loc = row.get('location', False)
            if loc is not None and not isinstance(loc, bool):
                loc = str(loc).strip().lower()
                if loc not in ('', 'tr', 'us'):
                    errors.append('Row %d [%s]: invalid location.' % (
                        idx + 1, label))
                    continue
            else:
                loc = False
            try:
                self.save_price_override(pid, corr, loc)
                updated += 1
            except Exception as exc:
                _logger.warning(
                    'Bulk price save skipped product %s: %s',
                    pid, exc)
                skipped.append(label)
        return {'updated': updated, 'skipped': skipped,
                'errors': errors[:50]}

    @api.model
    def bulk_set_location(self, product_ids, location):
        """Set the purchase location for many products at once.

        @param product_ids: list of product.product IDs.
        @param location: 'tr' or 'us'.
        @return: {'updated': int, 'location': str}.
        """
        env_sudo = _planning_env_sudo(self)
        loc = (location or '').lower()
        if loc not in ('tr', 'us'):
            raise UserError(_('Invalid location.'))
        pids = []
        for _p in product_ids or []:
            try:
                _pid = int(_p)
            except (TypeError, ValueError):
                continue
            if _pid > 0:
                pids.append(_pid)
        if not pids:
            raise UserError(_('No products selected.'))
        Ov = env_sudo['matiamobility.planning.price.override']
        done = 0
        skipped = []
        for rec in Ov.search([('product_id', 'in', pids)]):
            try:
                rec.write({'location': loc})
                done += 1
            except Exception as exc:
                _logger.warning(
                    'Planning bulk location failed for product %s: %s',
                    rec.product_id.id, exc)
                skipped.append(rec.product_id.display_name or
                               str(rec.product_id.id))
        have = Ov.search(
            [('product_id', 'in', pids)]).mapped('product_id').ids
        for _pid in pids:
            if _pid not in have:
                try:
                    Ov.create({'product_id': _pid,
                               'corrected_price_usd': 0.0,
                               'location': loc})
                    done += 1
                except Exception as exc:
                    _logger.warning(
                        'Planning bulk location create failed for product '
                        '%s: %s', _pid, exc)
                    skipped.append(str(_pid))
        return {'updated': done, 'location': loc,
                'skipped': skipped}

    @api.model
    def clear_price_overrides(self, product_ids):
        """Delete override rows for the given products.

        @param product_ids: list of product.product IDs.
        @return: {'cleared': int}.
        """
        env_sudo = _planning_env_sudo(self)
        pids = []
        for _p in product_ids or []:
            try:
                _pid = int(_p)
            except (TypeError, ValueError):
                continue
            if _pid > 0:
                pids.append(_pid)
        if not pids:
            raise UserError(_('No products selected.'))
        recs = env_sudo['matiamobility.planning.price.override'].search(
            [('product_id', 'in', pids)])
        count = len(recs)
        try:
            recs.unlink()
        except Exception as exc:
            _logger.warning(
                'Planning price override clear failed for %s: %s',
                pids, exc)
            raise UserError(_(
                'Could not delete the manual prices. Please try again.'))
        return {'cleared': count}
