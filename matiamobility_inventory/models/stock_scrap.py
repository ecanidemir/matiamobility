# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Redirect scrap orders to the stocked sub-location when needed.

A scrap order validated from a parent location (e.g. WHTR/Stock) while
the product physically sits in a child location (e.g. WHTR/Stock/OTS
Storage/7D) would otherwise drive the parent negative. Before the core
validation runs, a draft scrap whose exact source lacks on-hand is
pointed at a stocked descendant or sibling location holding enough
free product. Scraps linked to an NCR quarantine line are never
redirected: quarantine stock must be scrapped where it was segregated.
When nothing nearby covers the quantity, the location is left alone
and the negative-stock block raises its error.
"""

import logging

from odoo import _, models

_logger = logging.getLogger(__name__)


class StockScrap(models.Model):
    """Auto-correct the scrap source to a stocked location.

    The redirect runs in the same transaction as the validation, so a
    concurrent stock change is still judged by the exact-location block
    in ``stock.move._action_done``.
    """

    _inherit = "stock.scrap"

    def do_scrap(self):
        """Validate scraps, redirecting stockless sources first.

        @return: super result.
        """
        self._redirect_matiamobility_to_stocked_location()
        return super().do_scrap()

    def _redirect_matiamobility_to_stocked_location(self):
        """Point draft scraps at a stocked internal location.

        Only draft scraps from an ``internal`` source with insufficient
        exact on-hand are touched. NCR-linked scraps, subcontractor
        stock locations and non-positive quantities are skipped.

        @return: None.
        """
        Move = self.env["stock.move"]
        # Quarantine integrity: NCR-linked scraps must stay where the
        # stock was segregated. Collected once for the whole batch.
        NcrLine = self.env.get("matiamobility.ncr.line")
        ncr_scrap_ids = set()
        if NcrLine is not None:
            ncr_scrap_ids = set(
                NcrLine.search([("scrap_id", "in", self.ids)]).mapped(
                    "scrap_id.id"
                )
            )
        for scrap in self:
            if scrap.state != "draft":
                continue
            product = scrap.product_id
            location = scrap.location_id
            if not product or not location:
                continue
            if location.usage != "internal":
                continue
            company = scrap.company_id
            sub_ids = set()
            if (
                company
                and "subcontracting_location_id" in company._fields
                and company.subcontracting_location_id
            ):
                sub_ids.add(company.subcontracting_location_id.id)
            if location.id in sub_ids:
                continue
            # An NCR scrap must stay where the stock was segregated,
            # even when that location is short.
            if scrap.id in ncr_scrap_ids:
                continue
            demand = scrap.product_uom_id._compute_quantity(
                scrap.scrap_qty or 0.0,
                product.uom_id,
                rounding_method="HALF-UP",
            )
            if product.uom_id.compare(demand, 0.0) <= 0:
                continue
            lot = scrap.lot_id or False
            quant_domain = [
                ("product_id", "=", product.id),
                ("location_id", "=", location.id),
            ]
            if lot:
                quant_domain.append(("lot_id", "=", lot.id))
            onhand = 0.0
            for quant in self.env["stock.quant"].sudo().search(quant_domain):
                if (
                    company
                    and quant.company_id
                    and quant.company_id.id != company.id
                ):
                    continue
                onhand += quant.quantity or 0.0
            if product.uom_id.compare(onhand - demand, 0.0) >= 0:
                continue
            alternative = Move._find_matiamobility_available_location(
                product,
                location,
                demand,
                lot=lot,
                company_ids={company.id} if company else set(),
                skip_ids=sub_ids,
            )
            if not alternative:
                continue
            old_name = location.display_name
            scrap.location_id = alternative.id
            try:
                scrap.message_post(
                    body=self.env._(
                        "Scrap source had insufficient stock at %(old)s; "
                        "moved to %(new)s.",
                        old=old_name,
                        new=alternative.display_name,
                    ),
                    subtype_xmlid="mail.mt_note",
                )
            except Exception:
                _logger.warning(
                    "Scrap source redirect note skipped for %s",
                    scrap.name,
                    exc_info=True,
                )
