# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""PO Receive Status labels (post-install)."""

import xml.etree.ElementTree as ET

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestPoReceiptStatus(TransactionCase):
    """Core receipt_status is relabeled short and searchable."""

    def test_receipt_status_labels_are_short(self):
        """Selection keeps core keys with short EN labels."""
        field = self.env["purchase.order"]._fields["receipt_status"]
        self.assertEqual(
            [key for key, _label in field.selection],
            ["pending", "partial", "full"],
        )
        self.assertEqual(
            [label for _key, label in field.selection],
            ["Pending", "Partial", "Received"],
        )
        self.assertEqual(field.string, "Receive Status")

    def test_search_view_has_receipt_filters(self):
        """Search inherit exposes filters plus group-by."""
        view = self.env.ref(
            "matiamobility_purchase.view_purchase_order_search_receipt_status"
        )
        self.assertTrue(view.exists())
        self.assertTrue(view.active)
        arch = view.arch_db
        for token in (
            'name="receipt_pending"',
            'name="receipt_partial"',
            'name="receipt_full"',
            'name="group_receipt_status"',
            "receipt_status",
        ):
            self.assertIn(token, arch)

    def test_list_view_shows_receipt_status(self):
        """List inherit flips the core column to visible."""
        view = self.env.ref(
            "matiamobility_purchase.view_purchase_order_list_receipt_status"
        )
        self.assertTrue(view.exists())
        # Semantic check: the inherit view is an xpath attribute setter
        # (expr uses single quotes, "show" is element text), so raw
        # substring matching on quote style is brittle. Parse instead.
        setters = [
            node
            for node in ET.fromstring(view.arch_db).iter("xpath")
            if "receipt_status" in (node.get("expr") or "")
        ]
        self.assertTrue(setters, "no xpath targets receipt_status")
        self.assertTrue(
            any(
                attr.get("name") == "optional"
                and (attr.text or "").strip() == "show"
                for node in setters
                for attr in node.iter("attribute")
            ),
            "receipt_status is not set to visible",
        )

    def test_partial_pill_is_orange_not_red(self):
        """Partial forces warning; danger excludes partial."""
        view = self.env.ref(
            "matiamobility_purchase.view_purchase_order_list_receipt_status"
        )
        arch = view.arch_db
        self.assertIn("receipt_status == 'partial'", arch)
        self.assertIn("decoration-warning", arch)
        self.assertIn("receipt_status != 'partial'", arch)

    def test_rfq_views_mirror_receipt_status(self):
        """RFQ list and search carry the same column and filters."""
        list_view = self.env.ref(
            "matiamobility_purchase.view_purchase_rfq_list_receipt_status"
        )
        self.assertTrue(list_view.exists())
        self.assertIn('name="receipt_status"', list_view.arch_db)
        self.assertIn('"show"', list_view.arch_db)
        search_view = self.env.ref(
            "matiamobility_purchase.view_purchase_rfq_search_receipt_status"
        )
        self.assertTrue(search_view.exists())
        for token in (
            'name="receipt_pending"',
            'name="receipt_partial"',
            'name="receipt_full"',
            'name="group_receipt_status"',
            "receipt_status",
        ):
            self.assertIn(token, search_view.arch_db)
