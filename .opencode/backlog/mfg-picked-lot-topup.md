---
id: mfg-picked-lot-topup
title: Check availability does not top up picked lot lines when run quantity grows
kind: implementation
status: done
priority: medium
---

## Objective
When Quantity Producing grows (partial run), pressing Check availability
(Uygunluk Kontrolu / action_assign) tops up previously lot-selected
(picked) component reservations from the SAME lots' free stock, up to the
new run need — without dropping or replacing the user's lot selections.

## Evidence (prod, 2026-12-25, MO WHTR/MO/26-00049-002 after 14 -> 18)
- Unpicked moves rebuilt to 18 by _matia_assign_partial_run (screws 108/18, shaft 18; paints partially 14/16 = genuine shelf shortage).
- Rubber (54354) and Inner Tube (54355): pure lot picked lines only, still 14 (2+12 / 14), move.picked=true. Same-lot free exists (Rubber lot 265100: 24 on hand, 12 reserved, 12 free; Inner Tube lot 265100: 24/14/10 free).
- Root cause (code): mrp_production.action_assign docstring + _matia_assign_partial_run filter explicitly exclude pure-lot moves ("Pure lot moves (lot lines only) stay protected"); core _action_assign also skips picked moves. Top-up was never implemented — protection silently became stagnation when run qty grows.

## Acceptance
- Partial run need > own held share: Check availability increases existing picked lot lines from the same lots' free shelf stock (allocation in existing-lot order), up to shortage; selections preserved (no unreserve/rebuild of pure-lot moves).
- Same-lot free insufficient: partial top-up from selected lots first; REMAINING shortage is then allocated from other lots that have free shelf stock (auto-selected, new lines at the quant's exact location), preserving existing selections. Only when total shelf free (selected + unselected) is insufficient does shortage stay open. (User decision 2026-12-25, supersedes earlier no-pull acceptance; test_41 updated accordingly.)
- Idempotent: repeat press with shortage 0 changes nothing. Decrease/equal run need: lines untouched (out of scope to auto-shrink manual selections).
- Protections preserved: done lines, manual-consumption-with-lines, consume-guard skips untouched.
- Regression tests: increase top-up (lines+reserved grow, covered==need), insufficient same-lot free (unchanged), idempotent/no-op. Existing assign/planning tests pass. Manifest bump from current origin/main version.
- Independent review, CI manufacturing green, user approval before main push.

## Execution
- Fresh worktree from origin/main; branch qc-picked-lot-topup.
- Worker session: ses_d524a2daeffe8Z7VYWINtstzEx (general, muse-ember-1.1), worktree `wt-lot-topup`, branch `qc-picked-lot-topup` from origin/main (worker to create).
- Delivery chain: `63c35d7` phase1 top-up → review request-changes (rounding/location/savepoint/package-owner) → `09271bd` fixes + test_43/44/45 → test CI fixes `272a671`/`cf90db5` → user scope extension phase2 `d332004` (unselected lots) → review net-free blocker + CI expiry_date crash → `951535a` (net group free, expiry guard, rounding-independent test_45, test_47; reviewer APPROVE-with-nits) → sync merges `68bfc31`/`b08208d`.
- CI evidence: 51803736274 @63c35d7 mfg green (simple shapes); 51804431793 @09271bd 2 test failures (setup/rounding); 51804988191 @272a671 test_45 rounding; 51805690226 @cf90db5 superseded; 51806221518 @d332004 mfg 1F+2E (expiry sort crash prod-critical + dozen); 52242866060 @951535a mfg GREEN; 52243604035 @68bfc31 green; 52244419272 @b08208d green; main 52245021515 @b08208d manufacturing 0 failures (only pre-existing base 6F+1E throughout).
- Integrated (user approved): FF push origin main 4b5c8ae..b08208d (only 3 manufacturing files). Remote branch deleted.
- Staging: latest_version STILL 19.0.1.2.76 — auto-upgrade never observed across .77/.78/.79/.80 deploys; manual staging -u needed (#92 runbook). Prod: user Apps Upgrade (.76 -> .80 from disk).
- Workspace lifecycle: worktree `wt-lot-topup` RETAINED — removal permission-denied (recurring pattern, sessions moved to main checkout). Content fully in origin/main.
- Residual nits accepted: fallback-create path has no exercising test (safe-by-inspection, savepoint rollback); FEFO only when expiry_date field exists (not installed here/prod).
