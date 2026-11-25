# Diğer modele 7. tur sorular — implementasyon eşiği (KISA cevap)

Kısa cevap istiyorum: her maddeye ONAY / DÜZELT + en fazla 1 cümle gerekçe. Uzun açıklama yazma.

Bağlam: Odoo 19 CE, TR, `anglo=false`, `periodic`, AVCO; "Fiyatı İşle": receipt LC'ye tam havuz, MO LC'leriyle tüketilen pay (LC başına tek MO + tek cost line), cap A>B>C, recompute-and-topup, `round(False)` + nihai `currency.round()`, YALNIZ `purchase_line_id`, lotlu üründe lot-bağı birincil, registry YOK (LC linkleri + `description` etiketi + `FOR UPDATE`).

1. İç transfer sonrası receipt hareketinin `remaining_qty`'si zincirle mi takip edilir: yürüyüş konum-bilinçli olmalı mı, yoksa miktar-bazlı kronoloji yeterli mi?
2. Efektif gerçek birim tabanı nasıl hesaplanır: satır iskontosu + alt toplam iskontosu (`discount_allocation`) + TR'ye özgü tevkifat/ÖTV varken `price_subtotal` yeterli mi, tevkifat maliyete girer mi?
3. Daha önce MANUEL açılmış LC'ler recompute'ta nasıl hesaba katılmalı: hedef hareketlerdeki TÜM valuation line'lar mı okunmalı (kaynak ayırt etmeden)?
4. Eşzamanlılık kilidi hangi satırlara konmalı: receipt hareketleri yeterli mi, yoksa ürünün ilgili tüm hareketleri mi (`FOR UPDATE` kapsamı)?
5. Tek "Onayla" tüm belgeleri sırayla validate etsin mi (receipt→B→C); yarıda kesilirse re-run kaldığı yerden devam eder mi — bu akış doğru mu?
6. Lot kuralı genellenebilir mi: `lot_valuated` olan HER seviyede lot-bağı birincil, yoksa FIFO — A seviyesi dahil doğru mu?
7. Uç durumlar doğru mu: tahmin 0 girilmişse d = gerçek fiyatın tamamı; fatura receipt'ten önce gelmişse d≈0 → "işlenecek fark yok" ve çıkış?
