# Intercompany Transfer (US <-> TR) — tasarim

## Hedef

TR ve US sirketleri arasinda faturali ticari transfer: PO -> SO -> OUT (satici)
/ IN (alici) -> fatura/bill. Fiyatlar belgede serbest girilir. OUT'taki
lot/seri adlari IN'e aynen dolar. Gumruk adimi yok.

## Kilitli kararlar (2026-11-10, kullanici)

- SO onayi ELLE: satici sirket onaylar (`sale_auto_validation=False`).
- Karsi IN ELLE karsilanir: alici urun gelince validate eder; modul receipt'i
  ASLA validate etmez.
- Fiyat serbest giris; marj kurali yok.

## Mimari

- **OCA taban** (git-attach, pin `docs/thirdparty.md`): `OCA/multi-company@19.0`
  icinden `purchase_sale_inter_company` (19.0.1.0.1) +
  `account_invoice_inter_company` (19.0.1.0.6). PO onayi -> karsi SO,
  fatura -> karsi bill.
- **`matiamobility_intercompany`** (bu modul): OCA 19.0'da stok glue'si
  olmadigi icin (`purchase_sale_stock_inter_company` 18.0'da kaldi) yalniz iki
  davranis port edilir: (a) sevk edilen miktarlar receipt move line'larina
  yazilir, (b) lot/seri adi karsida aynen kullanilir.

## 19.0 canli dogrulamalar (staging fields_get + cekirdek kaynak)

- `res.partner.ref_company_ids` VAR (OCA `button_approve` bu yola dayanir).
- `stock.move.line.picked` VAR (compute stored, readonly=False).
- `stock.move._prepare_move_line_vals(quantity=None, reserved_quant=None)` VAR;
  `quantity=0` falsy oldugu icin anahtar eklenmez -> miktar ile create edilir.
- `stock.picking._action_done(self)` argumansiz; backorder `cancel_backorder`
  CONTEXT anahtari. `stock.move._action_done(cancel_backorder=False)` kwarg.
- `product.template.company_id` tek M2o (`company_ids` YOK); bos = paylasimli.
- `purchase.order.note` (html); `notes` alani YOK.
- `sale_order_line._get_location_final()` cekirdekte var ve docstring'i
  "Can be overriden for inter-company transactions" diyor.
- Odoo 19 intercompany transit lokasyonu native (`stock_location_inter_company`).

## Modul kapsami

- `stock.picking.intercompany_picking_id` (M2o self, `check_company` YOK —
  karsi transfer her zaman diger sirkete aittir).
- `res.company.intercompany_sync_notify_user_id` (aktivite hedefi).
- `purchase.order._get_intercompany_open_receipt()`: acik, iade olmayan,
  `incoming` receipt; eslesmemis olan tercih edilir.
- OUT `_action_done` sonrasi: her move icin receipt move'u bulunur, lot'a gore
  eslesen bos satir yeniden kullanilir, yoksa satir yaratilir; `quantity` +
  `picked` yazilir, lot paylasilir (`company_id=False`).
- Hata yolu: savepoint + aktivite (teslimat ASLA rollback olmaz).
- `sale_order_line._get_location_final`: musteri baska sirketse satis
  sirketinin musteri lokasyonu kullanilir.

## Kapsam disi

Gumruk adimi, marj/transfer fiyat kurali, receipt otomasyonu (auto-validate),
iade akisi, paket senkronu, multi-step/backorder otomasyonu.

## Test matrisi (staging, hepsi rollback'li)

1. TR->US seri urun: OUT lotlari IN'de ayni adla, miktar dolu, IN acik kalir.
2. US->TR lotsuz urun: miktar dolu, lot yok.
3. Kismi sevkiyat + backorder: iki satir (5+5), ayni lot ezilmez.
4. Fiyat: PO/SO serbest fiyat korunur.
5. Fatura -> karsi bill (OCA `account_invoice_inter_company`).
6. Hata yolu: acik receipt yoksa aktivite duser, OUT `done` kalir.
7. Iade picking'i varken dogru receipt secilir.
8. Transit lokasyonlu sevkiyat da senkronlanir.

## Riskler

- `stock.lot.company_id=False` geri alinamaz master-data mutasyonu; alici
  sirkette ayni adli lot varsa `_check_unique_lot` hata verir -> savepoint
  yakalar, aktivite duser.
- OCA `sale.order.action_confirm` SO fiyatini PO satirina geri yazar
  (`_intercompany_update_purchase_line_price`); belgeler esit kalir.
- Alan/method adlari OCA 18.0 stok glue'siyle ayni: OCA 19.0'a migrate ederse
  cakisma olur (`auto_install`), o zaman bu modul kaldirilir.
