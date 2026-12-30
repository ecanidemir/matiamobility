---
id: qc-plan-form-simplify
title: Kontrol planı formu sadeleştirme (ürün resmi, Talimat sekmesi, sütunlar)
kind: implementation
status: done
---

## Objective
Kullanıcı geri bildirimi (2026-12-17, staging ekran görüntüsü):
1. Kontrol planı sayfasında ürün resmi görünmeli.
2. Kriterler altında gereksiz sütun kalabalığı var; uygulamada geçti/kaldı + not yeterli.
3. "Talimat" alanı ne için var, gerekli mi?
4. Satın alınan ürünlerde kayıtlı tedarikçiler ve satınalma açıklaması da plan
   sayfasında görünmeli; dahası sayfadan eklenip çıkarılabilmeli (salt-okunur değil).

## Decision
- Alanlar SİLİNMEDİ (boyutsal kriterlerde tolerans/ölçüm değeri ileride gerekebilir);
  varsayılan olarak gizlendi (`optional="hide"`), ⚙ sütun seçicisinden geri açılabilir.
- Plan formu: kriterler `Kriter | Hedef Değer(kabul kriteri)` görünür; Tolerans,
  Ölçüm Ekipmanı, Örneklem, Yönlendirme varsayılan gizli.
- Kontrol (check) formu: `Kriter | Hedef Değer | Sonuç | Not` görünür;
  Tolerans ve Ölçülen Değer varsayılan gizli.
- Talimat (`html_instruction`): silinmedi; kontrol anında denetçiye gösterilen uzun
  açıklama metni (GKK planlarında boş, kriterler + ekli şartname yeterli).
  Ana sayfadan ayrı "Talimat" sekmesine alındı, boş haliyle ekranı meşgul etmez.
- Ürün resmi: `product_image_1920` related Binary alan (şablondan), form sağ üstte
  `widget="image"`, fotoğraf yoksa alan gizli.

## Acceptance
- staging'de plan formu: resim sağ üstte, Talimat sekme içinde, kriter tablosu sade.
- `python scripts/lint_i18n.py --strict` 0 hata; XML parse + py_compile temiz.
- Manifest bump 19.0.1.3.256 -> 19.0.1.3.257, sonra tedarikçi isteğiyle
  19.0.1.3.258 (stored alan yok; related non-stored).
- Satın Alma sekmesi: yalnızca `qc_group` purchased/subcontract/
  subcontract_manufactured ise görünür. `purchase_description` (Text, related,
  yazılabilir) ve `product_seller_ids` (One2many related -> seller_ids,
  yazılabilir) ürün şablonuyla senkron; satır ekleme/silme plan sayfasından.
  Yazarlık testi staging upgrade sonrası XML-RPC ile doğrulanacak
  (yazılabilir related x2many varsayımı); tutmazsa salt-okunur + ürün butonu
  alternatifi uygulanır.

## Evidence (2026-12-17)
- Commits: `7f5391a` (resim + Talimat sekmesi + sade sütunlar), `d38d4e4`
  (Satın Alma sekmesi); manifest 19.0.1.3.258.
- Staging otomatik upgrade aldı (`product_image_1920` fields_get'te mevcut).
- Yazılabilir-related kanıtı: `scratch/test_plan_purchase_related.py` ALL PASS —
  purchased bir plandan geçici tedarikçi eklendi (şablonda görüldü), plan
  üzerinden silindi, açıklama round-trip + orijinal değer geri yüklendi.
  Geride test verisi kalmadı.

## Next step
Kullanıcı staging'de görsel kontrolü yapacak; beğenirse prod HTML importuyla
birlikte prod upgrade'i yapılacak.
