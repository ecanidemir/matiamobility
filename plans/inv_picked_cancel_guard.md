# Validation heals stale `picked` flags on cancelled moves (Odoo 19)

## Objective
`WHTR/RES/26-00429` (prod): typing a quantity and confirming the backorder
wizard did nothing (no state change, no backorder). The server call succeeded
(HTTP 200) but validated no line.

## Root cause (evidence, prod logs + DB)
- Odoo 19 validates only lines flagged `picked`; when no open line is flagged,
  `_pre_action_done_hook` flags every move (`picking.move_ids.picked = True`).
- That write also hits moves already in state `cancel`, and `_compute_picked`
  skips the `cancel` state, so the stored flag stays forever
  (`_action_cancel` itself clears the flag; the auto-pick later re-sets it).
- On the next validation `has_pick` is true (cancelled move), the auto-pick
  never runs, the typed open line stays unpicked and `moves_todo` is empty:
  no line is done, no backorder is created, only `date_done` is written.
- Picking 199 has 12 cancelled moves, all `picked = true` (over-supply
  correction of 2026-12-02); the control picking 238 has none and validated
  normally at 06:48 the same day.

## Decisions (user approved 2026-12-08)
- Narrow guard in `matiamobility_inventory`: clear `picked` on cancelled
  moves at the start of `stock.picking.button_validate`. Self-heals pickings
  already poisoned (no prod data write needed) and matches the existing
  "Clear Quantities" scar tissue in the same module.
- No schema change; no new user-visible strings.

## Scope
- `matiamobility_inventory/models/stock_picking.py`: helper
  `_matia_clear_cancelled_picks()` + `button_validate` override.
- `matiamobility_inventory/tests/test_picked_cancel_guard.py` (new):
  helper narrowness, end-to-end reproduction, plain-validation regression.
- `matiamobility_inventory/tests/__init__.py`, `__manifest__.py`
  (description bullet + version 19.0.1.2.16 -> 19.0.1.2.17 for the gate).
- `docs/discovery.md` append + error memory entry.

## Acceptance
- Poisoned picking (cancel move with stale `picked`) validates the typed
  quantity and produces the backorder.
- Plain picking validates exactly as before.
- Only lines in state `cancel` are cleared; open picked lines are untouched.
- `py_compile`, XML parse, `lint_i18n --strict` 0/0, `check_manifest_bump`
  clean, CI `test` job green.
