# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""needs_confirm dialog reflects the fresh-open default (text only).

Repeat creation defaults to opening NEW RFQs; updating the existing
drafts is the alternative. No behavior change: this only pins the
dialog message wording on both needs_confirm paths.
"""

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "matiamobility_planning")
class TestPoConfirmTextFreshOpen(TransactionCase):
    """Both confirm messages lead with fresh-open, update second."""

    def _make_buy_plan(self, name):
        """Plan + buy line + seller fixture (open quantity 8)."""
        unit = self.env.ref("uom.product_uom_unit")
        product = self.env["product.product"].create(
            {"name": "TEST %s" % name, "is_storable": True}
        )
        seller = self.env["res.partner"].create(
            {"name": "TEST %s seller" % name}
        )
        company = self.env.company
        plan = self.env["matiamobility.planning.plan"].create(
            {
                "name": "TEST-%s" % name,
                "company_id": company.id,
                "state": "supplier_review",
                "target_json": "{}",
                "currency_id": company.currency_id.id,
            }
        )
        self.env["matiamobility.planning.line"].create(
            {
                "plan_id": plan.id,
                "product_id": product.id,
                "order_qty": 8.0,
                "uom_id": unit.id,
                "route_type": "buy",
                "seller_id": seller.id,
                "last_price": 12.0,
                "last_currency_id": company.currency_id.id,
                "last_company_id": company.id,
            }
        )
        return plan, seller, company

    def _make_draft_po(self, plan, seller, company):
        """Draft RFQ linked to the plan (existing record)."""
        picking_type = self.env["stock.picking.type"].search(
            [("code", "=", "incoming"),
             ("company_id", "=", company.id)],
            limit=1,
        )
        po = self.env["purchase.order"].create(
            {
                "partner_id": seller.id,
                "company_id": company.id,
                "currency_id": company.currency_id.id,
                "picking_type_id": picking_type.id,
                "origin": plan.name,
                "date_order": "2026-01-05 10:00:00",
            }
        )
        plan.write({"purchase_order_ids": [(4, po.id)]})
        return po

    def test_plan_confirm_message_leads_with_fresh_open(self):
        """Plan-wide path: new RFQs first, update second."""
        plan, _seller, _company = self._make_buy_plan("CONFIRM-PLAN")
        self._make_draft_po(plan, _seller, _company)
        res = self.env["matiamobility.planning.plan"].\
            action_create_draft_rfqs(plan.id)
        self.assertTrue(res.get("needs_confirm"))
        self.assertIn("Open new RFQs for the open quantities",
                      res["message"])
        self.assertIn("or update the existing draft RFQ(s) instead",
                      res["message"])

    def test_supplier_confirm_message_leads_with_fresh_open(self):
        """Supplier path: new RFQs first, update second."""
        plan, seller, company = self._make_buy_plan("CONFIRM-SUP")
        self._make_draft_po(plan, seller, company)
        res = self.env["matiamobility.planning.plan"].\
            action_create_supplier_rfq(plan.id, seller.id, company.id)
        self.assertTrue(res.get("needs_confirm"))
        self.assertIn("Open new RFQs for the open quantities",
                      res["message"])
        self.assertIn("or update the existing draft(s) instead",
                      res["message"])
