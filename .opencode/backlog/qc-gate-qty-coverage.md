---
issue: 6
id: qc-gate-qty-coverage
title: QC kapisina miktar kapsama (check adedi vs belge adedi)
kind: implementation
status: done
---

## Objective
Zorunlu-QC kapisi birim/lot varliginin otesinde miktar da karsilastirsin (orn. 6 adetlik pass kontrol 10 adetlik fisi GECIRMESIN) — yanlis-blok riski tasiyorsa tasarim urun karariyla netlesir.

## Acceptance (kullanici kilitli 19.11)
- Kural: belge satiri, ayni urun(+lot) icin bitmis Gecti kontrollerin TOPLAM adedini gecemez. Ornek: 6 adetlik pass kontrol -> en fazla 6 adet giris; 10 adetlik fis bloklanir ("6 kontrol edildi, 4 bekliyor" mesajiyla).
- Parcali mal kabul dogal calisir: 6 girilir (kismi validate) -> backorder 4 -> 4'luk yeni kontrol -> 4 girilir. Backorder mekanizmasiyla uyumlu, ozel kod YOK.
- Sartli Gecti eslemesi aynen (kapali taviz NCR'si); mudur muafiyeti aynen + iz.
- Bilincli residual (v1): ayni kontrole karsi birden cok fis ayni adedi tekrar kullanabilir (tuketim takibi YOK); istenirse takip isi acilir.
- Kapilar: lint strict 0/0 + py_compile; review BLOKLAYICI YOK; push/staging -u otomatik modda.
- Commit SADECE bu isin dosyalari.

## Execution
- base: 0bb21af (staging 1.3.138)
- OTOMATIK MOD (19.11): review BLOKLAYICI YOK + MO-uretilen duzeltmesi (eb2ea26) + push + staging
- 19.11 STAGING GECER (1.3.140/141, otomatik mod): push 0bb21af..eb2ea26; -u (1.3.141 paketinde) exit 0; servis active
- CANLI MATRIS GECER (rollback'li sentetik zincir, iz YOK): reporter 10v6 BLOK ("only 6 of 10 Units inspected (4 Units still waiting)"); manager ayni hadisede bypass+not ile GECER
- KALAN: plan-importlu gercek UAT + prod Upgrade (onay bekler)
- DOGRULAMA (2026-12-11, orchestrator): eb2ea26 origin/main'de (merge-base teyitli); staging 1.3.252'de CANLI. Kullanici karari (2026-12-11): miktar kapsama EVET. Issue kapatildi; kalan = gercek UAT + prod Upgrade (ayri onay).

## Execution
- base: (baslarken guncel main)
- worker: (sira gelince)
- reviewer: (sonuc gelince)
