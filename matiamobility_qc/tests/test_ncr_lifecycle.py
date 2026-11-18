# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html)
"""NCR lifecycle smoke tests (transactional, no stock movement).

Covers the two invariants that every other flow depends on:
- a new NCR starts as a draft with its per-warehouse NCR location resolved;
- submitting without affected products is blocked instead of creating an
  empty NCR in the manager queue.

Deeper flows (segregation with real quants, decision, closing) need stock
fixtures and are covered separately once the fixture builder lands.
"""

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestNcrLifecycle(TransactionCase):
    """Lifecycle guards for ``matiamobility.ncr``."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Ncr = cls.env["matiamobility.ncr"]
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "NCR Test Warehouse", "code": "NCRT"}
            )

    def _create_ncr(self, **overrides):
        values = {
            "warehouse_id": self.warehouse.id,
            "source_location_id": self.warehouse.lot_stock_id.id,
            "source_type": "standalone",
            "detected_at_location": "warehouse",
            "reporter_id": self.env.user.id,
            "report_date": fields.Date.today(),
        }
        values.update(overrides)
        return self.Ncr.create(values)

    def test_create_defaults_to_draft_with_ncr_location(self):
        """A manual NCR opens as draft and resolves its NCR location."""
        ncr = self._create_ncr()

        self.assertEqual(ncr.state, "draft")
        self.assertTrue(
            ncr.ncr_location_id, "The per-warehouse NCR location must be resolved on create."
        )
        self.assertTrue(ncr.track_stock, "Tracked stock is the default for new NCRs.")
        self.assertFalse(ncr.segregated, "Nothing is segregated before submit.")

    def test_submit_without_lines_is_blocked(self):
        """Submit refuses an NCR with no affected products and stays draft."""
        ncr = self._create_ncr()

        with self.assertRaises(UserError):
            ncr.action_submit()

        self.assertEqual(ncr.state, "draft", "A blocked submit must not change the state.")
        self.assertFalse(ncr.segregated)
