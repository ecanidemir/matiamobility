---
id: qc-criterion-library-cleanup
title: Kriter kütüphanesi temizliği (benzer kriterleri birleştirme + yeni öneriler)
kind: implementation
status: done
---

## Bulgu (2026-12-17, staging dökümü)
74 kütüphane kaydı / 518 plan satırı incelendi. Aynı kriterin yazım
varyantları ayrı kayıtlar olarak duruyor (örn. "Şahit Numene" yazım hatası
98 kullanımda). Satırların `name` metni de varyant haliyle snapshot'lı.

## Önerme (kullanıcı onayına sunuldu)
- Varyant grupları kanonik tek kayda iner; satırlar criterion_id + name
  olarak kanoniğe çekilir, varyant kayıtlar pasifleşir (silinmez).
- Ürüne özel tek kullanımlık kayıtlar pasifleşir (satır bağlantıları korunur).
- Kaplama default hedefi temizlenir (ürüne özel).
- Yeni kriter önerileri: Fonksiyon Testi, Ambalaj ve Miktar Kontrolü,
  Etiket / Markalama Kontrolü, Sertifika / Belge Kontrolü, Süreklilik Testi.
- Uygulama: migration scripti (19.0.1.3.263) ile — staging manuel -u testi,
  prod upgrade'inde aynı temizlik otomatik çalışır.

## Acceptance
- Onay sonrası: aktif kayıt sayısı ~23 kanonik + onaylanan yeniler.
- Migration staging'de hatasız; satırların tamamı kanonik isme bağlı.

## Uygulama (2026-12-17, kullanıcı onayıyla — yeni kriterler EKLENMEDİ)
- Commit `6bae9dc` (19.0.1.3.263): `migrations/19.0.1.3.263/post-migrate.py`
  + library name/target_value `translate=True`.
- Staging manuel -u: "379 lines repointed/normalized, 51 entries deactivated".
- Doğrulama (`scratch/verify_criterion_cleanup.py`): aktif 23 kanonik kayıt;
  EN kaynak isimler + TR okuma eşleşiyor (örn. Resim/Şahit + Uyumlu olmalı);
  'Numene' yazım hatalı satır 0; Kaplama hedefi iki dilde de boş;
  ürüne özel 10 satır pasif kayıtlara bağlı kalmaya devam ediyor.
- Prod upgrade'inde aynı migration otomatik çalışır (satır sayısı prod'da
  GKK aktarımı yapılana kadar 0 olduğundan etkisi yalnız kütüphane kayıtları).
