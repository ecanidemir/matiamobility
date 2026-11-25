# Diğer modele teyit sorusu — satınalma fiyat farkı cascade (Odoo 19 CE, TR şirketi)

Bağlam: Odoo 19 Community; TR şirketi TRY, `anglo_saxon_accounting=false`, envanter `periodic`; ilgili kategoriler `average` + `periodic`; `stock_landed_costs` + `mrp_landed_costs` kurulu. Ham maddelerde lot takibi yok (canlı örneklemede `tracking=none` doğrulandı). Yalnız TR şirketi kapsamda.

Sorun: PO tahmini fiyatla onaylanıp mal kabul yapılıyor; bileşen (A) MO'da tüketilip ürün (B) üretiliyor, B de başka MO'da tüketilip üst ürün (C) oluyor; sonra fatura gerçek fiyatla geliyor. Fiyat gelmeden mal kabul bekleyince RES/SBC fason ve iç MO zinciri duruyor.

Tasarım (teyidine sunuyorum):
1. PO'da "Fiyatı İşle" manuel butonu (yalnız TR, company guard). d = gerçek birim (vergi hariç, iskonto dahil, stok UoM'ünden; fatura kuru ile şirket parasına) − tahmini birim (kabul kuru). Havuz = d × net alınan (iadeler düşülmüş; kısmi faturada yalnız faturalı miktar).
2. Elde kalan A → receipt-hedefli landed cost (`by_quantity`). Tüketilen A → MO-hedefli landed cost'lar (tüketim oranında; eski stok varsa FIFO yürüyüş, eski önce düşer). B birim ekstra = pay / üretilen. C seviyesi: tüketilen B'nin taşıdığı ekstra (B fungible → ağırlıklı ortalama) C'ye MO-hedefli LC ile taşınır; cap A>B>C (D kapsam dışı).
3. Yalnız done tüketimler işlenir; açık MO'lar kapanışta güncel değeri otomatik alır (tüketim produce/kapanışta değerlenir). Hesap recompute-and-topup: her çalışta T0'dan yeniden hesap, kayıtlı (PO→LC) belgelerde uygulanmışı düş, farkı yaz (pozitif/negatif ters). Buton-sonrası iade → otomatik ters kayıt (negatif LC). Kapalı dönem validate engeli. Çift taslak kilidi (registry).
4. FX: ödeme kuru oynaklığı finansal kur farkı (maliyete girmez). Hurda payı fire giderine. Kredi notu (`in_refund`) negatif delta. Satılmış/tüketilmiş pay COGS/gidere gider (19.0'da LC yalnız elde kalana işler — bunu doğrula).
5. Doğrulanan alanlar (canlı `fields_get`, prod): `stock.landed.cost(target_model ∈ picking/manufacturing, picking_ids, mrp_production_ids, vendor_bill_id, date, currency_id, account_journal_id, amount_total, state ∈ draft/done/cancel)`; satır `price_unit/split_method/account_id`; düzeltme satırı `move_id/product_id/quantity/former_cost/additional_landed_cost/final_cost`; `stock.move.value`; `product.product.avg_cost/total_value`; `account.move.purchase_id` + satırda `purchase_line_id`; `stock.picking.date_done` + `return_ids`; `stock.move.origin_returned_move_id`; `res.currency.rate(name, rate)`. `stock.move.unit_cost` 19.0'da YOK.

Senden istediklerim:
a) Yukarıdaki muhasebe akışı (`anglo=false` + `periodic` altında) doğru mu? Kapanış girişine (`action_close_stock_valuation`) etkisi ne olur?
b) Eksik veya yanlış senaryo var mı? (iade öncesi/sonrası, kısmi fatura/avans, çoklu receipt FIFO, fason tüketim olayının SBC bitimi olması, by-product, NCR konumu, sayım farkı, UoM çevrimi, vergi tabanı, kredi notu, kapalı dönem)
c) Standart Odoo içinde daha doğru veya daha basit alternatif var mı?
d) Her madde için net hüküm ver: onaylıyorum / şu şartla onaylıyorum / reddediyorum + gerekçe. Belirsizlik bırakma.
