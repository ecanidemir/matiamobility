---
id: inv-lot-guard-mo-planning
title: Lot guard MO planlama qty_producing yazimini blokluyor (WHTR/MO/26-00082 22->14)
kind: implementation
status: done
scope: matiamobility_inventory (stock_move_line guard) + matiamobility_manufacturing (mrp_production context) + testler
---

## Objective
Prod WHTR/MO/26-00082'de (39'luk emir, qty_producing=22) kullanici 14 yazmak
istediginde "Lot/Serial number is required for [M1MTRN03] Gear 1-Linear Motor
when quantity is greater than zero." hatasi veriyor. Planlama yazimi hatasiz
olacak; uygunluk kontrolu (Check Availability / run-scaled need) yazilan
14'e gore calismali. Uretim (Produce) kapilari aynen kalir.

## Kok neden (2026-12-18, prod salt-okunur teshis)
- MO id=121: product_qty=39, qty_producing=22, qty_produced=0, state=progress,
  finished tracking=lot. Bilesen M1MTRN03 id=299 tracking=lot.
- Bilesen move 576 (demand 39, unit_factor 1, picked): satirlar
  8348 qty=7 lot=242300 @18C picked; 8349 qty=8 lot=False @WHTR/Stock picked;
  9163 qty=7 lot=False @WHTR/Stock picked. Toplam 22.
- qty_producing degisimi cekirdekte `_change_producing` ->
  `_set_qty_producing` -> her bilesen move'da `_set_quantity_done(14)`:
  lotlu satir 7'yi alir, lotsuz 8349'u 8->7 gunceller, 9163'u siler.
  Bu planlama yazimi `matiamobility_inventory` lot guard'ina
  (`_check_lot_required_for_positive_qty`, 2026-12-17 eklendi) takiliyor:
  lotsuz pozitif satir = plan satiri, tuketim kaniti degil.
- Planlama akisi guard'dan eski ve kilitli: `mfg-serial-partial-plan`
  (lotsuz kismi miktar = yalniz planlama/cikti + uygunluk kontrolu; seri/lot
  zorunlulugu Produce aninda). `_matia_assign_partial_run` uygunluk
  kontrolunde satirlari dusurup raftan lotlu rezervasyonu kurar.

## Onerilen fix (context bayragi + karisik satir rebuild)
- Manufacturing: `_set_qty_producing` override'i tum planlama yazimini
  `matia_allow_lotless_planning` context'iyle sarar. `write()` override'i
  ayrica `qty_producing` vals'ta ise ayni bayragi tasir (form save'in
  move_raw_ids/move_line commands'i ayni env'de yazilir).
- Inventory guard: bayrak varsa iki dali da atlar (subcontracting exemption
  deseni). Bayraksiz manuel detay-satiri girisi bloklanmaya devam eder.
- Uygunluk kontrolu: kullanici ekran goruntusu (2026-12-18) mevcut lotsuz
  `WHTR/Stock` satirlarinin kalmasini istemiyor. `_matia_assign_partial_run`
  filtresi `not any(line.lot_id)` oldugu icin karisik (lotlu+lotsuz) move
  rebuild disi kaliyor ve lotsuz plan satirlari kalici oluyor. Filtre:
  lotlu satiri olup lotsuz pozitif satiri OLMAYAN move korunur (saf lot
  secimi); karisik move da rebuild'e girer (unreserve + run need kadar
  lotlu rezervasyon). Manuel tuketim (manual_consumption+satir) ve done
  satir korumalari aynen kalir.
- Produce wizard kapilari (lot/seriler, uygunluk) degismez.
- Kod-only: manifest bump yok (onceki lot-guard fix deseni).

## Acceptance
- Lot takipli bilesenli MO'da kismi qty_producing yazimi (artirma + 22->14
  tarzi azaltma, karisik lotlu/lotsuz satirlarla) hata vermez, deger kalir.
- Yazilan miktar run-scaled need'i belirler (`_matia_needed_run_qty` =
  yazilan x unit_factor); ardindan action_assign (uygunluk kontrolu)
  dusuk/kismi miktara bakar, eski tam-emir rezervasyonunu dayatmaz.
- Bayraksiz manuel lotsuz pozitif satir girisi inventory guard ile bloklu
  kalir (mevcut test + yeni context testi).
- Yeni regresyon testleri: manufacturing (lot bilesenli MO, qty yaz +
  azalt + assign) ve inventory (context'li satir gecer, context'siz bloklu).
- py_compile OK; `python scripts/lint_i18n.py --strict` 0 hata.
- Bagimsiz code-reviewer incelemesi; bulgular islenir.
- qc-* dali push -> CI yesil -> main merge/push -> staging manuel test
  (-u --test-enable ilgili siniflar) -> prod diskte kod dogrulamasi.
  Push prod diskine de iner (kullanici prod MO akisi icin dogrudan istedi).

## Execution
- Baslangic: origin/main @ 06122c4. Ana checkout kirli (backlog/docs
  duzenlemeleri) -> ayri worktree + qc-* dali.
- Workspace: `C:\work\20-projects\odoo\wt-lot-guard-mo-planning`
  (branch `qc-lot-guard-mo-planning`, lifecycle: retained-orphan).
  Kapanis: icerik ff38771 == origin/main ile birebir; uzak+yerel dal
  silindi; oturumlar ana checkout'a tasindi; `git worktree remove`
  Permission denied (dizin kilitli, git'ten dustu). Sonraki adim:
  sonraki oturumda dizini yeniden kaldirmayi dene (kayip yok).
- Worker: general ses_d77e0dbc4ffeSqrOI9tnAHhIJj (model: oturum modeli
  muse-ember-1.1; pool modeli kullanilamadi, hata alindi).
  Ilk atama: context bayragi + `_matia_assign_partial_run` karisik-move
  rebuild + 2 regresyon testi. Worker 3 turda editleri tamamladi
  (her tur ara rapor), kontroller+commit orchestrator'da yapildi.
- Delivery: `b4d409c` [FIX] matiamobility_manufacturing: allow lotless
  MO planning quantities (4 dosya, +175/-16), base 06122c4.
  Lokal kanit: py_compile OK, lint_i18n --strict 0 hata (worktree).
  Odoo testleri henuz kosulmadi (CI/staging bekleniyor).
- Reviewer: code-reviewer ses_d77de77c4ffe8B8IlZf100taN7 b4d409c
  uzerinde baslatildi (base 06122c4, diff + lokal kanit verildi).
  Hukum: approve-with-polish, bloklayan bulgu yok.
  - P1 (test): form-save `write()` flag yolu yeni testlerde yok ->
    lot-tracked tek-yazim (qty_producing + move_raw_ids) pozitif +
    qty_producing'suz izole lot-guard negatif case eklenecek.
  - P2 (sertlestirme): early-continue tracked lotless pozitif satiri
    atlayabilir -> tracked lotless varsa shortcut uygulanmayacak
    (untracked idempotency aynen).
  - P3 (tasarim teyidi): karisik move'da manuel lot secimi rebuild'de
    duser; kullanici istegi (lotsuz Stock satiri kalmasin) + saf-lot
    korumasi ile kabul edildi.
  - P4: lot-tracked byproduct prod'da yoksa kayitla gecilecek.
    Prod teshis (2026-12-18): MO 121'de production_id move'u yalniz
    ana mamul (538); yan urun yok -> P4 bu emir icin gecersiz.
- P1+P2 uygulandi (implementer editleri, amend orchestrator'da):
  yeni delivery SHA `ff38771` (base 06122c4 uzerine tek commit).
  Lokal kanit: py_compile OK, lint_i18n --strict 0 hata (hook tekrar).
- Reviewer delta kontrolu (b4d409c..ff38771) ayni oturuma verildi.
  Hukum: approve delta, P1+P2 cozuldu, yeni bloklayan bulgu yok.
- CI: dal run 50252068075 SUCCESS (test+lint-report+planning, ff38771).
- Merge: origin/main 06122c4..ff38771 FF push (ata kontrolu sonrasi).
  Main CI run 50252748565 SUCCESS (3 job).
- Staging kanit: diskte flag mevcut; manuel kosu
  (`-u inventory,manufacturing --test-enable --test-tags
  TestNegativeStockExact,TestProduceWizard`, odoo kullanicisi)
  EXIT=0 — inventory 15 test, manufacturing 36 test, FAIL/ERROR yok;
  test_33 + test_lot_guard_skips_planning_flag log'da baslamis goruldu.
  /tmp log+exit temizlendi (kanit bu bilet).
- Prod: diskte flag mevcut (manufacturing 4, inventory 2 eslesme);
  servis ActiveEnterTimestamp 2026-12-18 08:00:07 UTC (push sonrasi
  webhook restart) -> yeni Python kodu yuklu. Manifest bump yok
  (kod-only), modul upgrade gerekmez.
- P3 karari: karisik move rebuild manuel lot secimini dusurur;
  kullanici istegi (lotsuz Stock satiri kalmasin) ile kabul edildi,
  saf-lot move korumasi suruyor.
- Kullanim: WHTR/MO/26-00082'de 14 yazilip Check Availability'e
  basilabilir; lotsuz plan satirlari uygunluk kontrolunde lotlu
  rezervasyona cevrilir. Prod kaydina agent yazmadi.
