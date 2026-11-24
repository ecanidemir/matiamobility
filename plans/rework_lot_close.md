# Rework lot rotation follows into close (2026-11-24)

## Objective
A finished repair round rotates the lot (`243800` -> `243800A`) inside the
NCR location. Closing / re-deciding return must accept the repaired lot,
and the return/scrap documents must not pin the gone original lot.

## Decisions (user approved 2026-11-24)
- Close gate (`_check_ncr_stock`) counts original + repaired lots of the
  line's done repair jobs (same on-hand rule).
- Return transfer / scrap leave the lot open when the line has repaired
  lots (warehouse picks the lot in NCR, same pattern as rework decision).
- Traceability: Repair tab + Close tab job lists show `lot_id` /
  `repaired_lot_id` (view-only, no new strings); rotation chatter already
  posts old -> new on the NCR at finish.

## Scope
- `matiamobility_qc` only: `models/ncr.py`, `views/ncr_views.xml`,
  `tests/test_rework_lot_close.py`, `tests/__init__.py`,
  `__manifest__.py` bump 19.0.1.3.241 -> 19.0.1.3.242.
- No schema change. No new user strings (`tr.po` untouched).

## Acceptance
- `WHUS/NCR/26-00033` (staging): Record New Decision return_stock passes
  the gate; return transfer lot open; warehouse validates with `243800A`;
  close succeeds.
- Plain (unrepaired) return still pins the original lot.
- `lint_i18n --strict` 0/0, `check_manifest_bump` clean, new tests green.
