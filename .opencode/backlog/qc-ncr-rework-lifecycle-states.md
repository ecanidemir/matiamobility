---
issue: 20
id: qc-ncr-rework-lifecycle-states
title: Tamir cevresi gorunur durumlar (bekliyor / karar-bekliyor)
kind: implementation
status: done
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
- ON KOSUL TAMAM (2026-12-11, orchestrator): 1.3.91 (1070308) origin/main'de; #16 (otomatik kapanis) merge edildi.
- KAPSAM SORUNU (2026-12-11, orchestrator — implementasyon BASLATILMADI): tasarim "is acilirken netlestirilecek" diyor; yuzey cok buyuk (state + _TRANSITIONS + tum view/JS/gate/split/rapor/filtre + tr.po). Ustelik #11 (execution_status rozeti: Tamir Bekliyor/Tamirde/Dogrulama Bekliyor/Kapanisa Hazir) gorunurluk ihtiyacini turetilmis alanla KARSILADI. Secenekler kullaniciya soruldu: (a) tam yeni-state implementasyonu, (b) rozet yeterli — #20'yi kapat, (c) daraltimis kapsam. Cevap gelmeden kod YOK.
- KARAR (2026-12-11, kullanici): (b) rozet yeterli — issue #20 kapatildi, kod yazilmadi.
