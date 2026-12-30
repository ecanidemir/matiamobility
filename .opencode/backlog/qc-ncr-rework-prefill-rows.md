---
id: qc-ncr-rework-prefill-rows
title: Tuketim satirlari BOM'dan otomatik gelsin, Ekle dugmesi kalksin
kind: implementation
status: done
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

## Kapanış kanıtı (2026-12-14, orchestrator)
- Ana iş zaten uygulanmış: commit 1ff3e12 "prefill rework consumption from BOM, single table (1.3.146)".
- Staging canlı (matiamobility_qc installed 19.0.1.3.252, salt-okunur):
  - WHUS/NCR/26-00015-R1 (id 11): BOM 9 satır → 9 tüketim satırı; hepsinde bom_line_id + product dolu, miktar 0, lot boş.
  - WHTR/NCR/26-00010-R1 (id 12): BOM 1 satır → 1 tüketim satırı (miktar 0, lot boş, birim BOM ürününden mm).
- "Add Consumed Part" düğmesi form arch'ında yok (action_open_consume yok); wizard kodu duruyor (kabulde serbest).
- Tek tablo: bom_lines_html ne kodda ne staging form arch'ında var.
- Snapshot: satırlar yalnız iş açılışında `_prepare_rework_jobs` içinde kurulur; chatter'a "later BOM changes do not affect jobs" notu düşer; alanlar compute/stored bağlı değil → BOM revizyonu satırları değiştirmez.
- Silme serbest: editable list create="0", delete açık; sıfır tüketim geçerli. BOM'suz iş: bölüm gizli, satır yok.
- Kolon maddesi (19.11): 1.3.152 planı (`plans/rework_consume_row_mirror.md`) satır düzenini yeniden karara bağladı; bom_qty listeden kaldırıldı (alan durur), satır NCR satır düzenini izler. Biletin kolon listesini geçersiz kılan kayıtlı sonraki karar.
- Kod değişikliği gerekmedi → manifest bump yok, push yok.
