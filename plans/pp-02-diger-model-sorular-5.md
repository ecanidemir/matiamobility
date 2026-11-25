# Diğer modele 5. tur sorular — son gri alanlar (KISA cevap)

Kısa cevap istiyorum: her maddeye ONAY / DÜZELT + en fazla 1 cümle gerekçe. Uzun açıklama yazma.

Bağlam: Odoo 19 CE, TR, `anglo=false`, `periodic`, AVCO; "Fiyatı İşle": receipt LC'ye tam havuz, MO LC'leriyle tüketilen pay (LC başına tek MO + tek cost line), cap A>B>C, recompute-and-topup, `round(False)` + nihai `currency.round()`, YALNIZ `purchase_line_id`, lotlu B'de lot-bağı birincil. Canlı teyitli: `price_unit`/`remaining_*` (hareket), `is_storable`, `is_downpayment`, `subcontractor_id`, `cost_share` ×2, lock alanları.

1. LC `date` alanı ne olmalı: fatura tarihi mi, buton çalışma anı mı? (`periodic` + yevmiyesizlikte tarihin etkisi ne?)
2. MO-hedefli LC tutarı bitmiş + yan ürün hareketlerine nasıl bölünmeli: Odoo `cost_share`'i otomatik mi uygular, tek cost line yeterli mi, ayrı satır mı gerekir?
3. Phantom (kit) BoM'da ara ürün stoklanmazsa gömülü ekstra nereye gitmeli: doğrudan tüketen MO'ya mı (C seviyesi atlanarak)?
4. Fatura receipt'ten ÖNCE gelmişse (d≈0): buton "işlenecek fark yok" deyip çıkmalı mı?
5. Storable filtresi için doğru alan `is_storable` ("Track Inventory") mi? Kategori average/FIFO kontrolü için `property_cost_method` okumak yeterli mi?
6. Müşteri C'yi iade ederse (satış iadesi): standart ortalama maliyetle döner, butonun işi yok — doğru mu?
7. İade faturası kabul fiyatıyla AYNI fiyattansa ters kayıt atlanmalı mı (sıfır delta kuralı)?
8. Registry şeması eksiksiz mi: receipt başına baz birim + kur + net miktar + işlenen fatura satırları + yaratılan LC id'leri? Eksik alan var mı?
