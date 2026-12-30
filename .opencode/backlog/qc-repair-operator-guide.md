---
id: qc-repair-operator-guide
title: English HTML operator guide for QC repair jobs (same format as MO guide)
kind: implementation
status: done
---

## Objective
Create an English, image-illustrated HTML operator guide for quality repair jobs,
mirroring docs/mo_operator_guide_en.html (confirmed correct example by user 2026-12-19).

## Acceptance
- New standalone HTML under docs/ (qc_repair_operator_guide_en.html), same visual
  language/sections pattern as the MO guide.
- All user-visible text in English; steps match the real repair flow in
  matiamobility_qc code (no invented screens/buttons).
- Valid HTML: renders standalone, no broken local references, images embedded or
  present in repo.
- Independent review recorded before completion.

## Execution
- explore / MO guide anatomy: ses_d7054b368ffeJ6EwWA33aLA8qB — DONE 2026-12-19.
  Single-file HTML, embedded base64 JPEG screenshots in .shot blocks, <style> only:
  body 880px Arial, .simple (green), .example (yellow), .warn (red), .stepno badge,
  classless 3-col tables, .footer. 8 numbered steps + troubleshooting table + rules.
- explore / QC repair flow in code: ses_d7054b367ffe1ELZsh0FOIIC1u — DONE 2026-12-19.
  No mrp.repair in repo. Repair job = matiamobility.ncr.rework opened by NCR
  decision="rework" (ncr.py _prepare_rework_jobs). Lifecycle: open -> Start
  (self-claim operator) -> fill consumed parts/labor/work_note/verification ->
  Finish (stock -> production location moves; removed part scrap or child NCR)
  -> pass/fail does NOT close NCR -> manager redecide (return_stock closes with
  repaired-lot rotation + warehouse validates execution picking; or new round).
  Menu: Quality -> Repair Jobs. Cancel only open/in_progress, no stock moves yet.
- Build worker: general ses_d7053d116ffeXrB3irgVTmhpkx (launched 2026-12-19,
  docs-only, main checkout @ 6aafca3). No fake screenshots: .shot blocks use
  schematic HTML screen-layout mocks labeled as such. No commit/push by worker.
  Round 1 returned incomplete (verified flow + MO CSS, file not yet written);
  resumed same session 2026-12-19 to write file + run checks.
  Round 2 DONE: docs/qc_repair_operator_guide_en.html 15,670 bytes, untracked,
  10 h2 sections, 6 .shot mocks, html.parser OK, no Turkish chars, labels
  spot-checked vs ncr_rework_views.xml/ncr_rework.py/ncr.py. HEAD unchanged.
- Reviewer: code-reviewer ses_d7052eabfffeEiczNAfhnU2zCh — DONE. 3 blocking:
  (1) screen label is "Conditional Acceptance" not "Return to Stock";
  (2) decision prepares execution doc, warehouse validates, THEN NCR closes;
  (3) Removed Part Decision mandatory on every qty>0 row. Plus 6 optional
  fixes. Corrections sent to implementer ses_d7053d116ffeXrB3irgVTmhpkx.
- Workspace: main checkout (docs-only change, sequential).
- Next: worker builds docs/qc_repair_operator_guide_en.html; review; commit
  decision by orchestrator (no push without user signal: main feeds prod disk).
- DONE 2026-12-19: reviewer follow-up blocking-free (O2 residue fixed by
  implementer, lines 46/186). Committed locally as 60f6cc2 (1 file, hooks:
  lint_i18n 0 hata). NOT pushed (main feeds prod+staging disks; docs-only).

## Round 2 (2026-12-21): rebuild with real screenshots

User asked to redo the guide from a good US-company staging example, simple
English, screenshots embedded base64 single-file like the MO guide. Flow
changed since Dec 19 (~110 qc commits to HEAD 5d0119a): single decide wizard
(Save/Submit Decision/Confirm New Decision), redecide adds "Split into Child
NCRs", Finish gains BOM-overuse + all-zero confirmation wizards, Pick Stock
button replaces source/lot columns, labor 0 accepted, scope locked from
creation, other-operator buttons hidden.
- Staging search: no pass+fail US example exists (WHUS 00015 all-pass done;
  00022/00025 open). User chose existing **WHUS/NCR/26-00025** (id 257, jobs
  5-8: R1 221602., R1-2 223715, R1-3 243121A, R1-4 243122A, User Panel x1).
- Screenshots: user saves to docs/qc_repair_shots/ (00-16 + optional 17-18);
  full list in docs/qc_repair_shots/README.md. WAITING for user files.
- Scenario: R1 pass+material+removed Scrap; R1-2 fail WITH material
  (joystick replaced, panel still dead — user revision 2026-12-21);
  R1-3 pass+material+removed Open Follow-up NCR (child WHUS/NCR/26-00035);
  R1-4 pass no-material (all-zero wizard shown there); then Split by
  Decision (pass lots Conditional Acceptance, fail lot Repair round 2);
  warehouse validates execution picking.
- Extra narrative example (user 2026-12-21, NO screenshots needed): 10 Indoor
  Tail units in one repair job, result 5 pass / 5 fail recorded by the
  technician; then the NCR quantity is split by the manager — part Conditional
  Acceptance (return to stock), part Scrap, part new Repair round. Add as a
  short text example box in the guide near the split step.
- Risk Assessment (child close gate, blocked 2026-12-21): normally filled by
  Osman Dursun, who receives an e-mail at this stage. Guide note will say so;
  staging example continues with a short filler text (assumed filled by Osman).
- Iterative screenshot flow DONE (2026-12-21): 37 screenshots approved from
  docs/qc_repair_shots/ (00..27 incl. sub-steps). Live staging outcome:
  R1 pass+Scrap, R1-2 fail, R1-3 pass+child 00035, R1-4 pass no-material;
  split -> child -1 Conditional Acceptance closed (transfer WHUS/INT/26-00007
  Done), child -2 Repair with new job 2-R1 Open lot 223715.
- Rebuild worker: general ses_d672d37aaffee272BZCPHsA94W — overwriting
  docs/qc_repair_operator_guide_en.html with embedded JPEG screenshots,
  19-step simple-English structure, Indoor Tail text example, Osman note.
  No commit by worker; orchestrator reviews + commits after review.
- Guide v2 review (code-reviewer ses_d672bc180ffeCkTXdwBHYEeUT4): blocking-free.
  Coverage audit (explore ses_d672b3dcaffeel8uy3A4CK7Y3P) found missing:
  Print NCR Form, Drawing PDF, Cancel/Back to Draft, Evidence/Add Photo,
  chatter system notes, Save vs Submit, Impact conditional fields, Close
  checklist detail, split Vendor field, Pick Stock button names, repaired-lot
  link, status/execution badges, Decision History, Linked MO, Past Rounds,
  notification-fields note, Forecast-absent note, Split by Decision button.
  Correction round sent to builder ses_d672d37aaffee272BZCPHsA94W.
- DONE 2026-12-21: lot/serial box + scope sentence added; reviewer follow-up
  PASS (blocking-free); two optional duplicate-text cleanups applied.
  Committed 9c2e409 (guide 2.21 MB + 37 source PNGs in docs/qc_repair_shots/);
  i18n hook 0 errors. NOT pushed (main feeds prod+staging disks; docs-only).
  Later same day: version-phrasing cleanup + 00035 order clarification;
  a mistaken --amend onto concurrent QC commit b22649b was undone via
  reflog soft-reset (b22649b restored intact); guide fixes now in
  02301f5 + 9a6733a on top.
  NCR creation deliberately out of scope (guide starts after Repair decision).
- Next: on user "hazır", verify files exist/readable, rebuild HTML embedded
  via worker -> review -> commit (no push).
