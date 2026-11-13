# Putaway Check + Transfer (matiamobility_inventory)

## Objective

## Objective

Two Actions-menu entries on `stock.putaway.rule`:

1. Check + Transfer (1.0.4 -> 1.0.5): after a putaway location change, scan
   only selected rules, find stock under `location_in_id` not already at
   `location_out_id`, move only FREE quantities to putaway and report
   reserved quantities left behind. No reservation of other documents is
   ever touched.
2. List Missing (1.0.6): list active storable products with no putaway rule
   (neither product nor category) and create the missing rules line by line.

## Scope

- Module: `matiamobility_inventory` 1.0.4 -> 1.0.5 (check wizard: free-qty
  transfer, reserved report; no stored fields on existing models) ->
  1.0.6 (missing-putaway wizard, two new Transient models) ->
  1.0.7 (missing scan runs from a menu, no selection needed) ->
  1.0.8 (missing list as full page with per-row Save; saved rows vanish) ->
  1.0.9 (missing lines editable inline like Putaway Rules, no form popup) ->
  1.0.10 (fix: rule create uses `location_out_id`, not `location_dest_id`) ->
  1.0.11 (wizard window actions carry `name`, no more `model,id` title) ->
  1.0.12 (missing list mirrors Putaway Rules: no Create/Status/Result/
  Arrival columns, no row add/delete; per-row Save, errors as popups) ->
  1.0.13 (friendly page title via display_name, +New hidden) ->
  1.0.14 (missing scan scoped to current company) ->
  1.0.15 (Rescan button; scan shared as _find_missing).
- Entry: `stock.putaway.rule` list server action (Actions menu, selected rules).
- Scan scope: ONLY selected putaway rules (product rules + category rules expanded to products).
  Source quants: `location_id child_of rule.location_in_id`, `quantity > 0`,
  `usage = internal`, company matches rule, NOT `child_of rule.location_out_id`.
  NCR excluded automatically (not under Stock).
- Transfer scope: ONLY under Stock (enforced by source domain above).
- Transfer: one internal picking per (company, source, dest, picking type),
  `action_confirm` -> explicit lot/qty move lines (`picked=True`) -> `button_validate`.
  Only free quantities move; availability is re-checked live per line.
  No reservation of any other document is touched (no unreserve step).
- Lot/serial: preserved exactly (`lot_id`, `package_id`, `owner_id` carried to move line).
- Overlap: product-rule + category-rule for the same destination collapse to
  one line (group key has no rule id), so the same on-hand is never planned twice.
- Shared locations: a destination with `company_id=False` is accepted
  (company-owned destinations must match the line company).
- Check scan reads archived variants too (`active_test=False`): their quants
  still sit somewhere. Missing scan lists only active products (only those
  need new rules).

## Non-goals

- No change to putaway computation itself, no auto-putaway on receipt.
- No category-rule UI change, no new menus.
- No SLC auto-transfer if no active internal picking type: line stays with warning
  (SLC Internal Transfers currently inactive in prod).

## Live schema (fields_get, 2026-11-13)

- `stock.putaway.rule`: `product_id`, `category_id`, `location_in_id` (req),
  `location_out_id` (req), `company_id` (req), `active`, `sequence`.
- `stock.quant`: `product_id`, `location_id`, `lot_id`, `package_id`, `owner_id`,
  `quantity`, `reserved_quantity`, `company_id`, `tracking`.
- `stock.picking`: `picking_type_id`, `location_id`, `location_dest_id`,
  `move_ids`, `company_id`, `origin`, `state`, `do_unreserve()`, `button_validate()`.
- `stock.move`: `product_id`, `product_uom_qty`, `product_uom`, `location_id`,
  `location_dest_id`, `picking_id`, `company_id`, `quantity`, `picked`, `state`.
- `stock.move.line`: `picking_id`, `move_id`, `product_id`, `product_uom_id`,
  `lot_id`, `quantity`, `picked`, `location_id`, `location_dest_id`, `package_id`,
  `owner_id`, `company_id`, `state`.
- `stock.picking.type`: IST Internal Transfers id 7 active (TR),
  SLC Internal Transfers id 18 inactive (US) — US transfer warns until reactivated.

## Design

### Models

- `matiamobility.putaway.check.wizard` (Transient):
  `rule_ids` M2m (context rules), `line_ids` O2m.
  `action_transfer()` re-checks free quantity live per line
  (`_available_now`), groups transferable amounts by (company, source,
  dest), resolves picking type (`code=internal`, `company`, `active=True`,
  limit 1), creates + validates one picking per group, writes back
  picking name + reserved-not-moved note per line.
- `matiamobility.putaway.check.wizard.line` (Transient):
  `wizard_id`, `rule_id`, `product_id`, `lot_id`, `package_id`, `owner_id`,
  `source_location_id`, `dest_location_id`, `company_id`, `quantity`,
  `reserved_quantity`, `selected` (default True), `state` (pending/done/error),
  `message`.
- `matiamobility.putaway.missing.wizard` (Transient): `line_ids` O2m.
  Opens full-page (`target=current`, like a Putaway Rules page).
  List mirrors Putaway Rules: inline dest edit, per-row Save, no add/delete
  and no Create/Status/Result columns. Bulk `action_create_rules()` creates
  for all rows with a destination (all-or-nothing). Shared `_check_dest()`
  validates (active/internal/same-or-shared company); failures raise popups.
  Per-row Save unlinks the row so it vanishes.
- `matiamobility.putaway.missing.wizard.line` (Transient):
  `wizard_id`, `product_id`, `categ_id`, `company_id`,
  `arrival_location_id` (warehouse Stock, model-only), `dest_location_id`
  (editable).

### Flow

1. `stock.putaway.rule.action_check_misplaced()` (multi):
   for each rule: products = [rule.product_id] or category products
   (`product.product` search `categ_id child_of rule.category_id`);
   dest subtree = locations `child_of rule.location_out_id`;
   quants = search product + `location_id child_of rule.location_in_id` +
   (quantity > 0 OR reserved > 0) + company; filter out dest subtree in Python;
   group by (product, lot, package, owner, source, dest) summing quantity
   and reserved. Open wizard with lines. Empty -> notification, no wizard.
2. Wizard shows lines (product, lot, source, dest, qty, reserved, message).
3. `action_transfer()`: availability re-checked live per line
   (`_available_now` mirrors scan domain); transfer = min(planned free,
   live free). Fully reserved lines close with "Reserved X not moved";
   partial lines transfer and note the remainder. Groups by (company,
   source, dest) -> one picking each (explicit lot/qty move lines,
   `picked=True`), `action_confirm` + `button_validate`; per-group errors
   stay on lines. Chatter notes moved vs kept-reserved totals.
   Done lines show picking name; wizard stays open with results.
4. `stock.putaway.rule.action_list_missing_putaway()` (model, global scan):
   active storable variants x active warehouses; covered = active
   product-rule or active category-rule on an ancestor category for that
   company. Uncovered pairs open the missing wizard with arrival preset
   to the warehouse Stock. `action_create_rules()` validates dest
   (active/internal/same company), re-checks coverage (`parent_of`
   domain), creates one rule per line. Duplicates are skipped, never
   created twice.

### Views / security

- `data/putaway_check.xml`: one server action on `stock.putaway.rule`
  (binding list, `stock.group_stock_user`): Check Misplaced (opens wizard).
- `data/putaway_missing.xml`: server action (no list binding — global scan
  needs no selection) + menu `menu_putaway_missing` under
  `stock.menu_warehouse_config` (sequence 9, after Putaway Rules).
  Rule-less products have no row on the putaway screen, so no search
  filter could list them — the menu opens the product-based wizard.
- `views/putaway_check_wizard_views.xml`: check wizard form + lines list.
- `views/putaway_missing_wizard_views.xml`: missing wizard form + editable dest list.
- `security/ir.model.access.csv`: both wizards + lines, `stock.group_stock_user` 1/1/1/1.
- Manifest data order: security CSV -> views -> data.

### i18n

- All user strings EN in source (`_()`, `string=`, `help=`), TR in `i18n/tr.po`
  with `#. module:` + `#:` occurrence lines. Gate: `python scripts/lint_i18n.py`.

## Verification

- `py_compile` all new files, XML parse.
- `lint_i18n.py` 0 errors (normal + `--strict`).
- odoo-reviewer subagent on diff before push.
- Staging (auto-pull + auto-upgrade ON): change one product putaway dest,
  run Check, verify wizard lists only misplaced quants with reserved column,
  Transfer moves only free qty and reports reserved leftovers; run List Missing,
  enter one dest, Create, verify rule created. Rollback not possible after
  validate — test on staging only.
- Prod: Update now + Upgrade 1.0.6 separate approval; SLC transfer lines warn
  until internal type reactivated.

## Risks

- Partial transfers: if stock is consumed between scan and transfer, the line
  moves less and reports the remainder as reserved-not-moved (truthful by
  construction via live re-check).
- SLC has no active internal picking type -> US lines warn, no transfer.
- Large rule sets (1000+) scan may be slow: single search per rule,
  grouped in Python; acceptable for manual button, no cron.
