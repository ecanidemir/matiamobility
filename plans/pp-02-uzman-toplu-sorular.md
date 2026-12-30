# Uzman modele TOPLU sorular — muhasebe + kapanış (KISA cevap)

Kısa cevap istiyorum: her maddeye ONAY / DÜZELT + en fazla 1 cümle gerekçe. Uzun açıklama yazma. 21 madde var; A bölümü önceki kararların çelişki kontrolü, B ve C bölümü açık hüküm bekliyor.

## Bağlam (ölçüm-kanıtlı zemin, Odoo 19 CE)

- Şirket TR, TRY, `anglo_saxon_accounting=false`, değerleme `periodic`, kategoriler `average` (staging + prod canlı teyitli). Kaynak: Odoo 19 CE resmi dokümantasyon + OCA 19.0 kaynakları bilgin dahilinde değerlendir.
- Akış: PO tahmini fiyatla onaylanır, mal kabul bloksuz yapılır, RES/fason + iç MO aynı gün yürür. Fatura gelince "Fiyatı İşle" butonu: havuz = d × net alınan (d = gerçek − tahmin; gerçek = fatura satır `balance`, tahmin = receipt `move.price_unit` donmuş baz), receipt-hedefli landed cost'a TAM havuz (Odoo kalan oranınca işler, staging'de doğrulandı), tüketilen paya MO-hedefli LC'ler (B), B-ekstrasını taşıyan tüketime C seviyesi. Recompute-and-topup: uygulanmış LC linklerinden geri-oku, farkı yaz.
- Sınırlar: satılmış/tüketilmiş pay için AYRI yevmiye YOK (fatura tutarı zaten giderde); geçmiş COGS yeniden yazılmaz; done-LC iptal edilmez (negatif LC ile ters kayıt); kilit tarihleri kodda kontrol edilir.

## A. Onaylanmış kurallar — çelişki varsa DÜZELT, yoksa ONAY

A1. Fiyat farkı: elde kalan pay stok değerine, tüketilmiş/satılmış pay COGS/gidere (ayrı yevmiye yok). [Muhasebeci: Evet]
A2. Döviz: maliyete giren = fatura tutarı (fatura kuru) − tahmini tutar (kabul kuru); ödeme kuru farkı finansal kur farkıdır, maliyete girmez. [Muhasebeci: Evet]
A3. Baz: KDV hariç, iskonto düşülmüş birim fiyat. [Muhasebeci: Evet]
A4. Satıcı kredi notu (fiyat indirimi) aynı mantıkla ters yönde çalışır. [Muhasebeci: Evet]
A5. Kapanmış döneme kayıt atılmaz; sistem engeller + mesaj verir. [Muhasebeci: Evet]
A6. Yetki: ayrı muhasebe Validate onayı YOK — önizleme + tek Onayla işlemini butonu basan kullanıcı yapar. [Muhasebeci: Evet-ile-değişiklik (6. madde önerisi reddedildi)]
A7. Buton sonrası iade: otomatik ters kayıt (negatif LC; ayrı koşul yok). [Muhasebeci: Evet]
A8. Hurda payı fire giderine. [Muhasebeci: Evet]
A9. Periyodik kapanış akışı aynen devam eder; düzeltmeler kapanışa normal kalem olarak girer. [Muhasebeci: Evet]
A10. PPV cost-line hesabı: TDHP 710/712 altında EXPENSE türünde fiyat-farkı hesabı; 150 (AKTİF) altına AÇILMAZ. [Önceki uzman turu: bu yönde; Muhasebeci: hesap ADI bekleniyor]

## B. Açık muhasebe soruları — HÜKÜM ver (muhasebeci henüz cevaplamadı)

B1. B10'daki hesap için mevcut planda uygun kod varsa yaz, yoksa yeni alt hesap açılmasını onayla (isim önerisiyle).
B2. Tevkifat tutarı maliyete GİRMEZ; ÖTV ve indirilemeyen vergiler maliyete GİRER — doğru mu? İstisna: KDV'nin kanunen indirilemediği hallerde (binek araç, KDV istisnalı işlem) tevkifatlı KDV de maliyete eklenir mi?
B3. Negatif farkta stok değeri sıfıra inerse: sığan kısım uygulansın, kalan uyarıyla dışarıda kalsın (bloklanmasın) — muhasebe bütünlüğü açısından doğru mu? Dışarıda kalan kısım kapanışta tam olarak nereye gider?

## C. Açık teknik sorular — HÜKÜM ver

C1. Karışık tarihte (fatura-otomatik-düzeltmeli + 2 receipt + FIFO tüketimli ürün) receipt-LC validate kalanı basit kalan-oranıyla artırmadı (gözlenen +0.444×havuz, beklenen +0.8×havuz). 19.0 `stock_account`'ta LC-uygulama metodu hangisi, kalan-değer formülü nedir? (Önerimiz: formülü ezberleme, recompute-and-topup ile LC linklerinden geri-oku.)
C2. Negatif LC: cost line'da negatif `price_unit` `button_validate`'ten geçer mi, tutar/oran engeli var mı? (Önerimiz: geçer; `total_value` sıfırın altına düşemez.)
C3. By-product'lı MO LC'de `by_current_cost_price` dağılımı `cost_share` ile birebir mi çalışır; `former_cost` toplamı sıfırsa çekirdek ne yapar? (Önerimiz: `by_current_cost_price`, sıfırsa `by_quantity` + uyarı.)
C4. Miktarsız fiyat-farkı `in_refund` satırı paydayı şişirmez, `purchase_line_id` boşsa uyar+dur — doğru mu?
C5. Tek Onayla receipt→B→C sıralı validate tek transaction'da yarıda kesilirse re-run temiz baştan çalışır mı? (Önerimiz: tam rollback, re-run temiz.)
C6. Unbuild gören üretimde ekstra geri dönmez (değerleme farkı/fire); "kapsam dışı + uyarı" yeterli mi?
C7. Lotlu B'de C seviyesi: `stock.move.line.lot_id` ile birebir lot bağı birincil, lot bulunamazsa FIFO — doğru mu?
C8. Kapanış girişi (server-action, `res.company` üzerinde `_cron_post_stock_valuation`): LC validate sonrası kapanış kalan-değeri hangi hesaba/kaleme yazar?
