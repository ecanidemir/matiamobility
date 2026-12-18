# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Confirmation wizard: apply order prices onto products and pricelist.

Preview: one line per product order line (skipping lines without a
product, section/note display lines and downpayment lines). Each line
shows the discounted net unit price on the order, the converted target
price to write on the product template, and the fixed price for the
order pricelist rule.

Apply: every template's ``list_price`` is set to its (single) target
price and, when the order carries a pricelist, the template-based
fixed-price rule is created or updated. Two lines of the same order
targeting different prices for one template block the whole apply
with a UserError before anything is written.

sudo rationale: sales users have no write access on product templates
or pricelist items, and this action must not grant it broadly. The
sudo writes are limited to the templates and pricelist items of the
confirmed wizard lines, gated by the sales-group check, an explicit
preview confirmation, and recorded on the order chatter.
"""

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from ..models.sale_order import APPLIABLE_STATES, SALES_GROUP


class SoPriceWizard(models.TransientModel):
    """Preview and apply one sales order's prices onto its products."""

    _name = "matiamobility.sale.so.price.wizard"
    _description = "Apply Order Prices to Products"

    sale_order_id = fields.Many2one(
        string="Sales Order",
        comodel_name="sale.order",
        required=True,
        readonly=True,
        ondelete="cascade",
        help="Sales order whose line prices are applied.",
    )
    pricelist_id = fields.Many2one(
        string="Pricelist",
        comodel_name="product.pricelist",
        related="sale_order_id.pricelist_id",
        readonly=True,
    )
    so_currency_id = fields.Many2one(
        string="Order Currency",
        comodel_name="res.currency",
        related="sale_order_id.currency_id",
        readonly=True,
    )
    line_ids = fields.One2many(
        string="Products",
        comodel_name="matiamobility.sale.so.price.wizard.line",
        inverse_name="wizard_id",
        readonly=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Create the wizard and fill its preview lines from the order.

        :param vals_list: wizard values (``sale_order_id`` drives the
            preview; lines are computed here, never trusted from input).
        :return: created wizard recordset with preview lines.
        """
        records = super().create(vals_list)
        for wizard in records:
            if wizard.sale_order_id and not wizard.line_ids:
                line_vals = self._prepare_line_vals(wizard.sale_order_id)
                wizard.line_ids = [(0, 0, vals) for vals in line_vals]
        return records

    @api.model
    def _prepare_line_vals(self, sale_order):
        """Compute preview values for every applicable order line.

        Skips lines without a product, section/note lines and
        downpayment lines. Zero-priced product lines stay visible so
        the user sees the zero target before confirming.

        :param sale_order: sale.order the prices come from.
        :return: list of wizard-line value dicts (conflicts flagged).
        """
        vals_list = []
        for line in sale_order.order_line:
            if (
                not line.product_id
                or line.display_type
                or line.is_downpayment
            ):
                continue
            product = line.product_id
            template = line.product_template_id
            effective = line.price_unit * (1.0 - (line.discount or 0.0) / 100.0)
            if line.product_uom_id != product.uom_id:
                effective = line.product_uom_id._compute_price(
                    effective, product.uom_id)
            so_currency = sale_order.currency_id
            tmpl_currency = template.currency_id
            # Variant extra price: lst_price includes PTAV price_extra on top
            # of the delegated template list_price (product.list_price alone
            # always equals template.list_price in 19.0).
            target = self._convert_amount(
                effective, so_currency, tmpl_currency, sale_order,
            ) - (product.lst_price - product.list_price)
            target = tmpl_currency.round(target)
            pricelist_price = 0.0
            current_pricelist_price = 0.0
            current_pricelist_display = self.env._("N/A")
            new_pricelist_display = self.env._("N/A")
            pricelist = sale_order.pricelist_id
            if pricelist:
                pricelist_price = self._convert_amount(
                    effective, so_currency, pricelist.currency_id,
                    sale_order,
                )
                pricelist_price = pricelist.currency_id.round(pricelist_price)
                order_date = (
                    sale_order.date_order.date()
                    if sale_order.date_order else None)
                qty_in_product_uom = line.product_uom_id._compute_quantity(
                    line.product_uom_qty, product.uom_id,
                    rounding_method="HALF-UP")
                rule_price, rule_id = pricelist._get_product_price_rule(
                    product, qty_in_product_uom, date=order_date)
                if rule_id:
                    current_pricelist_price = rule_price
                    current_pricelist_display = self._format_amount(
                        rule_price, pricelist.currency_id)
                new_pricelist_display = self._format_amount(
                    pricelist_price, pricelist.currency_id)
            vals_list.append({
                "sale_line_id": line.id,
                "product_id": product.id,
                "product_tmpl_id": template.id,
                "effective_price": effective,
                "so_currency_id": so_currency.id,
                "target_price": target,
                "current_sales_price": template.list_price,
                "tmpl_currency_id": tmpl_currency.id,
                "pricelist_price": pricelist_price,
                "current_pricelist_price": current_pricelist_price,
                "current_pricelist_display": current_pricelist_display,
                "new_pricelist_display": new_pricelist_display,
                "conflict": False,
            })
        self._mark_conflicts(vals_list)
        return vals_list

    @api.model
    def _convert_amount(self, amount, from_currency, to_currency, sale_order):
        """Convert ``amount`` between currencies at the order date.

        :param amount: amount in ``from_currency``.
        :param from_currency: source res.currency.
        :param to_currency: target res.currency.
        :param sale_order: order providing company and date.
        :return: converted amount rounded by the caller.
        :raises UserError: no exchange rate exists for the pair/date.
        """
        if from_currency == to_currency:
            return amount
        date = sale_order.date_order.date() if sale_order.date_order else None
        try:
            return from_currency._convert(
                amount, to_currency, sale_order.company_id, date)
        except Exception as exc:
            raise UserError(self.env._(
                "No exchange rate found to convert %(amount)s "
                "%(from_currency)s to %(to_currency)s. Add the rate "
                "first.",
                amount=amount,
                from_currency=from_currency.name,
                to_currency=to_currency.name,
            )) from exc

    @api.model
    def _mark_conflicts(self, vals_list):
        """Flag preview lines whose template has divergent targets.

        Mutates ``vals_list`` in place: every line of a template whose
        target (or pricelist) price differs between its lines gets
        ``conflict=True``.

        :param vals_list: preview value dicts from ``_prepare_line_vals``.
        :return: None.
        """
        by_template = {}
        for vals in vals_list:
            by_template.setdefault(vals["product_tmpl_id"], []).append(vals)
        for group in by_template.values():
            if len(group) < 2:
                continue
            targets = {vals["target_price"] for vals in group}
            prices = {vals["pricelist_price"] for vals in group}
            if len(targets) > 1 or len(prices) > 1:
                for vals in group:
                    vals["conflict"] = True

    @api.model
    def _format_amount(self, amount, currency):
        """Format ``amount`` with the currency's own decimal places.

        :param amount: numeric amount to display.
        :param currency: res.currency providing decimals and code.
        :return: text like ``500.00 TRY``.
        """
        places = currency.decimal_places if currency.decimal_places is not None else 2
        formatted = ("%." + str(places) + "f") % amount
        return "%s %s" % (formatted, currency.name)

    def _find_conflicts(self):
        """Describe templates targeted with divergent prices.

        :return: list of human-readable conflict descriptions (empty
            when every template has a single target).
        """
        by_template = {}
        for line in self.line_ids:
            by_template.setdefault(line.product_tmpl_id, []).append(line)
        descriptions = []
        for template, group in by_template.items():
            targets = sorted({line.target_price for line in group})
            prices = sorted({line.pricelist_price for line in group})
            if len(targets) > 1 or len(prices) > 1:
                targets_text = ", ".join(
                    self._format_amount(value, group[0].tmpl_currency_id)
                    for value in targets)
                if group[0].pricelist_currency_id:
                    prices_text = ", ".join(
                        self._format_amount(
                            value, group[0].pricelist_currency_id)
                        for value in prices)
                    descriptions.append(self.env._(
                        "%(name)s: sales price %(targets)s; pricelist "
                        "fixed price %(prices)s",
                        name=template.display_name,
                        targets=targets_text,
                        prices=prices_text,
                    ))
                else:
                    descriptions.append(self.env._(
                        "%(name)s: sales price %(targets)s",
                        name=template.display_name,
                        targets=targets_text,
                    ))
        return descriptions

    def action_apply(self):
        """Write the confirmed target prices and close the wizard.

        Template sales prices and the (single) valid template-based
        pricelist fixed rules are the only writes. ``sudo()`` is used
        because sales users hold no master-data write rights (see the
        module docstring for the rationale and scope).

        :return: window-close action.
        :raises UserError: wrong order state or conflicting targets
            (nothing is written in either case).
        :raises AccessError: user is not in the sales group.
        """
        self.ensure_one()
        sale_order = self.sale_order_id
        if sale_order.state not in APPLIABLE_STATES:
            raise UserError(self.env._(
                "Prices can only be applied from a draft or confirmed "
                "sales order. Current status: %(state)s.",
                state=sale_order.state,
            ))
        if not self.env.user.has_group(SALES_GROUP):
            raise AccessError(self.env._(
                "Only sales users can apply order prices to products."))
        if not self.line_ids:
            raise UserError(self.env._(
                "This order has no product lines to apply."))
        # Recompute and compare with the previewed values: wizard rows
        # are writable over RPC, so never sudo-write stale numbers.
        fresh_vals = self._prepare_line_vals(sale_order)
        recorded = {
            (line.sale_line_id.id, line.product_tmpl_id.id,
             line.target_price, line.pricelist_price,
             line.current_pricelist_price)
            for line in self.line_ids
        }
        fresh = {
            (vals["sale_line_id"], vals["product_tmpl_id"],
             vals["target_price"], vals["pricelist_price"],
             vals["current_pricelist_price"])
            for vals in fresh_vals
        }
        if recorded != fresh:
            raise UserError(self.env._(
                "The order changed since the preview. Nothing was "
                "written. Close the wizard and reopen it."))
        conflicts = self._find_conflicts()
        if conflicts:
            raise UserError(self.env._(
                "Conflicting target prices for the same product "
                "template. Nothing was written:\n%(details)s",
                details="\n".join(conflicts),
            ))

        summary = [self.env._("Order prices applied to products.")]
        currency_model = self.env["res.currency"]
        template_model = self.env["product.template"]
        by_template = {}
        for vals in fresh_vals:
            by_template[vals["product_tmpl_id"]] = vals
        pricelist = sale_order.pricelist_id
        for tmpl_id, vals in by_template.items():
            template = template_model.browse(tmpl_id)
            template.sudo().write({"list_price": vals["target_price"]})
            summary.append(self.env._(
                "%(name)s: sales price %(price)s",
                name=template.display_name,
                price=self._format_amount(
                    vals["target_price"],
                    currency_model.browse(vals["tmpl_currency_id"])),
            ))
            if pricelist:
                self._apply_pricelist_rule(
                    pricelist, template, vals["pricelist_price"])
                summary.append(self.env._(
                    "%(name)s: pricelist fixed price %(price)s",
                    name=template.display_name,
                    price=self._format_amount(
                        vals["pricelist_price"], pricelist.currency_id),
                ))
        if not pricelist and self.line_ids:
            summary.append(self.env._(
                "No pricelist on this order; the pricelist step was "
                "skipped."))
        sale_order.with_user(self.env.user).message_post(
            body="\n".join(summary),
            author_id=self.env.user.partner_id.id,
            message_type="comment",
        )
        return {"type": "ir.actions.act_window_close"}

    @api.model
    def _apply_pricelist_rule(self, pricelist, template, fixed_price):
        """Create or update the template fixed-price rule (sudo).

        Only the dateless, quantity-free template rule of this
        pricelist is touched; other rules (dated, per-quantity,
        per-variant) are left alone.

        :param pricelist: product.pricelist receiving the rule.
        :param template: product.template the rule applies to.
        :param fixed_price: fixed price in pricelist currency.
        :return: None.
        """
        item_model = self.env["product.pricelist.item"].sudo()
        items = item_model.search([
            ("pricelist_id", "=", pricelist.id),
            ("applied_on", "=", "1_product"),
            ("product_tmpl_id", "=", template.id),
            ("min_quantity", "=", 0.0),
            ("date_start", "=", False),
            ("date_end", "=", False),
        ])
        if items:
            # Duplicate dateless rules may exist; update them all so
            # no stale fixed price survives silently.
            items.write({
                "compute_price": "fixed",
                "fixed_price": fixed_price,
            })
        else:
            item_model.create({
                "pricelist_id": pricelist.id,
                "applied_on": "1_product",
                "product_tmpl_id": template.id,
                "compute_price": "fixed",
                "fixed_price": fixed_price,
                "min_quantity": 0.0,
            })


class SoPriceWizardLine(models.TransientModel):
    """One previewed product line of the apply wizard."""

    _name = "matiamobility.sale.so.price.wizard.line"
    _description = "Order Price Apply Line"

    wizard_id = fields.Many2one(
        string="Wizard",
        comodel_name="matiamobility.sale.so.price.wizard",
        required=True,
        ondelete="cascade",
    )
    sale_line_id = fields.Many2one(
        string="Order Line",
        comodel_name="sale.order.line",
        readonly=True,
    )
    product_id = fields.Many2one(
        string="Product",
        comodel_name="product.product",
        readonly=True,
    )
    product_tmpl_id = fields.Many2one(
        string="Product Template",
        comodel_name="product.template",
        readonly=True,
    )
    effective_price = fields.Float(
        string="Order Unit Price",
        readonly=True,
        help="Net unit price from the order line after discount, in "
        "the product unit of measure.",
    )
    so_currency_id = fields.Many2one(
        string="Order Currency",
        comodel_name="res.currency",
        readonly=True,
    )
    target_price = fields.Float(
        string="New Sales Price",
        readonly=True,
        help="Price written on the product template (template "
        "currency); variant attribute differences are deducted.",
    )
    current_sales_price = fields.Float(
        string="Current Sales Price",
        readonly=True,
        help="Current template sales price (template currency).",
    )
    current_pricelist_price = fields.Float(
        string="Current Pricelist Price",
        readonly=True,
        help="Price currently resolved by the order pricelist "
        "(pricelist currency); 0 when no rule applies.",
    )
    current_pricelist_display = fields.Char(
        string="Current Pricelist",
        readonly=True,
    )
    new_pricelist_display = fields.Char(
        string="New Pricelist",
        readonly=True,
    )
    tmpl_currency_id = fields.Many2one(
        string="Template Currency",
        comodel_name="res.currency",
        readonly=True,
    )
    pricelist_price = fields.Float(
        string="Pricelist Fixed Price",
        readonly=True,
        help="Fixed price written on the order pricelist rule "
        "(pricelist currency).",
    )
    pricelist_currency_id = fields.Many2one(
        string="Pricelist Currency",
        comodel_name="res.currency",
        related="wizard_id.pricelist_id.currency_id",
        readonly=True,
    )
    conflict = fields.Boolean(
        string="Conflicting Price",
        readonly=True,
        help="Another line targets a different price for this "
        "template; applying is blocked.",
    )
