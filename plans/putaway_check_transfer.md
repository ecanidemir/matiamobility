# Putaway Check + Transfer (matiamobility_inventory)

## Objective

Add Check + Transfer flow on `stock.putaway.rule` screen: after putaway location change,
scan only putaway rules, find on-hand stock under `location_in_id` that is not already
at `location_out_id`, show in wizard, then auto-create and validate internal transfers
to putaway destination with lot/serial preserved. Reserves on those products are
unreserved first. Failures are reported as warnings, successes are committed.

## Scope

- Module: `matiamobility_inventory` 1.0.3 -> 1.0.4 (no stored fields on existing models,
  two new Transient models only).
- Entry: `stock.putaway.rule` list server action (Actions menu, selected rules).
- Scan scope: ONLY selected putaway rules (product rules + category rules expanded to products).
  Source quants: `location_id child_of rule.location_in_id`, `quantity > 0`,
  `usage = internal`, company matches rule, NOT `child_of rule.location_out_id`.
  NCR excluded automatically (not under Stock).
- Transfer scope: ONLY under Stock (enforced by source domain above).
- Transfer: one internal picking per (company, source, dest, picking type),
  `action_confirm` -> explicit lot/qty move lines (`picked=True`) -> `button_validate`.
  Before creating, `_do_unreserve` open moves holding the same product at source.
- Lot/serial: preserved exactly (`lot_id`, `package_id`, `owner_id` carried to move line).

## Non-goals

- No change to putaway computation itself, no auto-putaway on receipt.
- No category-rule UI change, no new menus.
- No SLC auto-transfer if no active internal picking type: line stays with warning
  (SLC Internal Transfers currently inactive in prod).
- No unreserve of `picked=True` lines: core `_do_unreserve` skips them by design;
  leftovers stay reserved and are reported.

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
- Core: `stock.move._do_unreserve()` unlinks non-picked lines; picked lines kept.

## Design

### Models

- `matiamobility.putaway.check.wizard` (Transient):
  `rule_ids` M2m (context rules), `line_ids` O2m.
  `action_transfer()` groups selected lines by (company, source, dest),
  resolves picking type (`code=internal`, `company`, `active=True`, limit 1),
  unreserves blockers, creates + validates one picking per group, writes back
  picking name + message per line.
- `matiamobility.putaway.check.wizard.line` (Transient):
  `wizard_id`, `rule_id`, `product_id`, `lot_id`, `package_id`, `owner_id`,
  `source_location_id`, `dest_location_id`, `company_id`, `quantity`,
  `selected` (default True), `state` (pending/done/error), `message`.

### Flow

1. `stock.putaway.rule.action_check_misplaced()` (multi):
   for each rule: products = [rule.product_id] or category products
   (`product.product` search `categ_id child_of rule.category_id`);
   dest subtree = locations `child_of rule.location_out_id`;
   quants = search product + `location_id child_of rule.location_in_id` +
   `quantity > 0` + company; filter out dest subtree in Python;
   group by (product, lot, package, owner, source, dest) summing quantity.
   Open wizard with lines. Empty -> notification, no wizard.
2. Wizard shows lines (product, lot, source, dest, qty, message).
3. `action_transfer()`: for each selected line with qty > 0:
   resolve picking type; if missing -> line error.
   Collect blockers: `stock.move` search product + source + open states,
   call `_do_unreserve()` (best effort, per picking).
   Create picking + moves, confirm, write explicit move lines
   (lot/package/owner, qty, picked True), set `move.quantity`,
   `button_validate()`. Catch per-group errors -> line warnings.
   Done lines show picking name; wizard stays open with results.

### Views / security

- `data/putaway_check.xml`: one server action on `stock.putaway.rule`
  (binding list, `stock.group_stock_user`): Check Misplaced (opens wizard).
  No form/list xpath inheritance: core has only editable `list` + `search`
  (live arch 2026-11-13), so Actions-menu entry is the correct Odoo pattern.
- `views/putaway_check_wizard_views.xml`: wizard form + lines list.
- `security/ir.model.access.csv`: wizard + line, `stock.group_stock_user` 1/1/1/1.
- Manifest data order: security CSV -> views -> data.

### i18n

- All user strings EN in source (`_()`, `string=`, `help=`), TR in `i18n/tr.po`
  with `#. module:` + `#:` occurrence lines. Gate: `python scripts/lint_i18n.py`.

## Verification

- `py_compile` all new files, XML parse.
- `lint_i18n.py` 0 errors (normal + `--strict`).
- odoo-reviewer subagent on diff before push.
- Staging (user does panel Update now + Upgrade, prod separate approval):
  change one product putaway dest, run Check, verify wizard lists only
  misplaced quants, Transfer creates + validates INT with lots, reserves cleared,
  failures warn. Rollback not possible after validate — test on staging only.
- Prod: Update now + Upgrade 1.0.4 separate approval; SLC rules warn until
  internal type reactivated.

## Risks

- Unreserving deliveries to move stock can break promised deliveries.
  Mitigated by per-line warnings + chatter notes on created pickings
  (origin `Putaway fix <rule>`), but user explicitly requested auto-unreserve.
- SLC has no active internal picking type -> US lines warn, no transfer.
- Large rule sets (1000+) scan may be slow: single search per rule,
  grouped in Python; acceptable for manual button, no cron.
