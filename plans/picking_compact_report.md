# Picking Operations kompakt rapor (IN/OUT/RES tek Depo, INT From+To)

- Amac: `stock.action_report_picking` (Picking Operations) ciktisini MO Compact yapisina cevirmek; az yer, barkodsuz, kisa lokasyon.
- Kapsam (SADECE `matiamobility_inventory`):
  1. `models/stock_picking.py`: YENI helper'lar (stored alan YOK, schema yok):
     - `_matia_compact_is_single_depot()` — IN/OUT/RES/MO tek sutun, INT cift sutun (`code` + `sequence_code` ile; RES/INT ayni `internal` kodunu paylasir).
     - `_matia_compact_short_location(loc)` — MO compact `_matia_strip_root` kopyasi (TR `WHTR/Stock` kokunu atar, digerleri depo kokunu atar; bagimsizlik icin kopya, manufacturing'e bagimlilik yok).
     - `_matia_compact_depot_for_move(move)` — tek-sutunda ic taraf: IN/MO -> dest, OUT/RES -> source, genel kural ic-kullanimli taraf.
     - `_matia_compact_has_serial()` — `move_line_ids.lot_id/lot_name` varsa Lot sutunu.
     - `_matia_compact_lot_for_move(move)` — satir lot ozeti (ad listesi).
     - `_matia_compact_qty_for_move(move)` + `_matia_compact_format_qty()` — done'da `quantity`, taslakta `product_uom_qty`; dile duyarli sade sayi.
     - `_matia_compact_sorted_moves()` — urun koduna gore sabit sira.
     - `_matia_compact_company_name()` — TR kisa ad.
  2. `reports/stock_picking_compact.xml` (YENI): `paperformat_picking_compact` + `stock.action_report_picking` override (`report_name` bizim sablon) + `internal_layout_picking_compact` (ince baslik + footer) + kompakt tablo (Urun/Miktar/Depo veya From-To/Lot-kosullu). Barkod HIC YOK (belge/urun/lot).
  3. `__manifest__.py`: reports dosyasi `data` + version `19.0.1.2.13 -> 2.14` (staging otomatik -u icin).
  4. `i18n/tr.po`: yeni EN kaynaklar + TR (Depot/Depo, From/To, Lot/Serial Number, Quantity, Product + yardimlar).
  5. `tests/test_picking_compact.py`: helper testleri (`new()` bazli, stok hareketi YOK).
- Kapsam-disi: Delivery Slip degismez; adres bloklari sade tutulur; paket/seri-barkod isleri yok.
- Kapi: py_compile + XML parse + `lint_i18n --strict` 0/0 + `check_manifest_bump` temiz.
- Kabul: IN/OUT/RES tek Depo (kisa), INT From+To (kisa), lotlu kayitta Lot sutunu var/lotsuzda yok, barkod yok, MO compact gorunumu.
