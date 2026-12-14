# -*- coding: utf-8 -*-
"""Prices tab: quantity-independent overview + override CRUD (19).

Kaynak: matia (Odoo 15) ``matia.procurement.plan`` 4b dilimi.
``_inherit`` ile ayni modele eklenir. 19 NOTU: ``uom_po_id`` 19'da YOK
(canli ``fields_get`` ile dogrulandi) -> alim birimi olarak stok
birimi (``uom_id``) kullanilir; tedarikci birimi gerektiginde
``product.supplierinfo.product_uom_id`` okunur.
"""
import logging
import math

from odoo import api, models, _
from odoo.exceptions import AccessError, UserError

from .procurement_helpers import (
    _planning_can_create_docs,
    _planning_env_sudo,
    _planning_kit_tmpl_ids,
    _planning_last_buy_scope,
    _planning_location_routes,
    _planning_price_overrides,
    _planning_product_routes,
    _planning_stock_per_po_factor,
    _planning_uom_en,
)


_logger = logging.getLogger(__name__)


class MatiamobilityPlanningPrices(models.Model):
    """Prices tab data + manual override CRUD."""

    _inherit = 'matiamobility.planning.plan'

    @api.model
    def save_price_override(self, product_id, corrected_price_usd=False,
                            location=False):
        """Create or update one product override (global, all plans).

        @param product_id: product.product ID.
        @param corrected_price_usd: manual USD price per stock UoM
            (>= 0; False keeps the stored value).
        @param location: 'tr' / 'us' / False (False keeps stored).
        @return: {'product_id', 'corrected', 'corrected_display',
            'price_uom', 'price_factor', 'location'}.
        """
        if not _planning_can_create_docs(self):
            raise AccessError(self.env._(
                'Only administrators can edit manual prices.'))
        env_sudo = _planning_env_sudo(self)
        try:
            pid = int(product_id)
        except (TypeError, ValueError):
            raise UserError(self.env._('Invalid product.'))
        prod = env_sudo['product.product'].browse(pid)
        if not prod.exists():
            raise UserError(self.env._('Product not found.'))
        _pu = prod.uom_id
        _ppu = _pu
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
                raise UserError(self.env._('Invalid corrected price.'))
            if price < 0 or not math.isfinite(price):
                raise UserError(
                    self.env._('Corrected price cannot be negative.'))
            _input_price = price
            vals['corrected_price_usd'] = price / _pf if _pf \
                else price
        if location is not False and location is not None:
            if not isinstance(location, str):
                raise UserError(self.env._('Invalid location.'))
            loc = location.strip().lower()
            if loc not in ('', 'tr', 'us'):
                raise UserError(self.env._('Invalid location.'))
            vals['location'] = loc or False
        if not vals:
            raise UserError(self.env._('Nothing to save.'))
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
            raise UserError(self.env._(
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
                raise UserError(self.env._(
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
                raise UserError(self.env._(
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
        if not _planning_can_create_docs(self):
            raise AccessError(self.env._(
                'Only administrators can edit manual prices.'))
        env_sudo = _planning_env_sudo(self)
        rows = list(rows or [])
        if not rows:
            raise UserError(self.env._('No rows to save.'))
        if len(rows) > 2000:
            raise UserError(self.env._('Too many rows (max 2000).'))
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
            raise UserError(self.env._('No rows to save.'))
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
        if not _planning_can_create_docs(self):
            raise AccessError(self.env._(
                'Only administrators can edit manual prices.'))
        env_sudo = _planning_env_sudo(self)
        loc = (location or '').lower()
        if loc not in ('tr', 'us'):
            raise UserError(self.env._('Invalid location.'))
        pids = []
        for _p in product_ids or []:
            try:
                _pid = int(_p)
            except (TypeError, ValueError):
                continue
            if _pid > 0:
                pids.append(_pid)
        if not pids:
            raise UserError(self.env._('No products selected.'))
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
        if not _planning_can_create_docs(self):
            raise AccessError(self.env._(
                'Only administrators can edit manual prices.'))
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
            raise UserError(self.env._('No products selected.'))
        recs = env_sudo['matiamobility.planning.price.override'].search(
            [('product_id', 'in', pids)])
        count = len(recs)
        try:
            recs.unlink()
        except Exception as exc:
            _logger.warning(
                'Planning price override clear failed for %s: %s',
                pids, exc)
            raise UserError(self.env._(
                'Could not delete the manual prices. Please try again.'))
        return {'cleared': count}
