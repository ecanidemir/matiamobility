# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Validation heals stale Picked flags left on cancelled moves."""

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestPickedCancelGuard(TransactionCase):
    """Odoo 19 validates Picked lines only; a stale flag blocks it."""

    @classmethod
    def setUpClass(cls):
        """Create two stocked products and resolve the internal type."""
        super().setUpClass()
        cls.products = cls.env["product.product"]
        for name in ("TEST PICKED CANCEL GUARD A", "TEST PICKED CANCEL GUARD B"):
            cls.products |= cls.env["product.product"].create(
                {"name": name, "is_storable": True}
            )
        cls.picking_type = cls.env["stock.picking.type"].search(
            [("code", "=", "internal")], limit=1
        )
        assert cls.picking_type, "internal picking type not found"
        cls.src = cls.picking_type.default_location_src_id
        cls.dest = cls.picking_type.default_location_dest_id
        assert cls.src and cls.dest, "picking type locations missing"
        for product in cls.products:
            cls.env["stock.quant"]._update_available_quantity(
                product, cls.src, 100.0
            )

    def _make_picking(self, quantities):
        """Create a confirmed picking with one move per demand quantity.

        Each move gets its own product: core merges same-product moves
        on confirm, and the scenario needs separate lines.

        @param quantities: list of demand quantities (max two moves).
        @return: (picking, moves) tuple.
        """
        assert len(quantities) <= len(self.products)
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.picking_type.id,
                "location_id": self.src.id,
                "location_dest_id": self.dest.id,
            }
        )
        moves = self.env["stock.move"]
        for qty, product in zip(quantities, self.products):
            moves |= self.env["stock.move"].create(
                {
                    "product_id": product.id,
                    "product_uom_qty": qty,
                    "product_uom": product.uom_id.id,
                    "picking_id": picking.id,
                    "location_id": self.src.id,
                    "location_dest_id": self.dest.id,
                }
            )
        picking.action_confirm()
        return picking, moves

    def _poison_cancelled_move(self, move):
        """Cancel a move, then re-flag it the way the core auto-pick does.

        ``_action_cancel`` clears the flag, but the next validation
        without a picked open line writes ``picked = True`` on every
        move of the picking, cancelled ones included. Their compute
        skips the cancel state, so the flag sticks.
        """
        move.quantity = 0.0
        move._action_cancel()
        assert move.state == "cancel"
        assert not move.picked
        move.picked = True
        assert move.picked, "cancelled move carries the stale flag"

    def _validate(self, picking):
        """Run the step the backorder wizard performs on confirm.

        @param picking: ``stock.picking`` record.
        @return: the standard validation result.
        """
        return picking.with_context(
            button_validate_picking_ids=picking.ids, skip_backorder=True
        ).button_validate()

    def test_clear_only_cancelled_picks(self):
        """Only cancelled moves lose the flag; open picks stay."""
        picking, (open_move, stale_move) = self._make_picking([10.0, 10.0])
        open_move.quantity = 4.0
        open_move.picked = True
        self._poison_cancelled_move(stale_move)

        cleared = picking._matia_clear_cancelled_picks()

        self.assertEqual(cleared, stale_move)
        self.assertFalse(stale_move.picked)
        self.assertTrue(open_move.picked, "open picked line keeps its selection")
        self.assertFalse(
            picking._matia_clear_cancelled_picks(),
            "second pass has nothing left to clear",
        )

    def test_stale_cancelled_pick_no_longer_blocks_validation(self):
        """A poisoned picking moves the typed quantity and backorders the rest."""
        picking, (open_move, stale_move) = self._make_picking([10.0, 10.0])
        self._poison_cancelled_move(stale_move)
        open_move.quantity = 5.0
        self.assertFalse(open_move.picked, "a typed quantity alone does not pick")

        self._validate(picking)

        self.assertEqual(picking.state, "done")
        self.assertEqual(open_move.state, "done")
        self.assertEqual(stale_move.state, "cancel")
        backorder = self.env["stock.picking"].search(
            [("backorder_id", "=", picking.id)]
        )
        self.assertEqual(len(backorder), 1)
        self.assertEqual(
            sum(backorder.move_ids.mapped("product_uom_qty")),
            5.0,
            "the unvalidated remainder goes to the backorder",
        )

    def test_plain_validation_is_unchanged(self):
        """No stale flag: the transfer validates exactly as in core."""
        picking, (move,) = self._make_picking([4.0])
        move.quantity = 4.0

        self._validate(picking)

        self.assertEqual(picking.state, "done")
        self.assertEqual(move.state, "done")
        self.assertFalse(
            self.env["stock.picking"].search([("backorder_id", "=", picking.id)])
        )
