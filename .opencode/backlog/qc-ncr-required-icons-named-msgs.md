---
issue: 19
id: qc-ncr-required-icons-named-msgs
title: Zorunlu alan ikonu + isme-gore faz mesajlari (kirmizi boyama sifir)
kind: implementation
status: done
---

## Objective
Kullanici karari (15.11.2026): kirmizi boyama (cekirdek + custom) TAMAMEN kalkiyor. Yerine: (1) tum gate-zorunlu alan etiketlerinin basinda HER ZAMAN gorunen ikon; (2) taslak Kaydet zorunlular bosken engellenir; (3) faz butonu o adimdaki TUM bos alanlarin isimlerini soyler (ilk-degil-hepsi).

## Accept
- View `required="1"` kalkar (cekirdek boyamaz/engellemez); model `required` aynen.
- `matia-ncr-required` ikonu: tum gate etiketleri + `page_affected_products` sekmesi (saf CSS).
- Kirmizi makine sokulur (olu kod 0); `missingFor*` + helper'lar kalir.
- Taslak Kaydet: draft'ta submit-kumesi bosken engel + tum-isimli mesaj; diger state serbest.
- Faz butonlari: eksikte kaydet/RPC yok + tum-isimli mesaj; tamamsa confirm+super (1.3.77 decide korunur).
- Sunucu guard'lari aynen (RPC yedegi).
- Kapilar: lint strict 0/0 + node + XML + py; review BLOKLAYICI YOK; push ayri onayli.

## Execution
- worker: general (required icons + named messages), sessionID ses_e1fb0c89affe2cl9ZtTIRxxRA1
- base: e53eadb (remote main) -> hedef 1.3.78
- reviewer: (sonuc gelince)
- 15.11 gece EK BULGU (parent lint): worker `tr.po`'dan `"Add at least one batch line..."` girdisini "olu" diye SILMIS ama `models/ncr.py:980` + `:1665` HALA kullaniyor -> lint uyardi (TR'de Ingilizce sizardi). Onarim ayni worker'a verildi (girdi geri eklenecek, SADECE py occurrence; JS satiri yok). Node OK.
- reviewer: (onarim sonrasi)
- 15.11 gece: onarim tamam (tr.po 107-111); kapilar: lint qc 0/0 + repo 0/0, node OK; commit `d9abbfe` (SADECE 5 QC dosyasi, hook 0/0) -> review'de (ses_e1fa9b051ffetHahzVk4bjj33x). Review sonrasi push.
- 15.11 gece: review BLOKLAYICI YOK (C-F parite dahil; 3 POLISH not: ikiz helper, stale docstring `ncr.py:1897-1900`, gorsel teyit). Parent teyitleri: diff 5 dosya + models bos + lint 0/0 + node OK + XML OK -> push `d01dda5..d9abbfe` done (remote `d9abbfe`). Siradaki: staging teyit (yildizlar + eksik-form bildirimi + tam-form confirm, TR/EN).
- 15.11 gece ETIKET DUZELTMELERI (kullanici, 2 kalem): (1) "Tedarikci Baglantili?" zorunlu DEGIL -> yildiz kalkar (vendor_id yildizi kalir); (2) "Tespit Asamasi?" ZORUNLU -> yildiz eklenir (model-required `detected_at_location` beklenir, teyitli eklenecek). Is: ses_e1fa4d72dffeH1rgkfoIPdy1LH (qc 1.3.79, SADECE views + manifest, commit OK push YOK).
- 15.11 gece: is tamam (commit `6de6657`, 2 dosya 4+/3-, kapilar lint 0/0 + XML OK). Parent teyidi: diff SADECE 2 dosya (Tespit'e label+yildiz, supplier_related'tan yildiz dustu, vendor_id aynen) + lint 0/0 -> push `d9abbfe..6de6657` done (remote `6de6657`). Siradaki: staging teyit (2 etiket, TR/EN).
- 15.11 gece YENI 2 IS (kullanici): (1) "Rapor Tarihi?" ZORUNLU -> yildiz eklenir. Is: ses_e1f9dcb06ffeLj67ENz1dV41ib (qc 1.3.80, SADECE views + manifest, commit OK push YOK). (2) "Karara gore bol" incelemesi: bolmeden once risk-degerlendirme vs neden zorunlu, mantik + akis BIRLIKTE incelenecek (KOD YOK, arastirma). Is: ses_e1f9dcb04ffer07AsCqA0EsR2C (explore, very thorough, salt-okunur).
- 15.11 gece: (1) tamam — commit `9d4e923` (2 dosya, lint 0/0 + XML OK); parent teyidi (diff SADECE label+yildiz) + lint 0/0 -> push `6de6657..9d4e923` done (remote `9d4e923`).

- KAPANIS 2026-12-11: kod stagingde canli teyitli, ekran teyidi kullanici feragatiyle atlandi.
