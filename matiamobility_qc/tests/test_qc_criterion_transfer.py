# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Criterion deletion guard and transfer wizard.

A library criterion used by plan lines cannot be deleted; the transfer
wizard moves every such line onto a replacement (name and target follow)
and only then deletes the source. Unused criteria delete freely, and
the transfer also works on approved (frozen) plan revisions.
"""

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("standard", "at_install")
class TestQcCriterionTransfer(TransactionCase):
    """In-use criteria are protected; the wizard unblocks deletion."""

    @classmethod
    def setUpClass(cls):
        """Shared fixture: criterion model and a second approving manager."""
        super().setUpClass()
        cls.Criterion = cls.env["matiamobility.qc.criterion"]
        cls.Wizard = cls.env["matiamobility.qc.criterion.transfer"]
        cls._seq = 0
        cls.approver = cls.env["res.users"].create(
            {
                "name": "Criterion Transfer Approver",
                "login": "qc_criterion_transfer_approver",
                "group_ids": [
                    (
                        4,
                        cls.env.ref("matiamobility_qc.group_ncr_manager").id,
                    )
                ],
            }
        )

    def _make_criterion(self, name, target, active=True):
        """Create one library criterion fixture.

        :param name: criterion wording.
        :param target: default target value.
        :param active: whether the entry starts active.
        :return: the created criterion record.
        """
        return self.Criterion.create(
            {"name": name, "target_value": target, "active": active}
        )

    def _make_plan_with_line(self, criterion):
        """Create a fresh product plan whose one line uses ``criterion``.

        :param criterion: library criterion for the single plan line.
        :return: the created plan (draft).
        """
        type(self)._seq += 1
        product = self.env["product.product"].create(
            {
                "name": "Criterion Transfer Part %d" % type(self)._seq,
                "is_storable": True,
            }
        )
        return self.env["matiamobility.qc.plan"].create(
            {
                "name": "Criterion Transfer Plan %d" % type(self)._seq,
                "product_tmpl_id": product.product_tmpl_id.id,
                "version": 1,
                "active": True,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "criterion_id": criterion.id,
                            "name": criterion.name,
                            "target_value": criterion.target_value or False,
                            "sequence": 1,
                        },
                    )
                ],
            }
        )

    def _run_transfer(self, source, replacement):
        """Run the transfer wizard from ``source`` onto ``replacement``.

        :param source: criterion being transferred (and then deleted).
        :param replacement: criterion receiving every plan line.
        :return: the wizard action dict.
        """
        wizard = self.Wizard.create(
            {"criterion_id": source.id, "replacement_id": replacement.id}
        )
        return wizard.action_transfer_and_delete()

    def test_unused_criterion_unlinks(self):
        """A criterion no plan line references deletes without complaint."""
        free = self._make_criterion("Transfer Free Criterion", "n/a")
        free.unlink()
        self.assertFalse(free.exists())

    def test_used_criterion_unlink_blocked(self):
        """Deleting a used criterion raises and leaves the record in place."""
        source = self._make_criterion("Transfer Used Criterion", "10 mm")
        self._make_plan_with_line(source)
        with self.assertRaises(UserError):
            source.unlink()
        self.assertTrue(source.exists())

    def test_transfer_moves_lines_and_deletes_source(self):
        """Lines take the replacement's link, name and target; source goes."""
        source = self._make_criterion("Transfer Source Criterion", "10 mm")
        replacement = self._make_criterion(
            "Transfer Replacement Criterion", "20 mm"
        )
        plan = self._make_plan_with_line(source)
        line = plan.line_ids[0]

        result = self._run_transfer(source, replacement)

        self.assertEqual(result, {"type": "ir.actions.act_window_close"})
        line.invalidate_recordset()
        self.assertEqual(line.criterion_id, replacement)
        self.assertEqual(line.name, replacement.name)
        self.assertEqual(line.target_value, replacement.target_value)
        self.assertFalse(source.exists())
        self.assertTrue(replacement.exists())

    def test_transfer_to_source_itself_rejected(self):
        """Transferring a criterion onto itself raises and keeps the line."""
        source = self._make_criterion("Transfer Self Criterion", "10 mm")
        plan = self._make_plan_with_line(source)
        wizard = self.Wizard.create(
            {"criterion_id": source.id, "replacement_id": source.id}
        )
        with self.assertRaises(UserError):
            wizard.action_transfer_and_delete()
        self.assertTrue(source.exists())
        self.assertEqual(plan.line_ids[0].criterion_id, source)

    def test_transfer_to_inactive_rejected(self):
        """An inactive replacement raises and leaves everything untouched."""
        source = self._make_criterion("Transfer Active Source", "10 mm")
        inactive = self._make_criterion(
            "Transfer Inactive Target", "20 mm", active=False
        )
        plan = self._make_plan_with_line(source)
        wizard = self.Wizard.create(
            {"criterion_id": source.id, "replacement_id": inactive.id}
        )
        with self.assertRaises(UserError):
            wizard.action_transfer_and_delete()
        self.assertTrue(source.exists())
        self.assertEqual(plan.line_ids[0].criterion_id, source)

    def test_transfer_works_on_approved_plan(self):
        """Frozen approved revisions accept the transfer (admin bypass)."""
        source = self._make_criterion("Transfer Approved Source", "10 mm")
        replacement = self._make_criterion(
            "Transfer Approved Replacement", "30 mm"
        )
        plan = self._make_plan_with_line(source)
        plan.with_user(self.approver).action_approve()
        line = plan.line_ids[0]

        self._run_transfer(source, replacement)

        line.invalidate_recordset()
        self.assertEqual(line.criterion_id, replacement)
        self.assertEqual(line.name, replacement.name)
        self.assertEqual(line.target_value, replacement.target_value)
        self.assertFalse(source.exists())
        self.assertTrue(replacement.exists())

    def test_transfer_with_deleted_replacement_rejected(self):
        """A replacement deleted after the wizard opened blocks the transfer."""
        source = self._make_criterion("Transfer Doomed Source", "10 mm")
        replacement = self._make_criterion("Transfer Doomed Target", "20 mm")
        plan = self._make_plan_with_line(source)
        wizard = self.Wizard.create(
            {"criterion_id": source.id, "replacement_id": replacement.id}
        )
        replacement.unlink()
        with self.assertRaises(UserError):
            wizard.action_transfer_and_delete()
        self.assertTrue(source.exists())
        self.assertEqual(plan.line_ids[0].criterion_id, source)

    def test_bulk_unlink_with_one_used_criterion_blocked(self):
        """One bulk unlink touching a used criterion refuses every record."""
        used = self._make_criterion("Transfer Bulk Used", "10 mm")
        free = self._make_criterion("Transfer Bulk Free", "20 mm")
        self._make_plan_with_line(used)
        with self.assertRaises(UserError):
            (used | free).unlink()
        self.assertTrue(used.exists())
        self.assertTrue(free.exists())

    def test_manager_transfers_on_approved_plan(self):
        """The approving manager runs the transfer on the frozen revision."""
        source = self._make_criterion("Transfer Manager Source", "10 mm")
        replacement = self._make_criterion(
            "Transfer Manager Replacement", "40 mm"
        )
        plan = self._make_plan_with_line(source)
        plan.with_user(self.approver).action_approve()
        line = plan.line_ids[0]

        wizard = self.Wizard.with_user(self.approver).create(
            {"criterion_id": source.id, "replacement_id": replacement.id}
        )
        wizard.action_transfer_and_delete()

        line.invalidate_recordset()
        self.assertEqual(line.criterion_id, replacement)
        self.assertEqual(line.name, replacement.name)
        self.assertEqual(line.target_value, replacement.target_value)
        self.assertFalse(source.exists())
        self.assertTrue(replacement.exists())

    def test_open_transfer_wizard_as_virtual_record(self):
        """Opening the wizard must not require the replacement up front.

        Regression: the opener used to create the wizard record with
        only ``criterion_id``, which raised on the required
        ``replacement_id`` before the form ever opened. It now opens a
        virtual record seeded through the default context.
        """
        source = self._make_criterion("Transfer Opener Source", "10 mm")
        replacement = self._make_criterion(
            "Transfer Opener Replacement", "50 mm"
        )
        plan = self._make_plan_with_line(source)
        line = plan.line_ids[0]

        action = source.action_open_transfer_wizard()

        self.assertEqual(action["type"], "ir.actions.act_window")
        self.assertEqual(
            action["res_model"], "matiamobility.qc.criterion.transfer"
        )
        self.assertFalse(action.get("res_id"))
        self.assertEqual(
            action["context"]["default_criterion_id"], source.id
        )

        wizard = self.Wizard.with_context(
            **action["context"]
        ).create({"replacement_id": replacement.id})
        self.assertEqual(wizard.criterion_id, source)
        wizard.action_transfer_and_delete()

        line.invalidate_recordset()
        self.assertEqual(line.criterion_id, replacement)
        self.assertFalse(source.exists())
        self.assertTrue(replacement.exists())

    def test_used_plan_products_lists_sorted_products(self):
        """The wizard lists each using product once, sorted, line by line."""
        source = self._make_criterion("Transfer Listed Source", "10 mm")
        replacement = self._make_criterion(
            "Transfer Listed Replacement", "60 mm"
        )
        plans = [self._make_plan_with_line(source) for _dummy in range(2)]

        wizard = self.Wizard.create(
            {"criterion_id": source.id, "replacement_id": replacement.id}
        )

        expected = "\n".join(
            sorted(
                {
                    plan.product_tmpl_id.display_name
                    if plan.product_tmpl_id
                    else plan.display_name
                    for plan in plans
                }
            )
        )
        self.assertEqual(wizard.used_plan_products, expected)
        lines = wizard.used_plan_products.split("\n")
        self.assertEqual(lines, sorted(lines))
        self.assertEqual(len(lines), len(set(lines)))

        unused = self._make_criterion("Transfer Unlisted Source", "10 mm")
        empty_wizard = self.Wizard.create(
            {"criterion_id": unused.id, "replacement_id": replacement.id}
        )
        self.assertFalse(empty_wizard.used_plan_products)
