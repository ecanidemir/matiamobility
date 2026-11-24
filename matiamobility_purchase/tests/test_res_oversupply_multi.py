# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""RES over-supply multi-component tests (TransactionCase, rollback)."""

from odoo.tests.common import TransactionCase, tagged

from ..models.res_oversupply_wizard import _common_delta


@tagged("post_install", "matiamobility_purchase")
class TestResOversupplyMulti(TransactionCase):
    """Balanced multi-component delta and shortcut fields."""

    def test_00_module_installed(self):
        """Module must be installed."""
        mod = self.env["ir.module.module"].search(
            [("name", "=", "matiamobility_purchase")], limit=1
        )
        self.assertTrue(mod, "module record missing")
        self.assertEqual(mod.state, "installed")

    def test_01_common_delta_balanced(self):
        """Equal deltas return the shared count."""
        self.assertEqual(_common_delta([(2.0, 1.0), (2.0, 1.0)]), 2)
        self.assertEqual(_common_delta([(1.0, 1.0), (2.0, 2.0)]), 1)

    def test_02_common_delta_buffer(self):
        """All below one finished unit means buffer, no growth."""
        self.assertEqual(_common_delta([(0.5, 1.0), (0.5, 1.0)]), 0)

    def test_03_common_delta_unbalanced(self):
        """Unequal deltas or missing coverage block growth."""
        self.assertIsNone(_common_delta([(2.0, 1.0), (1.0, 1.0)]))
        self.assertIsNone(_common_delta([(2.0, 1.0), (0.0, 1.0)]))
        self.assertIsNone(_common_delta([(2.0, 0.0)]))

    def test_04_shortcut_fields_exist(self):
        """RES shortcut fields are present on stock.move."""
        fields = self.env["stock.move"].fields_get(
            [
                "matia_subcontract_mo_id",
                "matia_purchase_order_id",
                "matia_mo_is_subcontract",
            ]
        )
        self.assertIn("matia_subcontract_mo_id", fields)
        self.assertIn("matia_purchase_order_id", fields)
        self.assertIn("matia_mo_is_subcontract", fields)
