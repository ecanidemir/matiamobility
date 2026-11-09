# Fason Resupply Eksik Takip — Tasarım (purchase)

Tarih: 2026-11-09 | Kapsam: kalıcı sistem | Durum: tasarım onaylı, implementasyon bekliyor

## 1. Problem (PO/26-00082 örneği)
- PO onaylanınca Odoo otomatik RES açıyor (`WHTR/Stock → Subcontracting`, BOM `type=subcontract`).
- 28 `done` → 43 ile iade `done` olunca ihtiyaç havada kalıyor. Odoo otomatik yeni giden açmıyor.
- Manuel RES riskli: unutulan/kaybolan ürün olur.

## 2. Mimari
- `matiamobility_inventory` (eski `matiamobility_stock`, rename subagent'te): negatif blok + envanter kuralları. `depends: stock`.
- `matiamobility_purchase` (yeni, `depends: purchase, stock, mrp`): bu tasarım burada yaşar. PO sekreteri.
- `matiamobility_qc` kurulu olduğu için rename yok. Kural: kurulu modül ismi değişmez.
- Infra-as-code: tüm ayar `noupdate="0"`, deploy `git push → panel Update now → Upgrade`.

## 3. Veri modeli
- `purchase.order` computed (stored=False):
  - `x_sub_req`: satır `product_qty × bom.line.product_qty` (sadece `type=subcontract` BOM).
  - `x_sub_sent_net`: bu PO origin'li RES `done` (Stock→Subcontracting) − iade `done` (Subcontracting→Stock). Yön tayini `picking_type.code` + `location usage` ile, `return_id`/`origin_returned_move_id` zinciri korunur.
  - `x_sub_missing`: req − net − bekleyen (`draft/confirmed/assigned` RES).
- Hesap `stock.move` üzerinden, `child_of` stok, UoM dönüşümlü. Tüm alan adları `fields_get` ile doğrulanacak (HOT: odoo19-xml-ezber).

## 4. Akış (hibrit — onaylı)
- PO formunda eksik listesi + `Eksikleri Gönder` butonu. Eksik sıfırsa buton gizli.
- Buton: aynı PO'ya ait aynı tip/kaynak/hedef `Taslak` RES varsa eksikleri üstüne ekler; yoksa (sadece `Hazır` varsa veya hiç yoksa) yeni taslak RES açar. Origin PO'ya bağlanır, chatter'a iade zinciri notu düşer.
- PO 82'de bugün: 42 `Hazır` olduğu için yeni taslak (iade edilen 5 kalem), 42'ye dokunulmaz.
- Manuel RES satırı ilk fazda uyarı verir (engel yok).

## 5. Hata/kenar durumlar
- BOM yoksa satır eksik hesaba girmez, raporda "BOM'suz" işaretlenir.
- UoM farklıysa `_compute_quantity` HALF-UP.
- Eşzamanlılık: `Hazır` fişlere dokunulmaz, rezerv bozulmaz.
- Negatif blok (`inventory`) aynen çalışır.

## 6. Doğrulama
1. `py_compile` + manifest import.
2. `odoo-reviewer` denetimi (kritik yok hedefi).
3. Staging: Update now → Upgrade → PO 82'de eksik rozeti + buton → taslak RES → Validate → net sıfırlanır. Prod kurulum ayrı onaylı.

## 7. Açıklar
- Manuel RES'e sert yasak (ValidationError) faz-2'de değerlendirilecek.
- Fason sayacı/putaway ile etkileşim yok.
