---
issue: 10
id: qc-ncr-defect-text
title: defect_description Html -> Text donusumu
kind: implementation
status: done
---

## Objective
Kullanici karari: A — `defect_description` Html'den Text'e cevrilecek (formdaki tek Html alan; 10+ kardes not alani Text).

## Accept
- Model 1 satir: `fields.Html(sanitize=True)` -> `fields.Text`.
- Submit gate `_is_empty_html` + JS `isHtmlBlank` sadelesmesi ( `not value.strip()`).
- Split gate deliği otomatik kapanir (`_check_split_ready` artik duz kontrol yeterli).
- Rapor satir-sonu: `white-space: pre-line` (baski teyidi kullanicida).
- Yol gosterici placeholder (diger alanlarla ayni dil): kisa sablon, EN kaynak + TR karsilik (orne interesa: Ne/nerede/ne zaman/nasil bulundu). View + tr.po.
- Veri temizligi: ~203 eski kayitta `<br/>` -> `\n` idempotent, once report-only prova.
- PG kolon tipi esitligi (`text`->`text`) implementasyonda staging'de teyit SART.
- `tr.po` degismemeli (msgid/help ayni; YENI placeholder EN+TR eklenir).

## Execution
- on-kosul: karisik-dil duzeltmesi (1.3.71) bitince ayni dosyalarda; Text donusumu + "Oneri Turu zorunlu" TEK commit 1.3.72.
- DONE 15.11: commit e2c7fc1 (review BLOKLAYICI YOK) + push ac84968..e2c7fc1 (lint qc 0/0, py OK, XML 23/23, node OK; full-repo 5 uyari intercompany'ye ait, bu ise degil).
- next: staging panel Update now + `-u matiamobility_qc` + restart + TR/EN baski teyidi (kullanicida); sonra done.

- KAPANIS 2026-12-11: kod stagingde canli teyitli, ekran teyidi kullanici feragatiyle atlandi.
