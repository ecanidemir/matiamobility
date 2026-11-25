# Diğer modele 8. tur sorular — final mikro-tur (KISA cevap)

Kısa cevap istiyorum: her maddeye ONAY / DÜZELT + en fazla 1 cümle gerekçe. Uzun açıklama yazma.

Bağlam (özet): Odoo 19 CE, TR, `anglo=false`, `periodic`, AVCO; "Fiyatı İşle": receipt LC'ye tam havuz, MO LC'leriyle tüketilen pay (LC başına tek MO + tek cost line), cap A>B>C, recompute-and-topup, `round(False)` + nihai `currency.round()`, YALNIZ `purchase_line_id`, tek Onayla ile receipt→B→C sıralı validate.

1. `company._get_user_fiscal_lock_date()` metodunun imzası ve dönüş değeri nedir (tarih mi / `False` mu; kullanıcı bağlamı gerekir mi)?
2. PPV cost-line hesabı için teknik kısıt var mı (hesap türü / plan konumu)? TDHP 150/710 altı uygun mu?
3. Tek transaction içinde receipt→B→C validate edilirken ara bir LC fail ederse öncekiler post edilmiş kalır mı; re-run kaldığı yerden devam edebilir mi?
