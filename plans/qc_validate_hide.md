# Validate butonu QC bitmeden gizlensin

- Amac: planli mal kabulde Validate butonu, QC bitmeden (raportor icin)
  hic gorunmesin; onaylanan miktar kadar validate zaten gate'de kapali
  (`short` blogu), ikinci kisim icin kod YOK - sadece gorunurluk isi.
- Kapsam (`matiamobility_qc` 19.0.1.3.223 -> 3.224):
  1. `models/stock_picking.py`: YENI `x_qc_validate_blocked`
     (store=False, depends state + move qty/state/product): blocker var
     VE cagiran manager/admin degilse True. Server gate
     (`button_validate`/`_action_done`) aynen - zorlayici yedek;
     bu alan yalniz gorunumu kapatir (RPC/barcode/wizard aynen gate'de).
  2. `views/picking_views.xml`: iki cekirdek Validate butonuna
     `or x_qc_validate_blocked` eklendi (canli arch: `stock.picking.form`
     id 730; immediate `state in ('draft','confirmed','done','cancel')`,
     normal `state in ('waiting','assigned','done','cancel')` - ikisi de
     aynen korunup eklendi) + gorunmez tasiyici alan.
  3. `i18n/tr.po`: yeni alan + yardim icin EN+TR kayit.
  4. Test: `TestQcValidateHidden` (raportor bloklu, manager acik,
     plansiz acik).
- Bilinen sinir (acikca): alan store degil; kontrol baska sekmede
  biterse bu form reload isteyebilir (yardim metninde yazar). Manager
  bypass aynen (butonu gorur, chatter notu duser). MO kapatma butonu
  kapsam disi (ayri bilet olabilir).
- Kapi: py_compile + XML + `lint_i18n --strict` 0/0 + `check_manifest_bump`
  temiz (view degisti -> bump SART, staging otomatik `-u` icin). CI'da
  kosacak. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Kabul: raportor planli firste Validate'i hic gormez; kontrol bitince
  (reload) gorur; manager hep gorur; plansiz fis aynen.
