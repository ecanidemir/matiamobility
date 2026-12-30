# -*- coding: utf-8 -*-
"""Auto-register PO vendors on subcontract BOMs before confirm.

Kaynak: matia (Odoo 15) ``purchase_subcontract_auto.py``.
Odoo picks the subcontract BOM matching the vendor at confirm time;
without a match the order falls back to a plain receipt and component
resupply moves are never created.
19 degisikligi: hardcoded sirket [1] YOK -> siparisin sirketi.
"""
import logging

from odoo import models


_logger = logging.getLogger(__name__)


class PurchaseOrderSubcontractAuto(models.Model):
    """Register vendors on subcontract BOMs prior to procurement.

    Runs inside ``button_confirm`` before ``super()`` because BOM
    selection happens during confirm; a post-confirm automation would
    only help the *next* order.
    """

    _inherit = 'purchase.order'

    def button_confirm(self):
        """Confirm after ensuring subcontract BOMs accept the vendor.

        Best-effort by design: auto-register failures must never break
        the purchase flow (the order then behaves as before).

        @return: super result.
        """
        try:
            self._planning_ensure_subcontract_vendors()
        except Exception:
            _logger.warning(
                'Subcontract auto-register failed.', exc_info=True)
        return super(
            PurchaseOrderSubcontractAuto, self).button_confirm()

    def _planning_ensure_subcontract_vendors(self):
        """Add each order's vendor to its subcontract BOMs.

        Only touches ``mrp.bom`` records with ``type=subcontract``
        whose product (template or variant) matches an order line.
        Lines without a BOM, non-subcontract BOMs and vendors already
        listed are skipped.

        @return: None.
        """
        for order in self:
            try:
                vendor = order.partner_id
                if not vendor:
                    continue
                tmpl_ids = list({
                    line.product_id.product_tmpl_id.id
                    for line in order.order_line
                    if line.product_id and line.product_id.product_tmpl_id
                })
                if not tmpl_ids:
                    continue
                try:
                    allowed = order.company_id.ids or \
                        self.env.company.ids or []
                except Exception:
                    allowed = []
                env_sudo = order.with_context(
                    allowed_company_ids=allowed,
                    active_test=False).sudo().env
                boms = env_sudo['mrp.bom'].search([
                    ('active', '=', True),
                    ('product_tmpl_id', 'in', tmpl_ids),
                    ('type', '=', 'subcontract'),
                    ('company_id', 'in',
                     [False, order.company_id.id]),
                ])
                for bom in boms:
                    try:
                        if bom.product_id:
                            line_pids = {
                                line.product_id.id
                                for line in order.order_line
                                if line.product_id}
                            if bom.product_id.id not in line_pids:
                                continue
                        if vendor.id in bom.subcontractor_ids.ids:
                            continue
                        bom.write({
                            'subcontractor_ids': [(4, vendor.id)],
                        })
                        _logger.info(
                            'PO %s: vendor %s added to subcontract BOM %s.',
                            order.name, vendor.id, bom.id)
                    except Exception:
                        _logger.warning(
                            'PO %s: could not update BOM %s.',
                            order.name, bom.id, exc_info=True)
                        try:
                            order.message_post(
                                body=self.env._(
                                    'Could not automatically register vendor '
                                    'on subcontract BOM %(bom)s; please verify '
                                    'resupply transfers were created.',
                                    bom=bom.display_name,
                                ),
                                subtype_xmlid='mail.mt_note',
                            )
                        except Exception:
                            _logger.warning(
                                'PO %s: could not post BOM warning to chatter.',
                                order.name, exc_info=True)
            except Exception:
                _logger.warning(
                    'Subcontract auto-register failed for an order.',
                    exc_info=True)
