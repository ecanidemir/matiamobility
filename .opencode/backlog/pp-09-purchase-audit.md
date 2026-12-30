---
id: pp-09-purchase-audit
title: matiamobility_purchase modul denetimi (pp-07/pp-08 sonrasi)
kind: verification
status: done
priority: 2
scope: matiamobility_purchase/models (fason kapilari haricindeki kisimlar agirlikli)
---

## Objective
Kullanici prod upgrade sonrasi modulun kalan kisimlarinda hatali kod olup olmadigini
sordu. `matiamobility_purchase/models` dosyalari bagimsiz review ile taranacak;
dogrulanmis bulgular oncelikli takip bileti olacak.

## Acceptance
- Asagidaki 3 bagimsiz review tamamlanir, bulgulari bilete islenir.
- Dogrulanan blocking bulgu varsa pp-10+ takip tasi; yoksa bilet Done kapatilir.
- Kod degisikligi YOK (sadece okuma); duzeltmeler ayri onayli is.

## Execution
- R1 (chain): reviewer ses_d8ba0e03effe9SUuVg57jzAiAZ DONE. (1 BLOCKING origin kalibi;
  2 kucuk: company scope, float compare. 6 suphe.)
- R2 (cost): reviewer ses_d8ba0e02dffeIJhZuuXqK75VLo DONE. (1 BLOCKING: dil degisiminde
  cift kayit; 3 potansiyel-yanlis: ayni-urun cok-satir cift sayim, acik-MO paylasim,
  ikinci-lot dusmesi; 1 polish: chatter toplami. 4 suphe S1-S4.)
- R3 (price): reviewer ses_d8ba0e02cffeQ87MUX23i0JIUG DONE. (8 confirmed: fiyat precision,
  latest-bill uyumsuzlugu->mukerrer LC, LC-before-PO-write, FX tarihi, bos-picking LC,
  cross-PO orphan, abs() eksik, sessiz skip. 6 suphe S1-S6. 3 sadelestirme adayi.)
- Kapsam disi (yakin zamanda derin incelendi): res_oversupply_wizard.py kapi kismi,
  in_overreceipt_wizard.py, stock_picking.py, common.py.
- Kapanis (2026-12-14): 3 review tamamlandi. Duzeltilenler: R1-1 + R2-1 (pp-10),
  R3 8'li (pp-12), R2-4 scrap dali (pp-22). Suphelerin cogu pp-21'de dusuruldu.
  KALAN KUCUKLER (gelecek mikro-paket adayi, istenirse): R1-2 purchase stock_move
  company filtresi; R1-3 iki `!= 0.0` -> compare; R2-2/3/4 paylasim dagilimlari
  (buyuk, veri ister); R2 polish (chatter toplami); R3 sadelestirme #3 (LC tarihi fallback).
