# Intercompany SO -> PO (wizard-free, bidirectional)

## Objective
Sale order confirm creates the counterpart purchase order in the other
company. Both directions work the same way (TR SO with US customer ->
US PO, US SO with TR customer -> TR PO). No wizard, no Operations menu.

## Decisions (user approved 2026-11-26)
- Only SO -> PO remains. Old PO -> SO path is disabled (wizard deleted,
  `so_from_po` must be False; code also guards against OCA duplicate SO).
- Counterpart PO opens as draft, buyer confirms by hand.
- Price carried as-is (`price_unit` + `discount`, same currency as SO).
- Receipt (IN) cannot be validated before the linked delivery (OUT) is done
  (hard block, `UserError`).
- Lot/serial names carry over exactly (existing sync kept, extended to new link).

## Scope
- `matiamobility_intercompany` only. Version 19.0.1.2.2 -> 19.0.1.3.0
  (schema: 2 new stored M2o links).
- Delete: `models/intercompany_wizard.py`, `views/intercompany_wizard_views.xml`,
  `security/ir.model.access.csv`.
- New links: `sale.order.x_intercompany_purchase_id`,
  `purchase.order.x_intercompany_sale_id` (both stored, readonly, copy=False).
- `sale.order.action_confirm` creates draft PO when customer is an
  intercompany company (`partner.commercial_partner_id.ref_company_ids`).
  Skip when sale already has a link or is OCA-generated
  (`auto_purchase_order_id` set).
- Price follow-up: SO `price_unit`/`discount`/`product_uom_qty`/`product_id`
  edits sync to the counterpart PO while it is draft/RFQ (line link
  `purchase.order.line.x_intercompany_sale_line_id`; quantity maps to
  `product_qty`, product carries its description); a confirmed PO keeps its
  values and the seller gets the manual reminder instead. New SO lines are
  added to the draft PO the same way (confirmed PO: reminder only), and
  deleted SO lines drop their draft PO line (confirmed PO: reminder only).
  Never breaks the sale write/delete (savepoint + log).
- Order-proof sync: OUT validated before PO confirm no longer strands the
  receipt — `purchase.button_confirm` pulls done deliveries into the fresh
  receipt, and the upgrade migration backfills receipts stuck the same way.
- Quiet drafts (3.4): OUT validated while the PO is still a draft no longer
  posts a warning (the receipt comes at confirm + pull); only a confirmed PO
  with no open receipt still warns.
- Line-match fix (3.3): `_get_intercompany_purchase_line` returned the
  receipt *move* on the SO->PO path and the caller read `move_ids` off it
  (`'stock.move' object has no attribute 'move_ids'`); it now returns the
  purchase *line* (exact `x_intercompany_sale_line_id` match, product
  fallback), so lot copy actually runs.
- `purchase.order._inter_company_create_sale_order` returns existing sale
  when PO already has `x_intercompany_sale_id` (no duplicate SO on PO confirm).
- `stock.picking`: delivery detection accepts both links; new receipt gate
  blocks IN validate while linked OUT is not done.
- i18n EN + TR for all new strings; wizard strings removed.
- New tests `tests/test_intercompany_so_to_po.py` (creation, price, IN block).

## Acceptance
- TR SO (customer = US company partner) confirm -> US draft PO same lines,
  same price/currency, linked both ways, stays draft.
- US SO (customer = TR) confirm -> TR draft PO (mirror).
- OUT validate with lots -> IN lines filled with same lot names, IN stays open.
- IN validate before OUT done -> `UserError`, nothing validated.
- `lint_i18n --strict` 0/0, `check_manifest_bump` clean, new tests green.
- Setup: both companies `so_from_po = False` (code guard is backup, config is primary).
