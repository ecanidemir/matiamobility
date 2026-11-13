# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""List products without a putaway rule and create the missing rules.

Entry point is :meth:`StockPutawayRule.action_list_missing_putaway`,
called from a list server action on ``stock.putaway.rule``. The scan covers
active storable products: a product counts as covered for a company when an
active rule names the product or any of its ancestor categories for that
company. Uncovered (product, company) pairs become wizard lines with the
company's Stock as arrival; the user enters the destination per line and
creates the rules in bulk. Duplicate creation is guarded by a re-check.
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

        Destination must be an active internal location of the line
        company; coverage is re-checked so concurrently created rules are
        skipped instead of duplicated.

        @return: True (wizard stays open with results).
        """
        self.ensure_one()
        lines = self.line_ids.filtered(
            lambda l: l.create_it and l.state != "done"
        )
        if not lines:
            raise UserError(_("Select at least one pending line first."))
        Rule = self.env["stock.putaway.rule"]
        for line in lines:
            dest = line.dest_location_id
            if not dest:
                line.write(
                    {
                        "state": "error",
                        "message": _(
                            "Enter a putaway location first."
                        ),
                    }
                )
                continue
            if (
                not dest.active
                or dest.usage != "internal"
                or (
                    dest.company_id
                    and dest.company_id.id != line.company_id.id
                )
            ):
                line.write(
                    {
                        "state": "error",
                        "message": _(
                            "Destination must be an internal location of "
                            "%(company)s."
                        )
                        % {"company": line.company_id.display_name},
                    }
                )
                continue
            if self._covered_now(line):
                line.write(
                    {
                        "state": "error",
                        "message": _(
                            "Rule already exists for %(product)s "
                            "(%(company)s); skipped."
                        )
                        % {
                            "product": line.product_id.display_name,
                            "company": line.company_id.display_name,
                        },
                    }
                )
                continue
            rule = Rule.create(
                {
                    "product_id": line.product_id.id,
                    "location_in_id": line.arrival_location_id.id,
                    "location_out_id": dest.id,
                    "company_id": line.company_id.id,
                }
            )
            line.write(
                {
                    "state": "done",
                    "message": rule.display_name,
                }
            )
        return True

    def _covered_now(self, line):
        """Re-check rule coverage for a wizard line.

        @param line: missing-putaway wizard line (single).
        @return: True when an active product or category rule now covers it.
        """
        rules = self.env["stock.putaway.rule"].search(
            [
                ("active", "=", True),
                ("company_id", "=", line.company_id.id),
                "|",
                ("product_id", "=", line.product_id.id),
                (
                    "category_id",
                    "parent_of",
                    line.product_id.categ_id.id,
                ),
            ]
        )
        return bool(rules)
