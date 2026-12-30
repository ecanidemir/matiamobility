---
id: fason-seq-pick-clear-junk
title: Miktarlari Sifirla lotsuz-sifir Artik satirlari temizlesin
kind: implementation
status: done
priority: 1
scope: matiamobility_inventory
depends_on: fason-seq-pick-clear-lines
---

## Ariza (kullanici, staging IN/26-00260, ekran goruntulu)
Uygunluk Kontrolu + Miktarlari Sifirla sonrasi Detaylar'da 6 satir: 1 LOT'lu (LARGE) + 5 bos lotsuz 0-adet "artik". Ayrica ana form Operasyonlar'da Miktar hucresine dogrudan giris isteniyor.

## Kok neden (cekirdek-kanitli)
1. Uygunluk Kontrolu (assign) lot-takpli girislerde lot'suz satir uretir (lot bilinemez) — cekirdek davranis, her basista cogalir.
2. 2.20 Clear lotsuz satirlari da iskelet diye SAKLADI -> artik birikir (kullanici ekran goruntusu).
3. Ana-form Miktar hucresi lot-takpli fason giriste cekirdek-gerekcesi salt-okunurdur (`is_subcontract` + tracked -> duzenlenebilir degil) — ACILAMAZ. Sebebi: lotsuz satir tetikledigi MO-split `_split_productions`'ta sifira bolunur (sahada ZeroDivisionError kanitli). Kullanici "mumkun degilse"yi kabul etti.

## Cozum (dar)
Clear: sifir-miktarli LOTSUZ satirlari lot-takpli hamlelerde SIL (artik), lot'lu iskelet + izlenmeyen hamle satirlari DURUR. unlink tetikledigi `_sync` guard'li kodda zararsizdir (sifir gruplar atlanir, MO'ya dokunulmaz — fason-seq-subcontract-sync-guard ile ayni surumde canli).

## Acceptance
- Clear sonrasi Detaylar: yalniz lot'lu iskelet satir(lar) 0 adet + lokasyon hazir; lotsuz sifir satir YOK.
- Rezervasyonlu (cikis/internal) akis aynen (mevcut davranis degismedi).
- Ana-form Miktar hucresi degisikligi YOK (cekirdek readonly aynen).
- Staging E2E (revert'li, validate YOK): fason zincir kur -> lotsuz+lot'lu sifir satirlar -> Clear -> lot'suzlar silinmis, lot'lu durur, MO qty/lot degismemis -> purge -> residue 0.
- `lint_i18n --strict` 0/0 (yeni metin YOK), `py_compile` temiz, yeni stored alan yok, bump staging otomatik `-u` icin. Mevcut `test_clear_quantities` + YENI artik-temizleme testi yesil.

## Execution
- Worker: coordinator-inline (subagent infra down; reviewer code-reviewer calisiyor).
- Workspace: C:\work\20-projects\odoo\wt-fason-seq-pickjunk, branch feat/fason-seq-pick-junk from origin/main HEAD (re-read at start).
- Delivery: implement -> gates -> commit+push -> wait_ci (dispatch, run 48540508839 GREEN) -> review (code-reviewer ses_da036a2f2ffeqKKxTubdRmCA7y, mergeable-yes, no blocking) + follow-up (lot_name fix, mergeable-yes) -> merge -> main CI -> staging upgrade + staging E2E.
- Delivery SHA: b9c5dc7 (rebased onto 247f766; manifest 2.21).
- Integration: origin/main fast-forward 247f766..b9c5dc7 (target re-read, unchanged). Main CI run 48541349822 success on b9c5dc7.
- Staging upgrade 2.21 (manual -u, service active). Staging E2E FULL PASS (TEST-CLEAR-JUNK, M3H1PB05 lot-tracked, PO/26-00188): assign junk created -> Clear dropped lot-less lines, skeleton kept (lot+loc, qty 0) -> assign again did NOT crash (the reported RPC_ERROR path), MO stayed 2.0 -> retype +4 exact delta -> restored -> residue 0 (psql ground truth). Zero stock moves, zero validation.
- Not: ana-form Miktar hucresi lot-takpli fason giriste cekirdek-gerekcesi salt-okunur kaldi (acilmasi teknik olarak mumkun degil — lotsuz satir MO-split'i sifira boler, sahada kanitli). Detaylar'da iskelet satir hazir, yalniz miktar yaziliyor.
- Workspace released (worktree removed, dir gone, remote branch retained).
- Full lifecycle E2E on staging 2.21 (TEST-CLEAR-LIFE): assign (1 lot-less line) -> Clear (line kept? none - junk removed) -> assign again (1 line, NO pile-up) -> Clear (clean) -> residue 0, no crash, MO untouched, zero validation. Assign creates exactly ONE lot-less line per cycle (not per press pile-up); Clear removes it every time.
- Kullanicinin ekran goruntusu (6 satir) 2.20-oncesi davranis: 2.20 iskeletle birlikte junk'i de sakliyordu. 2.21'de junk birikemez.
- Prod `matiamobility_inventory` hala 2.18 (eski silen davranis) — kullanici Clear'i prod'da bastiysa gordugu normal. Prod upgrade karari kullanicida (manuel).
- Status: done.
