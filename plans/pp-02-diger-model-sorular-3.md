# Diğer modele 3. tur sorular — kapsam çakışması + defternelleşme + ön-koşullar (KISA cevap)

Kısa cevap istiyorum: her maddeye ONAY / DÜZELT + en fazla 1 cümle gerekçe. Uzun açıklama yazma.

Bağlam: Odoo 19 CE, TR, `anglo=false`, `periodic`, AVCO; "Fiyatı İşle": receipt LC'ye tam havuz, MO LC'leriyle tüketilen pay (LC başına tek MO + tek cost line), cap A>B>C, recompute-and-topup, `round=False` + nihai `currency.round()`.

1. MO-hedefli LC hangi hareketleri düzeltir — yalnız bitmiş ürün hareketleri mi, tüketilen hammadde hareketleri de mi? (Risk: receipt LC A'yı, MO LC B'yi düzeltirken aradaki tüketim hareketi iki kez değerlenip çifte sayım olur mu?)
2. Havuz tutarını yeniden hesaplamak yerine deftere yazılmış tutarları okumak doğru mu (tahmini taraf = receipt `move.value` toplamı, gerçek taraf = fatura satır bakiyesi)? Kur çevrimini kim yapmış olur, bu kestirme güvenli mi?
3. Cost-line ürünü/hesabı: PPV niyetli hizmet ürünü (`landed_cost_ok`) hangi hesaba bağlanmalı? (`periodic` + `anglo=false`'da yevmiye kesilmediği halde `account_id` zorunlu.) Önerimiz ne olmalı?
4. Ekstra gömülü B unbuild ile bileşenlerine ayrılırsa gömülü ekstra ne olur (bileşenlere mi döner, fire mi)? Recompute-and-topup bunu kendiliğinden düzeltir mi?
5. Fatura eşleşmesi: `purchase_line_id` boş satırlar (manuel fatura/global iskonto) + tek faturada çok PO + `purchase_id` boş faturada aday fatura listeleme kuralı ne olmalı? (Önerimiz: satırda `purchase_line_id` varsa onu kullan, yoksa `purchase_id`/`invoice_origin` ile eşleştir, hiçbiri yoksa uyar+dur.)
6. Yüksek hacimli üründe FIFO yürüyüşü için önerilen sorgu stratejisi ne (tarih-pencereli `read_group`, sayfalı `search_read`)? Backorder'lı MO'da üretilen kısma kadar dağıtım + kalan backorder'ın otomatik alması doğru mu?
7. Buton ön-koşul checklist'i eksiksiz mi: TR şirketi, kategori average/FIFO, storable ürün, done hareketler, açık dönem, registry'de aynı receipt için işlenmemiş delta? Eksik koşul var mı?
