---
id: pp-03-tahmini-fiyat-akis
title: Tahminli fiyatla PO onayla + mal kabul kilidini kaldir
kind: implementation
status: todo
priority: high
scope: matiamobility_purchase (PO + mal kabul)
---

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
