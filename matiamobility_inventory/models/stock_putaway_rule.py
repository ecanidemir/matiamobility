# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Check stock against putaway rules and move free quants home.

Entry point is :meth:`StockPutawayRule.action_check_misplaced`, called from
a list server action on ``stock.putaway.rule``. Only the selected rules are
scanned: for each rule, quants under ``location_in_id`` that are not already
under ``location_out_id`` become wizard lines with on-hand and reserved
amounts. The wizard then transfers only free quantities to the putaway
location and reports reserved quantities left behind.
"""

from odoo import _, api, models
from odoo.exceptions import UserError


class StockPutawayRule(models.Model):
    """Scan selected putaway rules for misplaced on-hand stock."""

    _inherit = "stock.putaway.rule"

    @api.model
    def action_list_missing_putaway(self):
        """Open the missing-putaway wizard for uncovered products.

        Scoped to the current company: only its warehouses are scanned and
        only its coverage counts. Switch company to list the other one.
        Coverage is per (product, company): active product rules and active
        category rules on ancestor categories both count. Only active
        storable variants are considered.

        @return: wizard window action or a notification when all covered.
        """
        Rule = self.env["stock.putaway.rule"]
        Product = self.env["product.product"]
        Category = self.env["product.category"]
        Warehouse = self.env["stock.warehouse"]
        warehouses = Warehouse.search(
            [
                ("active", "=", True),
                ("company_id", "=", self.env.company.id),
            ]
        )
        if not warehouses:
            raise UserError(_("No active warehouse found."))
        rules = Rule.search([("active", "=", True)])
        direct = {
            (rule.product_id.id, rule.company_id.id)
            for rule in rules
            if rule.product_id
        }
        cat_rules = [
            (rule.category_id.id, rule.company_id.id)
            for rule in rules
            if rule.category_id
        ]
        ancestors = {}
        for category in Category.search([]):
            path = category.parent_path or ""
            ancestors[category.id] = {
                int(part) for part in path.split("/") if part.isdigit()
            } | {category.id}
        missing = []
        products = Product.with_context(active_test=False).search(
            [("active", "=", True)]
        )
        for product in products.filtered("is_storable"):
            own_parents = ancestors.get(product.categ_id.id, set())
            for warehouse in warehouses:
                company_id = warehouse.company_id.id
                if (product.id, company_id) in direct:
                    continue
                if any(
                    cat_id in own_parents and rule_company == company_id
                    for cat_id, rule_company in cat_rules
                ):
                    continue
                missing.append(
                    {
                        "product_id": product.id,
                        "categ_id": product.categ_id.id,
                        "company_id": company_id,
                        "arrival_location_id": warehouse.lot_stock_id.id,
                    }
                )
        if not missing:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("Putaway Check"),
                    "message": _(
                        "All active storable products already have a "
                        "putaway rule."
                    ),
                    "type": "success",
                    "sticky": False,
                },
            }
        wizard = self.env["matiamobility.putaway.missing.wizard"].create({})
        for values in missing:
            self.env["matiamobility.putaway.missing.wizard.line"].create(
                dict(values, wizard_id=wizard.id)
            )
        return {
            "type": "ir.actions.act_window",
            "name": _("Products Without Putaway"),
            "res_model": "matiamobility.putaway.missing.wizard",
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_check_misplaced(self):
        """Open the putaway check wizard for the selected rules.

        Works both as a multi-record button and as a server action reading
        ``active_ids`` from context. Category rules are expanded to their
        products; quants under ``location_in_id`` (on-hand or reserved)
        outside the ``location_out_id`` subtree are reported.

        @return: wizard window action or a notification when nothing is found.
        """
        rules = self
        if not rules:
            active_ids = self.env.context.get("active_ids", [])
            rules = self.browse(active_ids)
        rules = rules.filtered(lambda r: r.location_in_id and r.location_out_id)
        if not rules:
            raise UserError(_("Select at least one putaway rule first."))
        Location = self.env["stock.location"]
        Quant = self.env["stock.quant"]
        Product = self.env["product.product"]
        groups = {}
        for rule in rules:
            if rule.product_id:
                products = rule.product_id
            elif rule.category_id:
                products = Product.with_context(active_test=False).search(
                    [("categ_id", "child_of", rule.category_id.id)]
                )
            else:
                continue
            if not products:
                continue
            src_internal = Location.search(
                [
                    ("id", "child_of", rule.location_in_id.id),
                    ("usage", "=", "internal"),
                ]
            )
            if not src_internal:
                continue
            dest_subtree = set(
                Location.search(
                    [("id", "child_of", rule.location_out_id.id)]
                ).ids
            )
            quants = Quant.search(
                [
                    ("product_id", "in", products.ids),
                    ("location_id", "in", src_internal.ids),
                    "|",
                    ("quantity", ">", 0),
                    ("reserved_quantity", ">", 0),
                ]
            )
            for quant in quants:
                if quant.company_id and quant.company_id != rule.company_id:
                    continue
                if quant.location_id.id in dest_subtree:
                    continue
                if quant.location_id.usage != "internal":
                    continue
                # One line per stock position: overlapping product and category
                # rules for the same destination collapse, so the same
                # on-hand can never be planned twice.
                key = (
                    quant.product_id.id,
                    quant.lot_id.id if quant.lot_id else False,
                    quant.package_id.id if quant.package_id else False,
                    quant.owner_id.id if quant.owner_id else False,
                    quant.location_id.id,
                    rule.location_out_id.id,
                    rule.company_id.id,
                )
                if key not in groups:
                    groups[key] = {
                        "rule_id": rule.id,
                        "product_id": quant.product_id.id,
                        "lot_id": quant.lot_id.id if quant.lot_id else False,
                        "package_id": quant.package_id.id
                        if quant.package_id
                        else False,
                        "owner_id": quant.owner_id.id if quant.owner_id else False,
                        "source_location_id": quant.location_id.id,
                        "dest_location_id": rule.location_out_id.id,
                        "company_id": rule.company_id.id,
                        "quantity": 0.0,
                        "reserved_quantity": 0.0,
                    }
                groups[key]["quantity"] += quant.quantity or 0.0
                groups[key]["reserved_quantity"] += quant.reserved_quantity or 0.0
        if not groups:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("Putaway Check"),
                    "message": _(
                        "All stock under the selected rules is already "
                        "at its putaway location."
                    ),
                    "type": "success",
                    "sticky": False,
                },
            }
        wizard = self.env["matiamobility.putaway.check.wizard"].create(
            {"rule_ids": [(6, 0, rules.ids)]}
        )
        for values in groups.values():
            if values["quantity"] <= 0 and values["reserved_quantity"] <= 0:
                continue
            self.env["matiamobility.putaway.check.wizard.line"].create(
                dict(values, wizard_id=wizard.id)
            )
        return {
            "type": "ir.actions.act_window",
            "name": _("Check Misplaced Stock"),
            "res_model": "matiamobility.putaway.check.wizard",
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }
