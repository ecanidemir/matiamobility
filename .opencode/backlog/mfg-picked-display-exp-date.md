---
id: mfg-picked-display-exp-date
title: Partial-run forecast pill still shows expected date after availability grant
kind: implementation
status: done
priority: medium
---

## Objective
When a partial run's need is covered (incl. picked lines), the component
row pill must show green Available and the header component status must
read Available — not the orange expected date.

## Evidence (prod, 2026-12-25, MO WHTR/MO/26-00049-002, module .78 installed)
- stock.move 54354 (Outer Wheel Rubber): forecast_availability = 62 (full grant from _compute_forecast_information partial branch, covered>=need holds with the new helper) BUT forecast_expected_date = 2026-10-13 still set -> core widget prioritizes the date -> orange "Exp 13.10.2026" pill.
- mrp.production.components_availability_state = "expected", text "Exp 13.10.2026": header override in _compute_components_availability only downgrades bare "available"; it never upgrades "expected" -> "available" in the partial-covered case.
- Quantities unchanged: lines 2+12 picked, quants 26 total / 14 reserved / 12 free, run need 14 covered.
- Why CI missed it: test_36 setup has no future incoming move, so core forecast_expected_date was empty; prod product has a scheduled incoming forecast that sets the date.

## Acceptance
- Partial branch grant also clears forecast_expected_date (widget shows Available, not Exp date).
- Header: partial run with every storable internal move covered -> components_availability_state "available" (text consistent), even when core computed "expected". Partial + not covered keeps existing behavior (bare available downgraded to unavailable; dated expected left to core).
- Regression test with a future incoming move so core sets forecast_expected_date in-test: after recompute, date is empty, availability == product_qty, header available. Existing forecast/header tests pass.
- Independent review, CI manufacturing green, user approval before main push.

## Execution
- Follow-up to mfg-picked-display-availability (8bf1c27, .78).
- Worker session: ses_d526e2de0ffe5l2E1XQTEXZyfG (general, muse-ember-1.1), worktree `wt-exp-date`, branch `qc-picked-exp-date` from origin/main (worker to create).
- Delivery: `b4dfca7` (base 16040ef, 5 files, manifest .79, tr.po Available->Uygun, tests test_38/test_39) + test corrections `30f0df7` (_action_confirm + date_start relation), `f71a461` (assigned state), `eb34f34` (covered assert direct). Reviewer ses_d526b5ab2ffe0aJb2yUP8dd77U: APPROVE (b4dfca7) + APPROVE confirm (1cd8482).
- CI: 51798976782 @b4dfca7 test_38/39 ERROR (action_confirm yok); 51799641207 @30f0df7 helper assert (assigned); 51800188605 @eb34f34 test_39 assert premise (core availability counts incoming); 51800883394 @eb34f34-corrected... final synced `1cd8482` CI 51801537251 manufacturing green; main CI 51802159745 @1cd8482 manufacturing 0 failures (only pre-existing base 6F+1E).
- Integrated (user approved): FF push origin main 20a8750..1cd8482 (only 5 manufacturing files). Remote branch deleted.
- Staging: DB latest_version STILL 19.0.1.2.76 at last poll — auto-upgrade never observed triggering across .77/.78/.79 deploys; manual staging -u needed (runbook memory #92). Prod: user Apps Upgrade pending (.76 -> .79 from disk).
- Workspace lifecycle: worktree `wt-exp-date` RETAINED — removal permission-denied again (sessions moved to main checkout). Content fully in origin/main; retry later session.
- Residual nit (reviewer): core `late` state from dated non-applicable move can leave header late while rows show Available — outside acceptance, known limitation.
