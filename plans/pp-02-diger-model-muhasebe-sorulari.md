# Diğer modele muhasebe soruları — uzman çapraz-doğrulama (KISA cevap)

Kısa cevap istiyorum: her maddeye ONAY / DÜZELT + en fazla 1 cümle gerekçe. Uzun açıklama yazma.

Bağlam: Odoo 19 CE, TR (`l10n_tr` kurulu olduğu varsayımıyla — değilse belirt), `anglo=false`, `periodic`, AVCO; "Fiyatı İşle" butonu receipt/MO-hedefli landed cost'lar yaratır. Aşağıdakiler muhasebeciye sorulan kurallardır; senden TEKNİK doğrulama istiyorum.

1. PPV cost-line hesabı olarak TDHP 150/710 altında yeni bir "Satınalma Fiyat Farkları" alt hesabı açılması uygun mu? Hesap türü ne olmalı (gider varyans hesabı mı, stok kontra hesabı mı)? `periodic` + `anglo=false`'da yevmiye kesilmese de tür önemli mi (ileride `perpetual`'a geçilirse ne olur)?
2. Tevkifat tutarının maliyete GİRMEMESİ, ÖTV ve indirilemeyen vergilerin maliyete GİRMESİ kuralı Odoo 19 TR lokasyonunda doğru mu? İstisnası var mı (ör. iade faturasındaki tevkifat iadesi, `include_base_amount` taşıyan vergiler)?
3. Negatif farkta ürün değeri sıfıra inerse sığan kısmı uygulayıp kalanı uyarıyla dışarıda bırakmak (bloklamamak) muhasebe bütünlüğü açısından doğru mu? Dışarıda kalan kısım kapanışta tam olarak nereye gider?
