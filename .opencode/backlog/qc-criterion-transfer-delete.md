---
id: qc-criterion-transfer-delete
title: Kriter kütüphanesi TR eksikleri + kullanılıyorsa aktarımsız silme yasağı (transfer sihirbazı)
kind: implementation
status: done
---

## Objective
1. Kriter Kütüphanesi sayfasında Türkçe görünmeyen yerleri düzelt.
2. Bir kriter herhangi bir planda kullanılıyorsa silinmesine izin verme;
   önce plan satırlarını var olan bir kritere aktaran sihirbazı sun.

## Keşif bulguları (2026-12-28)
- `lint_i18n.py` 0 hata veriyor; eksik occurrence'lar: `Criterion` msgid'inde
  `field_..._qc_criterion__name`, `Target Value`'da `__target_value`,
  `Active`'te `__active` ve kriter search görünümü yok. Alan başlıkları bu
  yüzden EN kalıyor (çeviri kayıt bazında uygulanır).
- `qc_criterion.py`'de unlink koruması yok; `plan.line.criterion_id`
  `ondelete="set null"` — silince satır boşta (kriter_id boş) kalıyor.
- Plan satırı `write()` onaylı/pasif planı kilitli sayar; yönetici
  `qc_allow_frozen_lines` bağlamı bypass eder (mevcut desen).

## Kullanıcı kararı (2026-12-28)
Sihirbaz + tüm planlar: formda/listede "Transfer and Delete" butonu;
yönetici aktif var olan kriter seçer; TÜM plan satırları (onaylı
revizyonlar dahil, chatter notuyla) seçilen kritere aktarılır —
satır adı+hedefi, onchange desenindeki gibi seçilen kriterin
varsayılanlarıyla yenilenir; sonra kaynak silinir. Aktarımsız doğrudan
silme `UserError` ile engellenir.

## Acceptance
- Kütüphane sayfasında Criterion/Target Value/Active (liste+form+search
  filtre) TR; lint_i18n 0 hata; yeni bütün string'ler EN kaynak + tr.po.
- Kullanımdaki kriterin doğrudan `unlink()`'i kullanımdaki satır/plan
  sayısını bildiren UserError ile durur; kullanılmayan silinir.
- Sihirbaz: kaynak readonly, hedef aktif ve kaynak dışı zorunlu, kullanım
  bilgisi görünür; onay = aktar + sil + pencere kapanır. Hedef= kaynak veya
  pasif/silinmiş hedef reddedilir.
- Plan satırı criterion_id help metni yeni davranışa göre güncellenir.
- Yeni testler: bloklu unlink, kullanılmayan unlink, sihirbaz aktarımı
  (ad+hedef yenilenir, kaynak silinir), geçersiz hedef reddi.
- Manifest bump 19.0.1.3.497 -> 498, yalnız `matiamobility_qc/` yolları commit.

## Execution
- Worker: general, sessionID `ses_d432dfc70ffeFusYLlt1MTtADv` (2026-12-28 başlatıldı)
- Tur 1 (inceleme): yalnız okuma, dosya değişmedi (HEAD 4c02b20 teyitli). Aynı oturum uygulama turuna gönderildi.
- Tur 2: qc_criterion.py koruması + wizard modeli/görünümü yazıldı; kablolama/test/commit kaldı, aynı oturum devam ediyor.
- Tur 3: butonlar, ACL, manifest bump 498, help metni yazıldı; tr.po + test + commit kaldı, aynı oturum devam ediyor.
- Tur 4: tr.po tamamlandı; üst lint koşusu 0 hata / 5 mevcut uyarı. Test + doğrulama + commit için aynı oturum son tura gönderildi.
- Teslim commit'i: `3e0cfef` (push edilmedi). py_compile/XML/lint/bump PASS (implementer kanıtı).
- Reviewer: code-reviewer, sessionID `ses_d432b5eb6ffedESUUJg3FTIYP0`, incelenen SHA `3e0cfef`.
  - BLOCKING 1: wizard `criterion_id`/`plan_count` field_description occurrence'ları yok → düzeltme turuna verildi.
  - BLOCKING 2: test eksikleri (silinmiş hedef, bulk unlink, manager'lı onaylı-plan aktarımı) → düzeltme turuna verildi.
  - Kozmetik (kabul): replacement domain'ine kaynak hariç + aktif filtresi. Reddedildi: çevrilmiş metin gömme (mevcut onchange deseniyle aynı, kapsam dışı).
- Düzeltme commit'i: `54b550a` (bump 499, 3 yeni test, 2 occurrence, domain). Aynı reviewer'a corrective diff incelemesine gönderildi.
- Reviewer düzeltmeyi KAPATTI (2 BLOCKING de statik olarak kapandı, yeni bloklayıcı yok). Açık not: Odoo testleri henüz koşulmadı.
- Push denemesi: non-fast-forward — remote main `b034f24`'e ilerlemiş (qc 19.0.1.3.511). Senkron: izole worktree'de cherry-pick + tek commit + bump .512, sonra reviewer re-review, sonra push. Local main checkout dalı ıraksayacak (kirli unrelated dosyalar nedeniyle reset YAPILMAYACAK).
- Senkron commit: `40d4ab9` (base b034f24, sürüm 19.0.1.3.512, lint 0/5, hook PASS). Worktree: `matiamobility-qc-sync` (branch tmp/qc-criterion-sync). Aynı reviewer'a re-review gönderildi.
- Reviewer senkron diff'i onayladı (blocking yok). Push: `40d4ab9` -> origin/main (2026-12-28 ~13:33 UTC pull). Staging installed_version 19.0.1.3.512 doğrulandı (odoo_staging MCP). Prod: kod diskte, upgrade manuel (Apps).
- Staging test koşumu: TestQcCriterionTransfer 9/9 test koşuldu, FAIL/ERROR satırı yok, koşum normal bitti.
- DB TR kapsama (check_tr_db_coverage.py, staging): criterion + wizard iş alanları gap listesinde yok (yalnız çekirdek teknik alanlar); genel ACTIONABLE-PO-OK-GAPS=102 önceden var olan kapsam dışı kayıtlar.
- Local main checkout `origin/main`'e hizalandı (HEAD 40d4ab9, qc temiz; unrelated kirli dosyalar korundu), sync worktree kaldırıldı, yedek stash düşürüldü.
- Prod: manuel upgrade bekliyor (Apps > matiamobility_qc > Upgrade).

## Bugfix turu (2026-12-28, canlı hata)
- Kullanıcı: "Aktar ve Sil"e basınca `Missing required value ... replacement_id` hatası.
- Kök neden: `action_open_transfer_wizard` sihirbazı zorunlu `replacement_id` olmadan `create()` ediyordu; testler opener'ı kapsamıyordu.
- Düzeltme: virtual record (context default_criterion_id, res_id yok) + opener regresyon testi + bump .513. Worker: aynı implementer oturumu.
- Fix commit `84a046e` push edildi; reviewer onayladı (blocking yok). Staging 19.0.1.3.513'e upgrade oldu; TestQcCriterionTransfer 10/10 PASS (opener testi dahil). Hata `log_error` ile kaydedildi; ders Magic Context #111'e işlendi. Prod upgrade'i hâlâ manuel.

## Revizyon: sihirbazda kullanılan ürünler listesi (2026-12-28)
- Kullanıcı isteği: aktarım sihirbazında kriterin kullanıldığı planların listesi, alt alta sıralı, ürün adı olarak görünsün.
- Uygulama: `used_plan_products` Text compute alanı (tekil ürün adları, alfabetik, newline) + formda group altında gösterim + test + bump .514.
- Teslim: senkron commit `7e279b0` (base 8c29cc7, final sürüm 19.0.1.3.519) push edildi; reviewer onayladı. Staging .519'a geçti; TestQcCriterionTransfer 11/11 PASS. Local main origin ile hizalı (HEAD 7e279b0, qc temiz), sync worktree kaldırıldı.
- Workspace: ana checkout, başlangıç SHA 4c02b20 (qc ağacı temiz)
