# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Company-scoped netting (TransactionCase, rollback).

TR-located product nets only TR free stock; US stock stays visible
as info. Location-less products keep the pooled behaviour.
"""

from odoo.tests import TransactionCase, tagged

from ..models.procurement_helpers import _planning_scoped_avail


@tagged("post_install", "matiamobility_planning")
class TestPlanningCompanyNetting(TransactionCase):
    """Scoped avail unit checks (no stock moves, no 15 writes)."""

    def test_01_tr_scoped_ignores_us(self):
        """TR located: US free stock must not erode the net."""
        scoped, other = _planning_scoped_avail(
            1, {1: {"location": "tr"}}, 0.0, 0.0, 50.0, 0.0,
        )
        self.assertEqual(scoped, 0.0)
        self.assertEqual(other, 50.0)

    def test_02_us_scoped_ignores_tr(self):
        """US located: TR free stock must not erode the net."""
        scoped, other = _planning_scoped_avail(
            2, {2: {"location": "us"}}, 30.0, 0.0, 0.0, 0.0,
        )
        self.assertEqual(scoped, 0.0)
        self.assertEqual(other, 30.0)

    def test_03_unlocated_keeps_pool(self):
        """No location: pooled behaviour unchanged."""
        scoped, other = _planning_scoped_avail(
            3, {}, 10.0, 2.0, 50.0, 5.0,
        )
        self.assertEqual(scoped, (10.0 - 2.0) + (50.0 - 5.0))
        self.assertEqual(other, 0.0)

    def test_04_scoped_clamps_reserved(self):
        """Scoped side clamps reserved overhang to zero."""
        scoped, other = _planning_scoped_avail(
            4, {4: {"location": "tr"}}, 5.0, 8.0, 7.0, 1.0,
        )
        self.assertEqual(scoped, 0.0)
        self.assertEqual(other, 6.0)
