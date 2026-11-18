---
id: qc-qc-button-plan-gate
title: QC butonu yalniz aktif planli urunde gorunsun
kind: implementation
status: done
---

## Objective
QC Check / QC butonlari (uretim emri + transfer) yalniz ilgili urunun aktif kontrol plani varsa gorunsun; plansiz urunde gizli kalsin (tiklayinca hata yerine hic gorunmeme).

## Acceptance (kullanici karari 18.11)
- MO formundaki QC butonu: urun sablonunun aktif revizyon plani yoksa invisible; varsa aynen.
- Transfer (picking) QC butonu: satirlardaki hicbir urunun aktif plani yoksa invisible (kural worker'da fields_get ile netlesir: header-buton icin "en az bir planli satir" sarti onerilir).
- Server guard aynen backstop (plansiz create somut UserError vermeye devam eder; gizleme RPC bypass'i kapatmaz, sadece UX).
- Cift-dil gerektiren yeni metin CIKMAMASI hedeflenir (varsa EN + tr.po TR).
- Kapilar: fields_get/canli kaynak (plan modeli + aktif revizyon alani) + lint strict 0/0 + py_compile + XML parse; review BLOKLAYICI YOK; push/staging -u ayri onayli.
- Commit SADECE bu isin dosyalari. Version: qc 19.0.1.3.126 (1.3.123 BOM + 1.3.124 redecide + 1.3.125 reserved running; manifest/tr.po hunk-disiplini). Manufacturing modulune dokunulursa o modul de kendi bump'ini alir.

## Execution
- base: 94c3074 (qc 19.0.1.3.122)
- worker: general, sessionID ses_e11121ed8ffeO90b7iKuqki7pS (completed 18.11)
- commit: a90fd1e (push YOK), worktree wt-qc-button-plan-gate, 6 dosya +85/-5, version 1.3.126
- worker kapilari: lint 0/0 (modul+full+hook), py_compile + XML temiz, fields_get'li
- URUN NOTU (worker, onemli): staging+prod'da 0 plan -> gizleme bugun TUM butonlari kapatir; plan importu yapilmadan QC akisi gorunmez (kullanicinin bilmesi sart)
- reviewer: code-reviewer, sessionID ses_e11098773ffedCDGNC6OcsmVQK (restart'ta kayboldu, sonucsuz) -> ses_e10bac4c9ffeILxQj0MlGlMoDi (2. baslatma 18.11)
- KAPANIS NOTU (18.11): review bitmeden opencode kapandi; acilista review durumu kontrol edilip gerekirse taze review; sira: review TEMIZ -> rebase + bump 1.3.135 + kapi -> push + staging
