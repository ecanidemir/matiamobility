---
id: qc-ncr-ux-simplify
title: NCR + Tamir isi sayfa sadelestirme ve gorsellik
kind: implementation
status: done
---

## Objective
NCR ve Tamir Isi sayfalari sade, anlasilir ve gorsel olarak net olsun. Kullanicinin karisik buldugu alanlar toparlanir; faz disi bilgi gizlenir, onemli bilgi one cikar.

## Acceptance (KILITLI 18.11 - kullanici cevabi)
- Once TAMIR formu; yonu: sekme azaltma + alan gizleme/toplama.
- Gorsel dil: standart Odoo (ozel OWL/CSS yok; rozet/renk disiplini korunur).
- Server guard/faz kilitleri/karar kapilari aynen; SADECE gorunum + yardim metinleri degisir (davranis degisikligi YOK).
- Cift-dil (EN + tr.po); Kapilar: lint strict 0/0 + XML parse (+node varsa); review BLOKLAYICI YOK; push/staging -u ayri onayli.
- Commit SADECE bu isin dosyalari.

## Execution
- base: b386a1b (matiamobility_qc 19.0.1.3.121)
- KUYRUK NOTU: 3 aktif is (mo-scope, rework-bom, rework-redecide) bitmeden BASLAMAZ — ayni view dosyalari (ncr_views.xml, ncr_rework_views.xml) uzerinde cakisir. Sira: aktifler entegre olduktan sonra.
- OTOMATIK MOD (18.11): baslatildi; version 1.3.131
- worker: general, sessionID ses_e10cce668ffeg04Qn6OJxvBwR1 (worktree wt-qc-rework-ux)
- reviewer: (sonuc gelince)
