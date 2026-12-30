---
issue: 5
id: qc-gate-execdoc-state-filter
title: NCR icra-belge muafiyetine state filtresi (tutarlilik)
kind: implementation
status: done
---

## Objective
`_qc_gate_is_execution_doc` 1. koluna (return_picking_id eslesmesi) state filtresi eklensin (`decided/closed`), 2. koldaki davranisla tutarli olsun.

## Acceptance
- (1) kol: `state in (decided, closed)` sarti; pratikte davranis degismez (karar transferleri zaten o statelerde), testle kanitlanir.
- Kapilar: lint strict 0/0 + py_compile; review BLOKLAYICI YOK; push/staging -u otomatik modda.
- Commit SADECE bu isin dosyalari.

## Execution
- base: origin/main (2026-12-10, green CI)
- OTOMATIK MOD (19.11): notify entegre oldu (1.3.137) -> kuyruk ACILDI; version 1.3.138
- worker: general, sessionID ses_d9aa73454ffey85HxLwwEyvY35 ("general - qc-gate-execdoc-state-filter #5"), 2026-12-11
- BULGU (2026-12-11, orchestrator parent-direct): uretim kodu 0bb21af (1.3.138) ile origin/main'de ZATEN mevcuttu; worker eksik parcayi (kanit testi) ekledi.
- commit: c9b3a7a (test-only, +45, test_ncr_lifecycle.py::TestCloseIntReady::test_execution_doc_exempts_only_decided_or_closed)
- reviewer: code-reviewer, sessionID ses_d9aa4f9ceffenOn0n3KLhHnn8u — MERGEABLE, bloklayici YOK (1 polish not)
- branch CI: run 48795698745 success (lint-report + test + planning) @ c9b3a7a, dal qc-gate-execdoc-state-filter
- entegrasyon: merge fc38822 -> main push -> main CI run 48796478680 success @ fc38822
- branch: qc-gate-execdoc-state-filter (korunuyor), worktree: git-deregistered (prune temiz); DIZIN KALINTISI retained: C:\work\20-projects\odoo\wt-qc-gate-execdoc bos gorunuyor ama `worktree remove` Permission denied verdi (olasi kilitli handle) — force YOK; sonraki turda retry. Kanit korunuyor (branch + c9b3a7a + fc38822 ticket'ta).
- DONE (2026-12-11): kod + test + review + branch CI + main CI hepsi yesil; issue #5 kapatildi.
