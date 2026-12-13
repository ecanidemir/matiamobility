# Plan: MO miktar artisinda olcek siniri (mfg-mo-scale-equality)

## Amac
Stoksuz DB'de MO miktari 2 -> 3 artirildiginda ham talep olcekte serbest kalsin;
olcek ustu (or. 7 birim) artis hala bloklansin. `test_27` skip'i kalksin.

## Kok neden (kod)
`stock_move._matia_demand_within_mo_scale` beklenen talebi
`mo.product_qty * move.unit_factor` ile hesapliyordu. `mrp`'de
`unit_factor = product_uom_qty / (mo.product_qty - qty_produced)` (stored,
product_uqty ve MO miktarina bagli) oldugu icin MO miktari yazildiktan sonra
bu carpim HER ZAMAN mevcut talebe esitlenir -> esitlik durumu (need == MO x
unit_factor) dahi bloklanir. Stoklu staging'de stok kapisi devreye girip
hata gorunmedigi icin fark edilmemis.

## Duzeltme
Beklenen talebi BOM oranindan hesapla:
`mo_qty(bom uom) * bom_line.product_qty / bom.product_qty` -> BOM satiri
biriminden urun birimine cevrilir. BOM/satir yoksa eski guvenli davranis
(blok). BOM'suz veya BOM satirsiz hareketlerde artis yine stok kapisina duser.

## fields_get dogrulamasi (staging, canli)
- `mrp.bom.line`: product_qty (float), product_uom_id (m2o, required), bom_id,
  product_id - VAR.
- `mrp.bom`: product_qty (float), product_uom_id (m2o, required),
  product_tmpl_id - VAR.
- `mrp.production`: product_qty (float), product_uom_id (m2o), bom_id,
  qty_produced (store=False) - VAR.

## Kapsam
- `matiamobility_manufacturing/models/stock_move.py` (tek metot).
- `matiamobility_manufacturing/tests/test_produce_wizard.py` (skip kaldir).
- Schema degisikligi YOK -> manifest bump YOK.

## Kabul
- Stoksuz DB'de 2 -> 3 artisi bloklanmaz; 7 (olcek ustu) bloklanir.
- `test_16` (stok 2, talep 3) hala bloklar; `test_27` CI'da yesil.

## Review bulgusu ve duzeltme (2026-12-14)
- Bloklayici: cekirdek `_get_moves_raw_values` factor'u YUVARLAMADAN hesaplar
  (`_compute_quantity(..., round=False) / bom.product_qty`), satiri BOM satiri
  biriminde `round(..., 'UP')` yapar (`mrp.bom.explode`). Ilk hal HALF-UP
  kullaniyordu -> kesirli oranda (BOM 10, satir 2, MO 6: UP(1.2)=2) cap 1'e
  dusup gercek ihtiyaci bloklayabiliyordu.
- Duzeltme: ayni cekirdek matematiği (round=False + UP); sifir kontrolu BOM
  satiri biriminde; BOM okumalari sudo; `bom_line.bom_id != mo.bom_id`
  (phantom/degismis BOM) durumunda stok kapisina geri don.
- Regresyon testi `test_29_mo_qty_increase_fractional_bom_ratio` eklendi
  (BOM 3, satir 1, MO 1 -> 4; `round(4/3)` UP serbest, HALF-UP bir adim dusuk;
  UP degerine yazim serbest, bir hassasiyet adimi ustu blok).
- Not: `uom.round`/`compare` "Product Unit" ondalik hassasiyetini kullanir
  (varsayilan 2), UoM kendi `rounding` alanini degil; test bu yuzden tekrar eden
  ondalik oran (4/3) secer.
