---
issue: 3
id: ic-prod-prep
title: Intercompany prod install readiness (staging-only prep)
kind: analysis
status: in-progress
---

## Objective
Prod kurulum için staging referanslı, uygulamaya hazır adım planı çıkar; bu oturumda prod write YOK.

## Acceptance
- Staging referans state (modül versiyonları, şirket ayarları, karsi-baglam listeler, Tedarikçi Para Birimi BOS) tablo halinde
- Prod ön-koşul kontrol listesi (OCA multi-company attach durumu, eksik modüller, şirket ayar farkları) salt-okunur teyitli
- Adım adım prod runbook (Update now + OCA attach + Install + Upgrade + verify), rollback notlarıyla; uygulaması ayrı onaylı

## Scope
- Salt-okunur analiz. Prod write, panel Update now, OCA attach YOK.
- İade manuel kalır (kilitli karar).

## Execution
- worker: general, sessionID ses_d9aa7344effe4eqenbPX0BqDCG ("general - ic-prod-prep #3"), 2026-12-11, READ-ONLY analiz
- RETRY researcher ses_d9aa6af88ffecSd6EOjuS3nrx2 ayni hatayla dustu (2026-12-11) -> PARENT-DIRECT moda gecildi; analiz parent'ta yapilacak.
- workspace: main checkout salt-okunur (mutating komut yok)
- reviewer: (analiz raporu gelince; kod yok, review gerekmez — orchestrator doğrular)
- next: rapor gelince runbook'u kullanıcı onayına sun; uygulaması ayrı onaylı ticket ile
