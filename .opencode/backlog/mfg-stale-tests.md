---
id: mfg-stale-tests
title: Manufacturing 5 eski testi (rezervasyon akisi sonrasi)
kind: implementation
status: done
---

## Objective

`matiamobility_manufacturing/tests/test_produce_wizard.py` icindeki 5 test,
rezervasyon-once akis ve Odoo 19 API degisikliklerinden sonra dusuyor. Su an
`@unittest.skip` ile isaretli; CI kapisi bu dosyada yalniz yeni testleri kosuyor.

Etkilenen testler:

- `test_09_name_create_blocked` - `stock.lot.name_create` artik `product_id`
  istiyor; test eski "isim reddedilir" beklentisine dayaniyor.
- `test_10_clear_deletes_only_generated` - "You cannot set more than 1 lot":
  lot secimi tekillestirildi.
- `test_13_inline_lot_pick` / `test_14_inline_serial_pick` /
  `test_15_picked_lot_shortage` - "Enter the total time (min, above one minute)":
  is emri suresi fixture'da dolu degil.

## Accept

- Uc test de yesil; `@unittest.skip` kaldirilir.
- Sure/lot fixture'lari ortak bir helper'a tasinir (tekrar yok).
- `--test-tags` icinde manufacturing kalir; skip sayisi 5 -> 0.

## Sonuc (2026-12-14, orchestrator) - DONE
- Kok nedenler (Odoo 19): (09) `stock.lot.name_create` urun gerektirir - `default_product_id` context'siz cagri duser; MO-form disinda format kapisi zaten susar. (10) lot-takip edilen MO'da `lot_producing_ids` >1 cekirdek `_check_lot_producing_ids` ile yasak ("You cannot set more than 1 lot") - eski lot + uretilen lot ancak SERI takipte yan yana durabilir. (13/14/15) reserve-first akis + is emri olmayan sipariste wizard `manual_duration` (>1 dk) zorunlu.
- Duzeltme: 5 test guncellendi; ortak helper'lar `_make_tracked_mo`, `_produce_wizard`, `_close_backorder`; `import unittest` ve 5 skip kaldirildi.
- Commit `7f0c376` + review iyilestirmeleri `adb2805` (main'e push edildi).
- Review: code-reviewer oturumu `ses_d8e6f87dcffeCeOMwOTdIBa1yW`; iki tur, BLOKLAYICI YOK (4 oneri uygulandi).
- Staging (test-matia, adb2805 deploy): 5 test x 2 faz (at_install/post_install) = 10 kosu -> EXIT=0, FAIL/ERROR yok. Skip sayisi 5 -> 0; `@tagged("post_install","matiamobility_manufacturing")` aynen.

## Execution

- KAPANIS 2026-12-11: `7f0c376 test(mfg): revive the five stale produce wizard tests` main ve origin/main'de (2026-12-14 tarihli commit); dosyada `skip` kalmadi, 30 test tanimli. Bilet bayatti, gercek durumla eslendi.
