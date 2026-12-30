---
id: qc-repair-form-overuse-picker-required
title: Tamir formu — BOM aşım onayı, stoktan seç butonu, kırmızı zorunlu işaretleri
kind: implementation
status: done
module: matiamobility_qc
---

## Objective
Kullanıcı istekleri (2026-12-19, seçimleri onaylı):
1. Changed Quantity, BOM miktarını (tamir edilen adet üzerinden) aşarsa Finish'te onay
   penceresi: aşan satırlar listelenir, "fazladan hurda/NCR durumu oluştu mu?" sorulur;
   "Yine de bitir" ile devam, vazgeçince miktar düzeltme. (Kesin engelleme DEĞİL.)
2. Source Location + Consumed Lot açılır listeleri yerine satırda "Pick Stock" butonu;
   tıklayınca parçanın stok satırları (lokasyon/lot/serbest miktar) listelenir, seçim
   kaynak+lotu yazar. Kolonlar tamamen kalkar (kullanıcı seçimi); boş = otomatik dağıtım aynen.
3. Finish'te zorunlu alan mesajları (teker teker) AYNEN kalır; ayrıca bu alanlar
   çekirdek required=kırmızı çerçeve ile işaretlenir. Çekirdek kanıtı (staging src):
   fieldInfo.required -> o_required_modifier (kırmızı border) + kaydetme denetimi.
   Koşul `state == 'in_progress'` ki Start (open'da operator boş) ve Cancel akışı kilitlenmesin:
   operator_id, labor_hours, work_note, verify_note, verify_verdict.
   Listede removed_mode: required="product_uom_qty > 0".

4. Grup yerleşimi (kullanıcı, 2026-12-19 ikinci mesaj — ilkinin yerine geçer):
   Sol grupta Round ALTINA Technician + Labor Duration; sağ grupta Lot/Serial ALTINA
   Drawing butonu. Sonuç (hepsi görünürken): sol 5 satır (NCR, Source, Round,
   Technician, Labor), sağ 5 satır (Product, Quantity, Unit, Lot/Serial, Drawing).
   Uygulama: operator_id + labor_hours sol iç gruba taşınır (attr'lar aynen +
   Feature 3 required); Drawing bloğu sağ iç grubun SONUNA: `has_product_pdf
   invisible="1"` + buton + boş etiket çifti (ikisi de `invisible="not has_product_pdf"`).
   Çift hücre ızgarayı kaydırmaz; PDF yokken satır kapanır. Eski grup-dışı blok kalkar.

## Teknik notlar
- Beklenen miktar formülü: bom_line.product_qty × (job qty / bom.product_qty),
  bom_line.product_uom_id -> line.uom_id çevrimiyle. ham bom_qty kolonu ölçekli değil.
- Aşım tetiği action_finish içinde, _check_complete + _check_consumption_stock SONRASI,
  _execute ÖNCESİ. Onay context bayrağı: ncr_overuse_confirmed (mevcut ncr_job_button deseni).
- Wizard'lar: matiamobility.ncr.rework.overuse.wizard (job_id + message Text),
  matiamobility.ncr.rework.pick.wizard + fly (line_id, quant satırları: location, lot,
  free_qty, selected; tam 1 seçim zorunlu; Clear Pick aksiyonu da var).
- Stok kapsamı: ncr_stock.stock_spare_location_ids (mevcut available_* hesaplarıyla aynı).
  Lot görünürlüğü: user_visible_lot_ids deseni.
- Yeni metinler EN kaynak + tr.po (occurrence: gerçek xmlid; bkz. hafıza #23,
  upgrade sonrası scripts/check_tr_db_coverage.py ile doğrulanacak).
- Manifest 19.0.1.3.268 -> 19.0.1.3.269.

## Acceptance
- Aşım yoksa Finish eskisi gibi biter. Aşım varsa wizard açılır, bitirme onaylanana dek
  state değişmez/hareket oluşmaz; onay sonrası tek transaction'da biter.
- Pick Stock: satır seçimi source+lot yazar; seçim yoksa hata; Clear Pick ikisini boşaltır;
  boş seçimde otomatik dağıtım (plan_auto_consumption) aynen çalışır.
- Form alanları in_progress'te kırmızı çerçeveli; open'da Start akışı bozulmaz.
- lint_i18n --strict 0; XML parse + py_compile temiz; yeni testler e-klendi,
  mevcut testlerde aşım senaryosu varsa context ile güncellenir (gerekçe testte görünür).

## Execution
- worker-1: general, sessionID ses_d6ffadcbdffe2JcqziUVrhSk2J — recon-only iki tur, düzenleme yapmadı, değiştirildi.
  Recon bulgusu (aktarıldı): mevcut testlerde BOM'lu satırla action_finish senaryosu yok;
  qty=2.0 satırları (L2950/L3241/L3690/L3714) finish çağırmıyor -> overuse wizard mevcut
  testleri tetiklememeli, context güncellemesi gerekmiyor (yeni worker teyit edecek).
- worker-2: general, sessionID ses_d6ff9c32bffeY1Gqt05GNK4eO1 — recon-only, tool erişimi kesildi, düzenleme yok.
- worker-3: parent takeover (2026-12-19): iki worker da düzenleme yapamadı (hafıza #98 deseni);
  uygulama parent oturumda, review yine bağımsız code-reviewer'a gidecek.
- parent kanıt: py_compile OK (model+2 wizard+testler+manifest), XML parse OK (3 view),
  lint_i18n --strict 0 hata/0 uyarı. Odoo testleri lokalde koşulamadı (CI/staging'de).
- reviewer: pending (bağımsız code-reviewer)

## Next
Worker -> review -> commit (parent, hook'lu) -> push onayı kullanıcıda ->
staging pull/-u/restart + check_tr_db_coverage -> görsel kontrol kullanıcıda.

## Outcome (2026-12-19)
- Review: code-reviewer ses_d6ff78b40ffem62jApqNu8iVJ2 approve-with-notes, 0 bloklayıcı.
  Orta notlar uygulandı: BOM birimi bom.product_uom_id'ye çevrildi (staging fields_get
  ile doğrulandı: required, product_id opsiyonel); testlere sıfır-seçim + preselect
  durumları eklendi.
- Commit 1d6bed7 (hook'lar temiz) -> push origin main (kullanıcı onaylı).
  Manifest 19.0.1.3.268 -> 19.0.1.3.269.
- Staging: disk pull -> -u (ilk deneme serialization hatası, tekrar exit=0) -> restart.
  Doğrulama: latest_version 19.0.1.3.269; arch'de operator round'dan sonra, Drawing
  lot'tan sonra, Pick Stock butonu var, source_location alanı yok, 5 required ifadesi;
  iki wizard view + pick wizard alanları kayıtlı.
- check_tr_db_coverage: 44 actionable gap'in 43'ü önceden vardı; bize ait tek satır
  pick.wizard.product_id yardım devrası (görünmez tooltip, takip opsiyonel).
- Yeni testler staging DB'de koşulamadı: test-matia product_template.name varchar
  (jsonb ->> patlıyor); mevcut TestReworkCrossCompanyBom da birebir aynı hatayı veriyor
  -> çevresel, otorite CI temiz DB. Hata log'a işlendi.
- Bilinen kabul edilmiş ödünleşmeler: picker sonrası On Hand sütunu sayfa yenilenene
  dek eski değeri gösterebilir (Finish sunucu değerlerini okur, veri riski yok);
  in_progress'te düzenleme halindeyken Cancel, kırmızı alanlar dolmadan kayıt
  denetimine takılabilir (önce discard).
