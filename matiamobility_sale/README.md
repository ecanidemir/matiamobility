# Matia Sale

Sales order price transfer: from a draft or confirmed sales order, a
sales user can apply the order's line prices onto the products and the
order pricelist through a confirmation wizard.

## Behaviour

* The **Apply Order Prices** header button is visible on draft and
  confirmed (`sale`) orders for members of `sales_team.group_sale_salesman`.
* The wizard previews every product line: net order unit price
  (discount applied, converted to the product unit of measure),
  the target template sales price (order currency converted to the
  template currency, variant attribute price differences deducted),
  and the pricelist fixed price (pricelist currency).
* On confirmation each template's `list_price` is written once, and
  when the order has a pricelist its dateless template-based
  fixed-price rule (`applied_on='1_product'`, `compute_price='fixed'`)
  is created or updated.
* Lines without a product, section/note lines and downpayment lines
  are skipped. Conflicting targets for one template abort the apply
  with nothing written. Orders without a pricelist skip the pricelist
  step, noted in the result and in an order chatter summary.

## Security note

Sales users hold no write access on product or pricelist master data.
The apply uses `sudo()` strictly limited to the confirmed wizard's
templates and pricelist, gated by the sales-group check, the preview
confirmation, and an audit message on the order.

## Tests

`tests/test_so_price_apply.py` (TransactionCase, tagged
`standard`/`at_install`): same-currency apply, currency conversion,
rule update, conflict block, pricelist-less order, discount effective
price, wrong-state rejection, variant attribute deduction. Runs in CI
through the `/matiamobility_sale` test tag.

Bilingual: source strings English, `i18n/tr.po` Turkish.
