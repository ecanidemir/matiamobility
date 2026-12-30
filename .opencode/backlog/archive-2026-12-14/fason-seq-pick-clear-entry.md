---
id: fason-seq-pick-clear-entry
title: Miktarlari Sifirla her hamlede tek giris satiri birakir
kind: implementation
status: done
priority: 1
scope: matiamobility_inventory
depends_on: fason-seq-pick-junk
---

## Ariza (kullanici, staging IN/26-00285: 6 hamle, satir yok)
Uygunluk Kontrolu + Miktarlari Sifirla sonrasi Detaylar BOMBOS (sifir satir). Onceki duzeltme lotsuz satirlari cop diye siliyordu; atanmis satirlar da lotsuz oldugu icin kullanicinin girecegi satir kalmiyor, lokasyon+lot sifirdan seciliyor.

## Kok neden
Clear sonrasi "lot satir yoksa Detay bos kalir" dali eksikti: iskelet YALNIZCA mevcut lot satirlariydi. Atanmis (lotsuz) satirlar cop diye silinince geriye hic satir kalmiyor.

## Cozum (dar)
Takpli bypass hamlelerde Clear sunlari birakir: tum lot/lot_name iskelet satirlari (0 adet) + TAM BIR TANE lotsuz giris satiri (0 adet, konumlar hamleden). Lotsuz fazlaliklar silinir (birikme yok); hic satir yoksa giris satiri OLUSTURULUR (konum hamleden hazir). `_sync` guard'lari ayni surumde canli oldugu icin sifir satirlar MO'ya dokunmaz (saha kanitli).
Izlenmeyen + rezervasyonlu hamlelerde davranis aynen (onceki biletler).

## Acceptance
- Clear sonrasi her takpli giris hamlesinde >=1 satir vardir; lokasyon hazir, yalniz lot+miktar kullaniciya kalir.
- Tekrarli Uygunluk Kontrolu + Clear dongusu satir biriktirmez (her Clear teke indirir).
- MO qty/lot degismez; rezervasyonlu akis aynen; `move.quantity` 0; `picked` False.
- Staging E2E (revert'li, validate YOK): fason zincir (lotsuz satirsiz hamle) -> Clear -> 1 giris satiri olustu -> assign (crash YOK, MO ayni) -> Clear (cok satir -> teke indi) -> purge -> residue 0.
- `lint_i18n --strict` 0/0 (yeni metin YOK), `py_compile` temiz, yeni stored alan yok, bump staging otomatik `-u` icin. Mevcut + YENI testler yesil.

## Execution
- Worker: coordinator-inline (subagent infra down; reviewer code-reviewer calisiyor).
- Workspace: C:\work\20-projects\odoo\wt-fason-seq-pickentry, branch feat/fason-seq-pick-entry from origin/main HEAD (re-read at start).
- Delivery: implement -> gates -> commit+push -> wait_ci (dispatch, run 48544475347 GREEN) -> review (code-reviewer ses_da0165f82ffevn2RelKzlsae2P, mergeable-yes, 2 optional polish applied verbatim, no re-review) -> merge (FF 247f766..5befaf7, target re-read) -> main CI run 48546397598 GREEN -> staging upgrade 2.22 (manual -u, service active).
- Staging E2E FULL PASS on 2.22 (TEST-CLEAR-ENTRY, lot-tracked incoming): assign junk (1 lot-less line) -> Clear (lot skeleton kept, junk gone) -> retype works (delta exact) -> assign again no crash, MO untouched -> full lifecycle (assign->clear->assign->clear, no pile-up) -> residue 0 (psql ground truth). Zero stock moves, zero validation.
- Workspace released (worktree removed, dir gone, remote branch retained).
- Status: done. Prod upgrade (inventory 2.22) user decision; staging verified live.
