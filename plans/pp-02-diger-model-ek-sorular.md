# Diğer modele ek sorular — gri alanlar + birim disiplini (KISA cevap istenir)

Kısa cevap istiyorum: her maddeye ONAY / DÜZELT + en fazla 1 cümle gerekçe. Uzun açıklama yazma.

Bağlam (önceki turdan): Odoo 19 CE, TR, `anglo=false`, `periodic`, AVCO; PO'da "Fiyatı İşle" butonu; havuz = d × net alınan; receipt LC'ye tam havuz, MO LC'leriyle tüketilen pay; cap A>B>C; recompute-and-topup.

1. LC dağıtımında kuruş yuvarlama farkı nasıl kapatılmalı: her MO'ya tam `d×tüketim` işlensin isteniyorsa LC başına tek MO + tek cost line mı açılmalı, split'e mi güvenilmeli? (Önerimiz: LC başına tek hedef + kuruş farkı en büyük paya.)
2. 19.0'da receipt-LC oran davranışını hesaplayan metot ve `remaining_qty`/`remaining_value` alan adları kesin nedir?
3. `periodic` + `anglo=false`'da LC validate anında `avg_cost`/`total_value` güncellenir, yevmiye kapanışa kalır — doğru mu?
4. Negatif LC (ters kayıt): cost line'da negatif `price_unit` validate'ten geçer mi, engel var mı?
5. Fason MO bayrağı 19.0'da `mrp.production` üzerinde tam alan adı ne? By-product `cost_share` hangi modelde/alandadır?
6. `account.move.line` downpayment bayrağı 19.0'da `is_downpayment` mi? Miktarsız fiyat-farkı satırını paydadan dışlamak doğru mu?
7. UoM: tüm miktar matematiği stok UoM'ünde (`product.uom_id`); çevrim `_compute_quantity` (HALF-UP) + fiyat `_compute_price`. Örnek: 3000mm alım, 100mm tüketim → havuz ve paylar mm bazında. Eksik nokta var mı (yuvarlama, kategori-içi farklı UoM, Ton→Kg fatura)?
