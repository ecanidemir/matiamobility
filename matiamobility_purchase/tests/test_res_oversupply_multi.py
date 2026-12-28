# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""RES over-supply multi-component tests (TransactionCase, rollback)."""

from odoo.tests.common import TransactionCase, tagged

from ..models.res_oversupply_wizard import _common_delta, _open_subcontract_mo


class _FakeSet(list):
    """Minimal recordset stand-in supporting ``filtered`` only."""

    def filtered(self, func):
        """Return the items passing ``func`` as the same fake type."""
        return type(self)(item for item in self if func(item))


class _FakeMO:
    """Fake ``mrp.production`` reduced to name and state."""

    def __init__(self, name, state):
        """Store identifying name and workflow state."""
        self.name = name
        self.state = state


class _FakeOriginMove:
    """Fake origin move exposing its production."""

    def __init__(self, production):
        """Store the linked fake production."""
        self.production_id = production


class _FakeOrigins(_FakeSet):
    """Origin moves stand-in aggregating their productions."""

    @property
    def production_id(self):
        """Return every production linked from these origin moves."""
        return _FakeSet(move.production_id for move in self)


class _FakeReceiptMove:
    """Fake PO receipt move with subcontract flag and origins."""

    def __init__(self, is_subcontract, origins):
        """Store the subcontract flag and origin moves."""
        self.is_subcontract = is_subcontract
        self._origins = origins

    @property
    def move_orig_ids(self):
        """Return this move's origin moves as a fake set."""
        return _FakeOrigins(self._origins)


class _FakeReceiptMoves(_FakeSet):
    """Receipt moves stand-in aggregating their origin moves."""

    @property
    def move_orig_ids(self):
        """Return all origin moves of the contained receipt moves."""
        origins = []
        for move in self:
            origins.extend(move.move_orig_ids)
        return _FakeOrigins(origins)


class _FakeProduct:
    """Fake finished product with a display name."""

    display_name = "Widget"


class _FakeEnv:
    """Fake environment whose translation is the identity."""

    def _translate(self, text):
        """Return the source text unchanged."""
        return text

    _ = _translate


class _FakeLine:
    """Fake PO line exposing move chain, product, env, received qty."""

    def __init__(self, moves, qty_received=0.0):
        """Store receipt moves and the already received quantity."""
        self.move_ids = _FakeReceiptMoves(moves)
        self.product_id = _FakeProduct()
        self.env = _FakeEnv()
        self.qty_received = qty_received


def _fake_line(states, qty_received=0.0):
    """Build a fake PO line whose subcontract chain carries ``states``."""
    origins = [_FakeOriginMove(_FakeMO("MO%d" % idx, state))
               for idx, state in enumerate(states, start=1)]
    return _FakeLine(
        [_FakeReceiptMove(True, origins)], qty_received=qty_received
    )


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

    def test_05_open_mo_backorder_chain(self):
        """Done chain links are ignored; the single open MO wins."""
        line = _fake_line(["done", "done", "confirmed"])
        # A non-subcontract receipt linked to an open MO must not count.
        line.move_ids.append(
            _FakeReceiptMove(
                False, [_FakeOriginMove(_FakeMO("EXTRA", "progress"))]
            )
        )
        mo, reason = _open_subcontract_mo(line)
        self.assertIsNone(reason)
        self.assertEqual(len(mo), 1)
        self.assertEqual(mo[0].name, "MO3")
        self.assertEqual(mo[0].state, "confirmed")

    def test_06_open_mo_partially_received_line(self):
        """A partially received line still returns its open MO."""
        line = _fake_line(["done", "progress"], qty_received=12.0)
        mo, reason = _open_subcontract_mo(line)
        self.assertIsNone(reason)
        self.assertEqual(len(mo), 1)
        self.assertEqual(mo[0].state, "progress")

    def test_07_open_mo_none_when_chain_closed(self):
        """Fully received line with closed MOs gives a clear reason."""
        line = _fake_line(["done", "done"], qty_received=88.0)
        mo, reason = _open_subcontract_mo(line)
        self.assertFalse(mo)
        self.assertIn("No open subcontract MO for Widget", reason)
        self.assertIn("fully received", reason)
        self.assertNotIn("was not found", reason)

    def test_08_open_mo_multiple_open(self):
        """Two open MOs are reported instead of guessing one."""
        line = _fake_line(["confirmed", "progress"])
        mo, reason = _open_subcontract_mo(line)
        self.assertFalse(mo)
        self.assertIn("matches multiple open subcontract MOs", reason)
        self.assertIn("Widget", reason)
