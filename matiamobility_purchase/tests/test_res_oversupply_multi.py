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


@tagged("post_install", "-at_install", "matiamobility_purchase")
class TestResOversupplyOpenMo(TransactionCase):
    """RES over-supply growth on a partially received PO line (real chain).

    Setup mirrors the production shape behind the fix: a partial
    receipt leaves a done MO slice plus one confirmed successor MO
    with qty_produced 0, while the PO line already shows
    qty_received > 0. The oversupply wizard must grow through that
    single open successor instead of reporting the MO as missing.
    """

    @classmethod
    def _search_or_create(cls, model, name, extra_vals=None):
        """Return the record named ``name`` or create it (rerun-safe).

        Post-install class data commits to the staging database, so
        a plain create of the same names on the next run collides
        (product template name is a jsonb column in staging).
        Searching first reuses the records a previous run created.
        """
        record = cls.env[model].search([("name", "=", name)], limit=1)
        if record:
            return record
        vals = {"name": name}
        vals.update(extra_vals or {})
        return cls.env[model].create(vals)

    @classmethod
    def setUpClass(cls):
        """Vendor, component, finished product and subcontract BOM."""
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.vendor = cls._search_or_create(
            "res.partner", "TEST RESMO Vendor", {"supplier_rank": 1}
        )
        cls.comp = cls._search_or_create(
            "product.product", "TEST RESMO Comp", {"is_storable": True}
        )
        cls.finished = cls._search_or_create(
            "product.product", "TEST RESMO Finished", {"is_storable": True}
        )
        supplierinfo = cls.env["product.supplierinfo"].search(
            [
                ("partner_id", "=", cls.vendor.id),
                ("product_tmpl_id", "=", cls.finished.product_tmpl_id.id),
            ],
            limit=1,
        )
        if not supplierinfo:
            cls.env["product.supplierinfo"].create(
                {
                    "partner_id": cls.vendor.id,
                    "product_tmpl_id": cls.finished.product_tmpl_id.id,
                    "price": 10.0,
                }
            )
        warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        assert warehouse, "warehouse missing in test database"
        internal_type = cls.env["stock.picking.type"].search(
            [
                ("code", "=", "internal"),
                ("warehouse_id", "=", warehouse.id),
            ],
            limit=1,
        )
        if not internal_type:
            stock = warehouse.lot_stock_id
            cls.env["stock.picking.type"].create(
                {
                    "name": "TEST RESMO Internal",
                    "code": "internal",
                    "sequence_code": "RESMO-INT",
                    "warehouse_id": warehouse.id,
                    "default_location_src_id": stock.id,
                    "default_location_dest_id": stock.id,
                }
            )
        bom = cls.env["mrp.bom"].search(
            [
                ("product_tmpl_id", "=", cls.finished.product_tmpl_id.id),
                ("type", "=", "subcontract"),
            ],
            limit=1,
        )
        if not bom:
            cls.env["mrp.bom"].create(
                {
                    "type": "subcontract",
                    "product_tmpl_id": cls.finished.product_tmpl_id.id,
                    "product_qty": 1.0,
                    "subcontractor_ids": [(4, cls.vendor.id)],
                    "bom_line_ids": [
                        (0, 0, {"product_id": cls.comp.id, "product_qty": 1.0})
                    ],
                }
            )
        # Pin the conversion-gate inputs (test_pp03_estimated_price
        # test_10 pattern): a US-country company (or a Finished Goods
        # product category) would make _collect_oversupply block the
        # RES line instead of growing it (conversion_block_reason).
        tr = cls.env["res.country"].search([("code", "=", "TR")], limit=1)
        assert tr, "TR country missing in test database"
        cls.env.company.country_id = tr
        cls.finished.product_tmpl_id.categ_id = cls._search_or_create(
            "product.category", "TEST RESMO Components"
        )

    def _make_po(self, qty):
        """Create a draft PO with a single subcontract finished line."""
        return self.env["purchase.order"].create(
            {
                "partner_id": self.vendor.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.finished.id,
                            "product_qty": qty,
                            "price_unit": 10.0,
                        },
                    )
                ],
            }
        )

    def _open_res_pickings(self, po):
        """Open internal RES pickings carrying this PO's origin."""
        return self.env["stock.picking"].search(
            [
                ("origin", "=", po.name),
                ("company_id", "=", po.company_id.id),
            ]
        ).filtered(
            lambda p: p.picking_type_id.code == "internal"
            and p.location_id.usage == "internal"
            and p.location_dest_id.usage == "internal"
            and p.state not in ("done", "cancel")
        )

    def _comp_move(self, picking):
        """Return the open component move of an RES picking."""
        move = picking.move_ids.filtered(
            lambda m: m.product_id.id == self.comp.id
            and m.state not in ("done", "cancel")
        )[:1]
        self.assertTrue(
            move, "RES %s carries no open component move" % picking.name
        )
        return move

    def _res_for_mo(self, po, mo):
        """Return the open RES picking whose moves belong to ``mo``."""
        for picking in self._open_res_pickings(po):
            if mo.id in picking.move_ids.mapped("production_id").ids:
                return picking
        self.fail(
            "no open RES picking linked to MO %s (pickings: %s)"
            % (
                mo.name,
                ", ".join(p.name for p in self._open_res_pickings(po)),
            )
        )

    def _setup_partial_chain(self):
        """PO 3 confirmed, components sent (full RES), 1 finished received.

        The production shape the fix targets (one done MO slice plus
        one confirmed successor MO with qty_produced 0) comes from
        the core sync itself: the tracking-none sync shrinks the MO
        to the received quantity (done slice) and leaves a confirmed
        backorder successor for the remainder. No MO is created by
        hand; only the successor's raw moves get an RES picking
        (they arrive picking-less) and its origin is normalized.

        @return: (po, line, open_mo, done_mos) with the line partially
            received (qty_received == 1), exactly one open successor
            MO with qty_produced 0 and at least one done MO slice.
        """
        po = self._make_po(3.0)
        po.button_confirm()
        line = po.order_line[:1]
        res = self._open_res_pickings(po)[:1]
        self.assertTrue(res, "PO %s formed no RES picking" % po.name)
        # RES sources the component from internal stock: without
        # available stock the inventory negative-stock guard stops
        # validation (matiamobility_inventory). Seed enough component
        # (test_produce_wizard.py _update_available_quantity pattern).
        self.env["stock.quant"]._update_available_quantity(
            self.comp, res[0].location_id, 20.0
        )
        # Send the full RES demand: a partial button_validate stops
        # at the backorder wizard and never completes the move, so
        # the component never reaches the subcontractor location
        # (staging proof: receipt shortfall "sent 0 + 0"). Full
        # quantity validates in one go (pp04/pp05 pattern); assert
        # both picking and move are really done afterwards.
        comp_move = self._comp_move(res[0])
        comp_move.quantity = comp_move.product_uom_qty
        res[0].action_assign()
        res[0].button_validate()
        res[0].invalidate_recordset()
        comp_move.invalidate_recordset()
        self.assertEqual(
            res[0].state,
            "done",
            "setup: RES picking %s not done after full validate" % res[0].name,
        )
        self.assertEqual(
            comp_move.state,
            "done",
            "setup: RES move not done after full validate",
        )
        receipt = po.picking_ids.filtered(
            lambda p: p.picking_type_id.code == "incoming"
            and p.state not in ("done", "cancel")
        )[:1]
        self.assertTrue(
            receipt, "PO %s formed no open incoming receipt" % po.name
        )
        for move in receipt.move_ids:
            move.quantity = 1.0
        # NOTE: no action_assign() here (unlike the RES step above):
        # assigning after setting quantity=1 re-reserves the full
        # demand and inflates the done quantity to 3, leaving
        # nothing remaining on the PO line (staging proof).
        # Partial receipt: button_validate stops at the stock
        # backorder confirmation wizard; run it like the OCA test
        # helper pattern (sale-workflow _validate_picking): create
        # the wizard from the returned action context and process it.
        # _action_done alone leaves the picking merely assigned.
        result = receipt.button_validate()
        if (
            isinstance(result, dict)
            and result.get("res_model") == "stock.backorder.confirmation"
        ):
            self.env["stock.backorder.confirmation"].with_context(
                **result["context"]
            ).process()
        receipt.invalidate_recordset()
        self.assertEqual(
            receipt.state,
            "done",
            "setup: partial receipt %s not done after backorder "
            "confirmation (validate result: %r)" % (receipt.name, result),
        )
        line.invalidate_recordset()
        self.assertEqual(
            line.qty_received,
            1.0,
            "setup: qty_received after partial receipt != 1 "
            "(got %r, product_qty %r)"
            % (line.qty_received, line.product_qty),
        )
        # Core successor: the partial-receipt sync shrinks the MO
        # to the received quantity (done slice) and leaves a
        # confirmed backorder production for the remainder
        # (staging proof: chain -001 done + -002 confirmed right
        # after the partial receipt, before any manual step). That
        # core successor is the single open MO used below; no MO is
        # created by hand anymore (a manual copy added a second
        # open successor on staging).
        chain_before = (
            line.move_ids.filtered(lambda m: m.is_subcontract)
            .move_orig_ids.production_id
        )
        self.assertTrue(
            chain_before,
            "setup: no MO linked to the line after partial receipt",
        )
        done_mo = chain_before.filtered(lambda m: m.state == "done")[:1]
        self.assertTrue(
            done_mo,
            "setup: partial receipt left no done MO (chain: %s)"
            % ", ".join("%s/%s" % (m.name, m.state) for m in chain_before),
        )
        remaining = line.product_qty - line.qty_received
        self.assertGreater(
            remaining,
            0.0,
            "setup: nothing remaining on the PO line "
            "(qty_received %r, product_qty %r)"
            % (line.qty_received, line.product_qty),
        )
        # Exactly one open MO must remain: the core successor.
        open_mo = chain_before.filtered(
            lambda m: m.state in ("confirmed", "progress")
        )
        self.assertEqual(
            len(open_mo),
            1,
            "setup: expected the core successor as single open MO, "
            "got %s"
            % ", ".join("%s/%s" % (m.name, m.state) for m in chain_before),
        )
        # Only connection fixes (manual links, no MO created): the
        # core successor's raw moves arrive without a picking and
        # without production_id pointing at the successor (staging
        # proof: RES picking exists and passes the open/origin
        # filters, but _res_for_mo's production_id match fails).
        # Link production_id to the successor, put picking-less raw
        # moves on a fresh RES picking mirroring the first RES
        # (same type and locations, PO name as origin), and
        # normalize any existing picking's origin the same way.
        raw_moves = open_mo.move_raw_ids.filtered(
            lambda m: m.state not in ("done", "cancel")
        )
        for move in raw_moves:
            if move.production_id.id != open_mo.id:
                move.write({"production_id": open_mo.id})
        raw_no_picking = raw_moves.filtered(lambda m: not m.picking_id)
        if raw_no_picking:
            picking = self.env["stock.picking"].create(
                {
                    "picking_type_id": res[0].picking_type_id.id,
                    "location_id": res[0].location_id.id,
                    "location_dest_id": res[0].location_dest_id.id,
                    "company_id": po.company_id.id,
                    "origin": po.name,
                }
            )
            raw_no_picking.write({"picking_id": picking.id})
        for picking in open_mo.move_raw_ids.mapped("picking_id"):
            if picking.origin != po.name:
                picking.write({"origin": po.name})
        self.assertTrue(
            [
                p
                for p in self._open_res_pickings(po)
                if open_mo.id in p.move_ids.mapped("production_id").ids
            ],
            "setup: successor RES picking not resolvable (raw moves: %s)"
            % ", ".join(
                "%s/%s/prod=%s/picking=%s"
                % (
                    m.product_id.name,
                    m.state,
                    m.production_id.name,
                    m.picking_id.name,
                )
                for m in raw_moves
            ),
        )
        line.invalidate_recordset()
        self.assertEqual(
            line.qty_received,
            1.0,
            "setup precondition failed: line not partially received",
        )
        chain = (
            line.move_ids.filtered(lambda m: m.is_subcontract)
            .move_orig_ids.production_id
        )
        open_mos = chain.filtered(
            lambda m: m.state in ("confirmed", "progress")
        )
        self.assertEqual(
            len(open_mos),
            1,
            "setup precondition failed: expected one open MO, got %s"
            % ", ".join("%s/%s" % (m.name, m.state) for m in chain),
        )
        open_mo = open_mos
        self.assertAlmostEqual(
            open_mo.qty_produced,
            0.0,
            places=2,
            msg="successor MO %s already produced units" % open_mo.name,
        )
        self.assertTrue(
            open_mo.subcontractor_id,
            "setup: open MO %s is not a subcontract MO" % open_mo.name,
        )
        done_mos = chain.filtered(lambda m: m.state == "done")
        self.assertTrue(
            done_mos,
            "setup precondition failed: partial receipt left no done MO "
            "(backorder split shape expected, chain: %s)"
            % ", ".join("%s/%s" % (m.name, m.state) for m in chain),
        )
        return po, line, open_mo, done_mos

    def test_09_partially_received_line_opens_oversupply_wizard(self):
        """qty_received > 0 still grows via the single open MO."""
        po, line, open_mo, done_mos = self._setup_partial_chain()
        res = self._res_for_mo(po, open_mo)
        move = self._comp_move(res)
        extra = self.comp.uom_id._compute_quantity(
            1.0, move.product_uom, rounding_method="HALF-UP"
        )
        move.quantity = move.product_uom_qty + extra
        result = res.button_validate()
        self.assertIsInstance(
            result,
            dict,
            "RES %s did not open the over-supply wizard" % res.name,
        )
        self.assertEqual(
            result.get("res_model"), "matiamobility.res.oversupply.wizard"
        )
        wiz = self.env["matiamobility.res.oversupply.wizard"].browse(
            result["res_id"]
        )
        wiz_line = wiz.line_ids.filtered(
            lambda wl: not wl.is_allowance and wl.po_line_id.id == line.id
        )[:1]
        self.assertTrue(
            wiz_line, "wizard holds no growth line for the PO line"
        )
        self.assertAlmostEqual(
            wiz_line.new_po_qty, line.product_qty + 1.0, places=2
        )
        self.assertAlmostEqual(
            wiz_line.new_mo_qty, open_mo.product_qty + 1.0, places=2
        )
        self.assertEqual(wiz_line.mo_id.id, open_mo.id)

    def test_10_stale_wizard_grows_successor_without_overshoot(self):
        """Stale mo_id/new_mo_qty: confirm targets successor by delta."""
        po, line, open_mo, done_mos = self._setup_partial_chain()
        stale_mo = done_mos[:1]
        delta = 2.0
        res = self._res_for_mo(po, open_mo)
        move = self._comp_move(res)
        extra = self.comp.uom_id._compute_quantity(
            delta, move.product_uom, rounding_method="HALF-UP"
        )
        move.quantity = move.product_uom_qty + extra
        wiz = self.env["matiamobility.res.oversupply.wizard"].create(
            {"picking_id": res.id}
        )
        self.env["matiamobility.res.oversupply.wizard.line"].create(
            {
                "wizard_id": wiz.id,
                "component_id": self.comp.id,
                "finished_id": self.finished.id,
                "po_line_id": line.id,
                "order_id": po.id,
                # Stale: MO closed since the wizard was planned, and a
                # new_mo_qty computed from the pre-split MO (3 + delta).
                "mo_id": stale_mo.id,
                "demand_qty": move.product_uom_qty,
                "demand_uom": self.comp.uom_id.display_name,
                "sending_qty": move.quantity,
                "extra_qty": extra,
                "delta_qty": delta,
                "new_po_qty": line.product_qty + delta,
                "new_mo_qty": 3.0 + delta,
                "amount_delta": delta * line.price_unit,
            }
        )
        old_open_qty = open_mo.product_qty
        wiz.action_confirm()
        open_mo.invalidate_recordset()
        line.invalidate_recordset()
        self.assertAlmostEqual(
            open_mo.product_qty,
            old_open_qty + delta,
            places=2,
            msg="successor MO overshot (stale absolute target applied)",
        )
        self.assertAlmostEqual(line.product_qty, 3.0 + delta, places=2)
