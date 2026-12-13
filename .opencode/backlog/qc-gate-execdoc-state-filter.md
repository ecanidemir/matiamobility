---
issue: 5
id: qc-gate-execdoc-state-filter
title: NCR icra-belge muafiyetine state filtresi (tutarlilik)
kind: implementation
status: in-progress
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
- ARIZA (2026-12-11): tum subagent baslatmalari tool_choice hatasiyla dustu (errors-log); worker atanmadi -> PARENT-DIRECT moda gecildi.
- branch: fix/qc-gate-execdoc-state-filter, worktree: C:\work\20-projects\odoo\wt-qc-gate-execdoc (origin/main tabanli, parent kurar)
- branch: fix/qc-gate-execdoc-state-filter, worktree: C:\work\20-projects\odoo\wt-qc-gate-execdoc (worker oluşturur/doğrular)
- reviewer: (sonuc gelince)
- NOT (2026-12-11, orchestrator): GitHub #5 hala OPEN/status:queued; local status done hükmü kanıtsızdı -> in-progress'e çekildi, kanıt gelince to-review/to-integrate.
