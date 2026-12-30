---
id: fason-seq-subcontract-sync-guard
title: Fason MO senkron sifir-guvenligi (ZeroDivisionError)
kind: implementation
status: done
priority: 1
scope: matiamobility_purchase
depends_on: fason-seq-pick-clear-lines
---

## Ariza (kullanici, staging, RPC_ERROR 2026-12-10 10:56:30)
`Miktarlari Sifirla` sonrasi Uygunluk Kontrolu: `stock.picking action_assign` -> satir create -> `_sync_subcontracting_productions` -> `_split_productions` -> `ZeroDivisionError` (`move.product_uom_qty / initial_qty_by_production[production]`, payda 0).

## Kok neden (cekirdek-kanitli, staging shell + psql)
- 2.20 Clear degisikligi sifir-miktarli lot satirlarini KORUR (ozellik). Sonraki `_sync` bu `0` miktarlari gercek talep sanir: lot-eslesmede `change.production.qty(0)` ile MO'yu sifira indirir; sonraki split `initial 0` uzerinden boler ve patlar.
- Ilk raporlanan "satirda miktar girilemiyor"un altinda da ayni cekirdek mekanik var: lotsuz satir -> split yolu.
- Core'da sifir korumasi YOK (mrp_subcontracting 284, mrp 2073).

## Cozum (dar, fail-open)
`matiamobility_purchase/models/stock_move.py` icinde `_sync_subcontracting_productions` override (cekirdek metodun kopyasi + 3 koruma, kaynak satir referansli):
1. `mos_to_create`e miktari sifir lotlar ALINMAZ (0-adetli backorder MO uretilmez).
2. Hedef miktar sifirken `change.production.qty` ATLANIR (MO sifirlanmaz).
3. Bolunecek MO miktari sifirsa split ATLANIR (savunma; (1)+(2) ile ulasilamaz olmali).
Sifir-disi davranis birebir cekirdek aynisi. Sifir uretim emri hicbir sekilde uretilmez/sifirlanmaz.

## Acceptance
- Staging E2E (revert'li, validate YOK): Clear (satir iskeleti durur) -> Uygunluk Kontrolu CRASH YOK + MO qty/lot degismez -> Detay esdegeri satir-yazim 14 -> MO 14 (cekirdek lot-senkr) -> geri al 29 (MO 29) -> sifir kalinti.
- Mevcut tum davranislar aynen (sifir-disi yolda kod degisikligi YOK denecek kadar az).
- `lint_i18n --strict` 0/0 (yeni kullanici metni YOK), `py_compile` temiz, yeni stored alan yok, bump staging otomatik `-u` icin.

## Execution
- Worker: coordinator-inline (subagent infra down; reviewer code-reviewer calisiyor).
- Workspace: C:\work\20-projects\odoo\wt-fason-seq-syncguard, branch feat/fason-seq-sync-guard from origin/main HEAD (re-read at start).
- Delivery SHA: db1ae30 (override + manifest 9.19).
- Checks at SHA: py_compile OK, lint --strict 0/0, pre-commit 0/0, CI run 48531202018 success (test 4.3 dk full).
- Review: code-reviewer ses_da05d155dffeCh2KuINoaewRhd — mergeable yes; 1 optional polish (guard-3 scope) applied verbatim as suggested, no re-review (non-substantive).
- Polish SHA: 46fcc12 (manifest 9.20). Checks: py_compile OK, lint --strict 0/0, CI run 48532411874 success.
- Integration: origin/main fast-forward a978b01..46fcc12 (target re-read, unchanged). Main CI run 48533209885 success on 46fcc12.
- Staging upgrade 9.20 (manual -u, service active). Staging E2E FULL PASS (TEST-FSYNC-GATE2, M3H1PB05 lot-tracked, PO/26-00186): Clear -> lines kept; Check Availability did NOT crash (the reported RPC_ERROR path); MO 00896 stayed 2.0 (no zeroing); 2 lines present (Details prefilled); residue 0 (psql ground truth). Zero stock moves, zero validation.
- Workspace: released (pending worktree removal + branch retention note).
- Status: done.
