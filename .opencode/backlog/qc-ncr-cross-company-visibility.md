---
id: qc-ncr-cross-company-visibility
title: NCR + tamir kayitlari sirketler-arasi gorunur
kind: implementation
status: done
---

## Objective
TR sirketteyken US NCR + tamir isleri (ve tersi) gorunur olsun: sirket kural directionu kaldirilir, yazma kilitleri aynen kalir.

## Acceptance (kullanici karari 19.11)
- `rule_ncr_company` + `rule_ncr_line_company` KALDIRILIR (XML + migration unlink; noupdate=0 oldugu icin Upgrade'de geri gelmez).
- Tamir isleri + satirlari: kural ZATEN YOK (teyit) — degisiklik yok, gorunurluk aynen global.
- QC check kurali AYNEN kalir (kapsam disi; istenirse ayri is).
- Yazma guvencesi degismez: faz kilitleri + manager guard'lar + sirket-bazli stok hareketleri (hareket HER ZAMAN kaydin kendi sirketinden) aynen.
- Gorunurluk matrisi: TR-kapsam US NCR/satir/is gorur + acar; US-kapsam tersi; kayit numaralari/siralari karismaz.
- Bilincli residual: vendor/partner satirlari ortak-kart kurallarina tabi olabilir (kismi gizlilik); check-bagi gorunmeyebilir (check kurali duruyor).
- Kapilar: lint strict 0/0 + py_compile + XML parse; review BLOKLAYICI YOK; push/staging -u otomatik modda.
- Commit SADECE bu isin dosyalari. Version 19.0.1.3.143.

## Execution
- base: (baslarken guncel main = 5a815bc)
- worker: (baslatiliyor)
- reviewer: (sonuc gelince)
