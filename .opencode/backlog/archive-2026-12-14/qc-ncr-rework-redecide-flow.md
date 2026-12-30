---
id: qc-ncr-rework-redecide-flow
title: Tamir sonrası yeni karar akışı + Concession butonu
kind: implementation
status: done
---

## Objective
Tamir turu bitip pass seçilince NCR kapanışa değil YENİ KARAR adımına gitmeli; ayrıca Repair sekmesindeki Record Concession butonu kalkmalı. Kullanıcı bulgusu (staging, WHTR/NCR/26-00089): 2. tamir pass ile bitti, Close butonu yok; Close sekmesi "No return transfer ... record a return decision first" diyor ama karar butonu hiçbir yerde yok.

## Acceptance
- Her tamir turu sonrası (pass dahil) NCR "yeni karar" adımına düşer: manager hurda / stoğa iade / yeni tamir turu seçebilir; işteki pass otomatik-kapanış üretmez.
- Close, iade-transferi yalnızca iade kararı varsa ister; tamir-kararlı NCR'da "önce iade kararı ver" mesajı + kararı yazacak buton birlikte görünür (butonsuz mesaj yok).
- Repair sekmesindeki Record Concession butonu KALKAR (concession artık karar popup'ının parçası değilse; akıştaki yeri raporda netleşir).
- 3-4 ardışık tamir turu senaryosu testle kapsanır (her tur sonrası yeni karar).
- `lint_i18n --strict` 0/0, py_compile + XML OK, ilgili testler CI'da yeşil.
- Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.

## Execution
- worker: general (rework redecide flow)
- sessionID: ses_df5d578c9ffesiaagBUWFrI14G
- base SHA: 31a22a8 (verify-inline merge sonrası rebase edildi)
- branch: qc-ncr-rework-redecide-flow
- kullanıcı netleştirmesi: ilk turda sorulduğu gibi HER tur sonrası NCR'da yine karar sorulur (tur sayısı fark etmez)
- CI: GitHub kotası bitti (0-step fail) → onaylı yedek: staging sunucusunda manuel koşum YEŞİL (191 test, 0 FAIL/ERROR) → main fast-forward 31a22a8..97efac7, push edildi; dal silindi; sunucu temizlendi (test DB + /tmp silindi)
- next: staging otomatik -u sonrası 26-00089 teyidi; sonra prod Apps Upgrade (ayrı onaylı). Kod: DONE.
