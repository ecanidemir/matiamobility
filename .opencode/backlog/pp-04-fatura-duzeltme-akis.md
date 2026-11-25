---
id: pp-04-fatura-duzeltme-akis
title: Fatura kesinlesince fiyat duzeltme (standart yol: PO/fatura + Landed Cost)
kind: implementation
status: todo
priority: high
scope: matiamobility_purchase + stock_landed_costs + mrp_account
---

## Objective
Gercek fiyat faturayla gelince PO/fatura esitlensin ve elde kalan stok degeri standart yolla duzelsin; tuketilmis kisim COGS/gidere gitsin.

## Acceptance
- Fatura gercek fiyatla kaydedilebiliyor; PO satiri ↔ fatura senkroni (OCA `purchase_stock_price_unit_sync` veya dar ozel senkron, pp-01 kararina gore) bitmis hareketin maliyetini guncelliyor.
- Elde kalan stok icin Landed Cost destegi var (transfer/MO hedefli; receipt LC'ye tam havuz girilir, Odoo kalan oraninca isler — diger-model duzeltmesi, staging'de dogrulanacak; Compute oncesi dagilim gorunur, Validate sonrasi `valuation_adjustment_lines` tutarli); satilmis/tuketilmis pay icin ayri yevmiye YOK (beklenti dokumante).
- RES/SBC (bilesen + fason hizmet bedeli) ve ic MO tuketimi bu akista kirilmiyor (en az 1 normal + 1 fason zincir staging'de deger-kanitli, sayi-degil-deger + negatif durum dahil).
- Kapi: `lint_i18n --strict` 0, `check_manifest_bump` temiz, CI/test yesil; staging `-u` + TR/EN teyit.

## Notes
- Bagimlilik: pp-01 (OCA/ozel secimi) + pp-02 (muhasebe dagilim karari).
- Derin gecmis-duzeltme bu bilette YOK (pp-05). Bu bilet yalniz elde kalan A'yi kapsar; tuketilen kisim → B/C pp-05'tedir, bu receipt kismi pp-05 tarafindan yeniden kullanilir (yeniden yazilmaz).
- Veri kurulumu: PPV hizmet urunu (`landed_cost_ok`, `by_quantity`, storable disi birakilir) + hesap (adi muhasebeciyle netlesecek); urun adi/etiketi TR/EN + tr.po.
