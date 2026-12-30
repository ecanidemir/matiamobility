---
id: qc-repair-form-product-click-picker
title: Tamir formu — ürün adına tıkla popup, salt-okunur kaynak/lot, engelsiz Pick Stock
kind: implementation
status: done
module: matiamobility_qc
---

## Objective
Kullanıcı istekleri (2026-12-19):
1. Consumed Parts satırlarındaki Drawing + Forecast butonları kalksın; ürün adına
   tıklayınca ürün sayfası popup açılsın. (Üst gruptaki Drawing butonu — geçen turda
   Lot/Serial altına konan — kapsam dışı, kalır.)
2. Pick Stock seçildiğinde salt-okunur Source Location ve varsa Lot/Serial görünsün.
3. Zorunlu alanlar doldurulmadan da Pick Stock butonu çalışabilmeli.

## Çekirdek bulguları (staging src, 2026-12-19)
- FormController.beforeExecuteActionButton: her buton öncesi root record.save();
  _checkValidity metin/m2o/seçim zorunlularını kilitler (float'lar atlanır).
  Yani work_note/verify/operator `required` + removed_mode `required`, Pick Stock'u kilitler.
- Çözüm: zorunlular `required` ifadesinden görsel sınıfa çevrilir:
  `class="o_required_modifier"` (çekirdeğin kırmızı çerçevesi, kaydetme denetimi yok).
  Alanlar: operator_id, labor_hours, work_note, verify_note, verify_verdict.
  removed_mode'daki required kalkar (listede koşulsuz kırmızı yanıltıcı olurdu);
  sunucu Finish denetimi aynen kalır.
- Düzenlenebilir listede salt-okunur m2o hücre tıklaması popup AÇMAZ (ListRenderer
  onCellClicked edit moduna girer). Küçük JS yaması gerekir (ncr_rework_open.js deseni):
  consumption satırında product_id hücresi tıklanırsa product.product formu modal açılır.

## Acceptance
- Consumption listesinde Drawing/Forecast butonları yok; Pick Stock var.
- source_location_id + lot_id salt-okunur kolon olarak Pick Stock yanında görünür.
- product_id hücresine tıklamak ürün popup'ı açar (diğer liste/formlarda davranış değişmez).
- required="state == 'in_progress'" ve removed_mode required'ı view'da yok;
  o_required_modifier sınıfı 5 alanda var; Finish sunucu mesajları aynen.
- Manifest 19.0.1.3.269 -> 19.0.1.3.270; lint 0; yeni arch testi eklendi.

## Execution
- parent takeover (worker'lar bu pakette iki kez düzenleme yapamadı, hafıza #98)
- parent kanıt: py_compile OK, XML OK, lint 0/0, node --check JS OK
- reviewer: code-reviewer, sessionID ses_d6fee0c83ffe11XwZ3wD2szm46 (pending)

## Next
Uygula -> kontroller -> review -> commit/push onayı -> staging -u/restart + görsel kontrol.

## Outcome (2026-12-19)
- Review: code-reviewer ses_d6fee0c83ffe11XwZ3wD2szm46 conditional approve.
  Blocker-1 (test assertleri + removed_mode required yokluğu) uygulandı;
  ölü has_product_pdf kolon yardımcısı da kaldırıldı.
  Blocker-2 (ürün tık popup staging click-through) prod öncesi kapı olarak açık.
- Commit eeafc3a (hook'lar temiz). Kullanıcı push'u ONAYLAMADI — commit yerelde,
  hiçbir ortama gitmedi. Push denince: push + staging pull/-u/restart ->
  kullanıcı ürün adına tıklayıp popup'ı dener -> çalışırsa prod Upgrade.
- Sonraki tur: c379030 (271, başlıklar + Verification yukarıda + hepsi-0 onayı) ile
  BİRLİKTE push onaylandı ve ikisi de staging'e alındı (271 doğrulandı:
  sıra, Pick Stock, salt-okunur kaynak/lot, 5 görsel zorunlu, nomaterial view).
- Baştan denetim (2026-12-19): kaçırılan ipucu metni Pick Stock diline güncellendi
  (commit f79344f, 272, YERELDE — push bekliyor).
- Adaylar (kullanıcı kararı bekliyor): üst Drawing butonu, Repair Jobs liste
  görünümündeki Drawing butonu, Consume wizard'daki Forecast + kaynak/lot
  açılırları, Pick Stock'un bitmiş/iptal işlerde görünmesi.
- Kararlar uygulandı (commit e15f895, 273): liste Drawing kalktı, Pick Stock
  miktar+açık-iş kapılı, sihirbaz Forecast kalktı; üst Drawing kaldı.
  Staging 273 doğrulandı (kapı ifadesi, liste Drawing yokluğu, yeni ipucu).
- Removed Part Decision: kullanıcı "ekleme, Scrap/NCR kalsın" dedi (2026-12-20).
- 274 (commit 82b4783, push+staging doğrulandı): tek Selected Source sütunu
  (lokasyon + tire + lot/seri), sütun sırası Product/BomQty/OnHand/Changed/Unit/
  Pick/SelectedSource/Removed; bom_name şirket eki kalktı (canlı doğrulama:
  job3 bom_name="[M2T1AN01] Outdoor Tail Kit").
- 275 (commit 4f52d23, push+staging doğrulandı): görsel sınıf yetersiz kaldığı için
  gerçek required geri geldi (6 ifade); Pick Stock kaydetme denetimini atlayan
  JS bypass yaması eklendi. Kullanıcı smoke listesi: kırmızılık, boş zorunlularla
  Pick Stock, ürün tık popup.
- 275 BUG (kullanıcı): miktar yazıp Pick yapınca miktar sıfırlanıyor, karar
  kilitleniyor, seçim görünüyor. Kök neden: bypass kaydetmeyi atlayınca miktar
  sunucuya gitmedi; sihirbaz kapanışında form sunucudan yüklenince yazılmamış
  miktar atıldı.
- 276 (commit 3921afa, push+staging doğrulandı): bypass kaldırıldı (JS dosyası
  silindi), required ifadeleri kalktı; kırmızı işaret form-kapsamlı SCSS ile
  zorlanıyor. Kullanıcı smoke: kırmızılık (Verdict dahil), miktar korunması,
  ürün tık popup.
- 277 (commit 4eb004a, push+staging doğrulandı): Removed Part Decision, miktar
  girilmiş ve karar boş satırlarda JS ile kırmızı işaretleniyor (engelleyici
  değil).
- 277 bug (kullanıcı): karar hücresi kırmızı olmuyor. Kök neden: miktar yazmak
  yalnız hücreyi yeniliyor, ListRenderer mounted/updated tetiklenmiyor.
- 278 (commit a9b2660, push+staging doğrulandı): işaretleme kayıt-bus
  güncellemesinde de çalışıyor (useBus + rAF). Smoke: miktar yaz -> kırmızı
  belirir; karar seç -> kalkar; miktarı sil -> kalkar.
- 278 HATA (kullanıcı "yine olmadı"): useBus "@odoo/owl"dan import edilmiş;
  OWL'de bu export yok (0 kayıt) -> dosya hiç yüklenmedi. Doğrusu
  "@web/core/utils/hooks".
- 279 (commit 2c2bd97, push+staging doğrulandı): import düzeltildi; üretilen
  asset paketinde _markRemovedModeRequired bulunduğu curl ile doğrulandı.
- 278/279 HATA (kullanıcı "yine olmadı", konsol temiz): bus "update" yalnız
  yüklemede ateşleniyor; mounted/updated hücre yazımında çalışmıyor.
- 280 (commit c525cfc, push+staging doğrulandı): tetikleme DOM MutationObserver
  (setup'ta onWillUnmount ile); pakette kod curl ile doğrulandı. Smoke:
  miktar yaz -> kırmızı; karar seç -> kalkar; miktar sil -> kalkar.
- 288 (commit f5ecb9a, push+staging dogrulandi): karar hucresi isaretleme denemeleri tamamen kaldirildi (kullanici karari: vazgec, kod kirlenmesin). Placeholder native olarak kaldi.
- 289 (commit 162a993, push+staging dogruladi): sutun genislikleri sabitlendi (Unit 70, Pick 115, BomQty 85, OnHand 95, Changed 115, Decision 165; Product/SelectedSource esnek).
- 292 (commit ae9a43f, CI YESIL 50551892222, staging dogrulandi): on-doldurma satirlarina product/uom acikca; test fixture lifecycle akisi; env._ cevirileri.
