---
id: qc-form-create-close
title: Manuel-kapali formlarda Yeni butonu da gizle (rework + check)
kind: implementation
status: done
---

## Objective
Manuel olusturmasi kapali kayitlarin FORM gorunumundeki Yeni butonu da gorunmesin (liste `create="0"` yetmiyor; server guard zaten blokluyordu, bu UX deligi).

## Acceptance (kullanici bulgusu 19.11: tamir formu sol-ustte + Yeni)
- Kok neden (cekirdek-kanitli, staging 19.0): `getActiveActions(rootNode)` form kokunden `create` okur; `<list create="0">` formu etkilemez.
- Duzeltme: `ncr_rework_views.xml` Tamir Isi formuna + `qc_views.xml` Kontrol Kaydi formuna `create="0"` (teklif/plana DOKUNULMAZ — plan yazarligi serbest).
- Server guard'lar aynen (backstop). Cift-dil: yeni metin YOK.
- Kapilar: lint strict 0/0 + XML parse; review BLOKLAYICI YOK; push/staging -u otomatik modda; TR/EN formda Yeni'nin YOKLUGU teyidi.
- Commit SADECE bu isin dosyalari. Version 19.0.1.3.144.

## Execution
- base: (baslarken guncel main = 935ccf4)
- worker: (baslatiliyor)
- reviewer: (sonuc gelince)
