# Diğer modele sorular 9. tur — pp-01 sonrası kalan gri alanlar (KISA cevap istenir)

Kısa cevap istiyorum: her maddeye ONAY / DÜZELT + en fazla 1 cümle gerekçe. Uzun açıklama yazma.

Bağlam (pp-01 staging kanıtlı, 2026-11-26): Odoo 19 CE, TR, `anglo=false`, `periodic`, AVCO; PO'da "Fiyatı İşle" butonu; havuz = d × net alınan; receipt LC'ye tam havuz girilir, Odoo kalan oranınca işler (temiz vakada doğrulandı); MO LC'leriyle tüketilen pay; cap A>B>C; recompute-and-topup (LC linklerinden geri-okuma); LC başına tek MO + tek cost line; kuruş farkı en büyük paya; fatura sonrası `move.value` otomatik düzelir (`price_unit` donmuş baz); done-LC iptal reddedilir; kilit server-side.

1. Karışık tarihte (fatura-otomatik-düzeltmeli + 2 receipt + FIFO tüketimli ürün) receipt-LC validate `remaining`'i basit kalan-oranıyla artırmadı (gözlenen +0.444×havuz, beklenen +0.8×havuz). 19.0 `stock_account`'ta LC-uygulama yolunu işleten metot hangisi, kalan-değer formülü nedir? (Önerimiz değişmedi: formülü ezberleme, recompute-and-topup ile LC linklerinden geri-oku.)
2. Negatif LC (ters kayıt): cost line'da negatif `price_unit` `button_validate`'ten geçer mi, tutar/oran engeli var mı? (Önerimiz: geçer; sıfır-altı koruması `total_value`'yi sıfırın altına düşürmez.)
3. By-product'lı MO LC'de `by_current_cost_price` dağılımı `cost_share` ile birebir mi çalışır; `former_cost` toplamı sıfırsa çekirdek ne yapar? (Önerimiz: `by_current_cost_price`, sıfırsa `by_quantity` + uyarı.)
4. Miktarsız fiyat-farkı `in_refund` satırı paydayı şişirmez (satır filtresi), `purchase_line_id` boşsa uyar+dur — doğru mu?
5. Tek Onayla receipt→B→C sıralı validate tek transaction'da yarıda kesilirse (timeout/kilit) re-run temiz baştan çalışır mı, yarım LC artığı engel çıkarır mı? (Önerimiz: ara hata = tam rollback, re-run temiz.)
6. Unbuild gören üretimde ekstra gömülü B unbuild ile ayrılırsa ekstra geri dönmez (değerleme farkı/fire) — doğru mu, unbuild'i "kapsam dışı + uyarı" saymak yeterli mi?
7. Lotlu B'de C seviyesi: `stock.move.line.lot_id` ile birebir lot bağı birincil, lot bulunamazsa FIFO — doğru mu?
8. Kapanış girişi (server-action 460, `res.company` üzerinde `_cron_post_stock_valuation`): LC validate sonrası kalan-değer kapanışta hangi hesaba/kaleme yazılır? (Önerimiz: PPV niyetli expense hesabı + kapanış girişi; perpetual'a geçilirse LC bu hesabı alacaklandırır.)
