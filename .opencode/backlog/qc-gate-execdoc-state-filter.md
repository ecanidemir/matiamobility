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
- base: (baslarken guncel main)
- OTOMATIK MOD (19.11): notify entegre oldu (1.3.137) -> kuyruk ACILDI; version 1.3.138
- worker: (baslatiliyor)
- reviewer: (sonuc gelince)
