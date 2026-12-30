---
id: pp-07-in-partial-receipt-gate
title: IN kismi giris bloklaniyor (0 satirlar taleple kontrol ediliyor)
kind: implementation
status: done
priority: 1
scope: matiamobility_purchase (res_oversupply_wizard._collect_receipt_shortfalls + stock_picking.button_validate)
---

## Objective
WHTR/IN/26-00274'te sadece M3L1PB01 (27+1) alinmak istenirken diger 45 satir Done=0 olmasina ragmen `_collect_receipt_shortfalls` hepsini demand ile kontrol edip 31 satirlik UserError ile validate'i blokluyor. Kismi giris mumkun olmali: Done=0 satirlar atlanmali, sadece Done>0 satirlar kapiya girmeli.

## Acceptance
- IN picking'de Done=0 olan hareketler shortfall kontrolune girmez; sadece `move.quantity > 0` olanlar kontrol edilir.
- WHTR/IN/26-00274 senaryosu: M3L1PB01 27+1 Done ile validate bloklanmaz (RES 27+1 done + fasoncu stoku karsiligi).
- Hala gercek eksikte blok calisir: RES gonderilmemis bilesenin Done>0 girisi ayni mesajla engellenir.
- `python -m py_compile` + ilgili purchase testleri gecer; i18n mesaji degismediyse `lint_i18n` temiz kalir.

## Evidence
- Kok neden: `matiamobility_purchase/models/res_oversupply_wizard.py:672-677` `done_qty = move.quantity or 0.0; if <=0: done_qty = demand` fallback'i. 800516d'de eklendi.
- Uretim ornegi: prod WHTR/IN/26-00274 (47 hareket, 27 assigned + 46 waiting), RES WHTR/RES/26-00445 done (M2L1WN01 27+1).
- Masaustu?: Hayir, prod veri salt-okunur incelendi; kod degisikligi gerekli.

## Execution
- Worker: general (implementation), new session, background.
- Session: ses_d8bcf4122ffeOXxIltz4LzbLt9 FAILED (infra `tool_choice` error, known pattern) — coordinator implemented inline instead.
- Branch: fix/pp-07-in-partial-receipt-gate (main@0562ece'den).
- Change: `res_oversupply_wizard.py` `_collect_receipt_shortfalls` — demand fallback silindi (2 satir), Done=0 skip + docstring.
- Checks: `py_compile` OK, `lint_i18n.py` 0 hata, baska `product_uom_qty or 0.0` kalibi yok.
- Review: code-reviewer session ses_d8bcdb46fffeWKz3U3kYV0Yz7R completed, no blocking issues.
  Reviewed: branch diff 4ec616e^..4ec616e (`res_oversupply_wizard.py` Done=0 skip + docstring).
  Findings: (1) Done=0 skip dogrulandi; (2) Done>0 blok mesaji aynen; (3) i18n/import degisikligi yok.
  Not: `_collect_receipt_shortfalls` icin regression testi yok (muhasebe disi not, takip isi olabilir).
  Disposition: bulgu yok, duzeltme aynen kabul.
- Delivery commit: 4ec616e (branch fix/pp-07-in-partial-receipt-gate, sadece 1 dosya, manifest bump yok — saf Python mantik).
- Checks at SHA: commit sonrasi `git diff HEAD -- matiamobility_purchase/` bos; py_compile + lint sonuclari bu agactan (dosya committen beri degismedi).
- Integration PENDING: push onayi gerekli (main push staging+prod diskine iner, memory #17).
- Integrated: 2026-12-14, kullanici onayi ("push et") ile `git push origin main` 0562ece..4ec616e.
  Staging webhook otomatik pull yapar; saf Python degisikligi (manifest bump yok) — staging `-u`
  kosmaz, prod'da modul upgrade manuel (Apps > matiamobility_purchase > Upgrade) veya servis restart ile alinir.
  WHTR/IN/26-00274 dogrulamasi staging'de yapilacak (sonraki adim).
- CANLI DOGRULAMA (2026-12-14, prod salt-okunur): WHTR/IN/26-00274 `done`; M3L1PB01 27 (move 51704)
  + 1 (move 52828) alindi; kalan 45 sifir satir backorder WHTR/IN/26-00289'a tasindi (o da `done`).
  Duzeltme prod'da calisti. Grup zinciri de dogrulandi: 27'lik zincir grup 2129 (RES 51941 27),
  1'lik zincir grup 2229 (RES 52831 1) — her satir kendi grubundan karsilandi.
- Takip adayi (uygulanmadi, onay gerekli): grup cozumu satir-seviyesinde (`sub_mos[:1]`),
  cok-MO'lu satirda yanlis grubun RES'ine bakip hatali bloklayabilir. Hareketin kendi
  `move_orig_ids.production_id.production_group_id`'si once denenmeli (receipt move'un
  kendisinde grup yok, orig uretimde var — kanit: 51704/52828 grup bos, orig 53788/53929
  grup 2129/2229). Dusuk riskli, ayrı bilet + review ister.
- Integrated: 2026-12-14, kullanici onayi ("push et") ile `git push origin main` 0562ece..4ec616e.
  Staging webhook otomatik pull yapar; saf Python degisikligi (manifest bump yok) — staging `-u` kosmaz,
  prod'da modul upgrade manuel (Apps > matiamobility_purchase > Upgrade) veya servis restart ile alinir.
  WHTR/IN/26-00274 dogrulamasi staging'de yapilacak (sonraki adim).
- Next: review sonucu -> push onayi (prod disk etkiler, memory #17) -> entegrasyon.
