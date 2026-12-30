---
id: mfg-picked-display-availability
title: Component availability pill ignores picked lot lines in partial runs
kind: implementation
status: done
priority: medium
---

## Objective
In partial runs, component rows whose picked lot lines cover the run need
must show the green "Available" (Uygun) pill and the header component
status must not downgrade — today they show the orange expected-date pill.

## Evidence (prod screenshot 2026-12-25, MO WHTR/MO/26-00049-002)
- After the mfg-picked-lot-availability fix (16540ce, prod upgraded), Produce works, but Outer Wheel Rubber row shows orange "Exp 13.10.2026" instead of green "Uygun"; header Bilesen Durumu also Exp. Other rows (unpicked reserved lines) show Uygun. Inner Tube (picked line, free stock 96) shows Uygun.
- Root cause: display helpers in models/stock_move.py — `_matia_covered_run_qty()` uses `_matia_shelf_free_qty() + _matia_own_reserved_qty()`; the latter excludes picked lines. Rubber: free 12 + own unpicked 0 = 12 < run need 14 -> `_compute_forecast_information` partial branch (stock_move.py ~587) does not grant full availability -> core dated forecast pill. Header `_compute_components_availability` partial branch (mrp_production.py ~162) uses the same covered/needed pair.
- Non-partial header branch (mrp_production.py ~187) also credits only unpicked own share vs full demand.

## Acceptance
- Partial run covered by picked lines: covered == needed, open == 0; row forecast reports full availability (Uygun pill); header stays available.
- Credit is picked+unpicked own share CAPPED at the reservation actually held on in-scope shelf quants (same semantics as the produce gates, 16540ce) — picked inflation without held reservation creates no cover.
- `_matia_own_reserved_qty` semantics unchanged for its other callers (consume-increase guard stock_move.py ~224; serial availability in wizard) unless evidence-backed change is justified per caller.
- Regression tests: picked-line cover at helper level (+ forecast pill if feasible), negative via out-of-scope-location inflation line (pattern from test_34/35); existing covered/open tests unchanged pass. Manifest bump (.77 -> .78 from current origin/main version, verify).
- Independent review, CI (manufacturing green), user approval before main push (deploy).

## Execution
- Fresh worktree from origin/main (previous wt-picked-avail retained/locked, branch merged).
- Worker session: ses_d52880a30ffepBP7rwn3IJfZWT (general, muse-ember-1.1), worktree `wt-picked-display`, branch `qc-picked-display` from origin/main (worker to create).
- Delivery commit: `4aaf383775c068f2a741d0bca2ae516a2500db50` (base 79a36ce, 4 files +146/-9, manifest .78, tests test_36/test_37). Implementer checks: py_compile 0, lint_i18n --strict 0 hata, check_manifest_bump OK, pre-commit passed. Runtime tests pending CI.
- Reviewer session: ses_d528647b2ffefTEByJii7agGjr (code-reviewer, muse-ember-1.1) reviewing 4aaf383 vs base 79a36ce.
- Follow-up ticket to mfg-picked-lot-availability (done, 16540ce).
- Delivery: `4aaf383` (base 79a36ce) + review-nit correction `c7578b1` (docstring cap wording, test_36 picked-survive assert, test_37 non-partial header assert). Reviewer ses_d528647b2ffefTEByJii7agGjr final verdict: approve.
- CI: 51795563693 @ c7578b1 manufacturing green; sync merge `8bf1c27` (origin/main fdd73f5, QC-only, manufacturing diff empty) CI 51796063417 manufacturing green, loads OK.
- Integrated (user approved): FF push origin main fdd73f5..8bf1c27 (only 4 manufacturing files). Main CI 51797220016 @ 8bf1c27: manufacturing 0 failures; only pre-existing base 6F+1E. Remote branch deleted.
- Staging: DB latest_version STILL 19.0.1.2.76 at last poll (auto-upgrade did not trigger for .77 either — pattern #92 confirmed again; manual staging -u needed to reach .78). Prod: user Apps > matiamobility_manufacturing > Upgrade (.76 -> .78 directly from disk code).
- Workspace lifecycle: worktree `wt-picked-display` RETAINED — `git worktree remove` permission-denied (sessions moved to main checkout first). Content fully in origin/main (8bf1c27 ancestor); retry removal in a later session.
- Residual nits (accepted): serial picked-inclusive consistency (future), test_37 covered-assert clamp-masked (helper assert discriminates).
