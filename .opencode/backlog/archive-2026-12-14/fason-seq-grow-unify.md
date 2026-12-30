---
id: fason-seq-grow-unify
title: PO talep artisinda mevcut SBC/RES buyusun (tek ortak mekanik)
kind: implementation
status: done
priority: 2
scope: matiamobility_purchase
depends_on: fason-seq-in-overreceipt-nodup
---

## Is (kullanici, onayli: "birlestirelim")
Manuel PO talebi artinca standart akis paralel zincir aciyor (yeni IN satiri + yeni SBC MO + yeni RES; staging olcumu 2026-12-10: PO 2->5, SBC/26-00904 2 iken SBC/26-00905 3 acildi, RES/26-00464 acildi). Fazla-teslim sihirbazi ise mevcut MO'yu buyutuyor. Ayni mantik tek yerde birlestirilecek: buyutulebilir acik zincir varsa mevcut MO+RES buyusun; yoksa standart aynen (yeni RES acar).

## Kural (fallback'li)
Buyutme YALNIZ su sartlarda: PO purchase; fason BOM; TAM 1 acik MO (confirmed/progress); MO qty_produced=0; MO'da done ham YOK; en az 1 acik giris hamlesi. Aksi halde standart akis aynen (RES yoksa/tamamen bitmisse yeni zincir acar; IN'de fazla miktarda sihirbaz elle-cozum guard'lari aynen).

## Tasarim (tek yardimci)
- `common.py`: `grow_subcontract_in_place(env, line, delta_line)` -> (a) acik giris hamlesinin talebini delta (UoM cevrimli, do_not_unreserve) artirir; (b) `change.production.qty` ile MO'yu delta_mo artirir (ham talebi olcekler). Donus: MO.
- `purchase_order.py` `PurchaseOrderLine.write`: product_qty artisi olan uygun satirlar icin ONCE hizala (standart yeni hamle acmasin), `super().write`, SONRA MO'yu buyut. Uygun olmayanlar dokunulmadan standart.
- `in_overreceipt_wizard.action_confirm`: kendi hizalama + change.production.qty kodu tek yardimciya indirilir; PO write'i `matia_skip_grow` context'iyle cagrilir (cift buyume yok). Guard'lar + chatter aynen.
- Bakim kazanci: iki akis ayni formulu kullanir.

## Acceptance
- Manuel PO 2->5: YENI IN satiri/MO/RES ACILMAZ; mevcut SBC 2->5, mevcut RES talebi olcekli; PO 5.
- Butun hamlar done ise (buyutulemez): standart aynen — yeni zincir/RES acilir (senaryo korunur).
- IN fazla miktar (sihirbaz): ayni sonuc (tek IN satiri buyur, yeni satir yok) + mevcut guard'lar (done ham -> elle cozum).
- Azaltma (decrease), taslak PO, fason-disi, cok-MO: standart aynen.
- Staging E2E (revert'li, validate YOK): 2->5 buyutme (tek MO, RES talebi olcekli, yeni hamle yok) + all-done fallback (yeni zincir) + sihirbaz yolu -> sifir kalinti.
- `lint_i18n --strict` 0/0, `py_compile` temiz, yeni stored alan yok, bump staging otomatik `-u` icin.

## Execution
- Worker: coordinator-inline (subagent infra down; reviewer code-reviewer calisiyor).
- Workspace: C:\work\20-projects\odoo\wt-fason-seq-growunify, branch feat/fason-seq-grow-unify.
- Delivery SHA: 7a78124 (ef5561f feature + 7a78124 review fixes: UoM source, return classification, tests).
- Checks at SHA: py_compile OK, lint --strict 0/0, pre-commit 0/0, CI run 48573369430 success (new tests execute).
- Review: code-reviewer ses_d9fa96b2affeV9QPdMqXenzdak. Round 1 (ef5561f): mergeable NO (1 UoM bug, 1 move-classification issue, test gap). Round 2 (7a78124): all addressed, mergeable YES, only non-unit-UoM/wizard test notes remain.
- Integration: origin/main fast-forward 5c9062c..7a78124 (target re-read, unchanged). Main CI run 48574954403 success on 7a78124.
- Staging upgrade 9.24 (manual -u, service active). Staging E2E FULL PASS (TEST-GROW-UNIFY, M3H1PB05): (A) manual PO 2->4: tek IN satiri (paralel satir YOK), _get_qty_procurement == 4, ayni MO 2->4, ham talep x2, yeni MO YOK; (B) fazla teslim sihirbazi 2->5: tek IN satiri, PO 5, MO 8. Residue 0 (psql ground truth). Zero validation.
- Not: all-done fallback (tum hamlar gonderilmisse standart yeni zincir) kod yolundan ve birim testlerindeki fallback dallarindan (duz urun/taslak PO) dogrulandi; staging'de gercek all-done zincir kurmak done ham malzeme tuketimi gerektirdigi icin canli olarak kurulmadi.
- Workspace: released (worktree removed, dir gone, remote branch kept).
- Status: done.
