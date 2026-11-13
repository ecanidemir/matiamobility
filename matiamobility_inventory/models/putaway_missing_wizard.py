# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""List products without a putaway rule and create the missing rules.

Entry point is :meth:`StockPutawayRule.action_list_missing_putaway`,
called from the Warehouse Management menu. The scan covers active storable
products: a product counts as covered for a company when an active rule
names the product or any of its ancestor categories for that company.
Uncovered (product, company) pairs become wizard lines with the company's
Stock as arrival; the user enters the destination per line and creates
the rules one by one or in bulk. Duplicate creation is guarded by a
re-check.
"""

from odoo import _, fields, models
from odoo.exceptions import UserError


class PutawayMissingWizardLine(models.TransientModel):
    """One uncovered product and its new putaway destination."""

    _name = "matiamobility.putaway.missing.wizard.line"
    _description = "Putaway Missing Product Line"

    wizard_id = fields.Many2one(
        "matiamobility.putaway.missing.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    product_id = fields.Many2one(
        "product.product", string="Product", required=True, readonly=True
    )
    categ_id = fields.Many2one(
        "product.category", string="Product Category", readonly=True
    )
    company_id = fields.Many2one(
        "res.company", string="Company", required=True, readonly=True
    )
    arrival_location_id = fields.Many2one(
        "stock.location", string="Arrival Location", readonly=True
    )
    dest_location_id = fields.Many2one(
        "stock.location",
        string="Putaway Location",
        domain="[('usage', '=', 'internal')]",
    )
    create_it = fields.Boolean(string="Create", default=True)
    state = fields.Selection(
        [("pending", "Pending"), ("done", "Done"), ("error", "Error")],
        string="Status",
        default="pending",
        readonly=True,
    )
    message = fields.Char(string="Result", readonly=True)

    def _create_rule(self):
        """Create the putaway rule for this line.

        Destination must be an active internal location of the line company;
        coverage is re-checked so concurrently created rules are skipped
        instead of duplicated. On success the line is removed so it
        vanishes from the list; the product then shows on Putaway Rules.

        @return: None.
        """
        self.ensure_one()
        dest = self.dest_location_id
        if not dest:
            self.write(
                {
                    "state": "error",
                    "message": _("Enter a putaway location first."),
                }
            )
            return
        if (
            not dest.active
            or dest.usage != "internal"
            or (
                dest.company_id
                and dest.company_id.id != self.company_id.id
            )
        ):
            self.write(
                {
                    "state": "error",
                    "message": _(
                        "Destination must be an internal location of "
                        "%(company)s."
                    )
                    % {"company": self.company_id.display_name},
                }
            )
            return
        if self._covered_now():
            self.write(
                {
                    "state": "error",
                    "message": _(
                        "Rule already exists for %(product)s "
                        "(%(company)s); skipped."
                    )
                    % {
                        "product": self.product_id.display_name,
                        "company": self.company_id.display_name,
                    },
                }
            )
            return
        self.env["stock.putaway.rule"].create(
            {
                "product_id": self.product_id.id,
                "location_in_id": self.arrival_location_id.id,
                "location_dest_id": dest.id,
                "company_id": self.company_id.id,
            }
        )
        self.unlink()

    def _covered_now(self):
        """Re-check rule coverage for this line.

        @return: True when an active product or category rule now covers it.
        """
        rules = self.env["stock.putaway.rule"].search(
            [
                ("active", "=", True),
                ("company_id", "=", self.company_id.id),
                "|",
                ("product_id", "=", self.product_id.id),
                (
                    "category_id",
                    "parent_of",
                    self.product_id.categ_id.id,
                ),
            ]
        )
        return bool(rules)

    def action_create_one(self):
        """Create this row's rule and refresh the page.

        @return: wizard reopen action (full page refresh).
        """
        self.ensure_one()
        wizard_id = self.wizard_id.id
        self._create_rule()
        return {
            "type": "ir.actions.act_window",
            "res_model": "matiamobility.putaway.missing.wizard",
            "res_id": wizard_id,
            "view_mode": "form",
            "target": "current",
        }


class PutawayMissingWizard(models.TransientModel):
    """Create putaway rules for uncovered products."""

    _name = "matiamobility.putaway.missing.wizard"
    _description = "Putaway Missing Products"

    line_ids = fields.One2many(
        "matiamobility.putaway.missing.wizard.line",
        "wizard_id",
        string="Products Without Putaway",
    )

    def action_create_rules(self):
        """Create one putaway rule per selected line.

        Created rows vanish from the list; failures keep their reason.

        @return: True (page stays open with results).
        """
        self.ensure_one()
        lines = self.line_ids.filtered(
            lambda l: l.create_it and l.state != "done"
        )
        if not lines:
            raise UserError(_("Select at least one pending line first."))
        for line in lines:
            line._create_rule()
        return True
