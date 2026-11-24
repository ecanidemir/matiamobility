# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Cross-company BOM reads for repair jobs (US job, TR-only BOM).

Regression test for the US-company rework decision crash:
``Administrator ... doesn't have read access: mrp.bom.line``.
The global multi-company rule on ``mrp.bom(.line)`` stays, but repair
structure reads run sudoed, and the consume wizard picks products
(readable across companies) instead of BOM rows.
"""

from odoo import fields
from odoo.tests import TransactionCase, tagged

from ..models.ncr_rework import (
    _bom_line_for_product,
    assert_job_bom_line,
    bom_allowed_products,
    resolve_job_bom,
)


@tagged("standard", "at_install")
class TestReworkCrossCompanyBom(TransactionCase):
    """TR-only BOM usable from a job owned by another company."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "NCR Test Warehouse", "code": "NCRX"}
            )
        cls.other_company = cls.env["res.company"].create(
            {"name": "Cross BOM Other Co"}
        )
        cls.component = cls.env["product.product"].create(
            {"name": "Cross BOM Component", "is_storable": True}
        )
        cls.repaired = cls.env["product.product"].create(
            {"name": "Cross BOM Repaired", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.repaired, cls.warehouse.lot_stock_id, 5.0
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.component, cls.warehouse.lot_stock_id, 5.0
        )
        cls.bom = (
            cls.env["mrp.bom"]
            .sudo()
            .create(
                {
                    "product_tmpl_id": cls.repaired.product_tmpl_id.id,
                    "product_qty": 1.0,
                    "product_uom_id": cls.repaired.uom_id.id,
                    "company_id": cls.other_company.id,
                    "bom_line_ids": [
                        (
                            0,
                            0,
                            {
                                "product_id": cls.component.id,
                                "product_qty": 2.0,
                                "product_uom_id": cls.component.uom_id.id,
                            },
                        )
                    ],
                }
            )
        )
        cls.bom_line = cls.bom.sudo().bom_line_ids.filtered(
            lambda line: line.product_id.id == cls.component.id
        )[:1]
        ncr = cls.env["matiamobility.ncr"].create(
            {
                "warehouse_id": cls.warehouse.id,
                "company_id": cls.env.company.id,
                "source_location_id": cls.warehouse.lot_stock_id.id,
                "source_type": "standalone",
                "reporter_id": cls.env.user.id,
                "report_date": fields.Date.today(),
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": cls.repaired.id,
                            "product_uom_qty": 1.0,
                            "uom_id": cls.repaired.uom_id.id,
                            "origin_location_id": cls.warehouse.lot_stock_id.id,
                        },
                    )
                ],
            }
        )
        cls.job = cls.env["matiamobility.ncr.rework"].with_context(
            ncr_migration=True
        ).create(
            {
                "name": "TEST-CROSS-R1",
                "ncr_id": ncr.id,
                "product_id": cls.repaired.id,
                "product_uom_qty": 1.0,
                "uom_id": cls.repaired.uom_id.id,
                "round": 1,
            }
        )
        cls.job.with_context(ncr_migration=True).write(
            {"operator_id": cls.env.user.id}
        )

    def test_resolve_falls_back_to_other_company(self):
        """The job BOM resolves to the other company's BOM."""
        bom = resolve_job_bom(self.env, self.repaired, self.env.company)
        self.assertTrue(bom, "A cross-company BOM must resolve.")
        self.assertEqual(bom.id, self.bom.id)

    def test_allowed_products_survives_cross_company(self):
        """Component set reads sudoed (no record-rule crash)."""
        bom = resolve_job_bom(self.env, self.repaired, self.env.company)
        products = bom_allowed_products(bom)
        self.assertIn(self.component.id, products.ids)

    def test_assert_line_survives_cross_company(self):
        """Line membership check reads sudoed (no AccessError)."""
        assert_job_bom_line(self.env, self.job, self.bom_line)

    def test_line_for_product_resolves_sudoed(self):
        """Product resolves to its sudoed BOM row."""
        bom = resolve_job_bom(self.env, self.repaired, self.env.company)
        found = _bom_line_for_product(bom, self.component)
        self.assertEqual(found.id, self.bom_line.id)

    def test_create_with_product_only_resolves_line(self):
        """A product-only line resolves its BOM row (wizard path)."""
        line = (
            self.env["matiamobility.ncr.rework.line"]
            .with_context(ncr_migration=False)
            .create(
                {
                    "job_id": self.job.id,
                    "product_id": self.component.id,
                    "product_uom_qty": 1.0,
                    "uom_id": self.component.uom_id.id,
                }
            )
        )
        self.assertEqual(line.bom_line_id.id, self.bom_line.id)
        self.assertEqual(line.product_id.id, self.component.id)
        self.assertEqual(line.bom_qty, 2.0)

    def test_wizard_confirm_with_product_only(self):
        """Consume wizard creates the line from the product pick."""
        wizard = self.env[
            "matiamobility.ncr.rework.consume.wizard"
        ].create(
            {
                "job_id": self.job.id,
                "product_id": self.component.id,
                "product_uom_qty": 1.0,
                "uom_id": self.component.uom_id.id,
                "removed_mode": "scrap",
            }
        )
        wizard.action_confirm()
        line = self.job.consumption_ids.filtered(
            lambda cons: cons.product_id.id == self.component.id
            and cons.product_uom_qty == 1.0
        )[:1]
        self.assertTrue(line, "Wizard must create the consumption line.")
        self.assertEqual(line.bom_line_id.id, self.bom_line.id)

    def test_execute_pins_move_reference(self):
        """Standalone consumption moves carry a reference.

        Regression: core ``stock_account`` builds valuation lines as
        ``self.reference + ' - '``; a standalone move (no picking,
        scrap, or inventory) computes ``reference`` as False and the
        finish flow crashed with ``unsupported operand(s) for +``.
        """
        line = (
            self.env["matiamobility.ncr.rework.line"]
            .with_context(ncr_migration=True)
            .create(
                {
                    "job_id": self.job.id,
                    "bom_line_id": self.bom_line.id,
                    "product_id": self.component.id,
                    "product_uom_qty": 1.0,
                    "uom_id": self.component.uom_id.id,
                    "removed_mode": "scrap",
                }
            )
        )
        move = line._execute()
        self.assertTrue(move, "A positive line must execute a move.")
        self.assertTrue(
            move.reference,
            "Standalone repair moves must pin reference (stock_account).",
        )
        self.assertEqual(move.reference, self.job.name)
