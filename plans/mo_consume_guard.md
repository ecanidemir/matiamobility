# MO Consume Guard — Plan (matiamobility_manufacturing 1.2.0)

## Findings (staging WHUS/MO/26-00071, id 265)

- MO `progress`, `reservation_state=assigned`, `reserve_visible=True`, `unreserve_visible=False`, `components_availability=Not Available` (shell teyitli).
- `N1LBRN20` (move 1125): `confirmed`, `demand 1.0 / qty 0.0`, `picked=True`, `manual=True`, no move lines. `WHUS/Stock` onhand 0, reserved 2.0 (MO-00072/73). Correctly unreserved, but `picked=True` excludes it from `_compute_reservation_state`, so MO looks `assigned`.
- `E1MTRN01` (move 1032): `demand 1.0 / qty 125.0`, `manual+picked`. `WHUS/Stock` onhand 29, reserved 129. Manual inflation from earlier session; wizard `_check_availability` uses `product_uom_qty` (1.0) so it passes; final `_action_done` would block (29 < 125) but edit itself succeeded.
- Buttons: `unreserve_visible=False` is core design (`not any(picked)`); any manual touch hides Unreserve. `Check availability` should be visible (`reserve_visible=True`); if user does not see it, need screenshot (form vs list).

## Code (new file `models/stock_move.py`)

- `_inherit stock.move`, only for `raw_material_production_id` moves (MO components). Subcontract MOs skipped (`subcontractor_id` set).
- `@api.constrains(product_uom_qty, quantity)` `_check_matiamobility_consume_limit`:
  - Skip: no product, `not is_storable`, `is_inventory`, no location or `usage != internal`, `state in (done, cancel)`.
  - Only-increase: compare new vs `_origin`; if both fields `<=` origin, skip.
  - Demand = increased field value converted `move.product_uom -> product.uom_id` (`HALF-UP`).
  - Onhand = `sudo` `stock.quant` `quantity` sum for `product_id` + `location_id child_of`. Same definition as wizard (reserved not subtracted).
  - If `compare(demand_onhand...) < 0` → `ValidationError` (EN source, TR in po).
- `write` override: if `quantity` in vals and zero → force `picked=False, manual_consumption=False` (same vals dict, no extra write). Fixes zero-qty lines hiding shortage. `create` same for `quantity==0`.
- No stored fields → no deploy-window risk.

## i18n

- 1 new EN string + TR translation in `i18n/tr.po` with `#. module:` + `#:` occurrence.
- Gate: `python scripts/lint_i18n.py` + `--strict` 0/0.

## Tests (`tests/test_produce_wizard.py`)

- Increase beyond stock blocked (ValidationError).
- Decrease allowed.
- Quantity 0 clears picked/manual.
- Wizard `_check_availability` still passes for normal demand (no regression).

## Staging verify

1. Push → panel Update now → staging `matiamobility_manufacturing` Upgrade 1.2.0.
2. Shell rollback tests: try `write(125)` on normal move (blocked), `write(0)` clears picked.
3. Data fix (staging, approved): move 1032 `125.0 → 1.0` (or true need), move 1125 `picked=False, manual=False`. Then re-read MO: `reservation_state` should become `confirmed`/`partially_available`, `reserve_visible=True`, Check availability works, N1 line reservable only after stock arrives.
4. Produce dry-run: wizard open should still block on N1 (no stock) with clear message.

## Prod

- Separate approval. Same code (already on disk after push), prod Upgrade separate. Data fix prod only after staging parity verified.

## Live schema proof (staging 2026-11-12)

- `stock.move fields_get`: `product_id, product_uom_qty, product_uom, location_id, state, picked, quantity, is_storable, raw_material_production_id, manual_consumption` all present.
- `stock.move fields_get(is_inventory)`: present.
- Known limitation (reviewer S1/S2, accepted): quant total is product + `child_of`, lot-blind and reserve-blind — same definition as wizard `_check_availability`. Two sibling MOs can each see the same 2 units as enough. Caught at `_action_done` at latest.
