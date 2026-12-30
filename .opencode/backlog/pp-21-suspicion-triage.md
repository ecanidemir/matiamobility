---
id: pp-21-suspicion-triage
title: Canli-dogrulama supheleri triyaji (pp-09/pp-11 artiklari)
kind: verification
status: done
priority: 2
scope: staging salt-okunur + secili yazili reprolar; karar: bug (fix bileti) / dusur
---

## Objective
Denetimlerden kalan ~25 supheyi canli veri/kod ile hukme bagla.
Faz A (salt-okunur, hizli): fields_get + search_read ile sema/varsayim dogrulamalari.
Faz B (yazili repro): rezervasyon yarisi, cift-bitirme, write-grow karisik-UoM (ayri plan).

## Acceptance
- Her suphe: CONFIRMED (takip linki) veya DROPPED (gerekce) olarak islenir.
- Prod'a dokunulmaz; staging yazilari test verisiyle sinirli + temizlik.

## Execution
- Coordinator inline.
- Faz A (salt-okunur) 1. tur TAMAM (2026-12-14, staging):
  - Price S2 DROPPED: BILL/2026/12/0001 satirinda balance==price_subtotal; vergi
    satirlari PO-baglanti filtresine takilir, downpayment ayrica dislanir.
  - Price S3 LOW (fixture ister): sifir-miktarli vergi satirlari PO-baglantisiz
    oldugu icin dislanir; PO-bagli sifir-miktar masraf satiri ornegi yok.
  - Price S5 DROPPED: 712000 (expense) var; STJ/"Inventory Valuation" var (2 sirket).
  - Price S6 DROPPED: stock.move.value + stock.landed.cost.vendor_bill_id mevcut ve kullanimda.
  - D3-S3 DROPPED: intercompany_sale_user_id res.company'de mevcut.
  - Cost S3 CONFIRMED (kod): scrap+MO yuruyusu B girisi isler; canli ornek yok (staging'de
    MO-bagli scrap move yok). Fix: scrap dalini kayip olarak isle (bu turda yapildi).
  - Q2 S1/S3/S4 DROPPED (capraz okuma): finish ncr_finish context veriyor;
    split wizard confirm yeniden kontrol ediyor; UNIQUE(name) DB kilidi var.
  - R1 supheleri: find_supplierinfo company kapsami CONFIRMED->duzeltildi (bu tur);
    _find_previous_vendor merged-origin fail-open birakildi (ekstra tik, guvenli);
    _cancel_normal_line fail-closed birakildi (nadir tetik, manuel guvenli);
    convert-wizard partner/price birakildi (yeni tedarikci rank 0 olur, draft duzeltilebilir);
    write-grow karisik-UoM birakildi (egzotik tetik, asagi guard'lar korur);
    display-flag depends display-only birakildi (enforcement yeniden kontrol eder).
- Next: Faz A fix paketi (scrap guard + supplierinfo) -> checks -> review -> push onayi.
