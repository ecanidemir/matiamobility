---
id: qc-ncr-reqcat-offdrawing
title: Off-Drawing kategorisini kaldır (arşivle)
kind: implementation
status: done
---

## Execution
- worker: general (Off-Drawing kategorisini arşivleme)
- sessionID: ses_df60c6dd2ffe6gG4eltz39PREc
- base SHA: 24ee574
- delivery commits: d4c7494 + 01c2085 (M2M active_test okuma deseni)
- reviewer: odoo-reviewer, sessionID ses_df60ad1d2ffeMCA2Sly5gkqO64 — BLOKLAYICI YOK (gerçek kayıt assertion'ı staging psql'e bırakıldı)
- davranış notu: arşivli etiket DB bağını korur ama form/rapor okumasında active_test ile filtrelenir (standart arşiv semantiği)
- CI: 45253199196 KIRMIZI (test) -> 45254345930 YEŞİL -> main fast-forward 24ee574..01c2085, push edildi; dal silindi
- next: staging otomatik -u sonrası kullanıcı teyidi; sonra prod Apps Upgrade (ayrı onaylı). Kod: DONE.

## Objective
Nonconformity Categories listesinden `Off-Drawing` seçeneği kalkıyor. Modelin kendi kuralı (`active` bayrağı: pasif etiket eski NCR'larda durur, yenilerde seçilemez) kullanılıyor — kayıt silinmiyor, arşivleniyor.

## Scope
- `matiamobility_qc/data/ncr_requirement_categories.xml` (`reqcat_off_drawing` kaydına `active=False`)
- Dosyanın `noupdate` durumu kontrol edilecek (upgrade'te uygulanmazsa migration ile `active=False` yazılır)
- `matiamobility_qc/models/ncr.py` `requirement_category_ids` domain'inde `active` filtresi yoksa eklenir (yeni seçimde pasif görünmez)
- `i18n/tr.po` (kayıt durduğu için çeviri durur; lint 0/0 korunur), `__manifest__.py` (data değişikliği için bump)

## Acceptance
- Yeni NCR'da kategori seçiminde Off-Drawing YOK (TR/EN).
- Off-Drawing'li eski NCR'lar aynen açılır, etiket görünür, kapanış etkilenmez.
- `lint_i18n --strict` 0/0, XML parse OK, `check_manifest_bump` temiz.
- Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.

## Dependencies
- qc-ncr-segregate-hide SONRASI kosar (SIRALI, paralel YOK). Kucuk is; onceki dallarin uzerine rebase.
