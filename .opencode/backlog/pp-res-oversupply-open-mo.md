---
id: pp-res-oversupply-open-mo
title: RES oversupply: backorder zincirinde tek açık fason MO seç, yanıltıcı mesajı düzelt
kind: implementation
status: done
module: matiamobility_purchase
---

## Objective
RES oversupply akışında PO satırının fason MO seçimi, backorder zincirindeki
(done/kapalı parçalar + tek açık parça) tek AÇIK MO'yu bulmalı; hiç açık MO
yoksa veya birden fazla açık MO varsa dürüst mesaj vermeli. Kısmen alınmış
satırda (qty_received > 0) büyütme bloklanmamalı (açık tek MO şartıyla).

## Bağlam (prod kanıtı, 2026-12-28)
- Vaka-1 M3E2PB10: PO/26-00077 satır 1433, 88/88 alınmış; MO'lar SBC/26-00803
  (76, done) + SBC/26-00857 (12, done). RES/26-00483 move 52199 M3E2MN06
  demand 12 quantity 20. Mesaj: "Subcontract MO for [M3E2PB10]... was not
  found; close it manually." → yanıltıcı (MO var, ikisi de kapalı).
- Vaka-2 M3S1PB02: PO/26-00077 satır 1452, 35 adet, 12 alınmış; MO zinciri
  SBC/26-00822-002 (5, done) + -004 (7, done) + -005 (23, confirmed/açık).
  RES/26-00485 move 53921 M2S1WN03 demand 18 quantity 24. Kullanıcı 24+
  göndermek istiyor; kod len(mos)!=1 + qty_received>0 guard'larıyla blokluyor.
- Noktalar: matiamobility_purchase/models/stock_picking.py:162-209
  (button_validate ön-kontrol), res_oversupply_wizard.py:871-894
  (action_confirm guard'ları), _collect_oversupply aynı dosyada satır 179+.

## Acceptance
1. Ortak helper (örn. `_open_subcontract_mo`) iki noktada da aynı mantığı
   kullanır: satırın is_subcontract move'larının orig production_id'leri
   içinden state in (confirmed, progress) olanları seçer.
2. Tam 1 açık MO → wizard büyütme planı kurulur; qty_received > 0 olması
   tek başına bloklamaz (kısmen alınmış satır büyütülebilir).
3. 0 açık MO → net mesaj: ürün adı + "(satır tamamen alınmış / MO'lar kapalı)"
   anlamı; mevcut yanıltıcı "was not found" msgid'i bu yoldan kalkar.
4. Birden fazla açık MO → ayrı, net mesaj.
5. Mesajlar kaynakta EN, i18n/tr.po'da TR; `python scripts/lint_i18n.py` 0 hata.
6. Manifest bump (matiamobility_purchase version +1) aynı commit'te.
7. Oversupply testleri varsa genişlet (backorder zinciri + kısmen alınmış
   satır senaryosu); yoksa hedefli TransactionCase ekle. py_compile temiz.
8. Review: bağımsız code-reviewer onayı; corrective diff'ler gözden geçer.

## Execution
- Worker: general (implementasyon) — sessionID: ses_d44433653ffeb3fA9sXHze40Gd
- Reviewer: code-reviewer (fresh session) — kaydedilecek.
- Workspace: worktree `C:\Users\enes\.local\share\opencode\worktree\9311e7\res-oversupply-open-mo`
  (opencode worktree_create). Base SHA: f09775f (main). Worker branch:
  fix/res-oversupply-open-mo (worktree içinde açacak).
- Workspace: retained — worktree_remove `permission.rejected` (edit yetkisi
  yok); branch `fix/res-oversupply-open-mo` tip 35e1ea8 remote main'de güvende,
  worktree dizini `...\9311e7\res-oversupply-open-mo` elle temizlenebilir.
- Durum: done.
  HEAD=f09775f doğrulandı), kod henüz yazılmadı. Tur-2: helper + iki guard
  noktası yazıldı (unstaged, worktree'de), docstring güncellendi; i18n/bump/
  test/commit kaldı. Tur-3: kod+i18n+bump+test yazıldı, lint_i18n strict
  0 hata, py_compile temiz; commit atılmadı. Tur-4: kritik bölgeler okundu,
  AST doğrulama 4/4 PASS; commit Temp'e yazma izni engeliyle atılamadı.
  Tur-5: `git commit -m` ile stage+bump kapısı+commit verildi.
- Commit: 80fb7b38a59fc8b5505289578e36883b609670bc (parent f09775f, tek commit,
  5 dosya +192/-48). Kanıt: lint_i18n strict 0/0, py_compile 0, AST 4/4 PASS,
  check_manifest_bump OK, hook geçti. Odoo testleri koşulmadı (yerel Odoo yok).
- Reviewer: code-reviewer sessionID ses_d44411e86ffe01EvcDkPkjZdcr (fresh),
  hedef 80fb7b3. Hüküm: DÜZELTME SONRASI ONAY.
  - BULGU-1 (blocking, correctness): action_confirm stale wizard'da eski
    mutlak wiz_line.new_mo_qty kullanıyor; helper ardıl MO bulursa PO sync
    sonrası karşılaştırma overshoot yapar (MO, alınmış miktar kadar fazla
    büyür). Fix: target = old_mo + delta_qty (UoM çevrimiyle) kullan.
  - BULGU-2 (blocking, kanıt): test_05–08 yalnız helper'ı sahte sınıflarla
    sınıyor; button_validate (kısmen alınmış satır planı) ve action_confirm
    (stale mo_id → ardıl MO) entegrasyon yolları testsiz. TransactionCase
    senaryoları eklenecek; koşu staging'de entegrasyon sonrası yapılacak.
  - Notlar (opsiyonel): sahte recordset dedup case'i; tr.po "was not found"
    occurrence satırları stale (runtime etkisiz); to_close MO blokajı ifade
    yaklaşık ama kabul edilebilir.
- Corrective commit: a328cec7f34198cbea2c408a53bc933b9a1b7977 (parent 80fb7b3).
  Bulgu-1: target_mo = old_mo + delta. Bulgu-2: TestResOversupplyOpenMo
  (test_09 kısmen alınmış satır, test_10 stale wizard overshoot'suz).
  Bump 19.0.1.9.27. Kanıt: lint 0/0, py_compile 0, bump-check OK, hook geçti.
- Corrective review (aynı reviewer): Bulgu-1 KAPANDI ✅. Bulgu-2 KAPANMADI ❌ —
  _setup_partial_chain split kurmuyor (button_mark_done + backorder adımı yok)
  ve comp stoğu yok (negatif stok bloğu RES'i durdurur); staging'de setup
  assert'lerinde takılır. Fix görevi implementer'a verildi (test_produce_wizard
  desenleri + conversion_block_reason pini). Hüküm: düzeltme sonrası onay.
- Corrective-2 commit 2f96a62 → rebase sonrası acf5e9f (base 10ba1ef),
  ff push ile origin/main. Reviewer son kontrol: stok/split/pin doğru,
  kalan engel yalnız koşu kanıtı.
- BULGU-2 KAPANDI: staging .37 koşusu test_09/test_10 YEŞİL (84 test paketi,
  oversupply sınıfında FAIL/ERROR yok; log /tmp/oversupply-test10.log).
  Reviewer nihai onayı verdi (ses_d44411e86ffe01EvcDkPkjZdcr). Final tip
  35e1ea869a069e64f6a924171652c239868770d8 (origin/main).
- PROD: installed_version 19.0.1.9.37 doğrulandı (odoo_19 MCP).
- STAGING KOŞUSU (2026-12-28, test-matia .28, --test-tags /matiamobility_purchase):
  test_09/test_10 ERROR — _setup_partial_chain IN receipt shortfall guard'ına
  takıldı ("Comp sent 0 + 0 at subcontractor of 1 required"). RES akışı
  pp03 deseninden sapıyor; kurgu düzeltmesi implementer'a verildi (fix-forward).
  pp04/pp05 FAIL'leri de vardı (landed-cost assert'leri) — diff kapsamı dışı,
  önceden var olma ihtimali yüksek, ayrıca izlenecek.
- Kurgu turları: .29 RES kısmi validate takılması → .30 _action_done assigned →
  .31 setUpClass JSON (kalıcı veri) → .32 sync dalı ardıl bırakmıyor (zincir
  elle kuruldu) → .33 action_assign kalanı şişiriyordu. 6. koşu (.33):
  zincir sayımına üçüncü in-house MO (WHTR/MO/26-02093) karıştı — assert
  PO line kümesine bağlanacak.
- PROD: installed_version 19.0.1.9.33 doğrulandı (kod fix'i .28'den beri
  main'de; .29+ yalnız test değişiklikleri).

## Evidence
- Keşif: prod salt-okunur okuma 2026-12-28 (odoo_19 MCP).
- docs/discovery.md sonuna iki vaka kaydı eklendi.
