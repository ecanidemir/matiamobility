# -*- coding: utf-8 -*-
"""Manual price/location overrides per product (global, all plans).

19 degisikligi: ``_sql_constraints`` YASAK -> ``models.Constraint``.
"""
from odoo import _, fields, models
from odoo.exceptions import UserError


class MatiamobilityPlanningPriceOverride(models.Model):
    """Manual USD price + purchase location for one product.

    @param product_id: product this override belongs to (unique).
    @param corrected_price_usd: manual USD unit price, 0.0 = none set.
    @param location: 'tr' / 'us' purchase location, False = not chosen.
    """

    _name = 'matiamobility.planning.price.override'
    _description = 'Matia Manual Price Override (global per product)'

    product_id = fields.Many2one(
        'product.product', required=True, ondelete='cascade',
        help='Product this manual price/location belongs to.')
    corrected_price_usd = fields.Float(
        digits=(16, 4), default=0.0,
        help='Manual USD unit price per plan-line UoM. Overrides the '
             'last-buy USD price in rolled costs, supplier totals and '
             'draft RFQs when greater than zero.')
    location = fields.Selection(
        [('tr', 'TR'), ('us', 'US')],
        help='Purchase location: routes the draft RFQ to the TR or US '
             'company. Empty keeps the last-buy company rule.')

    _product_uniq = models.Constraint(
        'UNIQUE(product_id)',
        'Only one price override per product is allowed.',
    )

    def copy(self, default=None):
        """Block duplication: the UNIQUE(product_id) would explode.

        @param default: unused, duplication is always refused.
        @raise UserError: always.
        """
        raise UserError(self.env._(
            'Price overrides cannot be duplicated. '
            'Edit the original instead.'))
