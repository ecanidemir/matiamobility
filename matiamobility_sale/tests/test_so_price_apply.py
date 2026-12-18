# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Order price apply wizard: preview, conversion, conflicts, pricelist.

The company currency is pinned to TRY so template prices live in TRY:
a USD order line of 100 converts to 4000 TRY at the fixed test rate
(1 TRY = 0.025 USD, i.e. ``res.currency`` rate 0.025 for USD and 1.0
for the base TRY).
"""

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged


@tagged("standard", "at_install")
class TestSoPriceApply(TransactionCase):
    """Apply wizard behaviour on sales orders."""

    @classmethod
    def setUpClass(cls):
        """Pin TRY as company currency and fix the USD/TRY test rate."""
        super().setUpClass()
        cls.company = cls.env.company
        cls.try_currency = cls.env.ref("base.TRY")
        cls.usd_currency = cls.env.ref("base.USD")
        cls.try_currency.write({"active": True})
        cls.usd_currency.write({"active": True})
        cls.company.write({"currency_id": cls.try_currency.id})
        today = fields.Date.today()
        rate_model = cls.env["res.currency.rate"]
        # Idempotent fixture: drop same-day rates for this company so
        # repeated runs cannot hit the (date, currency, company) key.
        rate_model.search([
            ("name", "=", today),
            ("company_id", "=", cls.company.id),
            ("currency_id", "in", [cls.try_currency.id, cls.usd_currency.id]),
        ]).unlink()
        for currency, rate in ((cls.try_currency, 1.0), (cls.usd_currency, 0.025)):
            rate_model.create({
                "name": today,
                "currency_id": currency.id,
                "rate": rate,
                "company_id": cls.company.id,
            })
        cls.partner = cls.env["res.partner"].create({
            "name": "Price Apply Customer",
            "is_company": True,
        })
        cls.pricelist = cls.env["product.pricelist"].create({
            "name": "TRY pricelist",
            "currency_id": cls.try_currency.id,
        })
        cls.usd_pricelist = cls.env["product.pricelist"].create({
            "name": "USD pricelist",
            "currency_id": cls.usd_currency.id,
        })

    def _make_template(self, name="Widget", list_price=100.0):
        """Create a sellable template at the given list price."""
        return self.env["product.template"].create({
            "name": name,
            "list_price": list_price,
        })

    def _make_order(self, lines, pricelist=None):
        """Create a draft order from (product, price, discount) tuples."""
        return self.env["sale.order"].create({
            "partner_id": self.partner.id,
            "pricelist_id": pricelist.id if pricelist else False,
            "order_line": [
                (0, 0, {
                    "product_id": product.id,
                    "product_uom_qty": 1.0,
                    "price_unit": price,
                    "discount": discount,
                })
                for product, price, discount in lines
            ],
        })

    def _apply(self, order):
        """Open the wizard on ``order`` and confirm the apply."""
        action = order.action_open_so_price_apply_wizard()
        wizard = self.env["matiamobility.sale.so.price.wizard"].browse(
            action["res_id"])
        wizard.action_apply()
        return wizard

    def _rule(self, pricelist, template):
        """Return the dateless template fixed rule, if any."""
        return self.env["product.pricelist.item"].search([
            ("pricelist_id", "=", pricelist.id),
            ("applied_on", "=", "1_product"),
            ("product_tmpl_id", "=", template.id),
        ])

    def test_same_currency_applies_price_and_rule(self):
        """TRY order price lands on the template and as a fixed rule."""
        template = self._make_template()
        order = self._make_order(
            [(template.product_variant_id, 500.0, 0.0)], self.pricelist)
        wizard = self._apply(order)
        self.assertEqual(len(wizard.line_ids), 1)
        self.assertAlmostEqual(template.list_price, 500.0, places=2)
        rule = self._rule(self.pricelist, template)
        self.assertEqual(len(rule), 1)
        self.assertEqual(rule.compute_price, "fixed")
        self.assertAlmostEqual(rule.fixed_price, 500.0, places=2)

    def test_currency_conversion_usd_to_try(self):
        """100 USD at rate 0.025 becomes 4000 on the TRY template."""
        template = self._make_template()
        order = self._make_order(
            [(template.product_variant_id, 100.0, 0.0)], self.usd_pricelist)
        self.assertEqual(order.currency_id, self.usd_currency)
        self._apply(order)
        self.assertAlmostEqual(template.list_price, 4000.0, places=2)
        rule = self._rule(self.usd_pricelist, template)
        self.assertEqual(len(rule), 1)
        self.assertAlmostEqual(rule.fixed_price, 100.0, places=2)

    def test_existing_rule_is_updated_not_duplicated(self):
        """An existing fixed rule gets the new price, no second rule."""
        template = self._make_template()
        self.env["product.pricelist.item"].create({
            "pricelist_id": self.pricelist.id,
            "applied_on": "1_product",
            "product_tmpl_id": template.id,
            "compute_price": "fixed",
            "fixed_price": 111.0,
            "min_quantity": 0.0,
        })
        order = self._make_order(
            [(template.product_variant_id, 500.0, 0.0)], self.pricelist)
        self._apply(order)
        rule = self._rule(self.pricelist, template)
        self.assertEqual(len(rule), 1)
        self.assertAlmostEqual(rule.fixed_price, 500.0, places=2)

    def test_conflicting_lines_write_nothing(self):
        """Two different targets for one template abort everything."""
        template = self._make_template()
        product = template.product_variant_id
        order = self._make_order(
            [(product, 500.0, 0.0), (product, 600.0, 0.0)], self.pricelist)
        action = order.action_open_so_price_apply_wizard()
        wizard = self.env["matiamobility.sale.so.price.wizard"].browse(
            action["res_id"])
        self.assertTrue(all(wizard.line_ids.mapped("conflict")))
        with self.assertRaises(UserError):
            wizard.action_apply()
        self.assertAlmostEqual(template.list_price, 100.0, places=2)
        self.assertFalse(self._rule(self.pricelist, template))

    def test_no_pricelist_still_applies_sales_price(self):
        """Without a pricelist only the sales price is transferred."""
        template = self._make_template()
        order = self._make_order([(template.product_variant_id, 777.0, 0.0)])
        self.assertFalse(order.pricelist_id)
        self._apply(order)
        self.assertAlmostEqual(template.list_price, 777.0, places=2)
        self.assertFalse(
            self.env["product.pricelist.item"].search([
                ("product_tmpl_id", "=", template.id)]))

    def test_discounted_line_uses_effective_price(self):
        """20% discount on 1000 transfers the effective 800."""
        template = self._make_template()
        order = self._make_order(
            [(template.product_variant_id, 1000.0, 20.0)], self.pricelist)
        wizard = self._apply(order)
        self.assertAlmostEqual(
            wizard.line_ids.effective_price, 800.0, places=2)
        self.assertAlmostEqual(template.list_price, 800.0, places=2)

    def test_wrong_state_is_rejected(self):
        """Cancelled orders can neither open nor apply the wizard."""
        template = self._make_template()
        order = self._make_order(
            [(template.product_variant_id, 500.0, 0.0)], self.pricelist)
        order.write({"state": "cancel"})
        with self.assertRaises(UserError):
            order.action_open_so_price_apply_wizard()
        wizard = self.env["matiamobility.sale.so.price.wizard"].create(
            {"sale_order_id": order.id})
        with self.assertRaises(UserError):
            wizard.action_apply()
        self.assertAlmostEqual(template.list_price, 100.0, places=2)

    def test_variant_attribute_difference_is_deducted(self):
        """A +50 variant ordered at 550 writes the 500 template base."""
        attribute = self.env["product.attribute"].create({
            "name": "Size",
            "value_ids": [
                (0, 0, {"name": "S", "default_extra_price": 0.0}),
                (0, 0, {"name": "L", "default_extra_price": 50.0}),
            ],
        })
        template = self.env["product.template"].create({
            "name": "Sized Widget",
            "list_price": 100.0,
            "attribute_line_ids": [(0, 0, {
                "attribute_id": attribute.id,
                "value_ids": [(6, 0, attribute.value_ids.ids)],
            })],
        })
        large = template.product_variant_ids.filtered(
            lambda variant: variant.product_template_attribute_value_ids.product_attribute_value_id.name == "L")
        large_value = attribute.value_ids.filtered(lambda v: v.name == "L")
        large_ptav = self.env["product.template.attribute.value"].search([
            ("product_tmpl_id", "=", template.id),
            ("product_attribute_value_id", "=", large_value.id),
        ])
        self.assertEqual(len(large_ptav), 1)
        large_ptav.write({"price_extra": 50.0})
        large.invalidate_recordset(["list_price"])
        self.assertEqual(len(large), 1)
        self.assertAlmostEqual(large.lst_price, 150.0, places=2)
        order = self._make_order([(large, 550.0, 0.0)], self.pricelist)
        self._apply(order)
        self.assertAlmostEqual(template.list_price, 500.0, places=2)
        small = template.product_variant_ids.filtered(
            lambda variant: variant.product_template_attribute_value_ids.product_attribute_value_id.name == "S")
        self.assertAlmostEqual(small.list_price, 500.0, places=2)

    def test_dozen_line_converts_to_unit_price(self):
        """120 per dozen equals 10 per unit everywhere it lands."""
        template = self._make_template()
        dozen = self.env.ref("uom.product_uom_dozen")
        order = self.env["sale.order"].create({
            "partner_id": self.partner.id,
            "pricelist_id": self.pricelist.id,
            "order_line": [(0, 0, {
                "product_id": template.product_variant_id.id,
                "product_uom_qty": 1.0,
                "product_uom_id": dozen.id,
                "price_unit": 120.0,
            })],
        })
        wizard = self._apply(order)
        self.assertAlmostEqual(
            wizard.line_ids.effective_price, 10.0, places=2)
        self.assertAlmostEqual(template.list_price, 10.0, places=2)
        rule = self._rule(self.pricelist, template)
        self.assertAlmostEqual(rule.fixed_price, 10.0, places=2)

    def test_usd_order_writes_try_pricelist_rule(self):
        """USD order price converts into the TRY pricelist rule."""
        template = self._make_template()
        order = self._make_order(
            [(template.product_variant_id, 100.0, 0.0)], self.pricelist)
        order.write({"currency_id": self.usd_currency.id})
        self.assertEqual(order.currency_id, self.usd_currency)
        self._apply(order)
        self.assertAlmostEqual(template.list_price, 4000.0, places=2)
        rule = self._rule(self.pricelist, template)
        self.assertEqual(len(rule), 1)
        self.assertAlmostEqual(rule.fixed_price, 4000.0, places=2)

    def test_section_and_downpayment_lines_are_skipped(self):
        """Only the real product line reaches preview and apply."""
        template = self._make_template()
        order = self.env["sale.order"].create({
            "partner_id": self.partner.id,
            "pricelist_id": self.pricelist.id,
            "order_line": [
                (0, 0, {"display_type": "line_section", "name": "Section"}),
                (0, 0, {
                    "product_id": template.product_variant_id.id,
                    "product_uom_qty": 1.0,
                    "price_unit": 500.0,
                }),
                (0, 0, {
                    "name": "Downpayment",
                    "product_id": template.product_variant_id.id,
                    "price_unit": 100.0,
                    "is_downpayment": True,
                }),
            ],
        })
        wizard = self._apply(order)
        self.assertEqual(len(wizard.line_ids), 1)
        self.assertEqual(
            wizard.line_ids.product_id, template.product_variant_id)
        self.assertAlmostEqual(template.list_price, 500.0, places=2)

    def test_non_sales_user_is_rejected(self):
        """Users outside the sales group can neither open nor apply."""
        template = self._make_template()
        order = self._make_order(
            [(template.product_variant_id, 500.0, 0.0)], self.pricelist)
        outsider = self.env["res.users"].create({
            "name": "Price Outsider",
            "login": "so_price_outsider",
        })
        with self.assertRaises(AccessError):
            order.with_user(outsider).action_open_so_price_apply_wizard()
        wizard = self.env["matiamobility.sale.so.price.wizard"].create(
            {"sale_order_id": order.id})
        with self.assertRaises(AccessError):
            wizard.with_user(outsider).action_apply()
        self.assertAlmostEqual(template.list_price, 100.0, places=2)

    def test_empty_order_apply_is_rejected(self):
        """An order without product lines cannot be applied."""
        template = self._make_template()
        order = self.env["sale.order"].create({
            "partner_id": self.partner.id,
            "pricelist_id": self.pricelist.id,
            "order_line": [
                (0, 0, {"display_type": "line_section", "name": "Section"}),
            ],
        })
        action = order.action_open_so_price_apply_wizard()
        wizard = self.env["matiamobility.sale.so.price.wizard"].browse(
            action["res_id"])
        self.assertFalse(wizard.line_ids)
        with self.assertRaises(UserError):
            wizard.action_apply()
        self.assertAlmostEqual(template.list_price, 100.0, places=2)

    def test_current_values_shown_with_existing_rule(self):
        """Preview shows the old template and pricelist prices."""
        template = self._make_template()
        self.env["product.pricelist.item"].create({
            "pricelist_id": self.pricelist.id,
            "applied_on": "1_product",
            "product_tmpl_id": template.id,
            "compute_price": "fixed",
            "fixed_price": 111.0,
            "min_quantity": 0.0,
        })
        order = self._make_order(
            [(template.product_variant_id, 500.0, 0.0)], self.pricelist)
        action = order.action_open_so_price_apply_wizard()
        wizard = self.env["matiamobility.sale.so.price.wizard"].browse(
            action["res_id"])
        line = wizard.line_ids
        self.assertEqual(len(line), 1)
        self.assertAlmostEqual(line.current_sales_price, 100.0, places=2)
        self.assertAlmostEqual(
            line.current_pricelist_price, 111.0, places=2)
        self.assertEqual(line.current_pricelist_display, "111.00 TRY")
        self.assertEqual(line.new_pricelist_display, "500.00 TRY")

    def test_current_pricelist_na_without_rule(self):
        """Without a rule the current pricelist cell shows N/A."""
        template = self._make_template()
        order = self._make_order(
            [(template.product_variant_id, 500.0, 0.0)], self.pricelist)
        action = order.action_open_so_price_apply_wizard()
        wizard = self.env["matiamobility.sale.so.price.wizard"].browse(
            action["res_id"])
        line = wizard.line_ids
        self.assertEqual(line.current_pricelist_display, "N/A")
        self.assertAlmostEqual(line.current_pricelist_price, 0.0, places=2)
        self.assertEqual(line.new_pricelist_display, "500.00 TRY")

    def test_no_pricelist_displays_na(self):
        """Without a pricelist both pricelist cells show N/A."""
        template = self._make_template()
        order = self._make_order([(template.product_variant_id, 777.0, 0.0)])
        self.assertFalse(order.pricelist_id)
        action = order.action_open_so_price_apply_wizard()
        wizard = self.env["matiamobility.sale.so.price.wizard"].browse(
            action["res_id"])
        line = wizard.line_ids
        self.assertEqual(line.current_pricelist_display, "N/A")
        self.assertEqual(line.new_pricelist_display, "N/A")
        self.assertAlmostEqual(line.current_sales_price, 100.0, places=2)

    def test_current_pricelist_resolved_at_line_quantity(self):
        """A min_quantity=10 rule applies to a 12-unit order line."""
        template = self._make_template()
        self.env["product.pricelist.item"].create({
            "pricelist_id": self.pricelist.id,
            "applied_on": "1_product",
            "product_tmpl_id": template.id,
            "compute_price": "fixed",
            "fixed_price": 111.0,
            "min_quantity": 10.0,
        })
        order = self.env["sale.order"].create({
            "partner_id": self.partner.id,
            "pricelist_id": self.pricelist.id,
            "order_line": [(0, 0, {
                "product_id": template.product_variant_id.id,
                "product_uom_qty": 12.0,
                "price_unit": 500.0,
            })],
        })
        action = order.action_open_so_price_apply_wizard()
        wizard = self.env["matiamobility.sale.so.price.wizard"].browse(
            action["res_id"])
        line = wizard.line_ids
        self.assertEqual(len(line), 1)
        self.assertAlmostEqual(
            line.current_pricelist_price, 111.0, places=2)
        self.assertEqual(line.current_pricelist_display, "111.00 TRY")
