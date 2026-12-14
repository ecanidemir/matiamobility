# -*- coding: utf-8 -*-
"""RFQ creation from a supplier-reviewed preview plan (19).

Kaynak: matia (Odoo 15) ``matia_procurement_plan_rfq.py``. Bu dosya
SADECE genisletir (``_inherit``); preview mantigi degismedi.

Kurallar: tedarikci + para birimi basina bir taslak RFQ; buy +
subcontract satirlar uygun; fiyat snapshot'i donusumsuz yazilir;
tekrar koruma ``confirm=True`` ister.

19 degisikligi: M2M iliski tablosu yeni adla, manual konum cozumu
dinamik, ``message_post``'ta ``subtype_xmlid`` YOK (``comment`` tipi
19'da zaten ``mt_note`` ile post edilir).
"""
import json
import logging

from xml.sax.saxutils import escape as _xml_escape

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError

from .procurement_helpers import (
    _planning_browse_plan,
    _planning_can_create_docs,
    _planning_env_sudo,
    _planning_line_uom_factor,
    _planning_override_company,
    _planning_price_overrides,
)


_logger = logging.getLogger(__name__)


class MatiamobilityPlanningRfq(models.Model):
    """RFQ creation extension for the preview plan."""

    _inherit = 'matiamobility.planning.plan'

    state = fields.Selection(
        selection_add=[('rfq_created', 'Draft RFQs created')],
        ondelete={'rfq_created': 'set default'},
    )
    purchase_order_ids = fields.Many2many(
        'purchase.order', 'matiamobility_planning_po_rel',
        'plan_id', 'po_id',
        string='Draft RFQs', readonly=True,
        help='Draft purchase orders created from this plan. '
             'Existing records are never deleted by this module.')
    rfq_count = fields.Integer(
        compute='_compute_rfq_count', store=True,
        string='RFQ Count')

    @api.depends('purchase_order_ids')
    def _compute_rfq_count(self):
        """Count linked draft RFQs.

        @return: None (sets rfq_count).
        """
        for plan in self:
            plan.rfq_count = len(plan.purchase_order_ids)

    @api.model
    def _rfq_line_eff(self, env_sudo, usd, plan, line, overrides):
        """Effective RFQ price/company for one plan line.

        A manual USD override wins (corrected price per line UoM in
        USD, routed to the override purchase location). Otherwise the
        last-buy snapshot with the last-buy company.

        @param env_sudo: sudo environment.
        @param usd: USD currency record (or False).
        @param plan: planning plan record.
        @param line: planning plan line record.
        @param overrides: _planning_price_overrides() map.
        @return: {price, currency_id, currency_name, company_id}.
        """
        _ov = (overrides or {}).get(line.product_id.id, {})
        _corr = float(_ov.get('price') or 0.0)
        _loc = _ov.get('location')
        _loc_cid = _planning_override_company(env_sudo).get(_loc) \
            if _loc else None
        if _corr > 0:
            return {
                'price': _corr,
                'currency_id': usd.id if usd else 0,
                'currency_name': 'USD',
                'company_id': _loc_cid or (
                    line.last_company_id.id if line.last_company_id
                    else plan.company_id.id),
            }
        if _loc_cid:
            return {
                'price': (line.last_price or 0.0)
                * _planning_line_uom_factor(line),
                'currency_id': line.last_currency_id.id
                if line.last_currency_id else 0,
                'currency_name': line.last_currency_id.name
                if line.last_currency_id else '',
                'company_id': _loc_cid,
            }
        return {
            'price': (line.last_price or 0.0)
            * _planning_line_uom_factor(line),
            'currency_id': line.last_currency_id.id
            if line.last_currency_id else 0,
            'currency_name': line.last_currency_id.name
            if line.last_currency_id else '',
            'company_id': line.last_company_id.id
            if line.last_company_id else plan.company_id.id,
        }

    @api.model
    def _rfq_po_line_vals(self, line, qty, price):
        """PO-line UoM, quantity and price in the purchase UoM.

        Quantity and price are converted together so the line total is
        unchanged. Conversion failure falls back to the raw plan-UoM
        values (fail-safe, warning logged).

        @param line: planning plan line record.
        @param qty: ordered quantity in the plan line UoM.
        @param price: unit price per plan line UoM.
        @return: {'uom_id': int/False, 'qty': float, 'price': float}.
        """
        prod = line.product_id
        line_uom = line.uom_id
        po_uom = line_uom or prod.uom_id
        if not line_uom or not po_uom or line_uom.id == po_uom.id:
            return {
                'uom_id': (line_uom.id if line_uom
                           else po_uom.id if po_uom else False),
                'qty': qty,
                'price': price,
            }
        try:
            qty_po = line_uom._compute_quantity(qty, po_uom)
            per_po = po_uom._compute_quantity(
                1.0, line_uom, round=False)
            if not per_po:
                raise ValueError('zero UoM factor')
            return {
                'uom_id': po_uom.id,
                'qty': qty_po,
                'price': price * per_po,
            }
        except Exception as exc:
            _logger.warning(
                'Planning RFQ UoM fallback for product %s: %s; '
                'using plan UoM values.',
                prod.default_code or prod.id, exc)
            return {
                'uom_id': line_uom.id,
                'qty': qty,
                'price': price,
            }

    def _rfq_groups(self, plan, min_choices=None):
        """Bucket RFQ-eligible lines by (seller, currency, company).

        Only the OPEN part of each line is grouped (coverage via
        _rfq_coverage_map). Below-minimum lines follow the user's
        release choice: 'round' sends the seller minimum, 'split'
        isolates the line into its own RFQ group, anything else sends
        the remainder as-is. The default (no choices) is exactly the
        old behavior.

        @param plan: planning plan record (sudo env).
        @param min_choices: optional {plan_line_id: 'round'/'split'/
            'as_is'} from the release preview. Keys may be str.
        @return: (groups, skipped) tuple.
        """
        _choices = {}
        if isinstance(min_choices, dict):
            for _k, _v in min_choices.items():
                try:
                    _i = int(_k)
                except (TypeError, ValueError):
                    continue
                if _v in ('round', 'split', 'as_is') and _i > 0:
                    _choices[_i] = _v
        groups = {}
        skipped = {
            'make': 0, 'unknown': 0, 'zero_qty': 0,
            'no_supplier': 0, 'covered': 0,
        }
        env_sudo = plan.env
        usd = env_sudo['res.currency'].search(
            [('name', '=', 'USD')], limit=1)
        overrides = _planning_price_overrides(env_sudo)
        cov = self._rfq_coverage_map(env_sudo, plan)
        try:
            _min_map = self._planning_min_choice_map(env_sudo, plan)
        except Exception:
            _min_map = {}
        for line in plan.line_ids:
            route = line.route_type or 'unknown'
            if route not in ('buy', 'subcontract'):
                skipped[route if route in skipped else 'unknown'] += 1
                continue
            if not (line.order_qty or 0.0) > 0:
                skipped['zero_qty'] += 1
                continue
            if not line.seller_id:
                skipped['no_supplier'] += 1
                continue
            _rem = float((cov.get(line.id) or {}).get(
                'remaining', line.order_qty) or 0.0)
            if not _rem > 1e-9:
                skipped['covered'] += 1
                continue
            eff = self._rfq_line_eff(
                env_sudo, usd, plan, line, overrides)
            cur_id = eff['currency_id']
            comp_id = eff['company_id']
            _choice = _choices.get(line.id, 'as_is')
            if _choice == 'round':
                try:
                    _mq = float((_min_map.get(line.id) or {}).get(
                        'min_qty', 0.0) or 0.0)
                except (TypeError, ValueError):
                    _mq = 0.0
                if _mq > 0:
                    _rem = max(_rem, _mq)
            if _choice == 'split':
                key = (line.seller_id.id, cur_id, comp_id, line.id)
            else:
                key = (line.seller_id.id, cur_id, comp_id)
            bucket = groups.setdefault(key, {
                'seller_id': line.seller_id.id,
                'seller_name': line.seller_id.display_name,
                'currency_id': cur_id,
                'currency_name': eff['currency_name'],
                'company_id': comp_id,
                'company': self._planning_company_code(
                    plan.env, comp_id),
                'lines': [],
                'qty_map': {},
                'subtotal': 0.0,
            })
            bucket['lines'].append(line)
            bucket['qty_map'][line.id] = _rem
            bucket['subtotal'] += _rem * eff['price']
        return list(groups.values()), skipped

    @api.model
    def _rfq_resolve_currency(self, env_sudo, company_id, currency_id):
        """Effective PO currency for an RFQ group.

        @param env_sudo: sudo environment.
        @param company_id: res.company id.
        @param currency_id: group snapshot currency id (or 0/False).
        @return: res.currency id.
        """
        if currency_id:
            return currency_id
        _comp = env_sudo['res.company'].browse(company_id)
        if _comp.exists():
            return _comp.currency_id.id
        return False

    @api.model
    def _rfq_find_updatable(self, plan, seller_id, company_id,
                            currency_id):
        """Find the draft RFQ that can take a group's remainder.

        Only a linked RFQ in state 'draft' with the same vendor,
        company and currency qualifies.

        @param plan: planning plan record (sudo env).
        @param seller_id: res.partner id.
        @param company_id: res.company id.
        @param currency_id: effective PO currency id.
        @return: purchase.order record or False.
        """
        for po in plan.purchase_order_ids:
            if po.state != 'draft':
                continue
            if po.partner_id.id != seller_id:
                continue
            if po.company_id.id != company_id:
                continue
            if (po.currency_id.id or False) != (currency_id or False):
                continue
            return po
        return False

    @api.model
    def _rfq_fmt_price(self, val):
        """Format a unit price compactly (up to 4 decimals).

        @param val: float price.
        @return: str without trailing decimal noise.
        """
        try:
            _v = float(val or 0.0)
        except (TypeError, ValueError):
            return '0'
        if abs(_v - round(_v)) < 1e-9:
            return str(int(round(_v)))
        return ('%.4f' % _v).rstrip('0').rstrip('.')

    @api.model
    def _rfq_add_lines(self, env_sudo, plan, po, grp, usd, overrides):
        """Add a group's remaining quantities to an existing draft RFQ.

        Existing PO line prices are NEVER overwritten; only brand-new
        lines take the snapshot price. When the snapshot price moved
        since the PO line was priced, the bump keeps the old price and
        the BOM chatter notes the kept vs current price.

        A second PO line for the drift was considered and rejected:
        one plan line links to exactly one PO line (purchase_line_id),
        and coverage (_rfq_groups) plus release tracking assume a
        single line per product per PO (po_by_product takes the
        first); a second line would orphan the link accounting. The
        chatter note is the safe minimum.

        @param env_sudo: sudo environment.
        @param plan: planning plan record (sudo env).
        @param po: purchase.order record (state 'draft').
        @param grp: one _rfq_groups bucket (lines + qty_map).
        @param usd: USD currency record (or False).
        @param overrides: _planning_price_overrides() map.
        @return: {'added': int, 'bumped': int, 'amount': float}.
        """
        po_by_product = {}
        for _pl in po.order_line:
            if _pl.display_type or not _pl.product_id:
                continue
            po_by_product.setdefault(_pl.product_id.id, []).append(_pl)
        _added = 0
        _bumped = 0
        _amount = 0.0
        _delta = {}
        _qty_info = {}
        _price_info = {}
        for line in grp['lines']:
            _rem = float(grp['qty_map'].get(line.id, line.order_qty)
                         or 0.0)
            if not _rem > 1e-9:
                continue
            _cands = po_by_product.get(line.product_id.id, [])
            _target = _cands[0] if _cands else False
            if _target:
                try:
                    _add = line.uom_id._compute_quantity(
                        _rem, _target.product_uom_id) \
                        if line.uom_id and _target.product_uom_id \
                        else _rem
                except Exception:
                    _logger.warning(
                        'Planning RFQ update: UoM conversion failed for '
                        'product %s, adding raw qty %s.',
                        line.product_id.default_code or
                        line.product_id.id, _rem)
                    _add = _rem
                _old_po = float(_target.product_qty or 0.0)
                _eff_now = self._rfq_line_eff(
                    env_sudo, usd, plan, line, overrides)
                _now_vals = self._rfq_po_line_vals(
                    line, _rem, _eff_now['price'])
                _now_price = float(_now_vals['price'] or 0.0)
                _old_price = float(_target.price_unit or 0.0)
                _eff_ccy = _eff_now.get('currency_id') or False
                _po_ccy = po.currency_id.id or False
                _now_uom = _now_vals['uom_id'] or False
                _tgt_uom = _target.product_uom_id.id or False
                if _eff_ccy == _po_ccy and _now_uom == _tgt_uom \
                        and round(_old_price, 4) != round(
                            _now_price, 4):
                    _price_info[line.id] = (
                        _old_price, _now_price,
                        po.currency_id.name or '')
                _target.write({
                    'product_qty': _old_po + _add,
                })
                line.write({
                    'purchase_order_id': po.id,
                    'purchase_line_id': _target.id,
                })
                _bumped += 1
                _delta[line.id] = _rem
                _qty_info[line.id] = (
                    _old_po,
                    _old_po + _add,
                    _target.product_uom_id.name
                    if _target.product_uom_id else '',
                )
                _amount += _add * (_target.price_unit or 0.0)
            else:
                _conv = self._rfq_line_eff(
                    env_sudo, usd, plan, line, overrides)['price']
                _vals = self._rfq_po_line_vals(line, _rem, _conv)
                _po_line = env_sudo['purchase.order.line'].create({
                    'order_id': po.id,
                    'product_id': line.product_id.id,
                    'product_qty': _vals['qty'],
                    'product_uom_id': _vals['uom_id'],
                    'price_unit': _vals['price'],
                    'name': self._rfq_std_line_name(po, line.product_id),
                    'date_planned': fields.Date.today(),
                })
                line.write({
                    'purchase_order_id': po.id,
                    'purchase_line_id': _po_line.id,
                })
                po_by_product.setdefault(
                    line.product_id.id, []).append(_po_line)
                _added += 1
                _delta[line.id] = _rem
                _qty_info[line.id] = (
                    None,
                    _vals['qty'],
                    _po_line.product_uom_id.name
                    if _po_line.product_uom_id else '',
                )
                _amount += _vals['qty'] * _vals['price']
        if _delta:
            try:
                self._rfq_bom_chatter(
                    env_sudo, plan, po,
                    [ln for ln in grp['lines'] if ln.id in _delta],
                    _delta, qty_info=_qty_info,
                    price_info=_price_info)
            except Exception:
                _logger.warning(
                    'Planning BOM chatter failed for PO %s.', po.id)
        return {'added': _added, 'bumped': _bumped, 'amount': _amount}

    def _rfq_plan(self, plan_id):
        """Load the plan in sudo env and validate its state.

        @param plan_id: database id of the plan (int or int-like).
        @return: (env_sudo, plan) tuple.
        """
        env_sudo = _planning_env_sudo(self)
        plan = _planning_browse_plan(env_sudo, plan_id)
        if plan.state not in ('supplier_review', 'calculated',
                              'rfq_created'):
            raise UserError(self.env._(
                'Run supplier preview before creating draft RFQs.'))
        return env_sudo, plan

    def _rfq_find_bom(self, env_sudo, product, company_id, cache=None):
        """Find the best BOM for a product and company.

        Prefers the company's own BOM over a global one, and a
        normal/subcontract BOM over a phantom kit.

        @param env_sudo: sudo environment.
        @param product: product.product record.
        @param company_id: res.company id (or False).
        @param cache: optional {(tmpl_id, company_id): bom} dict shared
            across the lines of one document.
        @return: mrp.bom record or False when none exists.
        """
        ckey = (product.product_tmpl_id.id, company_id or 0)
        if cache is not None and ckey in cache:
            return cache[ckey]
        boms = env_sudo['mrp.bom'].search([
            ('active', '=', True),
            ('product_tmpl_id', '=',
             product.product_tmpl_id.id),
            '|', ('product_id', '=', product.id),
            ('product_id', '=', False),
        ], order='id')
        if not boms:
            return False

        def _rank(bom):
            """Sort key: own company, then kind, then id.

            @param bom: mrp.bom record.
            @return: (company_rank, kind_rank, id) tuple.
            """
            if company_id and bom.company_id.id == company_id:
                comp = 0
            elif not bom.company_id:
                comp = 1
            else:
                comp = 2
            kind = 0 if bom.type in (
                'normal', 'subcontract') else 1
            return (comp, kind, bom.id)

        best = sorted(boms, key=_rank)[0]
        if cache is not None:
            cache[ckey] = best
        return best

    def _rfq_fmt_qty(self, qty):
        """Format a quantity compactly (integer when whole).

        @param qty: float quantity.
        @return: str without trailing decimal noise.
        """
        qty = float(qty or 0.0)
        if abs(qty - round(qty)) < 1e-9:
            return str(int(round(qty)))
        return ('%.2f' % qty).rstrip('0').rstrip('.')

    def _rfq_std_line_name(self, po, product):
        """Standard purchase line description (no module prefix).

        Variant display name plus the product's Purchase Description,
        in the vendor's language.

        @param po: purchase.order record (vendor lang source).
        @param product: product.product record.
        @return: description string.
        """
        ctx = {'partner_id': po.partner_id.id}
        if po.partner_id.lang:
            ctx['lang'] = po.partner_id.lang
        prod = product.with_context(**ctx)
        name = prod.display_name or ''
        if prod.description_purchase:
            name += '\n' + prod.description_purchase
        return name

    def _rfq_usage_map(self, plan):
        """Invert the plan explosion edges (child -> parents).

        @param plan: planning plan record.
        @return: ({child_id: [(parent_id, qty_per_unit)]},
            {product_id: plan line}).
        """
        try:
            edges = json.loads(plan.edge_json or '{}')
        except ValueError:
            edges = {}
        parents = {}
        for _p, _ch in (edges or {}).items():
            if not isinstance(_ch, dict):
                continue
            try:
                _pi = int(_p)
            except (TypeError, ValueError):
                continue
            for _c, _q in (_ch or {}).items():
                try:
                    parents.setdefault(int(_c), []).append(
                        (_pi, float(_q or 0.0)))
                except (TypeError, ValueError):
                    continue
        lines = {}
        for _line in plan.line_ids:
            lines.setdefault(_line.product_id.id, _line)
        return parents, lines

    def _rfq_usage_lines(self, parents, lines_by_pid, child_id,
                         child_uom):
        """Net-based where-used breakdown for one child product.

        @param parents: inverted edge map from _rfq_usage_map.
        @param lines_by_pid: {product_id: plan line}.
        @param child_id: product.product id of the RFQ line.
        @param child_uom: UoM name of the RFQ line.
        @return: list of display strings, biggest first (max 10).
        """
        found = []
        seen = set()
        queue = [(child_id, 1.0)]
        guard = 0
        while queue and guard < 500:
            guard += 1
            _pid, _factor = queue.pop(0)
            for _pp, _q in parents.get(_pid, []):
                _nf = _factor * float(_q or 0.0)
                if _nf <= 0 or _pp in seen:
                    continue
                seen.add(_pp)
                _pl = lines_by_pid.get(_pp)
                if _pl is None:
                    queue.append((_pp, _nf))
                    continue
                _n = float(_pl.order_qty or 0.0)
                if _n <= 0:
                    continue
                _contrib = _nf * _n
                _puom = (_pl.uom_id.name
                         if _pl.uom_id else '')
                _pcode = _pl.product_id.default_code or ''
                _pname = _pl.product_id.name or ''
                if _pcode:
                    _pname = '[%s] %s' % (_pcode, _pname)
                found.append((_contrib,
                    '%s: %s %s x %s %s = %s %s' % (
                        _pname,
                        self._rfq_fmt_qty(_nf), child_uom,
                        self._rfq_fmt_qty(_n), _puom,
                        self._rfq_fmt_qty(_contrib),
                        child_uom)))
        found.sort(key=lambda t: -t[0])
        res = [t[1] for t in found[:10]]
        if len(found) > 10:
            res.append(self.env._('... and %d more parents') % (
                len(found) - 10))
        return res

    def _rfq_bom_chatter(self, env_sudo, plan, po, lines,
                        qty_map=None, qty_info=None, price_info=None):
        """Post a BOM-detail note on a freshly created RFQ.

        Posted as an internal note so the vendor is not emailed.

        @param env_sudo: sudo environment.
        @param plan: planning plan record.
        @param po: purchase.order record to post on.
        @param lines: plan line recordset ordered on this RFQ.
        @param qty_map: optional {plan_line_id: ordered qty}.
        @param qty_info: optional {plan_line_id: (old, new, uom)}.
        @param price_info: optional {plan_line_id:
            (kept_price, now_price, ccy)} for update-mode drifts.
        @return: None.
        """
        items = []
        usage_parents, lines_by_pid = self._rfq_usage_map(plan)
        _bom_cache = {}
        for line in lines:
            _oqty = (qty_map or {}).get(line.id, line.order_qty)
            prod = line.product_id
            src_uom = (line.uom_id or prod.uom_id)
            src_uom_name = src_uom.name if src_uom else ''
            _code = prod.default_code or ''
            _pname = prod.name or ''
            if _code:
                _pname = '[%s] %s' % (_code, _pname)
            head = '%s - %s %s' % (
                _pname,
                self._rfq_fmt_qty(_oqty),
                src_uom_name)
            _qi = (qty_info or {}).get(line.id)
            if _qi:
                _old_q, _new_q, _po_uom = _qi
                if _old_q is None:
                    _tail = self.env._('(new: %s%s)') % (
                        self._rfq_fmt_qty(_new_q),
                        ' %s' % _po_uom if _po_uom else '')
                else:
                    _tail = self.env._('(was %s, now %s%s)') % (
                        self._rfq_fmt_qty(_old_q),
                        self._rfq_fmt_qty(_new_q),
                        ' %s' % _po_uom if _po_uom else '')
                _pi = (price_info or {}).get(line.id)
                if _pi is not None and _old_q is not None:
                    _kept, _now, _ccy = _pi
                    _tail = self.env._(
                        '(was %s, now %s%s; price not updated: '
                        'was %s, now %s %s)') % (
                        self._rfq_fmt_qty(_old_q),
                        self._rfq_fmt_qty(_new_q),
                        ' %s' % _po_uom if _po_uom else '',
                        self._rfq_fmt_price(_kept),
                        self._rfq_fmt_price(_now),
                        _ccy or '')
                head += ' ' + _tail
            bom = self._rfq_find_bom(
                env_sudo, prod, po.company_id.id,
                cache=_bom_cache)
            subs = []
            if bom:
                try:
                    need = src_uom._compute_quantity(
                        _oqty or 0.0, bom.product_uom_id)
                except Exception:
                    need = _oqty or 0.0
                factor = (need / bom.product_qty) if bom.product_qty \
                    else 0.0
                for bl in bom.bom_line_ids:
                    cprod = bl.product_id
                    cqty = (bl.product_qty or 0.0) * factor
                    _ccode = cprod.default_code or ''
                    _cname = cprod.name or ''
                    if _ccode:
                        _cname = '[%s] %s' % (_ccode, _cname)
                    subs.append('%s - %s %s (%s per %s %s)' % (
                        _cname,
                        self._rfq_fmt_qty(cqty),
                        bl.product_uom_id.name,
                        self._rfq_fmt_qty(bl.product_qty),
                        self._rfq_fmt_qty(bom.product_qty),
                        bom.product_uom_id.name))
            for _use in self._rfq_usage_lines(
                    usage_parents, lines_by_pid, prod.id,
                    src_uom_name):
                subs.append(self.env._('uses: %s') % _use)
            if subs:
                items.append(
                    '<li>%s<ul><li>%s</li></ul></li>' % (
                        _xml_escape(head),
                        '</li><li>'.join(
                            _xml_escape(c) for c in subs)))
            else:
                items.append('<li>%s</li>' % _xml_escape(head))
        if not items:
            return
        body = '<p>%s</p><ul>%s</ul>' % (
            _xml_escape(self.env._('BOM detail from %s:') % plan.name),
            ''.join(items))
        self.env['purchase.order'].browse(po.id).message_post(
            body=body, message_type='comment')

    @api.model
    def action_create_draft_rfqs(self, plan_id, confirm=False,
                                 mode='create', _groups=None,
                                 _skipped=None):
        """Create one draft RFQ per (supplier, currency) group.

        @param plan_id: database id of the plan.
        @param confirm: True when the user confirmed repeat creation.
        @param mode: 'create' opens new RFQs; 'update' first reuses the
            matching draft RFQ per group.
        @param _groups: precomputed _rfq_groups() result (internal
            callers avoid a second coverage pass).
        @param _skipped: skipped counters matching _groups.
        @return: dict with created/updated RFQs or {'needs_confirm'}.
        """
        if not _planning_can_create_docs(self):
            raise AccessError(self.env._(
                'Only administrators can create draft RFQs.'))
        mode = 'update' if mode == 'update' else 'create'
        env_sudo, plan = self._rfq_plan(plan_id)
        if getattr(plan, 'release_state', 'draft') in (
                'released', 'closed'):
            raise UserError(self.env._(
                'Plan is released and locked. Open it for revision '
                'first, then create RFQs.'))
        existing = plan.purchase_order_ids
        if existing and not confirm:
            return {
                'needs_confirm': True,
                'existing_count': len(existing),
                'existing': [{
                    'id': po.id, 'name': po.name,
                    'partner': po.partner_id.display_name,
                } for po in existing],
                'updatable': [{
                    'id': po.id, 'name': po.name,
                    'partner': po.partner_id.display_name,
                } for po in existing if po.state == 'draft'],
                'message': self.env._(
                    'This plan already has %d RFQ(s). '
                    'Open new RFQs for the open quantities, or update '
                    'the existing draft RFQ(s) instead; existing '
                    'records are kept.') % len(existing),
            }
        if _groups is None:
            groups, skipped = self._rfq_groups(plan)
        else:
            groups, skipped = _groups, _skipped
        if not groups:
            raise UserError(self.env._(
                'No open lines: need buy lines with quantity and an '
                'assigned supplier that are not already covered by an '
                'RFQ or PO.'))
        pickings = {}

        def _incoming(cid):
            """Incoming picking type for one company (cached).

            @param cid: res.company id.
            @return: stock.picking.type record.
            """
            if cid not in pickings:
                pick = env_sudo['stock.picking.type'].search([
                    ('code', '=', 'incoming'),
                    ('company_id', '=', cid),
                ], limit=1)
                if not pick:
                    # pylint: disable-next=prefer-env-translation
                    raise UserError(_(
                        'No incoming picking type found for company %s.')
                        % cid)
                pickings[cid] = pick
            return pickings[cid]

        usd = env_sudo['res.currency'].search(
            [('name', '=', 'USD')], limit=1)
        overrides = _planning_price_overrides(env_sudo)
        created = []
        updated = []
        try:
            for grp in groups:
                gcomp = env_sudo['res.company'].browse(
                    grp['company_id'])
                _eff_cur = self._rfq_resolve_currency(
                    env_sudo, grp['company_id'], grp['currency_id'])
                _po = False
                if mode == 'update':
                    _po = self._rfq_find_updatable(
                        plan, grp['seller_id'], grp['company_id'],
                        _eff_cur)
                if _po:
                    _res = self._rfq_add_lines(
                        env_sudo, plan, _po, grp, usd, overrides)
                    updated.append({
                        'id': _po.id,
                        'name': _po.name,
                        'partner': grp['seller_name'],
                        'currency': grp['currency_name'],
                        'line_count': _res['added'] + _res['bumped'],
                        'amount': _res['amount'],
                    })
                    continue
                picking = _incoming(grp['company_id'])
                po = env_sudo['purchase.order'].create({
                    'partner_id': grp['seller_id'],
                    'company_id': grp['company_id'],
                    'currency_id': _eff_cur
                    or gcomp.currency_id.id,
                    'picking_type_id': picking.id,
                    'origin': plan.name,
                    'date_order': fields.Datetime.now(),
                })
                amount = 0.0
                for line in grp['lines']:
                    _conv = self._rfq_line_eff(
                        env_sudo, usd, plan, line,
                        overrides)['price']
                    _rem = grp['qty_map'].get(line.id,
                                              line.order_qty)
                    _vals = self._rfq_po_line_vals(line, _rem, _conv)
                    po_line = env_sudo['purchase.order.line'].create({
                        'order_id': po.id,
                        'product_id': line.product_id.id,
                        'product_qty': _vals['qty'],
                        'product_uom_id': _vals['uom_id'],
                        'price_unit': _vals['price'],
                        'name': self._rfq_std_line_name(
                            po, line.product_id),
                        'date_planned': fields.Date.today(),
                    })
                    line.write({
                        'purchase_order_id': po.id,
                        'purchase_line_id': po_line.id,
                    })
                    amount += (_vals['qty'] * _vals['price'])
                try:
                    self._rfq_bom_chatter(
                        env_sudo, plan, po, grp['lines'],
                        grp['qty_map'])
                except Exception:
                    _logger.warning(
                        'Planning BOM chatter failed for PO %s.', po.id)
                created.append({
                    'id': po.id,
                    'name': po.name,
                    'partner': grp['seller_name'],
                    'currency': grp['currency_name'],
                    'line_count': len(grp['lines']),
                    'amount': amount,
                })
            plan.write({
                'purchase_order_ids': [(4, c['id']) for c in created],
                'state': 'rfq_created',
            })
        except UserError:
            raise
        except Exception:
            _logger.exception('Planning draft RFQ creation failed.')
            raise UserError(self.env._(
                'Draft RFQ creation failed. The technical detail was '
                'written to the server log.'))
        return {
            'needs_confirm': False,
            'created': created,
            'updated': updated,
            'skipped': skipped,
        }

    @api.model
    def action_create_supplier_rfq(self, plan_id, seller_id,
                                   company_id=None, confirm=False,
                                   mode='create'):
        """Create draft RFQ(s) for ONE supplier in ONE company.

        @param plan_id: plan ID.
        @param seller_id: res.partner ID.
        @param company_id: res.company ID (row's source company).
        @param confirm: True when the user confirmed repeat creation.
        @param mode: 'create' or 'update' (reuse matching draft RFQ).
        @return: dict with created/updated POs + fresh summary.
        """
        if not _planning_can_create_docs(self):
            raise AccessError(self.env._(
                'Only administrators can create draft RFQs.'))
        mode = 'update' if mode == 'update' else 'create'
        env_sudo, plan = self._rfq_plan(plan_id)
        if getattr(plan, 'release_state', 'draft') in (
                'released', 'closed'):
            raise UserError(self.env._(
                'Plan is released and locked. Open it for revision '
                'first, then create RFQs.'))
        try:
            seller_id = int(seller_id)
        except (TypeError, ValueError):
            raise UserError(self.env._('Invalid supplier.'))
        try:
            company_id = int(company_id) if company_id else False
        except (TypeError, ValueError):
            company_id = False
        groups, skipped = self._rfq_groups(plan)
        groups = [g for g in groups if g['seller_id'] == seller_id
                  and (not company_id or g['company_id'] == company_id)]
        if not groups:
            raise UserError(self.env._(
                'No open lines for this supplier: need buy or '
                'subcontract lines with quantity that are not already '
                'covered by an RFQ or PO.'))
        if not company_id:
            names = sorted(set(
                g['company'] for g in groups if g.get('company')))
            if len(names) > 1:
                raise UserError(self.env._(
                    'This supplier has open lines in several companies '
                    '(%(companies)s); pick one company first.') % {
                    'companies': ", ".join(names)})
        company_id = groups[0]['company_id']
        groups = [g for g in groups
                  if g['company_id'] == company_id]
        existing = [po for po in plan.purchase_order_ids
                    if po.partner_id.id == seller_id
                    and po.company_id.id == company_id
                    and po.state == 'draft']
        if existing and not confirm:
            return {
                'needs_confirm': True,
                'seller_id': seller_id,
                'seller_name': groups[0]['seller_name'],
                'company_id': company_id,
                'company': groups[0]['company'],
                'existing': [{
                    'id': po.id, 'name': po.name,
                } for po in existing],
                'updatable': [{
                    'id': po.id, 'name': po.name,
                    'currency': po.currency_id.name
                    if po.currency_id else '',
                } for po in existing],
                'message': self.env._(
                    'This supplier already has %d draft RFQ(s) from '
                    'this plan in %s. Open new RFQs for the open '
                    'quantities, or update the existing draft(s) '
                    'instead; existing records are kept.') % (
                        len(existing), groups[0]['company']),
            }
        company = env_sudo['res.company'].browse(company_id)
        picking = env_sudo['stock.picking.type'].search([
            ('code', '=', 'incoming'),
            ('company_id', '=', company.id),
        ], limit=1, order='id')
        if not picking:
            raise UserError(self.env._(
                'No incoming picking type found for %s.') % company.name)
        usd = env_sudo['res.currency'].search(
            [('name', '=', 'USD')], limit=1)
        overrides = _planning_price_overrides(env_sudo)
        created = []
        updated = []
        try:
            for grp in groups:
                _eff_cur2 = self._rfq_resolve_currency(
                    env_sudo, company.id, grp['currency_id'])
                _po2 = False
                if mode == 'update':
                    _po2 = self._rfq_find_updatable(
                        plan, grp['seller_id'], company.id, _eff_cur2)
                if _po2:
                    _res2 = self._rfq_add_lines(
                        env_sudo, plan, _po2, grp, usd, overrides)
                    updated.append({
                        'id': _po2.id,
                        'name': _po2.name,
                        'partner': grp['seller_name'],
                        'company': grp['company'],
                        'currency': grp['currency_name'],
                        'line_count': _res2['added'] + _res2['bumped'],
                        'amount': _res2['amount'],
                    })
                    continue
                po = env_sudo['purchase.order'].create({
                    'partner_id': grp['seller_id'],
                    'company_id': company.id,
                    'currency_id': _eff_cur2
                    or company.currency_id.id,
                    'picking_type_id': picking.id,
                    'origin': plan.name,
                    'date_order': fields.Datetime.now(),
                })
                amount = 0.0
                for line in grp['lines']:
                    _conv2 = self._rfq_line_eff(
                        env_sudo, usd, plan, line,
                        overrides)['price']
                    _rem2 = grp['qty_map'].get(line.id,
                                               line.order_qty)
                    _vals2 = self._rfq_po_line_vals(
                        line, _rem2, _conv2)
                    po_line = env_sudo['purchase.order.line'].create({
                        'order_id': po.id,
                        'product_id': line.product_id.id,
                        'product_qty': _vals2['qty'],
                        'product_uom_id': _vals2['uom_id'],
                        'price_unit': _vals2['price'],
                        'name': self._rfq_std_line_name(
                            po, line.product_id),
                        'date_planned': fields.Date.today(),
                    })
                    line.write({
                        'purchase_order_id': po.id,
                        'purchase_line_id': po_line.id,
                    })
                    amount += (_vals2['qty'] * _vals2['price'])
                try:
                    self._rfq_bom_chatter(
                        env_sudo, plan, po, grp['lines'],
                        grp['qty_map'])
                except Exception:
                    _logger.warning(
                        'Planning BOM chatter failed for PO %s.', po.id)
                created.append({
                    'id': po.id,
                    'name': po.name,
                    'partner': grp['seller_name'],
                    'company': grp['company'],
                    'currency': grp['currency_name'],
                    'line_count': len(grp['lines']),
                    'amount': amount,
                })
            plan.write({
                'purchase_order_ids': [(4, c['id']) for c in created],
                'state': 'rfq_created',
            })
        except UserError:
            raise
        except Exception:
            _logger.exception('Planning draft RFQ creation failed.')
            raise UserError(self.env._(
                'Draft RFQ creation failed. The technical detail was '
                'written to the server log.'))
        return {
            'needs_confirm': False,
            'created': created,
            'updated': updated,
            'skipped': skipped,
            'supplier_summary': self.get_supplier_summary(plan.id),
        }

    def _plan_summary(self, env_sudo, plan, ovr_map=None):
        """Extend the preview summary with linked RFQ info.

        @param env_sudo: sudo environment.
        @param plan: planning plan record.
        @param ovr_map: optional pre-fetched price-overrides map
            (passed through to the base summary).
        @return: summary dict with rfq info on supplier groups.
        """
        res = super(MatiamobilityPlanningRfq, self)._plan_summary(
            env_sudo, plan, ovr_map)
        po_by_seller = {}
        for po in plan.purchase_order_ids:
            if po.state == 'cancel':
                continue
            po_by_seller.setdefault(po.partner_id.id, []).append({
                'id': po.id, 'name': po.name,
            })
        for sup in res.get('suppliers', []):
            sup['rfqs'] = po_by_seller.get(sup.get('seller_id'), [])
        res['rfqs'] = [{
            'id': po.id, 'name': po.name,
            'partner': po.partner_id.display_name,
        } for po in plan.purchase_order_ids
            if po.state != 'cancel']
        res['rfq_count'] = len([po for po in plan.purchase_order_ids
                                if po.state != 'cancel'])
        return res


class MatiamobilityPlanningLineRfq(models.Model):
    """RFQ traceability on plan lines."""

    _inherit = 'matiamobility.planning.line'

    purchase_order_id = fields.Many2one(
        'purchase.order', readonly=True,
        help='Draft RFQ created from this line (if any).')
    purchase_line_id = fields.Many2one(
        'purchase.order.line', readonly=True,
        help='Draft RFQ line created from this line (if any).')
