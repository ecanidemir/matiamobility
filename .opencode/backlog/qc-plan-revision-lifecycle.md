---
id: qc-plan-revision-lifecycle
title: Plan revizyon yaşam döngüsü (otomatik artan revizyon + eski revizyon arşivi) ve teknik resim PDF
kind: implementation
status: done
---

## Objective (kullanıcı isteği 2026-12-18)
1. Revizyon no elle değiştirilememeli, artan versiyon olarak devam etmeli.
2. İlk form Rev 0, onaylandığında 0 olarak onaylanır.
3. Manager'lara açık "Düzenle" butonu formu tekrar düzenlenebilir yapar;
   bir daha onaylandığında Rev 1 olur.
4. Eski revizyonlar geriye dönük görülebilmeli (değişiklik takibi).
5. Ürünün `<KOD>.pdf` teknik resmi varsa resmin hemen sağında görünmeli;
   resim/PDF tıklanınca büyük popup açılmalı.

## Tasarım
- `version`: readonly, default 0, copy=False.
- Onaylı plan kilitli: içerik yazımı (instruction/criteria/template) ve
  satır create/write/unlink UserError. Onay damgası otomatik düşme kalktı.
- `action_edit_revision` (manager/system): güncel onaylı içeriğin pasif
  kopyasını eski revizyon no + eski onay damgasıyla arşivler, kaydın
  revizyonunu +1 yapar, damgayı temizler, hazırlayanı editörü yapar.
  Sonraki onay aynı numarada kalır (0->Edit->1 draft->onayla 1).
- Arşiv kopya satırları context bayrağıyla (qc_allow_frozen_lines) yazılır;
  bayrak yalnız bu aksiyonun iç kullanımında.
- Teknik resim: `has_drawing_pdf` computed (compute_pdf_map), buton
  `action_open_product_pdf` mevcut popup yardımcısını kullanır.

## Acceptance
- Manuel revizyon girişi UI'da yok (readonly); ilk plan Rev 0.
- Onayla -> Düzenle (manager) -> onay döngüsü staging RPC testiyle kanıtlı;
  eski revizyon pasif kayıt olarak listede/formda görülebilir.
- Onaylı planda satır değişikliği hata veriyor.
- PDF'li üründe buton görünür ve popup açılır (staging'de PDF varsa).

## Evidence (2026-12-18, staging RPC testi)
- Commits: `ff406ce` (yaşam döngüsü + PDF butonu, 19.0.1.3.264),
  `b857075` (arşiv manuel create), `0bd8f3e` (flush düzeltmesi, 3.266),
  `06122c4` (arşiv revizyonlar listede görünür).
- Döngü kanıtı (`scratch/test_revision_lifecycle.py`): onayla Rev99 sabit,
  onaylı satır/plan yazımı kilit hatası, Düzenle sonrası Rev100 + damga
  temiz, arşiv Rev99 pasif + onay damgalı + satırlı, aynı hazırlayanın
  ikinci onayı dört-göz kuralıyla reddedildi, temizlik sonrası artık yok.
- Kök neden notu: ilk denemede copy() unique çakışması — bump yazımı
  flush edilmeden arşiv INSERT'i çalışıyordu; flush_recordset + manuel
  create ile çözüldü.
- PDF: E1BXRN07 vb. planlarda has_drawing_pdf=True, aksiyon
  `E1BXRN07.pdf` önizleme popup'ı (target=new) döndürüyor.
