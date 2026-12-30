---
id: mfg-picked-lot-availability
title: Picked lot lines falsely reported as shortage in produce availability gate
kind: implementation
status: done
priority: high
---

## Objective
Fix the false shortage that blocks Produce when component lots were
selected (picked) on the MO form for a partial run.

## Evidence (prod, 2026-12-25, read-only)
- MO WHTR/MO/26-00049-002 (id 2482): product_qty 62, qty_producing 14, state progress.
- Component [M1WHRN05] Outer Wheel Rubber (product 800, lot-tracked), move 54354: demand 62, state partially_available.
- Move lines: 2 x lot 242900 + 12 x lot 265100 = 14, both picked=true.
- Quants under WHTR/Stock: 2 + 24 = 26 total, reserved 2 + 12 = 14 (exactly this MO's lines), free 12.
- `_check_availability` need = 62 x 14/62 = 14; usable = free 12 + own unpicked share 0 (picked lines excluded by `stock_move._matia_own_reserved_qty`) = 12 < 14 -> false "Shortages" error.
- Precedent: `_check_form_lot_stock` was fixed for the identical pattern (WHTR/MO/26-00085, test_32) but the product-level `_check_availability` gate and `_snapshot_reserved_lots` still exclude picked lines.

## Acceptance
- Partial run with picked lot lines covering the run need passes `_check_availability` (own picked share credited, capped at the reservation actually held on the in-scope quants).
- `_snapshot_reserved_lots` includes picked form lines so `_check_consumed_lot_availability` credits them (existing per-lot cap at held reservation unchanged).
- Manual picked inflation without a held reservation does not create credit beyond held.
- New regression test(s) in `matiamobility_manufacturing/tests/test_produce_wizard.py`; existing produce wizard tests still pass; manifest version bumped; i18n lint clean if strings change (no new user strings expected).
- Independent review before integration. Prod deploy: push lands code on both instances (shared repo/main); prod module upgrade is manual (Apps > Upgrade) - user confirmation required before push.

## Execution
- Base: origin/main cc6c662 (manufacturing tree identical to local HEAD f09775f).
- Scope: `matiamobility_manufacturing/wizards/produce_wizard.py`, tests, manifest bump. Do NOT change `_matia_own_reserved_qty` globally without evidence (other post-rewrite callers rely on unpicked-only semantics).
- Worker session: ses_d52ba0e43ffeL5JYNnzQIn2CgS (general, muse-ember-1.1), worktree `wt-picked-avail`, branch `qc/picked-lot-availability`.
- Delivery commit: `22109959c7139a783aa50d8f5ea046a398514c02` (base f09775f, 3 files, manifest 19.0.1.2.77; tests test_34/test_35 added). Implementer checks: py_compile OK, lint_i18n --strict 0 hata, check_manifest_bump OK. Runtime tests pending staging run.
- Worker stalls: tool-death after progress in rounds 1-2, commit-msg file permission rejected in round 3 (coordinator sent inline-`-m` commit instruction; round 4 committed). No file loss.
- Reviewer session: ses_d52b840ebffebq7qwjcrZx3nRJ (code-reviewer, muse-ember-1.1), reviewing 2210995 against base f09775f.
- Review verdict: request-changes (test evidence only). Blocking: test_35 negative passes `reserved=10.0`, exercising the unchanged snapshot branch, not the new fallback cap; product-gate cap has no negative test. Code logic itself approved (units/caps verified). Nits: qualify "another order's reservation never counts" docstring (held-cap semantics); stale "live unpicked share" phrase. Simplification candidate (extract shared own-qty loop) SKIPPED by coordinator: minimal-diff priority, semantics of the three sites intentionally differ. Serial picked-inclusive consistency noted as future follow-up (out of scope, acceptance was serial-untouched).
- Correction: back to implementer ses_d52ba0e43ffeL5JYNnzQIn2CgS — real fallback negative (inflated picked lines, no reserved arg) + product-gate negative (factor 2.0), docstring nits, amend commit (not pushed yet).
- Amended commit: `a1cd2370997666721ae5cb0f848608e76e5503de` (amend used SKIP_MANIFEST_BUMP=1; bump vs base f09775f remains .76->.77). Inflation via `matia_allow_lotless_planning` bypass (inventory lot guard, stock_move_line.py:141/162); tests assert reserved stays 4.0.
- Corrective re-review: same reviewer session ses_d52b840ebffebq7qwjcrZx3nRJ, diff 2210995..a1cd237. Verdict: approve-with-nits (Issue 1 closed; runtime staging run remains as merge condition). Serial picked-inclusive consistency + helper extraction recorded as out-of-scope polish.
- CI run 51789214721 @ a1cd237 (dispatched; branch name qc/... does not match qc-* push trigger): test job FAILED — manufacturing exactly 2 failures (test_34/test_35 assert reserved==4.0 got 10.0: core ORM quantity write syncs quant reserved_quantity 4->10, reviewer assumption wrong, empirically disproven); matiamobility_base 6F+1E pre-existing (also red on main cc6c662/6ae9976 runs — parallel QC session; not caused by this change).
- Correction round 2 to implementer: merge origin/main, restore held=4 after inflation (quant write-back, SQL fallback), rerun CI, compare failure set vs main.
- Round 2 commits: merge `b87285d` (origin/main fab4b33, no conflicts) + `e5ed4ec` SQL restore. CI 51789915292 @ e5ed4ec: test_34/test_35 STILL fail reserved==4.0 (10.0) — `stock.quant.reserved_quantity` is stored-computed from move lines in Odoo 19, SQL restore overwritten on recompute. Planning/lint jobs green in that run.
- Correction round 3: model inflation as an extra picked line on a no-quant lot (own>held honestly), remove SQL restore.
- Round 3 commits: `1a7ccc3` (no-stock line) — CI 51790448912 still failed test_34/35: core created a reserved quant for lotB (6.0), own==held again.
- Round 4 commits: `92e9f6a` (out-of-scope-location picked line; parent_path assert). CI 51791016755 @ 92e9f6a: manufacturing GREEN (39 tests, no failure line), planning+lint green; test job red ONLY on pre-existing matiamobility_base 6F+1E (same on main fab4b33/6c935f9 runs — parallel QC session territory).
- Final reviewer check sent (test-only diff a1cd237..92e9f6a). Integration pending: sync to latest origin/main (6c935f9 at last fetch), rerun CI, user approval for main push (deploy).
- Final review (§70): approve-with-nits, no blockers; negatives honestly prove both caps; optional test-helper extraction skipped (minimal diff).
- Synced merge `f0fca29` (origin/main 6c935f9, QC-only, manufacturing untouched by merge). CI 51791689992 @ f0fca29: manufacturing 0 failures (39/39), planning+lint green; only pre-existing base 6F+1E remain (red on main itself).
- Integration state: branch `qc/picked-lot-availability` pushed @ f0fca29; origin/main advanced to df1cb51 (QC-only) after sync — one more trivial merge needed at integration. Awaiting user approval for main push (deploy: both instances pull, staging auto-upgrade .77, prod manual Apps Upgrade).
- User approved deploy (2026-12-25). Final sync merge `16540ce` (main b1170e5; main's 50a7abc QC menu.xml RNG break fixed by 3c1fea3/b1170e5). CI 51793262294 @ 16540ce: loads OK, manufacturing 0 failures, only pre-existing base 6F+1E.
- Integrated: fast-forward push origin main b1170e5..16540ce (only the 3 manufacturing files vs main). Main CI 51793726735 @ 16540ce: manufacturing 0 failures, base 6F+1E pre-existing (same before change). Remote branch deleted after merge.
- Staging check after push: DB still 19.0.1.2.76 at last poll (~10 min; auto-upgrade lag pattern #92) — staging manual -u may still be needed; disk code is .77 on both instances. Prod: user Apps > matiamobility_manufacturing > Upgrade (pending user action).
- Workspace lifecycle: worktree `wt-picked-avail` RETAINED — removal permission-denied (opencode tool + git native both denied; sessions moved to main checkout). Branch content fully in origin/main (16540ce ancestor); retry removal in a later session. Evidence preserved in this ticket + discovery.md + errors-log.
- Follow-ups (non-blocking, reviewer-noted): serial picked-inclusive consistency in _check_serial_availability; optional shared own-qty helper extraction; pre-existing matiamobility_base test failures (parallel QC/base session).
