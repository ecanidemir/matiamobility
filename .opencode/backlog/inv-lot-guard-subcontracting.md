---
id: inv-lot-guard-subcontracting
title: Lot guard subcontracting receipt validate'i blokluyor (WHTR/IN/26-00296)
kind: implementation
status: done
---

## Objective
`matiamobility_inventory` lot guard'i fason (subcontracting) giris validate'inde patliyor; qty 0 girilse bile hata veriyor. Kullanici onayi sonrasi fix + deploy.

## Bulgular (2026-12-17, prod salt-okunur teshis)
- Picking WHTR/IN/26-00296 (id 314, PO/26-00077, state assigned): M3M2PB02 Bridge Support Metal move 52394 demand 1, move line 8883 qty=0 lot_id=False — DB'de qty gercekten 0.
- Hata mesaji tek kaynak: `matiamobility_inventory/models/stock_move_line.py:116` `_check_lot_required_for_positive_qty` (commit 7c5987d + b762ea7, bugun; prod modul 19.0.1.2.26).
- Prod log: hata 13:32:37 / 13:33:23 / 14:26:58 / 14:27:37 UTC'de `stock.backorder.confirmation/process` icinde; once Tail Guide'in (tracking none, kullanicinin girdigi qty=32, line 10920) sifir iskelet satirlari [8853,10360,10460,10573] unlink ediliyor, sonra Bridge hatasi — transaction rollback oldugu icin DB ayni kaliyor.
- Kok neden: guard, intention'i kullanici rezervasyonu/girisi olan internal hareketler icin yazilmis ama subcontracting kaynagini kapsam disina almiyor. Subcontracting lokasyonu (id 27) usage=internal ve picking type reservation_method=at_confirm. Ayni repoda `stock_move.py` oversupply/negatif-stok kontrolleri subcontracting lokasyonlarini ozel olarak haric tutuyor (sub_locs), yeni guard bunu yapmamis.
- Tetik: kullanicinin 0'i DB'de duruyor; >0 olan miktar validate/backorder/subcontracting-sync sirasinda sunucu tarafinda yaziliyor (or. core mrp_subcontracting `mrp_production.write`: `sbc_move_line.quantity = mo.product_qty` once, `lot_id` atamasi sonra). Guard constraint'i bu dahili yazmalarda da atesleniyor.
- Veri katkisi: Bridge icin Subcontracting'de lot'suz phantom quant 4784 (quantity 0, reserved 1); zincirdeki Production>Subcontracting satiri 7380 de lot'suz qty=1 (kardes lot 264900).

## Onerilen fix
- Guard'in iki dalini da kaynagi subcontracting lokasyonu olan satirlarda atla (sub_locs deseni: company subcontracting_location_id + partner property_stock_subcontractor). Internal transfer / MO bilesen korumasi aynen kalir.
- Staging testi: subcontracting kaynakli lot'suz qty>0 satir gecer; internal kaynakli lot'suz qty>0 bloklanir (mevcut testler).
- Kod-only degisiklik: manifest bump yok. Push oncesi kullanici onayi (push prod diskine de iner).

## Acceptance
- WHTR/IN/26-00296 validate artuk Bridge hatasi vermez; Tail qty=32 validate olur, kalanlar backorder'a gider.
- Internal/MO lot'suz rezervasyon guard'i calismaya devam eder (test).
- `python scripts/lint_i18n.py --strict` 0 hata.

## Next step
Kullanici onayini bekle (fix + push prod'a da iner). Onay gelirse: parent/worker uygular, bagimsiz review, staging testi, push.

## Execution (2026-12-17)
- Kullanici "ok" onayi geldi; parent uyguladi (kucuk dogrudan is, alt ajan ekonomisi).
- Implementer: parent (ana oturum). Degisiklik: `stock_move_line.py` `_matia_subcontracting_source_ids` + guard skip; `test_negative_stock_exact.py` +2 test.
- Lokal kontroller: py_compile OK, `lint_i18n.py` 0 hata. fields_get prod dogrulama: `is_subcontract`, `subcontracting_location_id`, `property_stock_subcontractor` mevcut.
- Reviewer: code-reviewer ses_d7b93b134ffersqH21Cg9cRpXJ (diff working tree uzerinden). Sonuc: bekleniyor.
- Staging test kosumu: review sonrasi commit+push -> staging manuel -u --test-enable (memory #92 deseni) -> prod dogrulama.
- Review bulgulari: (1) testte `_fields` guard yoktu -> `skipTest` eklendi (uygulandi); (2) staging kosumu yoktu -> asagida kosuldu; polish: `@return` docstring eklendi (uygulandi); per-line scoping onerisi reddedildi (batch-union mevcut `stock_move.py` deseniyle ayni, reviewer da non-blocking isaretledi).
- Commit: `0d025d1` [FIX] matiamobility_inventory: skip lot guard on subcontracting sources (kod-only, SKIP_MANIFEST_BUMP=1, hook onayli). Push: origin main 7183e28..0d025d1.
- Staging kanit (SHA 0d025d1 disk kodu): `odoo-bin -u matiamobility_inventory --test-enable --test-tags /matiamobility_inventory:TestNegativeStockExact` (odoo kullanicisi) EXIT=0, 12 test (2 yeni dahil) FAIL yok.
- Prod: diskte fix mevcut (grep 3), servis restart 2026-12-17 14:35:41 UTC sonrasi active -> yeni Python kodu yuklu. Manifest 19.0.1.2.26 ayni (bump yok, schema yok).
- Kalan: kullanicinin WHTR/IN/26-00296'yi validate etmesi (biz prod'a kayit yazmadik). Zincirdeki lot'suz phantom quant 4784 ayrica ele alinmali.
- KULLANICI DOGRULADI (2026-12-17): WHTR/IN/26-00296 kayit edildi, sikinti olmadi.
- Phantom quant 4784 hakkinda kullanici karari (2026-12-17): secenek 1 — mudahale yok, backorder (WHTR/IN/26-00307) lot ile validate edilince rezerve kendiliginden duzelsin.
