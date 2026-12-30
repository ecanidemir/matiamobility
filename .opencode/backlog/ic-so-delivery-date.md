---
id: ic-so-delivery-date
title: Şirketler arası SO Teslim Tarihi'ne karşı taraf alım tarihini otomatik yaz
kind: implementation
status: done
---

## Objective
Şirketler arası transferde karşı şirket alımı tamamlanınca, SO'nun
`commitment_date` (ekran: Teslim Tarihi) alanı bağlı PO'nun son alım
irsaliyesinin `date_done` değeriyle otomatik dolsun. Elle girilmiş vaat
ezilmesin. Geçmiş kayıtlar da migration ile doldurulsun.

Kullanıcı kararı (2026-12-18): "Teslim Tarihi'ne oto-yaz (elle girilmiş
vaat ezilmez, geçmiş kayıtlar doldurulur)" + kısmi alımda "son alım
(tamamı gelince)".

## Kanıt (canlı, SO/26-00087)
- SO id 179: commitment_date=False, expected_date=date_order=2026-12-01.
- TR sevkiyat WHTR/OUT/26-00014 done 2026-12-08 11:30:20 (SO effective_date).
- PO/26-00172 (US) date_planned=2026-12-01 (SO'dan türetilmiş, anlamsız).
- US alım WHUS/IN/26-00017 done 2026-12-10 20:27:50 <- yazılacak değer.
- Sistemde commitment_date dolu yalnız 2 SO var; alan pratikte kullanılmıyor.
- Kod: matiamobility_intercompany/models/sale_order.py:121 PO date_planned'i
  commitment_date'ten türetiyor (setter yok); stock_picking.py:88-107
  _action_done kancası mevcut, _is_intercompany_receipt() ve
  purchase_order.py:60 _get_intercompany_sale() hazır.

## Tasarım
- stock_picking._action_done sonrası: done intercompany receipt için bağlı
  SO bulunur; PO tamamen alınmışsa (tüm satırlar qty_received >= ürün
  miktarı; alan adı staging fields_get ile doğrulanacak) ve SO
  commitment_date boşsa, son done alım irsaliyesinin date_done'ı yazılır.
- Yazma sudo + savepoint ile; hata alım onayını geri almaz (mevcut desen).
- Migration 19.0.1.3.6/post-migrate.py: geçmişte tamamen alınmış, boş
  commitment'lı intercompany SO'ları aynı kuralla doldurur.
- Manifest version 19.0.1.3.5 -> 19.0.1.3.6 (data değişikliği, bump zorunlu).
- Testler: tam alım yazar / elle vaat korunur / kısmi alımda yazmaz,
  tamamlanınca yazar. CI bu modülü kapsamıyor (yerleşik boşluk:
  workflow -i ve --test-tags listesinde yok, OCA purchase_sale_inter_company
  CI'da yok) -> doğrulama staging'de manuel koşu (md5 doğrulanmış ağaç).

## Acceptance
- Yeni testler staging manuel koşuda yeşil (ağaç SHA + md5 kanıtı biletle).
- lint_i18n --strict 0 hata; py_compile temiz.
- Bağımsız code-reviewer onayı; bulgular kapanır.
- qc dalı CI yeşil (lint job'ları), ff-merge main, main CI yeşil.
- Prod'da SO/26-00087 commitment_date = 2026-12-10 20:27:50 olur.

## Execution
- Workspace: C:\work\20-projects\odoo\wt-intercompany-delivery-date
  (branch qc-intercompany-delivery-date, başlangıç 720c5bf) — active.
- Backlog dosyası bu repoda commitlenmez (aksi turlar deseni).
- İmplementer: general / muse-ember-1.1 / ses_d763907d0ffefbrIHTcDYM92hu
  (2026-12-18 başlatıldı, görev: kod+test+migration+commit, push yok).
- Tur 1: araç kesintisi, düzenleme yok. Tur 2: staging fields_get kanıtı
  toplandı (qty_received stored; float_compare deseni purchase modülünde
  mevcut; tamamlanma kuralı: receivable satırlar service hariç, hepsi
  qty_received >= product_qty + en az bir done alım irsaliyesi; tarih =
  max(date_done)). Tur 3: uygulama başlatıldı.
- Teslim commit: c09c2aa077b8a03443cc36ff19bfd20d66f0f037 (5 dosya,
  +281/-1). Kapılar: py_compile OK, lint_i18n --strict 0 hata,
  check_manifest_bump exit 0. Testler yazıldı, koşu staging'de yapılacak.
- Reviewer: code-reviewer / muse-ember-1.1 /
  ses_d76367a38ffeJtzwzBcgU5dysk (salt-okunur, c09c2aa diff'i).
- Düzeltme commit'i (amend): ee766d78ee7ac6275bf57e9c460cef754b87a33c
  (5 dosya, +473/-1; baza göre version 19.0.1.3.5 -> 19.0.1.3.6;
  check_manifest_bump amend durumunda belgeli SKIP_MANIFEST_BUMP=1).
- Review hükmü: APPROVE-WITH-FIXES. Kabul edilen bulgular: (B1) yalnız
  service dışlanınca depolanamayan satır tamamlanmayı kilitliyor ->
  `is_storable` filtresi + karma satır testi; (B2) legacy yön + migration
  + hata izolasyonu testleri yok -> 3 test; (M1) migration'da çözümleme
  try dışında + çoklu SO'da yanlış satış logu; (M2) iptal/taslak SO'lar;
  (M3) tarih eşitlikleri zamanlama ile geçebilir -> deterministik sabit
  tarih iddiası + invalidate; (S1/S2) ölü kod temizliği. Bilinen
  sınırlama (kod yok): PO satır miktarı sonradan azaltılırsa damga yine
  alım onayı tetiğine bağlı.
- Tekrar inceleme hükmü: APPROVE-WITH-FIXES (fix = yalnızca staging
  koşu kanıtı; kod değişikliği gerekmez). B1/B2a/B2b/B2c/M1/M2/M3/S1/S2
  hepsi PASS; küçük notlar: karma satır testi service satırı kullanıyor
  (eski filtre de dışlıyordu, regresyon pini zayıf ama kod doğru),
  hata izolasyonu testinde mock çağrı iddiası yok.
- Staging koşusu 1 (verification worker ses_d76309dcdffef3MX1kU5mC5lKg):
  ağaç blob-md5 ile ee766d7 birebir kanıtlı. Sonuç: sınıf setUpClass'ta
  düşüyor (satır 24, ref_company_ids yazımı, res_company_name_uniq
  'My Company') — ee766d7 ile değişmemiş önceden var olan gizli kusur;
  20 test tanımlı, 0 koştu, 1 fixture hatası. Temizlik doğrulandı
  (DB drop + /tmp EMPTY). Düzeltme: setUpClass'a buyer flush_model()
  (repo emsali yok; yalnız test dosyası), amend ->
  1515508f40aa1ac90bcb6a3034a0f8fba0698f3e.
- Staging koşusu 2 (1515508): blob-md5 tam eşleşme, yine aynı
  UniqueViolation (satır 28) — flush_model yetersiz, sonraki yazımlar
  da flush tetikleyip şirket 2'yi varsayılan şirket değerleriyle
  güncelliyor; 0/20 test. Orkestratör sunucu temizliğini yaptı
  (DB + /tmp boş doğrulandı). 2. fixture düzeltme turu: adım adım
  flush/invalidate veya partner-önce kuruluş + çekirdek test emsali.
- Kök neden: ref_company_ids ters One2many (partner_id üzerinden);
  `|=` yazıları ortaklık değil partner takası yapıyor, iki şirket aynı
  partnere kalıp delegated isim çakışıyor. Düzeltme (Candidate B):
  iki yazı da silindi, çekirdek emsal stock/tests/test_multicompany.py.
  Commit d803a93fd309c2d5241c8d324114c26ac379e671 (amend). Reviewer
  delta hükmü: APPROVE. Staging koşusu 3 turda.
- Staging koşusu 3 (d803a93): fixture düzeltmesi çalıştı, 20/20 test
  koştu: 8 PASS, 1 FAIL (legacy: OCA SO oluşturmadı), 11 ERROR.
  Kümeler: (A) stock.move.line.product_uom_qty AttributeError x7
  (yardımcı alan hatası, biri önceden var olan testte); (B) legacy
  FAIL; (C) önceden var olan 4 kırık test (line_removed x2,
  no_duplicate_on_second_confirm, product_change — CI hiç koşmamış).
  Sunucu/local temizlik orkestratör tarafından doğrulandı.
  Düzeltme turu uygulayıcıda.
- Run #3 düzeltmeleri (yalnız test dosyası, amend ->
  5d6cffffa7fdd80c7bc6764a81d16ce39c6e2cc1): (A) 8 sitede
  move_line.move_id.product_uom_qty; (B) legacy testte
  seller.write({so_from_po: True}) (OCA kapısı, varsayılan False);
  (C) 4 önceden var olan test çekirdek-19 korumasına göre yeniden
  yazıldı (ikinci confirm UserError + idempotent guard, onaylı
  satır unlink UserError x2, product write UserError) —
  üretim kodu değişmedi. Staging koşusu #4 + reviewer delta turda.
- Reviewer delta hükmü (5d6cfff): APPROVE-WITH-FIXES — tek fix:
  test_product_change_updates_draft_purchase docstring'i (satır 310)
  güncel davranışla çelişiyor. Koşu #4 bitince tek satır amend +
  son SHA üzerinde kısa tekrar koşusu (kanıt zinciri temizliği).
- Staging koşusu 5 (9249241a8e9022ce93b7dd4ccb32554652c6799d): YEŞİL
  20/20 PASS, temizlik doğrulandı. Reviewer final delta: APPROVE.
  qc CI: GREEN (run 50527563886).
- Main kayması (1974f7cb, intercompany'ye dokunmuyor) üzerine rebase:
  yeni SHA 3d988a840d492d236f04a7aec2cc7b4d4354e0a2, 5 dosya blob
  kimliği bağımsız doğrulandı (9249241 ile aynı). Rebased qc CI:
  GREEN (run 50528077767). Sırada: kullanıcı main-push onayı ->
  ff-merge main -> main push + wait_ci -> prod upgrade sonrası
  SO/26-00087 kontrolü.
- Staging koşusu 4 (5d6cfff): 20 koştu, 12 PASS, 5 FAIL + 3 ERROR.
  Eski 13 testin 12'si PASS (out_first FAIL dahil cluster A/B/C
  düzeltmeleri çalıştı). Kalan 8 hata yeni testlerin stok akışı
  yardımcılarında (picking done'a ulaşmıyor: assigned/confirmed;
  3 testte delivery-first UserError). Docstring fix'i de bu turda.
  Sunucu/local temizlik orkestratörce doğrulandı.

## Closure (2026-12-19)
- ff-merge main + push: 3d988a840d492d236f04a7aec2cc7b4d4354e0a2.
  Main CI GREEN (run 50528691596). Manifest 19.0.1.3.5 -> 19.0.1.3.6.
- Workspace: wt-intercompany-delivery-date RETAINED (git kaydı düştü,
  dizin Permission denied kilitli; içerik main'de, kayıp yok). Sonraki
  oturumda dizin kaldırma tekrarı. Dal local+remote silindi.
- Prod doğrulaması KULLANICI upgrade'i sonrası: Apps >
  Matia Intercompany Transfer > Upgrade; ardından SO/26-00087
  commitment_date = 2026-12-10 20:27:50 beklenir.
- Ders: ref_company_ids ters One2many — yazmak partner takası yapar
  (bkz. ctx_memory CONSTRAINTS kaydı).
