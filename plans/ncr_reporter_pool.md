# Reporter pool + submit-day date (2026-11-24)

## Objective
Drafts open without a reporter (the pool owns them, field hidden);
whoever submits claims the draft (reporter + report date stamp the
submit day together). Report Date is also hidden in draft and stamped
on submit. A claimed draft stays its reporter's; only a manager
reassigns by hand.

## Decisions (user approved 2026-11-24/25)
- `reporter_id`: required + default removed (empty in draft allowed);
  invisible in draft, visible from submitted on.
- `report_date`: required + default removed; invisible in draft;
  stamped with submit day on every submit (resubmit re-stamps).
- `action_submit` writes reporter + report date = submitter/today.
- Guard helper `_is_pool_or_owner_write`: empty reporter + no reporter
  change = pool fill (any reporter); owner edits own; strangers only
  via submit-time self-claim (`ncr_button == submit` + vals reporter
  == caller). Forged reassigns still blocked; managers bypass as before.
- `back_to_draft` unchanged (no auto-clear; resubmit re-stamps).
- Cohort note: the 21 setup NCRs carry reporter=admin; a manager clears
  the field once in draft (editable since 245) or reassigns directly.

## Scope
- `matiamobility_qc` only: `models/ncr.py`, `views/ncr_views.xml`,
  `i18n/tr.po` (2 help updates), `tests/test_ncr_reporter_pool.py`
  (new, 5 tests), `tests/__init__.py`,
  `__manifest__.py` bump 19.0.1.3.245 -> 19.0.1.3.246.
- No stored-column change (required/default are app-level).

## Acceptance
- Draft without reporter saves; field hidden; any reporter may fill it.
- Submit stamps reporter + today; claimed draft rejects strangers;
  plain reassign by reporters blocked.
- `lint_i18n --strict` 0/0, `check_manifest_bump` clean, new tests green.
