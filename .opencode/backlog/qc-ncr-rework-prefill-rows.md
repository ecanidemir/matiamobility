---
id: qc-ncr-rework-prefill-rows
title: Tuketim satirlari BOM'dan otomatik gelsin, Ekle dugmesi kalksin
kind: implementation
status: in-progress
---

## Objective
Tamir isi acildiginda tuketim satirlari BOM bilesenlerinden OTOMATIK kurulsun (miktar 0); kullanici satir acmadan dogrudan Degisen Miktar + lot + cikan-karar girer. "Harcanan Parca Ekle" dugmesi kalkar.

## Acceptance (kullanici karari 19.11 + ekran kaniti)
- Is acilisinda (karar + yeni tur) BOM bileseni basina 1 tuketim satiri otomatik kurulur (urun/birim BOM'dan, Degisen Miktar 0, lotlar bos). Kullanici satir EKLEMEZ.
- "Harcanan Parca Ekle" wizard dugmesi formdan KALDIRILIR (wizard kodu durabilir; cagri noktasi kalkar).
- Gorunur kolonlar: Urun Agaci Satiri + Product + Degisen Miktar + Unit + Tuketilen Lot + Source Location + Cikan Parca Karari (+ Cikan Urun/Adet/Birim/Lot mevcut kolonlar aynen).
- TEK TABLO (kullanici karari 19.11): `bom_lines_html` gorunum tablosu KALDIRILIR; yapi bilgisini tasiyan salt-okunur "BOM Miktari" kolonu tuketim listesine eklenir (baslik `bom_name` kalabilir).
- Satir silme serbest kalir (degistirilmeyen bilesenin satiri silinebilir; sifir-tuketim gecerli = malzemesiz tamir).
- BOM'suz is davranisi aynen (bolum gizli). Is acildiktan SONRA BOM revizyonu satirlari degistirmez (snapshot; chatter'a not dusulur).
- Guard'lar + RPC aynen; cift-dil (yeni metin cikarsa EN + TR).
- Kapilar: lint strict 0/0 + py_compile + XML parse; review BLOKLAYICI YOK; push/staging -u otomatik modda.
- Commit SADECE bu isin dosyalari. Version 19.0.1.3.146.

## Execution
- base: (baslarken guncel main)
- worker: (baslatiliyor)
- reviewer: (sonuc gelince)
