---
id: qc-receipt-quarantine-flow
title: Satınalma girişi - karantina lokasyonu + QC pass ile stoğa alma akışı
kind: implementation
status: done
---

## Yürütme (orchestrator, 2026-12-24)
- Worker: general, session `ses_d5aba138affeebPEnVPMSgbx5a` (uygulama + statik kapılar + worktree commit, push yok).
- Worktree: `C:\Users\enes\.local\share\opencode\worktree\9311e7\qc-receipt-quarantine-flow`, branch `feat/qc-receipt-quarantine-flow`, baz SHA `9b8c86f`. Durum: active.
- Putaway doğrulandı (canlı staging çekirdek kaynağı): `stock.location._get_putaway_strategy(product, quantity=0, package=None, packaging=None, additional_qty=None)` (stock_location.py:297); `stock.putaway.rule` fields_get 16 alan. Lot parametresi 19'da yok.
- Plan: runtime QC lokasyonu (migration yok, stored alan yok), move-create redirect, yapısal gate ("quarantine" statüsü, manager bypass aşamaz), pass'te putaway hedefli draft release transfer, NCR aynen (sihirbaz kaynak = satır rafı).
- Sonraki adımlar: bağımsız review -> staging (ticket branch + manuel -u) uçtan uca test -> main merge + push (prod auto-upgrade kapalı, prod'a dokunulmaz).
- Staging: instance `test-matia` id `01a1ac89-990f-73f0-88b4-b4baaca51f50`; repo managed-module id `01a1a878-89b6-7197-8542-cd2b281500e4` (branch main); QC kurulu sürüm 19.0.1.3.433. Deploy yolu: branch push -> update_module_branch(feat) -> gerekirse ssh ile odoo kullanıcısı olarak manuel `-u matiamobility_qc` -> restart_instance; iş bitince branch main'e geri.
- Not: start-orchestrator-loop çağrısı session API hatası verdi (2026-12-24); loop kurulamadı, background bildirimleriyle koordinasyon sürecek.
- Tur 1 (keşif): worker workspace'i doğruladı, kod değişikliği yapmadan döndü (tool erişimi kesildi). tr.po deseni teyitli: `#. module:` + `#. odoo-python` + `#: code:addons/...:0`. Uygulama aynı oturuma follow-up ile devam ediyor.
- Tur 2 (keşif): worker yine kod yazmadan döndü (tool erişimi kapatıldı). Kritik bulgu: `ncr_line.py:348-367` `_onchange_product_id`, Stock/Spare scope dışı origin'i temizliyor — QC loc source'un UI onchange'de silinme riski, parent doğrulayacak.
- **Parent takeover (memory #98):** general worker iki turda da edit yapamadı; uygulama orchestrator tarafından aynı worktree/branch'te yapılıyor. Worker session `ses_d5aba138affeebPEnVPMSgbx5a` keşif notlarıyla kapalı.
- Uygulama: parent, commit `6b1118c` (12 dosya: qc_location.py yeni, qc_gate/stock_picking/qc_check/ncr_line/ncr_stock/ncr_create_wizard, test_qc_quarantine_flow.py yeni + lifecycle gate/validate-hide güncellemeleri, tr.po +3 kayıt, bump 434). Kanıt: py_compile OK, lint_i18n --strict exit 0 (5 önceden var olan test-fixture uyarısı), check_manifest_bump OK, pre-commit hook geçti.
- Review tur 1: odoo-reviewer hüküm "düzeltme gerekli" — #1 fail-open gate, #2 satır dest bypass, #3 nested enjeksiyon varsayımı, #4 fallback, #5 savepoint, #7 location yarışı (hepsi geçerli kabul edildi); #6 putaway imzası orchestrator kanıtıyla kapalı (canlı çekirdek stock_location.py:297). Yasak dosya ihlali yok (12 dosya listesi doğrulandı).
- Corrective commit `7bdf9a8`: fail-closed gate + satır dest denetimi, picking.create güvenlik ağı + nested satır rewrite, fallback kaldırıldı, savepoint, race-safe create, origin company filtresi. Ayrıca kullanıcı isteğiyle manager-only **Release from Quarantine** aksiyonu (karantinadaki malı denetimsiz putaway transferiyle çıkarma; plan pasifse yeni irsaliye zaten direkt stok). Bump 434->435, lint 0 hata. Branch origin'e push edildi (`feat/qc-receipt-quarantine-flow`).
- Review tur 2: ONAY (koşul: staging testleri yeşil + write-ACL riski gerçek rolle doğrulanmalı; sudo fix ile kapatıldı).
- Staging doğrulama (test-matia, 285 test): quarantine akışının tamamı başardı (karantinaya validate, direct-stock blok, kısmi+backorder, pass→putaway (lot+lot'suz), fail→NCR segregation karantinadan, manager skip-release, plansız unchanged). Kalan tek FAIL `TestNcrContextForgery.test_draft_create_allows_fully_reserved_stock` — kök neden staging config: tüm internal picking type'larda `reservation_method='manual'`, test confirm'de rezervasyon varsayıyor. Diff'ten bağımsız, önceden var.
- Staging ortam onarımları (test koşuları için): `res_partner.group_rfq/group_on` + `res_company.security_lead` DB default'ları eklendi (kısmi-registry at_install koşularında NOT NULL patlıyordu; kalıcı kod çözümü quarantine testleri post_install).
- Merge: origin/main ilerlemişti (operatör işi); merge commit `3b004f8` ile main'e push edildi (manifest 448). Staging tracked branch main, DB 448 kurulu, servis aktif. Prod'a dokunulmadı (auto-upgrade kapalı; kod diskte, upgrade ayrıca konuşulacak).
- Workspace: worktree kaydı kaldırıldı; dizin diskte kilitli kaldığı için retained (branch `tmp-merge-qc` == origin/main tipinde, `feat/qc-receipt-quarantine-flow` merged). Oturumlar ana repoya taşındı.

## Karar (kullanıcı, 2026-12-24): Yol B - Karantina lokasyonu
Mal kabul, planlı ürünlerde doğrudan stoğa DEĞİL karantina lokasyonuna
validate edilir. Giriş kontrol formu pass olunca ürün ana stoğa
alınır; fail olursa mevcut NCR akışı karantinadan çalışır.

## Kısıt (kritik): Putaway uyumu
Ürünler stoğa her zaman PUTAWAY kuralıyla ilgili rafa/lokasyona
depolanıyor. Akış buna uymalı: QC -> stock transferi ürünü ana stok
köküne bırakmamalı; hedef, putaway kurallarının önerdiği lokasyon
olmalı (kural çözümlemesi: ürün/lot bazlı putaway stratejisi).

## Mevcut durum (bu oturumda doğrulandı)
- Kapı bugün: planlı ürünlerde QC pass olmadan IN validate bloklu
  (stock_picking.button_validate + _action_done, qc_gate.py).
- Kontrol kaydı IN'e bağlı (picking_id), plan snapshot dondurulur,
  kısmi miktar kapsamı + concession köprüsü mevcut.
- NCR karantina altyapısı mevcut: ncr_location_id (warehouse bazlı),
  resolve, containment, lokasyon denetim sihirbazı
  (ncr_stock.py, ncr_location_audit). Yeniden kullanılabilir desen.

## Yapılacaklar
1. Karantina lokasyonu: warehouse altında, ana stok ağacının DIŞINDA
   konum (rezervasyonlar çekemesin). Mevcut NCR lokasyonundan ayrı
   QC lokasyonu önerilir (örn. WH/Quality Control).
2. Planlı ürünlerin mal kabul satır hedefi otomatik karantina:
   PO'dan irsaliye oluşurken (veya validate öncesi) satır
   location_dest_id = QC lokasyonu (yalnız aktif incoming planlılar).
3. Kapı değişikliği: karantinaya validate serbest; doğrudan stoğa
   validate planlı üründe bloklu. Kısmi kabul/backorder uyumu.
4. QC pass -> karantinadan stoğa transfer önerisi: hedef putaway
   kuralıyla çözülür; depo transferi onaylar (putaway adımı korunur).
   Fail -> mevcut NCR akışı karantinadan (return/scrap/rework).
5. IN formunda çip/not: "QC pass -> transfer #X" izi; Durum Takibi
   matrisindeki drawing/plan göstergeleriyle uyum.
6. Bildirim: pass/fail'de mevcut notify kurallarına bağlama.

## Kabul kriterleri
- Planlı ürün mal kabulü karantinaya düşer, ana stokta görünmez,
  üretim rezervasyonu çekemez.
- QC pass sonrası transfer putaway lokasyonuna iner, stok kullanılabilir.
- QC fail sonrası NCR akışı (iade/scrap/concession) karantinadan çalışır.
- Plansız ürünlerde akış değişmez (bugünkü gibi doğruda stoğa).
- Kısmi kabuller ve backorder bozulmaz; mevcut testler yeşil.

## Notlar
- Bu iş Faz A operatör akışından bağımsızdır; ayrı oturumda koşulacak.
- Önce çekirdek referanstan putaway kural çözümlemesini doğrula
  (stock.putaway.rule get_putaway_strategies / _get_putaway_strategies).
