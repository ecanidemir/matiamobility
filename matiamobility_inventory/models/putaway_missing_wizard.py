# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""List products without a putaway rule and create the missing rules.

Entry point is :meth:`StockPutawayRule.action_list_missing_putaway`,
called from the Warehouse Management menu. The scan covers active storable
products: a product counts as covered for a company when an active rule
names the product or any of its ancestor categories for that company.
Uncovered (product, company) pairs become wizard lines with the company's
Stock as arrival; the user enters the destination per line and creates
the rules one by one (row Save button) or in bulk. Duplicate creation is
guarded by a re-check.
"""

from odoo import _, api, fields, models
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

    def _check_dest(self):
        """Validate this row's destination, raising on any problem.

        @return: validated destination location (single).
        """
        self.ensure_one()
        dest = self.dest_location_id
        if not dest:
            raise UserError(_("Enter a putaway location first."))
        if (
            not dest.active
            or dest.usage != "internal"
            or (
                dest.company_id
                and dest.company_id.id != self.company_id.id
            )
        ):
            raise UserError(
                _(
                    "Destination must be an internal location of "
                    "%(company)s."
                )
                % {"company": self.company_id.display_name}
            )
        if self._covered_now():
            raise UserError(
                _(
                    "Rule already exists for %(product)s "
                    "(%(company)s); skipped."
                )
                % {
                    "product": self.product_id.display_name,
                    "company": self.company_id.display_name,
                }
            )
        return dest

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

        The row disappears because the product now has a putaway rule and no
        longer belongs in this list; it shows on the Putaway Rules page.

        @return: wizard reopen action (full page refresh).
        """
        self.ensure_one()
        wizard_id = self.wizard_id.id
        dest = self._check_dest()
        self.env["stock.putaway.rule"].create(
            {
                "product_id": self.product_id.id,
                "location_in_id": self.arrival_location_id.id,
                "location_out_id": dest.id,
                "company_id": self.company_id.id,
            }
        )
        self.unlink()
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

    @api.depends_context("lang")
    def _compute_display_name(self):
        """Show a friendly page title instead of the technical record name.

        The page opens a single wizard record, so the control panel title
        is the record display name; without this it falls back to
        ``model,id``.
        """
        for wizard in self:
            wizard.display_name = _("Products Without Putaway")

    def action_create_rules(self):
        """Create rules for all rows with a destination set.

        All-or-nothing: the first problem aborts the whole batch so no
        half-created set is left behind.

        @return: True (page reloads with remaining rows).
        """
        self.ensure_one()
        lines = self.line_ids.filtered(lambda l: l.dest_location_id)
        if not lines:
            raise UserError(
                _("Enter a putaway location on at least one line.")
            )
        Rule = self.env["stock.putaway.rule"]
        for line in lines:
            dest = line._check_dest()
            Rule.create(
                {
                    "product_id": line.product_id.id,
                    "location_in_id": line.arrival_location_id.id,
                    "location_out_id": dest.id,
                    "company_id": line.company_id.id,
                }
            )
        return True
