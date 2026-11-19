---
issue: 3
id: ic-prod-prep
title: Intercompany prod install readiness (staging-only prep)
kind: analysis
status: todo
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
- worker: pending (verify + review sonrası)
- workspace: TBD
- next: kullanıcı prod onayı verince ayrı ticket ile uygulanır
