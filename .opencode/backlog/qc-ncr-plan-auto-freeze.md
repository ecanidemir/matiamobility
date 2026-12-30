---
issue: 18
id: qc-ncr-plan-auto-freeze
title: NCR plan otomatik ata + versiyon snapshot + kosullu gizle
kind: implementation
status: done
---

## Objective
NCR'a kontrol plani kullanici islemi olmadan otomatik kaydedilsin (plan + versiyon snapshot); urun yoksa veya aktif plan yoksa alan gizlensin; plan varsa salt-okunur gosterilsin.

## Acceptance
- Satir kesinlesince server plan_id + snapshot yazar (tek urun + aktif plan); urun degisince yeniden senkronlar, plan yoksa temizler.
- `available_plan_ids` satirsizken bos; plan alani `not available_plan_ids` iken gizli (alan-seviyesi).
- Submit gati: aktif plan varsa plan dolu olmali, yoksa bos gecebilir (server + JS sessiz-kirmizi).
- Rapor plan satiri bosken basilmayacak, versiyon bilgisi eklenecek.
- Cift dil EN+TR; kapi: lint --strict 0/0, py_compile, XML parse, node --check (JS varsa), manifest 19.0.1.3.68.
- Staging `-u` + TR/EN teyit adimlari raporda; prod yazma yok.

## Execution
- worker: general (ncr plan auto-freeze implement)
- sessionID: ses_e20ed6057fferZpWgTO2LRU7qx
- base SHA: 66e9097680eaf92b8a48c7021b6487c64f646265
- commit: f91802b (pushed 66e9097..f91802b, fast-forward, no force)
- reviewer: odoo-reviewer, sessionID ses_e20e3d238ffeJMdGGXZDD5obz6 — BLOKLAYICI YOK, polish P1-P4 opsiyonel
- workspace: main checkout (tek yazar)
- next: staging panel Update now + `odoo-bin -d test-matia -u matiamobility_qc` + restart (stored plan_version; push->Update->Upgrade pes pese) + TR/EN teyit (kullanicida); sonra done; prod Upgrade ayri onayli

- KAPANIS 2026-12-11: kod stagingde canli teyitli, ekran teyidi kullanici feragatiyle atlandi.
