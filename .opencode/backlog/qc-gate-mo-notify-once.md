---
id: qc-gate-mo-notify-once
title: MO bypass chatter notu tekilleme (MRO sira-bagimsiz)
kind: implementation
status: done
---

## Objective
Zorunlu-QC kapisinda MO tarafi bypass chatter notu uretim-wizard zincirinde (MRO) cift/erken dusmesin; gercek kapanista TEK not.

## Acceptance
- `button_mark_done` ilk tikta (wizard acilirken) sessiz gecer/bloklar; gercek kapanista tek not (`skip_produce_wizard` context'li cozum onerisi review'de).
- Wizard-disi direkt close'larda not davranisi tanimli.
- Kapilar: lint strict 0/0 + py_compile; review BLOKLAYICI YOK; push/staging -u ayri/onayli (otomatik mod suruyorsa otomatik).
- Commit SADECE bu isin dosyalari.

## Execution
- base: (baslarken guncel main)
- OTOMATIK MOD (19.11): baslatildi; version 1.3.137
- worker: (baslatiliyor)
- reviewer: (sonuc gelince)
