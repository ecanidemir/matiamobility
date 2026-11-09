# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Altyapi saglik testleri (TransactionCase, rollback'li).

Politika: is verisi iddia ETME (sayimlar degisir); yalnizca altyapi varligi
+ kayit esikleri iddia et. Detay: odoo-test-writer skill'i.
"""
from odoo.tests.common import TransactionCase, tagged


@tagged('matiamobility_base')
class TestBaseSanity(TransactionCase):
    """Modul kurulu mu, kayit iskeleti saglikli mi?"""

    def test_00_module_installed(self):
        """matiamobility_base kurulu olmali."""
        mod = self.env['ir.module.module'].search(
            [('name', '=', 'matiamobility_base')], limit=1)
        self.assertTrue(mod, 'matiamobility_base kaydi yok')
        self.assertEqual(mod.state, 'installed')

    def test_01_tax_office_registry_seeded(self):
        """Vergi dairesi kaydi yuklu olmali (GIB, 1000+ satir)."""
        n = self.env['l10n.tr.tax.office'].search_count([])
        self.assertGreater(n, 1000, 'vergi dairesi kaydi eksik: %d' % n)

    def test_02_try_currency_present(self):
        """TRY para birimi aktif olmali (TCMB cron'un dayanagi)."""
        cur = self.env['res.currency'].search(
            [('name', '=', 'TRY'), ('active', '=', True)], limit=1)
        self.assertTrue(cur, 'aktif TRY yok')
