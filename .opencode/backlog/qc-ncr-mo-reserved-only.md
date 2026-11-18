---
id: qc-ncr-mo-reserved-only
title: MO sihirbazi yalniz rezerve bilesen + satir-bazli kaynak, header alanlar gizli
kind: implementation
status: done
---

## Objective
MO'dan NCR sihirbazi sadelessin: listede YALNIZ rezerve edilmis bilesen satirlari; her satir kendi lokasyonundan ayrilir; header'daki depo/kaynak/tedarikci uretim yolunda gizlenir; cok urun urun-basina ayri NCR acar (mevcut davranis korunur).

## Acceptance (kullanici karari 18.11)
- Uretim sihirbazinda YALNIZ rezerve edilmis hamle satirlari (`stock.move.line`, rezerve > 0) listelenir: satir = urun + lot (satirdan) + miktar (rezerve miktar) + birim + salt-okunur kaynak lokasyon (satirin kendi `location_id`).
- Rezerve satir yoksa liste bos + uyari bandi: EN "The list below shows only reserved components. If the suspect product is not listed, reserve it on the manufacturing order first." + TR karsiligi.
- Header alanlari uretim yolunda GIZLI: `warehouse_id`, `vendor_id`, `source_location_id` (picking/standalone yollari aynen). Ayirma her satirin KENDI lokasyonundan yapilir (tek-kaynak siniri kalkar).
- Cok urun secilirse urun basina ayri NCR (mevcut confirm davranisi korunur ve teyit edilir).
- MAJOR-1 kapanir: teklif edilen miktar = rezerve miktar (fazla teklif yok, depo-guardi ikinci tavan).
- Fill All/Reset, 0-atlama, tek-urun kurali, lot_prefilled kilidi aynen. Cift-dil EN + tr.po TR.
- Kapilar: fields_get/canli kaynak (move.line rezerve alani, location) + lint strict 0/0 + py_compile + XML parse; review BLOKLAYICI YOK; push/staging -u ayri onayli.
- Commit SADECE bu isin dosyalari. Version 19.0.1.3.125 (1.3.123 BOM + 1.3.124 redecide running; manifest/tr.po hunk-disiplini).

## Execution
- base: 94c3074 (qc 19.0.1.3.122, staging GECER)
- worker: general, sessionID ses_e11137e32ffeWsE65Qo4LLGkmi (completed 18.11)
- commit: cdd1a65 (push YOK), worktree wt-qc-ncr-mo-reserved, 4 dosya +185/-32, version 1.3.125
- SYNC NOTU (otomatik mod): review TEMIZ cikarsa origin/main (su an 249f896) ustune rebase + bump 1.3.132 + kapi tekrar, sonra push + staging (onay otomatik modda verildi)
- reviewer: (baslatiliyor)
