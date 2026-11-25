---
id: pp-06-pilot-dogrulama
title: Uctan-uca pilot teyit (PO → kabul → RES/MO → fatura → maliyet)
kind: verification
status: todo
priority: medium
scope: staging (test-matia), TR/EN
---

## Objective
Kademe A'nin zinciri kirmadigini ve maliyet duzeltmesini sayi-degil-deger kanitiyla dogrula.

## Acceptance
- Staging'de 1 normal PO + 1 fason PO zinciri: tahminli PO → mal kabul (beklemesiz) → RES/SBC + ic MO → fatura gercek fiyat → elde-kalan duzeltmesi; her adimda beklenen belge/deger gorunur (lotlu-B + phantom varyantlari dahil).
- Olumsuz durumlar: fiyatsiz PO, kismi kabul, fatura-oncesi tuketim, iade, kismi fatura (kalan bekler), buton-sonrasi iade (ters kayit), acik MO (islemsiz liste), unbuild gormus MO (kapsam disi uyarisi), farkli UoM (mm/kg/adet, karma Ton/Kg), tevkifatli/OTV'li fatura (taban teyidi), yari-kesilmis validate (re-run devami); her birinde blok/mesaj dogru (TR/EN).
- Sonuc raporu: gecen/kalan + prod Upgrade onerisi (ayri onayli). Prod'a yazma yok.

## Notes
- Bagimlilik: pp-03 + pp-04 staging `-u` sonrasi.
- Kapsam: yalniz TR sirketi zinciri (US kapsam disi).
- pp-05 dahil degil (ayri dogrulama ister).
