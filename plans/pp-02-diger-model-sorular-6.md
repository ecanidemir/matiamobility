# Diğer modele 6. tur sorular — sadeleştirme turu (KISA cevap)

Kısa cevap istiyorum: her maddeye ONAY / DÜZELT + en fazla 1 cümle gerekçe. Uzun açıklama yazma.

Bağlam: Odoo 19 CE, TR, `anglo=false`, `periodic`, AVCO; "Fiyatı İşle": receipt LC'ye tam havuz, MO LC'leriyle tüketilen pay (LC başına tek MO + tek cost line), cap A>B>C, recompute-and-topup, `round(False)` + nihai `currency.round()`, YALNIZ `purchase_line_id`, lotlu B'de lot-bağı birincil. Bu tur özellikle SİLİNEBİLECEK karmaşıklığı soruyor.

1. Phantom dalı gereksiz mi: Odoo 19 phantom BoM'u MO yaratımında üst MO'nun `move_raw_ids`'ine patlatır (explode) — yürüyüş tüm done raw hareketleri tararsa phantom için ÖZEL KOD yazmadan çözülür mü?
2. `by_current_cost_price` bölüşümü `cost_share` ile birebir aynı sonucu verir mi: tek cost line bırakıp ek pay hesabı yazmamıza gerek YOK mu?
3. Ayrı registry modeli yerine LC'lerin kendi linkleri yeterli mi: `vendor_bill_id` + hedefler + açıklama önekiyle "uygulanmış" sorgulanabilirse YENİ MODEL/TABLOYA gerek yok mu? (Şema değişikliğini sıfırlar.)
4. Yüksek hacimli üründe her çalışta T0'dan yürümek yerine ne önerirsin: watermark + delta mı, dönem penceresi mi, başka bir şey mi?
5. Sıfır-altı koruması: blok+mesaj yerine sığan kısmı uygulayıp kalanı gidere yazmak muhasebe açısından daha mı doğru, yoksa blok katı kural mı kalmalı?
6. FIFO yürüyüşünde şirket bağlamı dışında dikkat edilecek bağlam anahtarı var mı (`with_company` + `allowed_company_ids` dışında, örn. `active_test`, dil, tarih bağlamı)?
