# NCR quarantine-aware submit (migration/manual counts)

## Objective
`Submit` must not pull from source when the batch quantity already sits in the
NCR location (migration setup + manual inventory counts). Quarantine stays;
no stock is released to source.

## Decisions (user approved 2026-11-24)
- No stock moves to source; quarantine is never opened by this fix.
- `_segregate_stock` skips a movesiz line when NCR on-hand covers it
  (same on-hand rule as `_check_ncr_stock`), with chatter note.
- Lines the NCR location does not cover still segregate from source normally
  (e.g. `WHTR/NCR/26-00004` still blocks).

## Scope
- `matiamobility_qc` only: `models/ncr.py`, `i18n/tr.po`, `tests/`,
  `__manifest__.py` bump 19.0.1.3.240 -> 19.0.1.3.241.
- No schema change, no view change.

## Acceptance
- Staging `WHUS/NCR/26-00031` submits to `submitted` without source moves for
  the 3 covered lines; chatter notes the quarantine proof.
- A line the NCR location does not cover still raises the existing
  "Only ... on hand" error.
- `lint_i18n --strict` 0/0, `check_manifest_bump` clean, new test green in CI.
