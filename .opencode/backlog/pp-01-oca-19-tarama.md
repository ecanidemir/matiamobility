---
id: pp-01-oca-19-tarama
title: OCA 19.0 tarama + staging olcum (fiyat-sonrasi maliyet)
kind: research
status: todo
priority: high
scope: matiamobility_purchase, thirdparty.md proseduru
---

## Objective
19.0 CE'de fiyatsiz/tahminli PO → mal kabul → fatura-fiyati duzeltmesi icin varolan cozumu netlestir; ozel yazim gerekip gerekmedigine karar ver.

## Acceptance
- `purchase_stock_price_unit_sync` 19.0 davranisi staging'de okunmus: bitmis hareketi PO satiriyla ne zaman/ne kadar senkronluyor, AVCO periodic ile etkilesimi nedir.
- `product_cost_price_avco_sync` ve `purchase_stock_cost_update` 19.0'da neden yok (kaldirilma/yeniden-adlandirma mi), 19.0 karsiligi var mi; `purchase_landed_cost` + `stock_landed_costs_purchase_auto` bu ise uyar mi (bos dal, lisans AGPL-3/LGPL-3, depends: stock_landed_costs/purchase/mrp).
- Canli olcum: AVCO periodic kategoride PO 0/tahmini fiyatla kabul → tuketim/MO → fatura farkinda standart Odoo ne yapiyor (eldede kalan vs tuketilmis ayrimi, kapanis girisi etkisi).
- MO-hedefli landed cost mekanigi dogrulanmis: `mrp_production_ids` iliski/kardinalite; LC basina tek MO karari; MO LC'nin yalniz finished/byproduct duzelttigi (cift-sayim yok); LC tarihi + `by_current_cost_price`/`cost_share` dagilim eslesmesi staging kaniti; 19.0 periodic'te elde-kalan-disi davranis + kapanis girisi etkisi, iptal/geri alma semantigi.
- Tamamlayici OCA karari: `purchase_stock_price_unit_sync` receipt senkronu, ozel orkestrasyona karsin maliyetle karsilastirilmis (bagla vs yaz).
- Tipik eski-stok olcumu: receipt aninda elde eski A olur mu (oransal/FIFO dagitim sart mi, yoksa tarih kesimi yeterli mi); negatif stok blogu + fason-lokasyon muafiyetinin kesim kuralina etkisi.
- Davranissal edgeler staging'de: acik MO'da raw move done olmaz (tuketim produce/kapanista) teyidi; NCR konumu sayimi (ic konumsa kalan); by-product paylasimi; tamir-parca tuketimi kapsami (oneri: kapsam disi→gidere); tek-MO kurali; lotlu B'de lot-bagi dagitimi kaniti; phantom yuruyusu kaniti (ozel kod YOK); cok MO'lu urunde performans olcumu + FIFO sorgu stratejisi (son sifir-stoktan `date, id` sirali `search_read`; registry'siz sorgu + FOR UPDATE + sifir-alti sigdirma); kilit kapsami + OTV/tevkifat tabani (indirilemeyen KDV istisnasi) + tek Onayla sirali validate + yari-kesilme re-run kaniti; ic-ice transfer yuruyus disi kaniti; tek transaction rollback kaniti.
- Kapsam: yalniz TR sirketi (anglo=false/TRY); US olcum disi. Olcumler TR sirketteki bill/stock yevmiyeleri + kapanis girisi uzerinden.
- Kritik oran davranisi (diger-model iddiasi): receipt LC'ye tam havuz girildiginde Odoo'nun yalniz `remaining_qty/move.quantity` oranini isledigi staging'de kanitlanacak; `remaining_qty`/`remaining_value` alan adlari teyit edilecek.
- Alan adlari CANLI TEYITLI (2026-11-25): `mrp.production.subcontractor_id`, `stock.move.is_subcontract` + `cost_share` + `price_unit`, `mrp.bom.byproduct.cost_share`, `stock.move.remaining_qty`/`remaining_value`, `account.move.line.is_downpayment`, `res.company`: `hard_lock_date`/`purchase_lock_date`/`tax_lock_date` (+ user varyantlari); fason lokasyon `usage=internal` (TR loc 27) → kalan filtresine ek kosul gerekmez.
- Rapor: OCA bagla (instance'a 5. modul, `attach_git_addons` + `dirs` filtresi) vs `matiamobility_*` ozel yazim onerisi + gerekce + kalan belirsizlik.

## Notes
- Kaynak: `plans/purchase_price_after_receipt.md` §2. `docs/thirdparty.md` proseduru gecerli (canli 3rd-party kod repoya girmez).
- Butce: bounded (asiri dalmadan; deger katmayan taramada dur).
- Bagimlilik: pp-03/pp-04/pp-05 bu raporu bekler; pp-02 ile paralel yurutulebilir.
