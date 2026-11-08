# Stok Negatif Blok — Plan (matiamobility_stock)

## Karar (2026-11-09, kullanıcı onaylı)
- Sert engel (ValidationError, bypass yok).
- Kapsam: kaynak lokasyonu `internal` olan TÜM çıkışlar (Delivery + Internal + MO tüketim + Scrap + NCR çıkışı). Girişler (Receipts) muaf.
- Yer: yeni `matiamobility_stock` modülü (`depends: stock,mrp`). `base` hafif kalır, `qc` karışmaz.
- Mesaj: ürün + konum + miktar açıkça yazılır.

## Neden stock.move._action_done?
- Canlı kaynakla doğrulandı (`stock_move.py:2264`, `stock_move_line.py:603`, `stock_scrap.py:152`, `mrp_production.py:1917`):
  - picking Validate → `stock.move._action_done`
  - MO `button_mark_done` → raw + finished `stock.move._action_done`
  - scrap `do_scrap` → `move.with_context(is_scrap=True)._action_done`
- Tek choke-point hepsini yakalar. SO onayı stok düşürmez (sadece delivery yaratır), kontrol Validate/MO'dadır — SO confirm engellenmez.
- Standart `_update_available_quantity` negatife izin verir (quant yoksa negatif quant yaratır), `_check_quantity` sadece seri-mükerrer kontrolüdür. Bu yüzden custom şart.

## Kural
- `is_inventory=True` movelar muaf (sayım düzeltmesi; counted >= 0 zaten).
- `is_storable=False` (consu/service/combo) muaf.
- Kaynak `usage != internal` muaf (tedarikçi/üretim/envanter-giriş).
- `quantity <= 0` movelar muaf (super bunları cancel/backorder'a atar).
- `picking_id` var + `picked=False` ise muaf (super de işlemez).
- Kalan movelar `(product, location)` bazında toplanır (aynı picking/MO'daki çoklu satır tek potada).
- `tracking != none` + move-line lot varsa lot kırılımlı kontrol: kullanılabilir = lot kuantı + lotsuz kuant (Odoo `_synchronize_quant` telafisini yansıtır).
- Elde = `stock.quant` `quantity` toplamı (`location child_of`, lot kırılımlı). Rezerve düşülmez — kural "eksiye düşme"dir, ATP değildir.
- `product.uom_id.compare(elde - talep, 0) < 0` ise ValidationError.
- UoM dönüşümü: `from_uom._compute_quantity(qty, product.uom_id, HALF-UP)`.

## Mesaj formatı
`{display_name} ürünü {complete_name} konumunda {shortage} {uom} eksiye düşüyor, bu yüzden izin verilmedi. (Elde: {onhand}, Talep: {demand})`
Çoklu ihlal alt alta listelenir.

## Dosyalar
- `matiamobility_stock/__manifest__.py` (19.0.1.0.0, AGPL-3, depends stock)
- `matiamobility_stock/__init__.py`, `models/__init__.py`, `models/stock_move.py`
- i18n yok (v1 Türkçe kaynak, export ile çeviri sonra).

## Verify
1. `py_compile` + manifest import.
2. odoo-reviewer denetimi.
3. Staging: panel Update now → Apps Update List → Install → 3 senaryo (teslim, MO, hurda) + sayımın geçmesi.
4. Prod kurulum ayrı onaylı.
