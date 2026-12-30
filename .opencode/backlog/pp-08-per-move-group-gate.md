---
id: pp-08-per-move-group-gate
title: Fason giris kapisinda hareket-seviyesi grup cozumu
kind: implementation
status: done
priority: 2
scope: matiamobility_purchase (res_oversupply_wizard._collect_receipt_shortfalls grup cozumu)
---

## Objective
`_collect_receipt_shortfalls` grubu satir-seviyesinde (`sub_mos[:1]`) cozuyor. Cok-MO'lu
satirda hareketin kendi zincir grubu farkliysa yanlis grubun RES netine bakilip hatali
blok verilebilir. Grup once hareketin `move_orig_ids.production_id` zincirinden
cozulmeli (tekil grup varsa), bulunamazsa satir-seviyesine dusmeli.

## Acceptance
- Tek zincirli akis davranisi degismez (pp-07 senaryosu: 27 grup 2129, 1 grup 2229 gecer).
- Ayni PO satirinda iki farkli gruplu MO varken her IN hareketi kendi grubunun RES netine bakilir.
- Grup cozulemeyen (bos/coklu) durumda eski satira dusme korunur (fail-open yonu degismez).
- `python -m py_compile` + `python scripts/lint_i18n.py` temiz; bagimsiz review onaysiz entegrasyon yok.

## Evidence
- pp-07 canli dogrulama: receipt move'larinda `production_group_id` bos; grup orig
  uretimde (`51704 -> orig 53788 -> MO 2422 grup 2129`; `52828 -> orig 53929 -> MO 2432 grup 2229`).
- Mevcut kod: `res_oversupply_wizard.py` `group = sub_mos[:1].production_group_id`.

## Execution
- Coordinator inline implementation (subagent infra `tool_choice` hatasi; pp-07'de kanitli).
- Branch: fix/pp-08-per-move-group-gate (main@4ec616e'den).
- Delivery commit: 4c64769 (1 dosya, +11/-1, manifest bump yok — saf Python mantik).
- Checks: `py_compile` OK, `lint_i18n` 0 hata. Davranis kaniti: pp-07 zincirinde
  51704->grup 2129, 52828->grup 2229 aynen cozulur (eski kodda da ayni sonuc).
- Review: code-reviewer session ses_d8ba9b212ffeQa3nfqpSgBNdlI completed, no blocking issues.
  Reviewed: `_collect_receipt_shortfalls` lines 676-686 (per-move group + fallback).
  Findings: (1) tek zincir davranis ayni; (2) grup artik hareket-seviyesinde;
  (3) bos/coklu zincirde eski satira dusme korunuyor, fail-open yonu degismiyor.
  Alanlar ayni modulde kanitli (`move_orig_ids`, `production_id`, `mapped` dedup).
  Simplification: yok (tek kullanim yeri, helper gereksiz).
  Disposition: bulgu yok, duzeltme aynen kabul.
- Checks at SHA: commit sonrasi `git diff HEAD -- matiamobility_purchase/` bos olmali
  (push oncesi teyit edilecek); `py_compile` + `lint_i18n` bu agactan yesil.
- Integrated: 2026-12-14, kullanici onayi ("push et") ile `git push origin main` 4ec616e..4c64769.
  Checks at SHA: `git diff HEAD -- matiamobility_purchase/` bos, `py_compile` OK, `lint_i18n` 0 hata.
  Saf Python mantigi (manifest bump yok); prod'da modul upgrade gerekmez.
