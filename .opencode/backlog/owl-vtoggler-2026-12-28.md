---
id: owl-vtoggler-2026-12-28
title: OwlError VToggler.mount child.mount is not a function on test-matia
kind: implementation
status: done
---

## Objective
Diagnose and fix the 2026-12-28 13:33 GMT OwlError on test-matia:
`TypeError: this.child.mount is not a function at VToggler.mount`
(nested Toggler > ComponentNode.mount, VList.patch at the bottom).

## Evidence so far
- No `Toggler`/`t-toggler` in own code (grep 0 hits); VToggler is OWL/blockdom
  internal wrapping `t-call` results and `t-key` blocks. Child not being a
  VNode is the known signature (OWL issue: `t-out` of an object crashes
  exactly like this; also `t-call` template returning a non-VNode).
- `errors-log.md` 2026-12-22: an earlier OwlError on the Document Tracking
  click around `qc_status_link` (fixed in 3922e2a..b3e1925).
- Error time 16:33 TRT is ~5 min after the 16:28 TRT push (54b550a) and
  the criterion-transfer work; screen/action at failure time is unknown.
- Suspects to verify: `qc_status_link_field.xml/js` (inherits
  `web.BooleanField`, replaces `//CheckBox`), `qc_product_link_field`,
  `ncr_gate.js` dialog/notification, planning dialogs, stale browser
  assets after the staging auto-upgrade.
- Baseline: main @ 54b550a, working tree has unrelated backlog edits (preserve).

## Acceptance
- Named screen/action reproduced (or ruled out with evidence) on staging.
- Root cause fixed in code (not a hand-fixed staging copy), manifest bumped,
  `lint_i18n --strict` clean, relevant tests pass at the exact commit SHA.
- Independent review recorded before integration; commit pushed to main.
- Error logged via `log_error`.

## Execution
- Parent: initial grep/research (tags 8-38). Explore subagent (ses_d4323cd3affe0B6d4aDUXPeQpj,
  "explore - VToggler tetikleyici tarama"): full scan of custom JS/XML for
  VToggler-class triggers; report pending.
- Staging timeline (cloudpepper logs/audit, UTC): pushes 13:26-13:28 (16:26-16:31 TRT,
  qc .510-.512), instance restart/upgrade at 13:33:25-13:33:29, error reported
  13:33:14 (inside the restart window), new web asset bundle generated 13:35:02
  (error stack references the pre-restart bundle acee298).
- Browser activity: 13:27 qc.plan web_search_read; after restart 13:34:07
  stock.picking.type, 13:34:53 product.template, 13:34:57 GET /odoo/inventory.
- Staging modules installed at qt .512 (matches origin/main 40d4ab9; local HEAD
  moved 54b550a -> 40d4ab9 during this session via a parallel session).
- Open hypotheses: (a) restart-window stale assets/view mismatch, fixed by hard
  refresh; (b) a real widget/template bug in qc_doc_matrix (qc_status_link /
  qc_product_link) or another screen active at 13:33.
- Next: await explore report; reproduce on staging in a browser if a suspect
  screen is named; ask user for the screen/action only if evidence stays ambiguous.
- Explore report (ses_d4323cd3): suspect #1 qc_status_link (t-if/t-else root pair,
  CheckBox allegedly unresolved in subclass); #2 planning recursive rows (unlikely,
  unchanged since Dec 15); #3 inventory UploadButton gate (unchanged since Nov 20);
  all other JS ruled out.
- Parent check: core BooleanField defines `static components = { CheckBox }` and
  JS static inheritance carries it to the subclass (`parent.constructor.components`
  lookup in Owl app.ts), so suspect #1's stated mechanism is doubtful — the widget
  has also run on the matrix since Dec 22/23. Needs empirical repro, not assumption.
- Browser repro tab opened for the user: tab_30704bdb-77fe-4884-b5e4-35975158c65f
  at test-matia /odoo/action-594 (Document Tracking, login wall; user must log in —
  agent never handles credentials). Next step after login: open matrix with
  false-boolean rows (and ?debug=assets), watch console for VToggler error.
- 2026-12-28 (later session): core proof rechecked live — BooleanField
  `static components = { CheckBox }` (boolean_field.js:10); JS static
  inheritance carries it to QcStatusLinkField. The widget has run on the
  matrix since Dec 22 and was clicked repeatedly on Dec 28 (.508-.521)
  without recurrence; the single error sits inside the restart/asset
  regeneration window (pre-restart bundle acee298). Stale-asset mismatch
  is the leading hypothesis. New browser tab tab_d8eda204-0f0e-4358-8418-0ecd1078d4df
  opened at /odoo/action-594, awaiting user login for the empirical pass
  (open matrix, click status/product links, check console).
- 2026-12-28 (empirical pass, user logged in): matrix loads clean; false
  rows render the t-else CheckBox branch, true rows render link icons;
  product link opens the product form; a status (drawing) link opens the
  PDF popup dialog via doActionButton. Zero console errors throughout.
  The Ana Kit icon link is a no-action indicator by design (early return).
- Conclusion: no reproducible code bug. The 13:33 error occurred inside
  the restart/asset-regeneration window against the pre-restart bundle
  (acee298) — stale-asset mismatch, resolved by hard refresh. No code
  change; prevention note: hard-refresh (Ctrl+Shift+R) after staging
  auto-upgrades/restarts.
