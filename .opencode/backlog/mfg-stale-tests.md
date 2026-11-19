---
id: mfg-stale-tests
title: Manufacturing 5 eski testi (rezervasyon akisi sonrasi)
kind: implementation
status: queued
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
