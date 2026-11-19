# Plan: tamir isi otomatik kaynak konum (auto-source)

## Amac
Tuketim satirindaki kaynak konum secimini kaldir; kaynagi bos satir
bitirme aninda NCR deposunun Stok konumu + alt konumlarindaki serbest
stoktan otomatik dussun. Lot secimi elle kalir (o lot'un bulundugu
yerlerden duser, birden cok konuma bolunebilir). Kaynagi dolu eski
satirlar eski davranisla calismaya devam eder.

## Kapsam (matiamobility_qc 19.0.1.3.150 -> 1.3.151)
- `models/ncr_rework.py`: `free_lot_ids(root=...)`, YENI
  `auto_source_location_ids` + `plan_auto_consumption`;
  `_check_complete` (kaynak sarti kalkti), `_check_consumption_stock`
  (kaynak yoksa toplam kontrol), `_execute` (kaynak yoksa cok satirli
  tek hamle).
- `wizards/ncr_rework_consume_wizard.py` + views: `source_location_id`
  required -> opsiyonel ("bos = otomatik").
- `views/ncr_rework_views.xml`: kaynak sutunu kalir (tarihce), help
  guncellemesi.
- `i18n/tr.po`: degisen help'ler EN+TR, yeni msgid YOK (stok-mesaji
  mevcut `Only ... available ...` msgid'i `#: occurrence` ile yeniden
  kullanildi).
- `tests/test_ncr_lifecycle.py`: otomatik bolunme + explicit kaynak
  korunumu testi.
- Schema degisikligi YOK (stored alan eklenmedi/kaldirilmadi) -> bump
  sadece staging otomatik `-u` tetiklemek icin.

## fields_get dogrulamasi (odoo_19 MCP, prod salt-okunur, 2026-11-19)
- `stock.warehouse`: `lot_stock_id` m2o stock.location (required) VAR.
- `stock.location`: `usage` (internal secenegi VAR), `location_id`
  parent VAR, `company_id` opsiyonel VAR -> `child_of` + internal +
  company filtresi gecerli.
- `matiamobility.ncr.warehouse_id`: required m2o stock.warehouse VAR
  (kod, ncr.py:99).

## Kabul kriteri
- Kaynagi bos satirda Bitir: Stok+altlarindan tek/cok konumlu hamle,
  lot'lu urunde lot korunur; toplam yetmezse toplam gosteren UserError.
- Kaynagi dolu satir: eski tek-konumlu akis aynen.
- `lint_i18n --strict` 0/0, `check_manifest_bump` temiz,
  py_compile + XML parse temiz.
