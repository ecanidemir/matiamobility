---
id: qc-gkk-staging-reimport
title: GKK formlarını refresh sonrası staging'e kanonik kriterlerle tekrar aktarma
kind: implementation
status: done
---

## Objective
Staging refresh edildiği için kaybolan 142 GKK kontrol planı (+ fotoğraf +
product.document) tekrar aktarılacak; kriterler düzenlenen kanonik
kriter kütüphanesi (23 kayıt, EN/TR) ile uyumlu olmalı.

## Evidence (ön kontrol 2026-12-22)
- Staging modül 19.0.1.3.404; plan=0, plan.line=0, gkk doküman=0,
  fotoğraflı ürün=0. Kriter kütüphanesi 23 aktif kanonik kayıt olarak duruyor.
- Kaynak dosyalar: `Desktop\gkk\aktarilanlar` altında 142 .docx korunmuş;
  kökte atlanan 11 dosya (7 kodu olmayan + 4 genel şartname) aynen duruyor.

## Design
- Yeni script `scratch/gkk_reimport_staging.py` (eski scriptin idempotent
  iskeleti): her iki klasörü tarar, aktarılanı `aktarilanlar`'a taşır.
- Kriter eşlemesi: docx satır adı → varyant haritası (migration
  19.0.1.3.263 GROUPS'tan AST ile, tek kaynak) → kanonik TR isim →
  kütüphane kaydı (tr_TR okuma). Satır `name` = kanonik TR isim,
  `criterion_id` bağlı; hedef = docx değeri, boşsa kütüphane default'u.
  Eşlenemeyen ürüne özel satırlar serbest metin olarak kalır.

## Acceptance
- staging: aktif plan 142, satırların çoğunluğu criterion_id bağlı
  (kanonik), gkk dokümanı 142, fotoğraf 141/142 (T1TRRN01 görselsiz).
- Eşlenemeyen kriter adları raporlanır (ürüne özel olması beklenir).

## Evidence (2026-12-22)
- `scratch/gkk_reimport_staging.py` koşuldu: imported=142, skipped=11,
  errors=0; 507 satır kütüphaneye criterion_id ile bağlı, 10 satır
  (ürüne özel tek kullanımlık kriterler) serbest metin kaldı.
- Sunucu doğrulaması: aktif plan 142, plan.line 517 (bağlı 507),
  gkk dokümanı 142, fotoğraflı ürün 141 (T1TRRN01 istisnası aynı).
  'Numene' yazım hatalı satır 0. Örnek E1BXRN07: kanonik TR satır
  isimleri + bağlı kayıtlar + docx hedefleri korunmuş.
- Dosyalar: 142 .docx `aktarilanlar` altında; kökteki 11 atlanan dosya
  (7 kodu olmayan + 001/002/003 + mükerrer) aynen duruyor.
- Not: staging refresh'leri bu veriyi (DB-içi kayıtlar) götürür; dosyalar
  yerelde durduğu için script tekrar koşulabilir.
