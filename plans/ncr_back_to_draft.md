# NCR Back to Draft (submitted -> draft, sysadmin only)

## Objective
Under Review (submitted) NCRs can be sent back to Draft by system admin for correction of wrongly opened records.

## Decisions (user approved 2026-11-24)
- Authority: ONLY sysadmin (`base.group_system`), NCR manager excluded.
- Stock: stays in NCR location (`segregated=True` kept, no moves).
- Data: submit stamps cleared (`submitted_by`/`submit_date` -> False), all other data kept editable as draft.

## Scope
- `matiamobility_qc` only: `models/ncr.py`, `views/ncr_views.xml`, `i18n/tr.po`, `tests/test_ncr_back_to_draft.py`, `__manifest__.py` bump.
- No schema change (no new stored field), no stock moves, no split/rework/close impact.

## Implementation
1. `_TRANSITIONS["submitted"]` gains `"draft"`; `_BUTTON_FOR["draft"] = "back_to_draft"`.
2. New `action_back_to_draft()`: ensure submitted, require `base.group_system`, `with_context(ncr_button="back_to_draft").write({"state":"draft","submitted_by":False,"submit_date":False})` + chatter.
3. `write()`: for `target=="draft"` require sysadmin group (not just manager-or-admin); skip `_check_transition_stamps` (nothing to stamp, we clear).
4. `_check_phase_lock()`: allow stamp clearing on `submitted->draft` under `ncr_button=="back_to_draft"` + sysadmin.
5. View: header button `action_back_to_draft`, string "Back to Draft", groups `base.group_system`, `invisible="state != 'submitted'"`, `confirm=` (JS gate passes unknown buttons through).
6. i18n: EN source + TR translation for button + confirm + 2 messages.
7. Test: admin ok (stamps cleared, stock kept, editable), manager/reporter blocked, decided/closed/draft blocked, forged RPC without button context blocked.

## Acceptance
- Submitted NCR: sysadmin sees "Back to Draft", clicks, NCR becomes draft, stamps empty, batches/containment editable, stock still in NCR location.
- Manager/reporter: button invisible; direct RPC `action_back_to_draft` raises UserError.
- `lint_i18n --strict` 0/0, `check_manifest_bump` clean, py_compile + XML OK.

## Risks
- Draft with `segregated=True`: resubmit skips already-segregated lines via `segregate_move_id` (existing idempotent guard), edited/new lines segregate normally. No stock inconsistency by design; documented in method docstring.
