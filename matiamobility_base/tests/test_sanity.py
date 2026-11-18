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
        """TRY para birimi kayitli olmali; aktifligi ortama baglidir.

        Uretim veritabaninda TR yerelleştirmesi TRY'yi aktive eder; temiz bir
        CI veritabaninda kayit vardir ama pasif olabilir. Kaydin yoklugu
        gercek bir sorundur, aktiflik ise ortam verisidir.
        """
        cur = self.env['res.currency'].with_context(active_test=False).search(
            [('name', '=', 'TRY')], limit=1)
        self.assertTrue(cur, 'TRY para birimi kaydi yok (TCMB cron dayanagi)')
        if not cur.active:
            self.skipTest('TRY kayitli ama bu veritabaninda pasif (TR yerelleştirmesi aktive eder)')
