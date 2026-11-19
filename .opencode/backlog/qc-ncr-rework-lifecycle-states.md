---
issue: 20
id: qc-ncr-rework-lifecycle-states
title: Tamir cevresi gorunur durumlar (bekliyor / karar-bekliyor)
kind: implementation
status: queued
---

## Objective
Kullanici karari (16.11.2026): NCR durumu tamir cevresini gostermeli — tamir karari alininca "Tamir Bekliyor", tamir bitince "Tamir Karari Bekleniyor" (yeni karar: tekrar-tamir / hurda / stok / iade). Kullanici NCR durumundan fazini net gormeli; akis duzgun ilerlemeli + gozlemlenebilmeli.

## Tasarim taslagi (is acilirken netlestirilecek)
- Yeni state degerleri (örn. `repair_pending` / `rework_decision_pending` — isimler kodda netlesir) + `_TRANSITIONS` + statusbar + TR/EN.
- `decided(rework)` -> isler -> tamir bitince OTOMATIK yeni duruma (verify/hukum sonrasi) -> yeni karar (kapatma / yeni tur / hurda / iade) -> closed.
- Yuzey ALANI BUYUK: tum `state ==/in` view kosullari, JS `SOURCE_STATE`/`GATE_BY_BUTTON`, server gate dallari, split guard'lari, raporlar, search filtreleri, `tr.po` — HEPSI taranip guncellenecek.

## Accept
- Tamir cevresi her adimda statusbar'da gorunur; geri-donus/yeni-tur/hurda/iade dallari calisir.
- Mevcut kayitlar: state degeri degismedigi icin migrasyon YOK (yeni degerler sadece yeni gecislerde).
- Kapilar: lint strict 0/0 + py + XML; review BLOKLAYICI YOK; push ayri onayli.

## Execution
- worker: (1.3.91 push'laninca acilacak — AYNI dosyalar, seri calismak ZORUNLU)
- base: (1.3.91 commit'i) -> hedef 1.3.92
- reviewer: (sonuc gelince)
