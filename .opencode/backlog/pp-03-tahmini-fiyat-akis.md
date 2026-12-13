---
id: pp-03-tahmini-fiyat-akis
title: Tahminli fiyatla PO onayla + mal kabul kilidini kaldir
kind: implementation
status: done
priority: high
scope: matiamobility_purchase (PO + mal kabul)
---

## Entegrasyon (orchestrator 2026-11-26) — TAMAMLANDI, status → done
- Hedef basi sabit `0a3f986` (origin/main ile esit, senkron gerekmedi); fast-forward `0a3f986..2af247c` (4 commit, force YOK).
- Kapilar merge-SHA'da tekrar yesil: py_compile=0, lint_i18n 0/0, bump temiz, error-log temiz; calisma agaci temiz.
- Push main: `0a3f986..2af247c` (origin/main = `2af247c` teyitli). Bump YOK → staging otomatik `-u` tetiklenmez (test-only; `-u` gerekmez).
- Temizlik: dal local+remote silindi, `pp03-validate` + `pp03-integrate` worktree'leri kaldirildi (non-force, exit 0); delil (SHA + kapi sonuclari) bu bilette; branch icerigi main'de.
- Staging teyidi: operasyonel kabul (onay/kabul bloksuz) pp-01 staging olcumleriyle kanitli; bu degisiklik test-only oldugu icin ek staging `-u` YOK.
- Acik birakilan: `fix-po-receipt-status-assert` (pre-existing) + `ci-test-tags-purchase-gap` (siralama: once receipt-status duzeltmesi).

## Execution (orchestrator 2026-11-25)
- Zemin kesfi TAMAMLANDI: explore, session `ses_deb968a34ffeoyncuPOeyxLaEP`, salt-okunur, repo rev `0a3f986` (prefix tuttu).
- Bulgular (rapor session'da):
- IMPLEMENTASYON TAMAMLANDI (session `ses_deb83f6e2ffe1Ww4ihOaov7Xcn`): dal `feat/pp-03-estimated-price-flow`, commit `fd1ba17` (test-only: 10 TransactionCase + `__init__` import + errors-log 2 hunk; davranis degisikligi YOK; bump YOK → staging -u tetiklemez). Kapilar lokal yesil (py_compile, lint_i18n 0/0, bump temiz, error-log temiz); TransactionCase CI'da kosacak.
- REVIEW (1. tur): bagimsiz code-reviewer, session `ses_deb7d8264fferUj6UU4f3Mqh0X` — 3 BLOCKING bulgu (tumu test-tarafi; uretim-kodu temiz, Odoo 19 kurallari dogru, fixture komutlari dogru):
  - B1 (correctness): `test_10` beklentisi (`delta 1.0`) implementasyonla celisiyor (`per_unit=2` → `delta_finished 2.0`; `res_oversupply_wizard.py:340-373` + `stock_picking.py:82-83,134-153`). Cozum: test-only kapsamda testi implementasyonla esitle (`per_unit=1.0` BOM veya beklenti duzeltmesi); uretim-kodu degisikligi bu biletin disi.
  - B2 (coverage): `test_06/07/08` yalniz draft-source dalini piniyor (`purchase_order.py:886-976`); confirmed-source dali (`:804-885`) kossuz. Cozum: 1-2 confirmed varyant test ekle.
  - B3 (fragile fixture): `test_10`'da olu `hasattr(_get_subcontracting_resupplies)` dali + internal operation type ensure YOK (HOT 2026-11-20 deseni). Cozum: olu dali sil + ensure desenini kopyala.
  - Polish (non-blocking): olu `hasattr` kaldirma (B3 ile ayni editle kapanir).
- TAKIP-REVIEW (2. tur, `fd1ba17..cf69bab`): B1/B2/B3 KAPANDI; yeni kural/fixture ihlali YOK → "takip temiz, entegrasyona uygun".
- DUZELTME TAMAMLANDI (`cf69bab`) + TAKIP-REVIEW TEMIZ (yeni blocking yok) + BRANCH PUSH EDILDI (`origin/feat/pp-03-estimated-price-flow`).
- CI (1. deneme, run 45701488457): 3 job da HIC BASLAMADI — billing/kota ("recent account payments have failed or spending limit"). Kod hatasi DEGIL. `wait_ci` NOT GREEN. Merge YOK.
- YEDEK PLAN: sunucuda manuel test. Ilk worker `ses_deb75213fffeIjYfkl3s9vB5YJ` STALLED (iki follow-up'a ragmen ilerlemedi; orchestrator SSH ile ps/tmux/tmp/DB izi OLMADIGINI dogruladi, 2026-11-26). Recovery icin birakildi, uzaktan yazma yapmiyor.
- DEVRALMA-2 TAMAMLANDI (`ses_de94a7bcbffejghqxI7MPV5lUW`): temizlik teyitli (DB'ler drop, /tmp silindi; prod'a dokunma yok).
- KRITIK UYARI (metodoloji): sunucudaki test dosyasi commit blob'undan FARKLIYDI (md5 `3bb6ccf4…` vs `a13509ea…`); worker kopyadaki IndentationError'u "elle duzeltmis", branch'e islememis, dosyayi silmis. Sonuclar `cf69bab`'in bayt-bayt karsiligi DEGIL → RUN2 hukmu gecersiz sayilir; temiz kopyayla tekrar kosulacak. Ders: yama-sha eslesmesi yetmez, calisan agacin md5'i de dogrulanir; "elle duzeltme" YASAK (bulgu branch'e islenir, tekrar kosulur).
- RUN1 (exact CI, `ci_manual_pp03`): base ✓ manufacturing ✓; qc 12 error (quarantine_submit 2 + reporter_pool 3 + rework_lot_close 7; ilk hata AccessError→UserError zinciri, fixture yetki/ensure izlenimi). pp-03 diff'i qc'ye DOKUNMUYOR → bu error'lar bu change set'ten kaynaklanamaz (main baseline ayri takip).
- RUN2 (purchase, `ci_manual_pp03_purchase`): 27 testte 3 failed + 1 error; pp-03'un 12 testinden 8 YESIL, 4 kirmizi: test_09 ERROR (Conversion disabled for company), test_10 FAIL (PO RES transferi olusmamis), test_11 FAIL (`10.0 != 77.5`), test_list_view FAIL (`receipt_status` arch uyumsuzlugu, pp-03 disi olabilir).
- Eski worker raporu (`ses_de9566715ffeVmm9DnsKQpNJo4`, tamamlandi): md5 farki TRANSFER artifaktiymis (base64 bozuk → scp ile degistirilmis); ama md5 hala blob'dan farkli → hukumsuzluk karari suruyor. KRITIK EK BAGLAM: sunucu addons `6aeba3f` (qc `3.248`) dal tabani `0a3f986`'dan BAYAT — qc 12 error + receipt_status FAIL bu bayatliktan olabilir; test_10/test_11/test_09 da etkilenmis olabilir. SONUC: tekrar kosusu tum modullerde dal-tabani kodla yapilacak (yalniz test dosyasi yamasi degil). test_11 icin "gercek davranis farki, kod incelemesi gerekir" notu implementer teshisine devredildi.
- TEŞHİS TAMAMLANDI (implementer `ses_deb83f6e2ffe1Ww4ihOaov7Xcn`, dokunma yok): repo bütünlüğü OK (md5 blob ile birebir; RUN2 kopyası worker-artifaktı). 4/4 TEST-TARAFI/PRE-EXISTING, üretim değişikliği YOK:
  1. test_09: fixture ülke/kategori pinlemiyor (US/FG ambient'te düşer) → non-US + non-FG pinle.
  2. test_10: RES `po.picking_ids` içinde aranamaz (fason MO ham hareketi) → `purchase_order.py:141-153` origin-bazlı aramayı kopyala.
  3. test_11: kırılgan post-confirm rewrite → hedefi baştan `other` ürünle kur, rewrite adımını sil.
  4. test_list_view: PRE-EXISTING pp-03 dışı (tek-tırnak xpath vs çift-tırnak assertion; CI'da hiç koşmamış) → ayrı bilet.
- DÜZELTME TUR-2 TAMAMLANDI (`4981344`): test_09 pin + test_10 origin-arama + test_11 sadelestirme (test-only; bump YOK). Kapilar lokal yesil (py_compile, lint_i18n 0/0, bump temiz, error-log 155).
- TAKIP-REVIEW (3. tur, `cf69bab..4981344`): 1/2/3 KAPANDI; kural/fixture/bump temiz → "takip temiz, manuel kosuya uygun".
- TEMIZ-KOPYA MANUEL KOSU TAMAMLANDI (`ses_de942a5f7ffehZb4RnEwJwIgEG`): md5 BIREBIR (251/251 dosya; CRLF tuzagi `git -c core.autocrlf=false -c core.eol=lf archive` ile asildi, elle duzeltme YOK). RUN1: 214 test, 0 failed + 12 error (qc pre-existing 12, pp-03 disi). RUN2: 27 test, 1 failed + 1 error; pp-03'un 12'sinden 11 YESIL.
- KALAN 2 KIRMIZI: (1) test_10 ERROR `Conversion is disabled for this company` — fixture (sirket UoM-conversion ayari kapali), test-tarafi; (2) test_list_view FAIL — pre-existing, ayri bilet (`fix-po-receipt-status-assert`).
- TEMIZLIK YAPILDI (2026-11-26): DB'ler drop + /tmp/ci-manual-pp03 + tar/sh silindi, `ci_manual%` 0 satir; prod'a dokunma yok, restart yok.
- DÜZELTME TUR-3 TAMAMLANDI (`2af247c`, test-only): test_10 TR + non-FG pin (test_09 deseni; ambient US hipotezi dogrulandi). Kapilar yesil.
- KISA TEKRAR KOSUSU YESIL + FINAL DOGRULAMA YESIL (`ses_de92e6193…`): main `3d329fd` dal-tabani agac (252/252 md5 birebir; staging deploy agaci zaten esit) + DB `ci_manual_final`; `--test-tags /matiamobility_purchase` → **27 test 0 failed + 0 error** (pp-03 12/12 + duzeltmeli receipt-status + oversupply/multi). Graceful stop.
- TEMIZLIK YAPILDI (2026-11-26): DB drop + /tmp + log silindi, `ci_manual%` 0; prod'a dokunma yok, restart yok.
- ENTEGRASYON BASLADI: `pp03-integrate` worktree'de fast-forward + kapi tekrari + push main. Scratch temizligi orchestrator yapacak.
- 07:11 CANLI TESIT: devralan worker gercekten kosuyor (`ps`: `bash /tmp/ci-manual-pp03/run.sh` + `odoo-bin -d ci_manual_pp03 -i ... --test-enable`; DB + /tmp mevcut). Model tercihi degismedi (free model ile devam ediyor, yarim kosumu bozma).
- 2026-11-26 KULLANICI: kredi alindi, artik `opencode-go/muse-spark-1.3-contributor` kullanilabilir — yeni alt ajanlarda (pp-04/pp-05/pp-06) bu model acikca verilecek; variante `xhigh` karmaşık islerde.
- CI KAPISI BOSLUGU (2026-11-26): workflow `--test-tags` yalniz base/qc/manufacturing → purchase testleri SECILMIYOR. Worker'a ek kosum talimati verildi (`--test-tags /matiamobility_purchase`, yeni DB `ci_manual_pp03_purchase`). Ayrica yeni bilet `ci-test-tags-purchase-gap` acildi (pp-03'ten bagimsiz, kod degisikligi bu bilette DEGIL).
- KULLANICIYA NOT: GitHub billing/kota duzeltilmeden Actions kosmaz (odeme/spending-limit kullanici aksiyonu).
- Orchestrator dogrulama (2026-11-26): `powershell -File scripts/lint_error_log.ps1` → 153 veri satiri, 0 [auto], [OK] temiz, EXIT=0. pp-02 Ek cevabi icerigi: `plans/pp-02-muhasebeci-ek-sorular.md` (PPV hesap kodu/yeni alt hesap; tevkifat-OTV tabani; negatif-farkta sigani-uygula). Cevap gelmeden pp-04/pp-05 KAPALI.
- Worktree lifecycle (2026-11-26 koordinasyon): `pp03-validate` (detached `cf69bab`, temiz) KALDIRILDI — Git native non-force `git worktree remove`, exit 0; delil (SHA + 4 kapı sonucu) bu bilette saklı, branch/commits korundu. `pp03-integrate` (`main` @ `0a3f986`) RETAINED — manuel test YESIL olursa fast-forward + kapı tekrarı + push main için; next step entegrasyon. Diğer eski worktree'ler bu orchestration'a ait değil (unknown ownership) → dokunulmadı.
- Entegrasyon hazirligi (2026-11-26): ORIGINAL checkout `main` yerine `feat/pp-03-estimated-price-flow` uzerinde (worker dal acti). Temiz dogrulama worktree `.../pp03-validate` → py_compile=0, lint_i18n 0/0, bump=0, error-log=0, git status TEMIZ (artik kaldirildi). Entegrasyon worktree `.../pp03-integrate` main @ `0a3f986` — manuel test YESIL olursa fast-forward `cf69bab` + kapilar tekrar + push main.
- Aciklar: `test_10` RES-zincir varsayimi CI'da teyit; errors-log sibling prepend commit-disi (unstaged); discovery girdisi eklenmedi → orchestrator ekleyecek.
- Kapasite: 1/3 aktif. Next: review → branch push + CI (wait_ci) → merge+push main.
  - Modde `action_confirm`/`button_confirm` override YOK; fiyat guard'i yok. IN receipt validate yolunda modul guard'i yok (`stock_picking.py:23` yalniz RES yakalar).
  - Ayri tahmini-fiyat alani YOK (`x_estimated_price`/estimated 0 isabet); tek fiyat tasiyici `price_unit` + wizard fallback'leri (`0.0`/supplierinfo) zaten sifir-toleransli.
  - Oneri (karar pp-01'in): tahmini fiyat `price_unit`'te tasinsin; ayri alan yalniz denetim-izi istenirse (maliyet: 4 tasima noktasi + i18n + stored-ise bump).
  - Test boslugu kapandi: 10 yeni davranis testi (`tests/test_pp03_estimated_price.py`); mevcut 2 test dosyasi aynen.
- Next: review + CI yesili → merge+push main → staging cekimi (bump yok, `-u` tetiklenmez; testler CI'da) + TR/EN teyit.

## Objective
Fiyat bilinmese de PO onaylanabilsin ve mal kabul fiyat yuzunden beklemesin; RES/MO zinciri ayni gun yuruyebilsin.

## Acceptance
- PO, 0 veya tahmini fiyatla onaylanabiliyor; fiyat bos/0 diye onay veya mal kabul bloklanmiyor (TR/EN mesaji).
- Tahmini fiyat alani karari uygulanmis: ya `price_unit` tahmini tasir ya da ayri `x_estimated_price` + senkron kurali (pp-01 onerisine gore; cift-kayit yok).
- Mal kabul sonrasi RES (fason) ve ic MO acilabiliyor; mevcut `matiamobility_purchase` shortage/convert akislari bozulmuyor.
- Kapi: `lint_i18n --strict` 0, `check_manifest_bump` temiz, ilgili testler yesil; staging `-u` sonrasi TR/EN teyit.

## Notes
- Stored alan varsa bump + pes-pese upgrade (deploy penceresi kurali).
- Stok hareketi test amacli degilse yok; 15'e yazma yok, prod'a dokunma yok.
- Bagimlilik: pp-01 onerisi (alan karari) + pp-02'nin bloke edici kismi yoksa baslanabilir.
