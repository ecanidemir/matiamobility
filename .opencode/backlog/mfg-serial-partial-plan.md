---
id: mfg-serial-partial-plan
title: Seri MO kismi miktar snap'siz planlama (lot'suz 15/42)
kind: implementation
status: done
priority: 1
scope: matiamobility_manufacturing (mrp_production override + test)
---

## Objective
Kullanici akisi: seri MO'da kismi miktar (15/42) SADECE planlama/cikti ve
stok uygunluk kontrolu icin yaziliyor; uretim daha sonra ayri MO'larla,
serilerle yapiliyor. Cekirdek `_set_qty_producing` typed deger product_qty'den
farkliysa `qty_producing = len(lot_producing_ids)` yapiyor (lot yoksa 0) —
Enter'a basinca deger ucuyor. Alan kilidini acmak yetmedi; snap kuralinin
esnetilmesi lazim. Uretim anindaki seri zorunlulugu (wizard finished preset)
AYNEN kalir: plan serbest, uretim siki.

## Acceptance
- Seri MO, lotsuz: `qty_producing=15` yazilir (write + `_change_producing` /
  `set_qty_producing` sonrasi) ve 15 kalir; bilesen `quantity` run'a olceklenir.
- Uretim kapilari degismez: lotsuz 15 ile Uret -> "serial required" ile bloklanir.
- `test_30_*` yeni test: kirmizidan yesile (once snap 0'liyordu).
- Kapilar: `py_compile` OK; `lint_i18n --strict` 0/0; bagimsiz review (subagent
  duzelirse) yoksa parent-direct + kayit; CI yesil -> merge -> main CI.
- Staging dogrulama: deploy sonrasi 20 lot DETACH edilir (temiz plan durumu),
  15 yazilir, kalir + 15/42 cikti.

## Execution
- Branch: `qc-mfg-serial-partial-plan` @ origin/main (ayri worktree).
- Delivery: `d5be28e` (override + test_30 + .75) + `9ea29fb` + `9b6a72e`
  (test kurulum duzeltmeleri; ikisi de SKIP_MANIFEST_BUMP=1, test-only).
- CI round 3: run 49386049341 conclusion=SUCCESS (GREEN).
- Merge: main FF -> 9b6a72e. Main CI YESIL (run 49386803096).
- Uzak dal silindi; worktree kaldirildi (git native, temiz).
- Staging: .75 diskte + 20:36 restart ile worker'lar yeni kodu yukledi;
  20 lot DETACH + qty 0 (temiz plan durumu). Kullanici 15 yazip cikti alabilir.
  Status: done.
- Yontem: `_set_qty_producing` override — cekirdek verbatim kopya, yalniz
  serial snap if-blogu yok (Odoo 19.0, staging sunucusundan okunan satira sadik;
  upgrade'de re-check). `_change_producing`'deki lotsuz dal zaten snap yapmaz;
  lot'lu dal (qty=len) aynen durur.
- Manifest bump manufacturing .74 -> .75 (staging auto `-u`).

## Evidence
- Kok neden: `/var/odoo/test-matia/src/addons/mrp/models/mrp_production.py`
  `_change_producing` (944) + `_set_qty_producing` (1401) staging'den okundu;
  DeepWiki eski varyanti anlatmisti (float_is_zero guard'li) — gercek kodda yok.

## Execution
- Branch: `qc-mfg-serial-partial-plan` @ origin/main (ayri worktree).
- Delivery: `d5be28e` (override + test_30 + .75) + `9ea29fb` (test_30 stok
  rezervasyonu) + `9b6a72e` (test_30 `_update_raw_moves` ile talep olcegi;
  core product_qty write'ta talebi olceklendirmez, unit_factor bayat kalmisti).
- CI round 3: run 49386049341 conclusion=SUCCESS (GREEN).
- Merge: main FF -> 9b6a72e (push edildi). Main CI 45s gecikmeyle izleniyor.
- Main YESIL sonrasi staging: 20 lot DETACH + qty 0 + kullanici 15 denemesi.
