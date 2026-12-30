---
id: qc-gkk-staging-import
title: GKK şartnamelerini staging'e aktar (fotoğraf + QC planı + doküman)
kind: implementation
status: done
---

## Objective
`C:\Users\enes\Desktop\gkk` altındaki 153 GKK `.docx` şartnamesinden ürün kodu
eşleşenleri staging'e (`test-matia`) aktarmak: ürün fotoğrafı
(`product.template.image_1920`), kontrol planı + kriter satırları
(`matiamobility.qc.plan` / `.line`) ve orijinal şartname dokümanı
(`product.document`, `qc_doc_type=gkk`). Aktarılan dosyalar
`gkk/aktarilanlar/` klasörüne taşınır; kullanıcı takibi buradan yapar.

## Acceptance
- Eşleşen 142 ürünün tamamı için plan + fotoğraf + doküman oluşmuş (doğrulama:
  `scratch/gkk_verify_staging.py` çıktısında kalan klasörde yarım kayıt yok).
- 7 kodu Odoo'da olmayan ve 4 genel şartname dosyası kaynak klasörde kalır,
  ayrıca raporlanır.
- Prod'a yazılmaz; prod aktarımı staging doğrulamasından sonra ayrı onaylı iştir.

## Evidence / next step
- 2026-12-17: ilk koşu quota nedeniyle 9 dosyada yarım kaldı; 10. dosya
  `E1CBRR02` fotoğraf+plan oluşmuş, doküman oluşmamış (verify ile kanıtlı).
- Script idempotent yapıldı (plan/fotoğraf/doküman varlık kontrolü), kalan
  dosyalar için rerun ediliyor.
- 2026-12-17 tamamlandı: `imported=133, skipped=11, errors=0` (rerun).
  Doğrulama (`scratch/gkk_verify_staging.py`): aktif plan 142, kriter satırı
  517, GKK dokümanı 142; `aktarilanlar/` içinde 142 dosya. Kalan 11 dosya =
  7 kodu Odoo'da olmayan + 4 genel şartname (001/002/003 + mükerrer).
- Tek istisna: `T1TRRN01` (Dikiş İpi) plan+doküman var, fotoğraf yok — kaynak
  `.docx` içinde hiç gömülü görsel yok (0 image rels), aktarım hatası değil.
- Sonraki adım: kullanıcı staging'de örnek planları/fotoğrafları gözden
  geçirirse prod aktarımı ayrı onaylı iş olarak açılır (script URL/DB
  parametrik yapılmalı).

## Out of scope (sonraki fazlar)
- Üretim talimatları (`02_Talimatlar`) ve üretim sonrası kontrol formları.
- `.docx` -> PDF çevirimi (şartname şu an `.docx` olarak dokümana bağlanıyor).
- Prod aktarımı.
