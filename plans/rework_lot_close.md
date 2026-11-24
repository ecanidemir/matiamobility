# Repair lot rotation at return to stock (2026-11-24)

## Objective
Repairs run on the original lot through every round; only the final
return to stock opens the single new lot per NCR (`243800` -> `243800A`).
A later NCR repairing that lot steps forward (`243800A` -> `243800B`).
Serials keep theirs and collect the NCR note on their Description;
the new lot carries the note too. Scrap-final opens no lot.

## Decisions (user approved 2026-11-24)
- Finish no longer rotates (removed `_rotate_finished_lot` /
  `_check_finished_lot_name` / `round_suffix`); jobs only execute
  consumption + verification mirror.
- `_rotate_repair_lots()` runs inside `_prepare_decision_moves` for
  return_stock when the line has done repair jobs; lines already
  carrying a repaired lot (legacy finish-time rotation, e.g.
  `WHUS/NCR/26-00033`) reuse it.
- Generation comes from history: the root ancestor lot + one letter
  past the current suffix; taken names are skipped, never overwritten.
- Return transfer and scrap pin the repaired lot when one exists,
  else the original batch lot (rework decision still leaves it open).
- Traceability: per-job rotation chatter (existing message), Repair tab
  + Close tab job lists show `lot_id` / `repaired_lot_id`, NCR report
  Repair Jobs table shows both, lot/serial `note` (Description) gets
  one appended paragraph (existing content kept).
- Relabel warning: decide/re-decide wizard confirm returns a sticky
  `display_notification` ("Relabel required: X -> XA") chaining to the
  NCR form when the return transfer carries a repaired lot; plain
  flows still open the form directly.
- Close gate (`_check_ncr_stock`) keeps accepting original + repaired
  lots (needed for legacy rotated stock and post-rotation close).

## Scope
- `matiamobility_qc` only: `models/ncr.py`, `models/ncr_rework.py`,
  `wizards/ncr_decide_wizard.py`, `wizards/ncr_redecide_wizard.py`,
  `views/ncr_views.xml`, `reports/ncr_report.xml`, `i18n/tr.po`,
  `tests/test_rework_lot_close.py` (rewritten), `tests/__init__.py`,
  `__manifest__.py` bump 19.0.1.3.242 -> 19.0.1.3.244.
- Schema: no new stored fields (`repaired_lot_id` / `lot_move_id`
  reused, set at return instead of finish). Stored `stock.lot.note`
  is core-provided; only appended to, never overwritten.

## Acceptance
- Lot-tracked repair -> return: `XA` opens once, transfer pins `XA`,
  second repair round in the same NCR opens nothing new.
- `XA` repaired in a new NCR -> `XB`.
- Serial repair -> return: serial unchanged, note holds factory text +
  NCR paragraph; no new lot.
- Scrap-final after repair: scrapped under the original lot.
- `lint_i18n --strict` 0/0, `check_manifest_bump` clean, new tests green.
