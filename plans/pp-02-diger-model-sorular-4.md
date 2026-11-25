# Diğer modele 4. tur sorular — kalan gri alanlar (KISA cevap)

Kısa cevap istiyorum: her maddeye ONAY / DÜZELT + en fazla 1 cümle gerekçe. Uzun açıklama yazma.

Bağlam: Odoo 19 CE, TR, `anglo=false`, `periodic`, AVCO; "Fiyatı İşle": receipt LC'ye tam havuz, MO LC'leriyle tüketilen pay (LC başına tek MO + tek cost line), cap A>B>C, recompute-and-topup, `round(False)` + nihai `currency.round()`, YALNIZ `purchase_line_id` eşleşmesi. Canlı teyitli alanlar: `remaining_qty/value`, `subcontractor_id`, `is_subcontract`, `cost_share` (hareket + şablon), `is_downpayment`.

1. Tamamı tüketilmiş receipt'e LC açılırsa ne olur (boş adjustment mı, hata mı)? Atlayıp yalnız MO LC'leriyle devam etmek doğru mu?
2. Tahmini taraf ilk kabul `price_unit`'tan okunuyor; PO fiyatı sonradan güncellenirse baz hangi değer olur? Registry'de receipt başına ne saklanmalı (tahmini birim + kur + miktar)?
3. İki bacak da defter değerinden (şirket parası) okunursa PO/fatura para birimi uyumsuzluğu kendiliğinden çözülür mü?
4. Fason lokasyondaki stok receipt-LC kalanına dahil mi (location usage ne olmalı)? Değilse düzeltme o stoka nasıl ulaşır?
5. `cost_share` / `is_subcontract` alanları MO kapanmadan okunabilir mi, boşsa varsayılan ne alınmalı?
6. Kilit kontrolü için tam alan listesi ne (company + user lock'lar)? `vendor_bill_id` linki Odoo'da ek validasyon tetikler mi (fatura posted şartı, para birimi uyumu)? PPV ürününde hesap dışında zorunlu ek ayar var mı?
7. Lotlu B'de (`tracking`+`lot_valuated=true` bizde mevcut) C seviyesinde lot bağı kullanılabilir mi, yoksa FIFO'ya mı devam edilmeli?
8. Satıcı iadesi FIFO kuyruğunda nasıl modellenmeli: ilgili receipt katmanından düşüm mü, ayrı negatif katman mı?
