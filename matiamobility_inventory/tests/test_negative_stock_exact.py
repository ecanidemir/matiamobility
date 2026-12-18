# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Exact-location negative-stock block and scrap auto-location.

A parent location with no stock of its own must not be validated from
while its child holds the goods: the block stops the validation (or
the scrap is redirected to the stocked child first). Regression test
for the WHTR/Stock (-2) vs WHTR/Stock/OTS Storage/7D case.
"""

from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from unittest import mock


@tagged("post_install", "-at_install")
class TestNegativeStockExact(TransactionCase):
    """Parent demand is never covered by child stock."""

    @classmethod
    def setUpClass(cls):
        """Create a stocked child under an empty parent location.

        @return: None.
        """
        super().setUpClass()
        cls.company = cls.env.company
        cls.product = cls.env["product.product"].create(
            {"name": "TEST NEG EXACT PRODUCT", "is_storable": True}
        )
        cls.picking_type = cls.env["stock.picking.type"].search(
            [("code", "=", "internal"), ("company_id", "=", cls.env.company.id)],
            limit=1,
        )
        assert cls.picking_type, "internal picking type not found"
        cls.dest = cls.picking_type.default_location_dest_id
        assert cls.dest, "internal picking dest missing"
        Location = cls.env["stock.location"]
        cls.parent = Location.create(
            {
                "name": "TEST NEG EXACT PARENT",
                "usage": "internal",
                "location_id": cls.dest.id,
            }
        )
        cls.child = Location.create(
            {
                "name": "TEST NEG EXACT CHILD",
                "usage": "internal",
                "location_id": cls.parent.id,
            }
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.child, 339.0
        )
        cls.lot_product = cls.env["product.product"].create(
            {"name": "TEST NEG EXACT LOT PRODUCT", "is_storable": True,
             "tracking": "lot"}
        )
        cls.lot_a = cls.env["stock.lot"].create(
            {
                "name": "TEST NEG EXACT LOT A",
                "product_id": cls.lot_product.id,
                "company_id": cls.company.id,
            }
        )
        cls.lot_b = cls.env["stock.lot"].create(
            {
                "name": "TEST NEG EXACT LOT B",
                "product_id": cls.lot_product.id,
                "company_id": cls.company.id,
            }
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.lot_product, cls.child, 10.0, lot_id=cls.lot_a
        )
        cls.scrap_location = cls.env["stock.location"].search(
            [
                ("usage", "=", "inventory"),
                ("company_id", "in", [cls.company.id, False]),
            ],
            limit=1,
        )
        assert cls.scrap_location, "inventory loss location not found"

    def _make_move(self, location, quantity):
        """Create, confirm and prepare an internal move for validation.

        @param location: source ``stock.location`` record.
        @param quantity: done quantity to validate.
        @return: ``stock.move`` record ready for ``_action_done``.
        """
        move = self.env["stock.move"].create(
            {
                "product_id": self.product.id,
                "product_uom_qty": quantity,
                "product_uom": self.product.uom_id.id,
                "location_id": location.id,
                "location_dest_id": self.dest.id,
                "company_id": self.company.id,
            }
        )
        move._action_confirm()
        # A configured warehouse may reserve manually: assign explicitly.
        move._action_assign()
        move.quantity = quantity
        # Core `_action_done` only validates picked moves: mark as the UI does.
        move.move_line_ids.picked = True
        move.picked = True
        return move

    def test_parent_move_blocked_child_stock_ignored(self):
        """A stockless parent is blocked even when its child is stocked.

        Assignment reserves at the real quant location, so the line lands
        in the child; the guard judges the location Odoo deducts from.
        Pin the line back to the empty parent (the original WHTR/Stock
        case) to keep the parent-demand assertion.
        """
        move = self._make_move(self.parent, 2.0)
        move.move_line_ids.location_id = self.parent.id
        with self.assertRaises(ValidationError):
            move._action_done()

    def test_child_move_passes(self):
        """A stocked child location validates normally."""
        move = self._make_move(self.child, 2.0)
        move._action_done()
        self.assertEqual(move.state, "done")

    def test_helper_finds_stocked_child(self):
        """The helper prefers the stocked child over the empty parent."""
        found = self.env[
            "stock.move"
        ]._find_matiamobility_available_location(
            self.product, self.parent, 2.0
        )
        self.assertTrue(found)
        self.assertEqual(found.id, self.child.id)

    def test_helper_empty_when_nowhere_stocked(self):
        """No location qualifies when the demand exceeds every stock."""
        found = self.env[
            "stock.move"
        ]._find_matiamobility_available_location(
            self.product, self.parent, 100000.0
        )
        self.assertFalse(found)

    def _make_scrap(self, location, quantity):
        """Create a draft scrap order.

        @param location: source ``stock.location`` record.
        @param quantity: scrap quantity.
        @return: draft ``stock.scrap`` record.
        """
        return self.env["stock.scrap"].create(
            {
                "product_id": self.product.id,
                "product_uom_id": self.product.uom_id.id,
                "scrap_qty": quantity,
                "location_id": location.id,
                "scrap_location_id": self.scrap_location.id,
                "company_id": self.company.id,
            }
        )

    def test_scrap_redirects_to_stocked_child(self):
        """A parent scrap moves to the stocked child and validates."""
        scrap = self._make_scrap(self.parent, 2.0)
        scrap.do_scrap()
        self.assertEqual(scrap.state, "done")
        self.assertEqual(scrap.location_id.id, self.child.id)

    def test_scrap_blocked_when_nowhere_stocked(self):
        """A scrap with no stocked alternative is blocked, not moved."""
        scrap = self._make_scrap(self.parent, 100000.0)
        with self.assertRaises(ValidationError):
            scrap.do_scrap()
        self.assertEqual(scrap.location_id.id, self.parent.id)

    def test_line_location_decides_not_move_source(self):
        """Detailed lines are judged at their own location.

        A parent-sourced move whose lines sit in the stocked child
        passes; a child-sourced move whose lines sit in the empty
        parent is blocked.
        """
        move = self._make_move(self.parent, 2.0)
        move.move_line_ids.location_id = self.child.id
        move._action_done()
        self.assertEqual(move.state, "done")

        move = self._make_move(self.child, 2.0)
        move.move_line_ids.location_id = self.parent.id
        with self.assertRaises(ValidationError):
            move._action_done()

    def _make_lot_move(self, location, lot, quantity):
        """Create a confirmed lot-tracked move ready for validation.

        @param location: source ``stock.location`` record.
        @param lot: ``stock.lot`` record pinned on the lines.
        @param quantity: done quantity to validate.
        @return: ``stock.move`` record ready for ``_action_done``.
        """
        move = self.env["stock.move"].create(
            {
                "product_id": self.lot_product.id,
                "product_uom_qty": quantity,
                "product_uom": self.lot_product.uom_id.id,
                "location_id": location.id,
                "location_dest_id": self.dest.id,
                "company_id": self.company.id,
            }
        )
        move._action_confirm()
        # A configured warehouse may reserve manually: assign explicitly.
        move._action_assign()
        move.quantity = quantity
        move.move_line_ids.lot_id = lot.id
        # Core `_action_done` only validates picked moves: mark as the UI does.
        move.move_line_ids.picked = True
        move.picked = True
        return move

    def test_lot_bucket_blocks_unstocked_lot(self):
        """The lot bucket stops an unstocked lot on stocked ground.

        Lot B has no stock at the child: blocked even though the
        product-level bucket at the same location would pass. The
        move-line guard rejects the lot as soon as it is written, so the
        error comes from the setup line, not from ``_action_done``.
        """
        with self.assertRaises(ValidationError):
            self._make_lot_move(self.child, self.lot_b, 2.0)

    def test_lot_bucket_passes_stocked_lot(self):
        """A stocked lot validates normally."""
        move = self._make_lot_move(self.child, self.lot_a, 2.0)
        move._action_done()
        self.assertEqual(move.state, "done")

    def _make_line(self, location, quantity, lot=False, planning_flag=False):
        """Create one open lot-tracked move line at ``location``.

        @param location: source ``stock.location`` record.
        @param quantity: line quantity to write.
        @param lot: ``stock.lot`` record or False for a lot-less line.
        @param planning_flag: set the lot-less planning context flag.
        @return: the created ``stock.move.line`` record.
        """
        move = self.env["stock.move"].create(
            {
                "product_id": self.lot_product.id,
                "product_uom_qty": quantity,
                "product_uom": self.lot_product.uom_id.id,
                "location_id": location.id,
                "location_dest_id": self.dest.id,
                "company_id": self.company.id,
            }
        )
        line_model = self.env["stock.move.line"]
        if planning_flag:
            line_model = line_model.with_context(
                matia_allow_lotless_planning=True
            )
        return line_model.create(
            {
                "move_id": move.id,
                "product_id": self.lot_product.id,
                "product_uom_id": self.lot_product.uom_id.id,
                "location_id": location.id,
                "location_dest_id": self.dest.id,
                "company_id": self.company.id,
                "lot_id": lot.id if lot else False,
                "quantity": quantity,
            }
        )

    def test_lot_guard_blocks_internal_source(self):
        """Lot-less positive qty is blocked on an internal source."""
        with self.assertRaises(ValidationError):
            self._make_line(self.child, 2.0)

    def test_lot_guard_skips_subcontracting_source(self):
        """Subcontracting receipt lines pass the lot guard untouched.

        Core subcontracting sync writes quantity before lot during
        validation, and the subcontracting location carries internal
        usage, so neither the lot-required branch nor the lot-stock
        branch may fire on its lines (WHTR/IN/26-00296 regression:
        the receipt was blocked although Bridge Support qty was 0).
        """
        if "subcontracting_location_id" not in self.env["res.company"]._fields:
            self.skipTest("mrp_subcontracting is not installed")
        sub_loc = self.env["stock.location"].create(
            {
                "name": "TEST NEG EXACT SUBCONTRACTING",
                "usage": "internal",
                "location_id": self.dest.id,
                "company_id": self.company.id,
            }
        )
        self.company.subcontracting_location_id = sub_loc.id
        bare_line = self._make_line(sub_loc, 2.0)
        self.assertEqual(bare_line.quantity, 2.0)
        lot_line = self._make_line(sub_loc, 2.0, lot=self.lot_b)
        self.assertEqual(lot_line.quantity, 2.0)

    def test_lot_guard_skips_planning_flag(self):
        """MO planning flag lets lot-less plan lines pass the guard.

        Partial-run planning writes lot-less picked plan lines at
        internal locations (lots become mandatory only at Produce),
        so under ``matia_allow_lotless_planning`` neither branch may
        fire: the lot-less line stays, and the unstocked-lot line
        passes too. Unflagged manual entry stays blocked (see
        ``test_lot_guard_blocks_internal_source``).
        """
        bare_line = self._make_line(self.child, 2.0, planning_flag=True)
        self.assertEqual(bare_line.quantity, 2.0)
        self.assertFalse(bare_line.lot_id)
        lot_line = self._make_line(
            self.child, 2.0, lot=self.lot_b, planning_flag=True
        )
        self.assertEqual(lot_line.quantity, 2.0)

    def test_scrap_ncr_linked_not_redirected(self):
        """An NCR-linked scrap stays in quarantine and is blocked.

        The NCR guard is faked so this runs without the QC module: any
        truthy ``search`` result must skip the redirect.
        """

        class FakeNcrLine:
            """Stand-in answering like an NCR line recordset."""

            linked = []

            @classmethod
            def search(cls, domain, limit=None):
                """Pretend the linked scraps are quarantine-linked.

                @param domain: ignored search domain.
                @param limit: ignored limit.
                @return: list-like with a ``mapped`` method.
                """

                class FakeResult(list):
                    """Minimal recordset stand-in with mapped()."""

                    def mapped(self, field):
                        """Return linked scrap ids for the scrap field.

                        @param field: field path (only scrap link).
                        @return: linked scrap ids.
                        """
                        assert field == "scrap_id.id"
                        return list(self)

                return FakeResult(cls.linked)

        real_get = type(self.env).get
        env = self.env

        def fake_get(self_env, name, default=None):
            """Answer the NCR model with the fake, delegate the rest.

            @param self_env: environment (unused).
            @param name: requested model name.
            @param default: fallback for unknown models.
            @return: fake NCR line model or the real lookup.
            """
            if name == "matiamobility.ncr.line":
                return FakeNcrLine
            return real_get(env, name, default)

        scrap = self._make_scrap(self.parent, 2.0)
        FakeNcrLine.linked = [scrap.id]
        with mock.patch.object(type(self.env), "get", fake_get):
            with self.assertRaises(ValidationError):
                scrap.do_scrap()
        self.assertEqual(scrap.location_id.id, self.parent.id)
