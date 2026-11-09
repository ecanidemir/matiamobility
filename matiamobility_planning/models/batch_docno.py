# -*- coding: utf-8 -*-
"""Copy batch Doc No to transfers before batch validation.

Kaynak: matia (Odoo 15) ``stock_picking_batch_docno.py``.
19'da da guard'li: Studio ``x_docno`` veya l10n_tr ``document_number``
yoksa sessizce hicbir sey yapmaz.
"""
import logging

from odoo import models


_logger = logging.getLogger(__name__)


class StockPickingBatchDocno(models.Model):
    """Propagate batch Doc No to open transfers on validate."""

    _inherit = 'stock.picking.batch'

    def action_done(self):
        """Copy Doc No to open transfers, then validate as usual.

        @return: super result.
        """
        try:
            self._planning_copy_docno_to_pickings()
        except Exception:
            _logger.exception('Batch Doc No copy failed.')
        return super(StockPickingBatchDocno, self).action_done()

    def _planning_copy_docno_to_pickings(self):
        """Write each batch's Doc No onto its open transfers.

        Guards: ``x_docno`` is a Studio field and ``document_number``
        comes from ``l10n_tr``; either may be absent and then nothing
        happens. Filled numbers are overwritten (user decision).

        @return: None.
        """
        if 'x_docno' not in self._fields:
            return
        for batch in self:
            docno = (batch['x_docno'] or '').strip()
            if not docno:
                continue
            pickings = batch.picking_ids.filtered(
                lambda p: p.state not in ('done', 'cancel'))
            if not pickings or 'document_number' not in pickings._fields:
                continue
            pickings.write({'document_number': docno})
