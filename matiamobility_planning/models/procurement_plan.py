# -*- coding: utf-8 -*-
"""Procurement/production preview plan (Odoo 19, Faz 2b).

Kaynak: matia (Odoo 15) ``matia.procurement.plan``. Bu dosya 1. dilim:
alanlar, kopya, compute'lar, giris urunleri, plan acma, slot sistemi,
line modeli. Patlatma/netleme/RFQ/MO akislari sonraki dilimlerde.

19 degisiklikleri: ``_sql_constraints`` -> ``models.Constraint``,
hardcoded sirket 1 YOK (``env.company``), ``create_date/create_uid``
tekrar tanimi YOK (base verir).
"""
import json
import logging

from odoo import api, fields, models, _
from odoo.exceptions import UserError

from .procurement_helpers import (
    _PLANNING_SLOT_COUNT,
    _planning_can_create_docs,
    _planning_env_sudo,
    _planning_find_kit_boms,
    _planning_stock_split,
)


_logger = logging.getLogger(__name__)


class MatiamobilityPlanningPlan(models.Model):
    """Bulk procurement/production preview plan (quantities + netting)."""

    _name = 'matiamobility.planning.plan'
    _description = 'Matia Preview Plan (19)'
    _order = 'id desc'

    _slot_range = models.Constraint(
        'CHECK(slot >= -1 AND slot <= 9)',
        'Slot must be between -1 (legacy unbound) and 9.',
    )

    name = fields.Char(required=True, default=lambda self: _('New'))
    slot = fields.Integer(
        default=-1,
        help='Study slot 0..9 shown in the Plan tab header. '
             '-1 marks plans created before slots existed.')
    company_id = fields.Many2one(
        'res.company', required=True,
        default=lambda self: self.env.company.id,
        help='Owning company of the plan (currency/origin). '
             'Stock netting covers TR + US warehouses.')
    state = fields.Selection([
        ('draft', 'Draft (qty entry)'),
        ('calculated', 'Net requirement calculated'),
        ('supplier_review', 'Supplier preview'),
    ], default='draft', required=True)
    target_json = fields.Text(
        help='JSON: {product_id: qty} - Screen 1 entries.')
    edge_json = fields.Text(
        help='JSON: {parent_id: {child_id: qty}} - BOM edges for '
             'rolled-up cost (Screen 2 output).')
    built_target_json = fields.Text(
        help='Copy of target_json the lines were built from. '
             'Tree rebuild is skipped when it still matches.')
    producible_json = fields.Text(
        help='JSON: bottom-up producible snapshot written by '
             'action_explode_and_net.')
    currency_id = fields.Many2one(
        'res.currency', help='Total cost currency (default company).')
    total_cost = fields.Float(compute='_compute_total_cost', store=True)
    line_count = fields.Integer(compute='_compute_line_count', store=True)
    note = fields.Text()
    line_ids = fields.One2many('matiamobility.planning.line', 'plan_id')
    mo_ids = fields.Many2many(
        'mrp.production', string='Manufacturing Orders', readonly=True,
        help='Draft MOs created from this plan (make lines). '
             'Existing records are never deleted by this module.')
    mo_count = fields.Integer(compute='_compute_mo_count', store=True)

    def copy(self, default=None):
        """Duplicate as a fresh draft study.

        A released/closed plan duplicated via the UI would otherwise
        carry its release lock + snapshot to the copy. The copy starts
        unlocked with no history, unbound from study slots, and with
        no RFQ/MO links (linked docs stay on the original).

        @param default: optional override values.
        @return: new plan record.
        """
        default = dict(default or {})
        default.update({
            'release_state': 'draft',
            'release_snapshot': False,
            'released_rev': 0,
            'needs_revision': False,
            'slot': -1,
            'state': 'draft',
            'mo_ids': [(6, 0, [])],
            'purchase_order_ids': [(6, 0, [])],
        })
        new = super(MatiamobilityPlanningPlan, self).copy(default)
        new.line_ids.write({
            'mo_id': False,
            'purchase_order_id': False,
            'purchase_line_id': False,
        })
        return new

    @api.depends('line_ids.subtotal')
    def _compute_total_cost(self):
        """Sum line subtotals into the plan total.

        @return: None (sets total_cost).
        """
        for plan in self:
            plan.total_cost = sum(plan.line_ids.mapped('subtotal'))

    @api.depends('line_ids')
    def _compute_line_count(self):
        """Count plan lines.

        @return: None (sets line_count).
        """
        for plan in self:
            plan.line_count = len(plan.line_ids)

    @api.depends('mo_ids')
    def _compute_mo_count(self):
        """Count linked manufacturing orders.

        @return: None (sets mo_count).
        """
        for plan in self:
            plan.mo_count = len(plan.mo_ids)

    @api.model
    def get_entry_products(self):
        """ONLY the top products of the 4 kits (no sub-products).

        Read-only; TR + US unreserved stock, NCR excluded.

        @return: {'items': [...], 'total': int}.
        """
        env_sudo = _planning_env_sudo(self)
        kits = _planning_find_kit_boms(env_sudo)
        if not kits:
            raise UserError(_('Kit BOMs not found.'))

        top_map = {}
        for kit in kits:
            for line in kit['bom'].bom_line_ids:
                p = line.product_id
                if p.id not in top_map:
                    top_map[p.id] = {
                        'product_id': p.id,
                        'product_code': p.default_code or '',
                        'product_name': p.name or '',
                        'display_name': p.display_name or p.name,
                        'kit_key': kit['key'],
                    }

        pids = list(top_map)
        split = _planning_stock_split(env_sudo, pids)

        items = []
        for pid, info in sorted(
                top_map.items(),
                key=lambda kv: kv[1]['display_name'] or ''):
            oh_t, rs_t, oh_u, rs_u = split.get(pid, (0.0, 0.0, 0.0, 0.0))
            a_t = max(0.0, oh_t - rs_t)
            a_u = max(0.0, oh_u - rs_u)
            items.append(dict(
                info,
                stock_tr=oh_t,
                reserved_tr=rs_t,
                avail_tr=a_t,
                stock_usa=oh_u,
                reserved_usa=rs_u,
                avail_usa=a_u,
                fill_base=max(0.0, oh_t + oh_u),
                qty_input=0,
            ))
        return {'items': items, 'total': len(items)}

    @api.model
    def create_plan(self, items):
        """Screen 1 confirm: opens a plan header with {product_id: qty}.

        @param items: [{'product_id', 'qty_input'}] rows.
        @return: {'plan_id', 'name'}.
        """
        targets = {}
        if not isinstance(items, (list, tuple)):
            raise UserError(_('Invalid rows.'))
        for row in items:
            if not isinstance(row, dict):
                continue
            try:
                pid = int(row.get('product_id') or 0)
                qty = int(float(row.get('qty_input') or 0))
            except (TypeError, ValueError):
                continue
            if pid > 0 and qty > 0:
                targets[str(pid)] = qty
        if not targets:
            raise UserError(_('Enter a quantity for at least one product.'))
        company = self.env.company
        seq = self.env['ir.sequence'].sudo().next_by_code(
            'matiamobility.planning.plan') or _('MPP')
        try:
            plan = self.sudo().create({
                'name': seq,
                'company_id': company.id,
                'state': 'draft',
                'target_json': json.dumps(targets),
                'currency_id': company.currency_id.id,
            })
        except Exception as exc:
            _logger.warning('Planning create_plan failed: %s', exc)
            raise UserError(_(
                'Could not create the plan. Please try again.'))
        return {'plan_id': plan.id, 'name': plan.name}

    @api.model
    def _planning_check_slot(self, slot):
        """Validate a study slot number.

        @param slot: candidate slot value.
        @return: int slot 0..9.
        """
        try:
            _s = int(slot)
        except (TypeError, ValueError):
            _s = -1
        if _s < 0 or _s >= _PLANNING_SLOT_COUNT:
            raise UserError(_('Slot must be between 0 and 9.'))
        return _s

    @api.model
    def _planning_slot_plan(self, env_sudo, slot):
        """Latest plan bound to a slot (or an empty recordset).

        @param env_sudo: sudo environment.
        @param slot: int 0..9.
        @return: plan record (possibly empty).
        """
        return env_sudo['matiamobility.planning.plan'].search(
            [('slot', '=', int(slot))], order='id desc', limit=1)

    @api.model
    def _planning_create_slot_plan(self, env_sudo, slot):
        """Create an empty plan bound to a slot.

        @param env_sudo: sudo environment.
        @param slot: int 0..9.
        @return: new plan record.
        """
        company = env_sudo['res.company'].browse(
            self.env.company.id if self.env.company else False) \
            or env_sudo.company
        seq = env_sudo['ir.sequence'].sudo().next_by_code(
            'matiamobility.planning.plan') or _('MPP')
        try:
            return env_sudo['matiamobility.planning.plan'].create({
                'name': seq,
                'company_id': company.id,
                'state': 'draft',
                'slot': int(slot),
                'target_json': '{}',
                'currency_id': company.currency_id.id,
            })
        except Exception as exc:
            _logger.warning(
                'Planning slot plan creation failed for slot %s: %s',
                slot, exc)
            raise UserError(_(
                'Could not create the study. Please try again.'))

    @api.model
    def get_slot_list(self):
        """All study slots with their bound plan (if any). Read-only.

        @return: {'slots': [{slot, plan_id, name, note, state,
            target_count, rfq_count, write_date}], 'can_export_admin'}.
        """
        env_sudo = _planning_env_sudo(self)
        latest = {}
        for plan in env_sudo['matiamobility.planning.plan'].search(
                [('slot', '>=', 0)]):
            if plan.slot not in latest or plan.id > latest[plan.slot].id:
                latest[plan.slot] = plan
        slots = []
        for _s in range(_PLANNING_SLOT_COUNT):
            plan = latest.get(_s)
            if plan:
                try:
                    targets = json.loads(plan.target_json or '{}')
                except ValueError:
                    targets = {}
                _wd = plan.write_date
                try:
                    rfq_count = len(plan.purchase_order_ids)
                except Exception:
                    rfq_count = 0
                slots.append({
                    'slot': _s,
                    'plan_id': plan.id,
                    'name': plan.name,
                    'note': plan.note or '',
                    'state': plan.state,
                    'target_count': len(targets),
                    'rfq_count': rfq_count,
                    'write_date': _wd.strftime('%Y-%m-%d %H:%M')
                    if _wd else '',
                })
            else:
                slots.append({
                    'slot': _s,
                    'plan_id': False,
                    'name': '',
                    'note': '',
                    'state': '',
                    'target_count': 0,
                    'rfq_count': 0,
                    'write_date': '',
                })
        return {'slots': slots,
                'can_export_admin': _planning_can_create_docs(self)}

    @api.model
    def load_slot(self, slot):
        """Open the plan bound to a slot (creating it when empty).

        @param slot: int 0..9.
        @return: Same dict as get_tree_with_cost, plus slots/active_slot.
        """
        env_sudo = _planning_env_sudo(self)
        _s = self._planning_check_slot(slot)
        plan = self._planning_slot_plan(env_sudo, _s)
        if not plan:
            plan = self._planning_create_slot_plan(env_sudo, _s)
        res = self.get_tree_with_cost(plan.id)
        res['slots'] = self.get_slot_list()['slots']
        res['active_slot'] = _s
        return res

    @api.model
    def save_slot(self, slot, targets, note=False):
        """Save Needed numbers into a slot and rebuild the tree.

        @param slot: int 0..9.
        @param targets: {product_id: qty} Needed numbers from the client.
        @param note: slot description; False leaves the note untouched.
        @return: Same dict as get_tree_with_cost, plus slots/active_slot.
        """
        env_sudo = _planning_env_sudo(self)
        _s = self._planning_check_slot(slot)
        plan = self._planning_slot_plan(env_sudo, _s)
        if not plan:
            plan = self._planning_create_slot_plan(env_sudo, _s)
        clean = {}
        if not isinstance(targets, dict):
            targets = {}
        for _k, _v in targets.items():
            try:
                _pid = int(_k)
                _qty = int(float(_v))
            except (TypeError, ValueError):
                continue
            if _pid > 0 and _qty > 0:
                clean[str(_pid)] = _qty
        _vals = {'target_json': json.dumps(clean)}
        if note is not False and note is not None:
            _vals['note'] = str(note)
        if getattr(plan, 'release_state', 'draft') in (
                'released', 'closed'):
            raise UserError(_(
                'Plan is released and locked. Open it for revision '
                'first, then save.'))
        try:
            plan.write(_vals)
        except UserError:
            raise
        except Exception as exc:
            _logger.warning(
                'Planning save_slot failed for plan %s: %s',
                plan.name, exc)
            raise UserError(_(
                'Could not save the study. Please try again.'))
        res = self.get_tree_with_cost(plan.id)
        res['slots'] = self.get_slot_list()['slots']
        res['active_slot'] = _s
        return res


class MatiamobilityPlanningLine(models.Model):
    """One netted preview line (gross/stock/net/order + snapshots)."""

    _name = 'matiamobility.planning.line'
    _description = 'Matia Preview Plan Line (19)'

    plan_id = fields.Many2one('matiamobility.planning.plan', required=True,
                              ondelete='cascade')
    product_id = fields.Many2one('product.product', required=True)
    level = fields.Integer(default=0)
    gross_qty = fields.Float(digits=(16, 3))
    stock_tr = fields.Float(digits=(16, 3))
    reserved_tr = fields.Float(digits=(16, 3))
    avail_tr = fields.Float(digits=(16, 3))
    stock_us = fields.Float(digits=(16, 3))
    reserved_us = fields.Float(digits=(16, 3))
    avail_us = fields.Float(digits=(16, 3))
    incoming_info = fields.Float(
        digits=(16, 3),
        help='Info: remaining incoming qty from open POs '
             '(ordered minus received, NOT netted).')
    open_mo_info = fields.Float(
        digits=(16, 3),
        help='Info: remaining open MO output '
             '(to produce minus produced, NOT netted).')
    net_qty = fields.Float(digits=(16, 3))
    order_qty = fields.Float(digits=(16, 3))
    uom_id = fields.Many2one('uom.uom')
    route_type = fields.Selection([
        ('buy', 'Buy'),
        ('make', 'Make'),
        ('subcontract', 'Subcontract'),
        ('unknown', 'Unknown'),
    ], default='unknown', required=True)
    seller_id = fields.Many2one('res.partner')
    unit_price = fields.Float(digits=(16, 4))
    subtotal = fields.Float(digits=(16, 2))
    last_price = fields.Float(
        digits=(16, 4),
        help='Last purchase unit price in its own currency, per PO UoM '
             '(snapshot, NOT scaled by BOM qty).')
    last_currency_id = fields.Many2one('res.currency')
    last_uom_id = fields.Many2one(
        'uom.uom',
        help='PO line UoM of the last purchase (snapshot).')
    last_price_usd = fields.Float(
        digits=(16, 4),
        help='Last purchase price per PO UoM converted to USD at the USD '
             'rate of the last purchase date (snapshot).')
    last_date = fields.Date(
        help='Last purchase date (shown as Mon YYYY).')
    last_company_id = fields.Many2one(
        'res.company', readonly=True,
        help='Company of the last purchase (TR or USA).')
    rolled_usd = fields.Float(
        digits=(16, 4),
        help='NET USD unit cost: stock-netted gap cost per net unit.')
    rolled_total_usd = fields.Float(
        digits=(16, 2),
        help='Total NET USD gap cost for this row (net units only).')
    rolled_try = fields.Float(
        digits=(16, 4),
        help='NET TRY unit cost: stock-netted gap cost per net unit.')
    rolled_total_try = fields.Float(
        digits=(16, 2),
        help='Total NET TRY gap cost for this row.')
    retained_total_usd = fields.Float(
        digits=(16, 2),
        help='Want-attributable part of the NET USD gap cost.')
    retained_total_try = fields.Float(
        digits=(16, 2),
        help='Want-attributable part of the NET TRY gap cost.')
    scratch_unit_usd = fields.Float(
        digits=(16, 4),
        help='Zero-from-scratch USD unit cost (ignoring stock).')
    scratch_total_usd = fields.Float(
        digits=(16, 2),
        help='Scratch USD unit cost x gross qty.')
    scratch_unit_try = fields.Float(
        digits=(16, 4),
        help='Zero-from-scratch TRY unit cost (ignoring stock).')
    scratch_total_try = fields.Float(
        digits=(16, 2),
        help='Scratch TRY unit cost x gross qty.')
    min_qty_warn = fields.Char()
    note = fields.Text()
    mo_id = fields.Many2one(
        'mrp.production', readonly=True,
        help='Draft MO created from this make line (if any).')
