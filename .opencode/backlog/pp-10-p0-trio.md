---
id: pp-10-p0-trio
title: P0 trio duzeltme (cift-kayit + mukerrer-LC + origin kalibi)
kind: implementation
status: done
priority: 1
scope: matiamobility_purchase (deep_cost, price_correction, purchase_order)
---

## Objective
pp-09 denetimindeki 3 P0 bulgu duzeltilir:
(a) deep_cost dil-degisiminde cift kayit (`_pp05_receipt_booked` 271-275, `_pp05_mo_booked` 1091-1094);
(b) price_correction latest-bill uyumsuzlugu (`_pp04_line_latest_bill` 416-430 vs create 789-797);
(c) purchase_order birlesmis-origin 2-kalibi (142-149 + 622-628 -> 4-kalip).

## Acceptance
- (a) TR'de islenip EN'de tekrar kosma ikinci kez islemez (dil-bagimsiz eslesme).
- (b) Kismi iadede guard ile create ayni "latest" tanimini kullanir; tekrar kosma mukerrer LC uretmez.
- (c) Paylasimli RES (`"PO1,PO2"` her yonu) iki sitede de gorulur; davranis `_sent_net` ile tutarli.
- `python -m py_compile` + `python scripts/lint_i18n.py` temiz; bagimsiz review onaysiz entegrasyon yok.
- Kod degisikligi: 3 kucuk diff; sema/manifest degisikligi yok.

## Execution
- Coordinator inline implementation (subagent infra `tool_choice` hatasi; pp-07/pp-08'de kanitli).
- Branch: fix/pp-10-p0-trio (main@4c64769'dan).
- Delivery commit: 3979258 (3 dosya).
  (a) deep_cost: `want_names` exact-eslesme -> invariant tail `endswith(order+" "+product)`.
  (b) price_correction: `_pp04_line_latest_bill` invoice-oncelikli; create helper'i kullaniyor.
  (c) purchase_order: 2 site 2-kalip -> 4-kalip (`_sent_net` ile ayni).
- Checks: `py_compile` OK, `lint_i18n` 0 hata.
- Review: code-reviewer session ses_d8b89c2b0ffeHjeqpTQBFbwZl1 completed, no blocking issues.
  (a) tail EN+TR'de trailing, per-line attribution korunuyor, fail-closed yok;
  (b) guard+create ayni helper, refund-only fallback korunuyor, `line_bills` description'da kullaniliyor;
  (c) 3 `|` 4 clause gecerli, company filtresi duruyor, `_sent_net` ile birebir ayni.
  Not: urun adi degisirse eski satirlar kacar (eski davranisla ayni, aksiyon yok).
  Disposition: bulgu yok, duzeltme aynen kabul.
- Integrated: 2026-12-14, kullanici onayi ("ok") ile `git push origin main` 4c64769..3979258.
  Checks at SHA: `git diff HEAD -- matiamobility_purchase/` bos, `py_compile` OK, `lint_i18n` 0 hata.
  Saf kod degisikligi (manifest bump yok); prod'da modul upgrade gerekmez.
