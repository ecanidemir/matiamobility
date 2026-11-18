---
id: qc-ncr-report-revamp
title: NCR form PDF revampi (etiket kaldirma + form-ustu buton + gorsellik + foto)
kind: implementation
status: done
---

## Objective
NCR form PDF ciktisi gorsel ve islevsel olarak yenilensin: etiket raporu kaldirilir, PDF butonu form uzerinde olur, cikti modern/duzenli gorunur, formdaki kanit fotograflari ciktiya uygun boyutta konur.

## Acceptance (kullanici karari 18.11 + ekran kaniti WHUS/NCR/26-00045)
- Etiket raporu (`report_ncr_label` + bagli action/menu) KALDIRILIR (kullanim disi; menu + kod + tr.po stale temizligi).
- NCR Form raporu form uzerinde dogrudan buton (header button, `report` aksiyonu; cark menusune inmeden tek tikla basilir). Print menu baglantisi gozden gecirilir (cift-buton YOK).
- Gorsel revamp: kompakt profesyonel duzen (MO baski revamp deseni emsal: `internal_layout` + ince baslik + kademeli tablo). Ekran kanitindaki sorunlar cozulur: (a) TR/EN karisik etiketler (Durum/Majör + Report Date/Detection Stage/Source Location/Risk Level karisimi) — rapor dili + msgid tutarliligi; (b) bos/tekrar "Karar Sonucu" basligi (karar grubunda etiket + deger ayni satirda); (c) sirket blogu 2. sayfada TEKRAR basiyor (header yalniz ilk sayfada); (d) bos hucreli tablolar (Containment Actions bosken satir basilmaz veya N/A); (e) Decision Documents tablosu tasma/kirilma (8 kolon daraltiyor; kolon secimi sadelestirilir).
- Kanit fotograflari: NCR'daki resim ekleri (SADECE jpg/png — `image/jpeg`, `image/png` mimetype) rapora kucuk-galeri olarak konur (baski-dostu boyut, sayfa tasmaz); PDF (`application/pdf`) ve diger ekler SADECE liste satiri olarak kalir (gomulmez).
- Kapilar: odoo-report-design + lint strict 0/0 + XML parse; review BLOKLAYICI YOK; push/staging -u ayri onayli; TR/EN baski teyidi.
- Commit SADECE bu isin dosyalari.

## Execution
- base: (baslarken guncel main)
- OTOMATIK MOD (18.11): baslatildi; version 1.3.130
- worker: general, sessionID ses_e10cd23bfffe6NZTzu3VbIkS5o (worktree wt-qc-ncr-report)
- reviewer: code-reviewer (TEMIZ 18.11; parent diff/lint/py/XML bagimsiz teyitli)
- 18.11 STAGING GECER (1.3.134, otomatik mod): push fae789f..56c2d93 (remote = 56c2d93); disk 1.3.134; -u exit 0; DB installed, servis active
- RENDER TESTI GECER (WHUS/NCR/26-00045): EN+TR hatasiz (12.5KB), etiket 0, sirket blogu 1 kez; label action DB'de yok
- KALAN: browser gorsel teyit (kullanici) + prod Upgrade (onay bekler)
