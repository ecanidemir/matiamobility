---
id: pp-01-oca-19-tarama
title: OCA 19.0 tarama + staging olcum (fiyat-sonrasi maliyet)
kind: research
status: done
priority: high
scope: matiamobility_purchase, thirdparty.md proseduru
---

## Execution (orchestrator 2026-11-25)
- Worker A (OCA tarama): researcher, session `ses_deb968a38ffe5lZFExV4qF85Vp`, TAMAMLANDI.
- Worker B (staging olcum): general, session `ses_deb968a36ffeeimvUeJ5jA8bzr`, TAMAMLANDI.
- Kapasite: 3/3 dolu (3. is pp-03 zemin kesfi). Review/bekleyen yok.
- Next: iki rapor birlesince bind-vs-build onerisi + pp-03 alan karari; edge olcumleri (acik-MO/NCR/lot/phantom/performans/FIFO/kilit/OTV/tevkifat/rollback) takip isi olarak acilacak.

## Researcher raporu (session `ses_deb968a38ffe5lZFExV4qF85Vp`, TAMAMLANDI, rev `0a3f986`)
- Hukum: 19.0 CE'de hazir derin cozum YOK; plan §2 "YOK" dogrulandi.
- `purchase_stock_price_unit_sync` (19.0.1.0.0, AGPL-3, depends `purchase_stock`): yalniz `done` hareketin `price_unit`'ini PO satir yaziminda esitler; fatura→PO koprusu ayri is; AVCO+periodic'te muhasebe yalniz kapanis girisinde. Prosedure uygun — BAGLANABILIR (5. OCA modulu, `dirs` filtresi).
- `product_cost_price_avco_sync` / `purchase_stock_cost_update`: kaldirilma degil, 19.0'a migrate EDILMEMEME (katman mimarisi olu; port = yeniden yazim). 19.0 karsiligi yok.
- `purchase_landed_cost` (masraf dagitimi) + `stock_landed_costs_purchase_auto` (bos taslak otomasyonu): prosedure uygun AMA ise uymuyor — baglama. Viindoo OPL-1 + ucretli: politika disi.
- ONERI: (a) `purchase_stock_price_unit_sync` bagla (ucuz, receipt duzeltir) + (b) derin fark icin ozel "Fiyati Isle" (plan §7 aynen). Reddedilen: port (katman olu + `manual` varsayimi TR `periodic` zeminine ters).
- Staging'e devreden belirsizlikler: (a)'nin `done` move'da `value`/avg zinciri + kapanis kalemi; fatura→PO koprusu (pp-02/pp-04); §7 kritik oran + MO-LC kalan-disi + `cost_share` (kod yazilmadan kapanmaz); `mrp_production_ids` + `button_validate` davranisi.

## Staging olcum raporu (session `ses_deb968a36ffeeimvUeJ5jA8bzr`, TAMAMLANDI)
- A1/A2: tahmini fiyatla PO onayi + mal kabul BLOKSUZ (WHTR/IN/26-00230; `price_unit=0` denenmedi — edge isine devredildi).
- A3: tuketim produce/kapanista (acik MO raw `confirmed`, `value=0`); **dogrulandi**.
- A4 (kritik): fatura posted sonrasi hareket `value 1000→2000` OTOMATIK (periodic+AVCO); tuketilmis pay sabit. `move.value` fatura sonrasi siser → donmus baz `price_unit` karari guclendi.
- A5: kapanis girisi giris-noktasi bulunamadi, KOSULMADI — edge isine devredildi.
- B1: `mrp_production_ids` many2many, ters link yok; B2: cok-MO serbest (cekirdek kisit DEGIL, konvansiyon); B3: finished-only **dogrulandi** (cift-sayim yok); B4 `by_current_cost_price` olculmedi; B6 done-LC iptal reddi **dogrulandi** (negatif LC tezi).
- C1: `remaining_qty`/`remaining_value` yalniz `stock.move`'da; C2 temiz vakada ORAN validate'te **dogrulandi**; C3 karisik-tarihte basit-oran TUTMADI → `recompute-and-topup` "olc, tahmin etme" ZORUNLU.
- D2: NCR `usage=internal` sayima dahil; D3/D4 (byproduct/lot-bagi) ornek yok — olculmedi.
- E1: `hard_lock_date` MEVCUT (plan §8.12 "YOK" notu curutuldu → plan duzeltildi); company 1 `fiscalyear_lock_date=2026-01-01`. E2: kilit-kontrolu yalniz server-side. E3: `balance` + `price_unit` okunabilir.
- Artik: staging'de `PP01-TEST` kayitlari duruyor (delil; temizlik karari ayri). odoo19-core'da landed-cost/valuation sayfasi YOK — otorite canli olcum.

## Edge takip (session `ses_deb8b91daffefZYefrD6YaTSG1`, TAMAMLANDI)
- Kapsam (bounded): price=0 confirm/validate, kapanis giris-noktasi (kosmadan), C3 izolasyon, byproduct `cost_share`, lot-B lot-bagi, phantom, kilit/para, FIFO performans sondasi. Yeni kayitlar `PP01E-` prefix'li.
- Ara not (2026-11-25): ilk edge denemesi yontem hatasiyla bos dondu ("staging kimligi yok" — yanlis; onceki tur ayni kimlikle XML-RPC ile olctu, `odoo_19` MCP prod'a bagli oldugu icin staging'de kullanilmaz). Ayni oturuma duzeltme verildi (staging URL/DB + ayni kimlik + `scripts/smoke_lib.py` deseni + prod MCP'ye dokunma yasagi). Ders: "erisilemiyor" hukmu verilmeden once repo'daki calisan desen + onceki turun yontemi kontrol edilir.
- Edge SONUCLARI: price=0 confirm+validate BLOKSUZ (PO/26-00173 + WHTR/IN/26-00233; pp-03 eksik parcasi kapandi); kapanis girisi = server-action 460 `Stock Account: Inventory Valuation Closing` → `_cron_post_stock_valuation` (KOSULMADI); C3'te basit kalan-orani CURUTULDU (gozlenen ~0.444, beklenen 0.8 degil — kapali-form kod-okuma ister); byproduct: `cost_share` depolama OK, dagitim olculmedi; lot-B `lot_id` bagi calisiyor; phantom **dogrulandi** (ozel kod tezi); 4 kilit alani mevcut; 3 yeni 19.0 tuzagi: `remaining_qty` search'te `>` desteklemez (client-side filtre), `purchase.order.line.product_uom` YOK (`product_uom_id`), `product.product.detailed_type` YOK (`type`+`is_storable`); performans: TR 12.008 harekette 500'luk sayfa ~0.1sn. Artik: staging'de 2 adet @0 stok kirliligi (avg'ye gomulu — sonraki kosular bilmeli).
## SENTEZ — pp-01 KAPANDI (orchestrator 2026-11-25, status → done)
- Bind-vs-build KARARI: (a) `purchase_stock_price_unit_sync` (19.0.1.0.0, AGPL-3) 5. OCA modulu olarak baglanir (`dirs` filtresi; prosedur uygun) + (b) derin fark icin plan §7'deki ozel "Fiyati Isle" (yerlesik LC orkestrasyonu, degerleme-rewrite yok). Reddedilen: port (katman olu), `purchase_landed_cost`/`stock_landed_costs_purchase_auto` (ise uymuyor), Viindoo (OPL-1). Baglama icrasi pp-04'tedir (pp-02 Ek cevabi bekleniyor).
- pp-03 ALAN KARARI (baglayici): tahmini fiyat `price_unit`'te tasinir; ayri alan YOK. Dayanak: tek tasiyici + 0-fiyat confirm/validate bloksuz + fatura sonrasi `value` otomatik duzelir (`price_unit` donmus baz).
- Eski-stok sorusu: FIFO yuruyus SART (C3 basit-orani curuttu; `recompute-and-topup` "olc, tahmin etme").
- pp-05'e devir (implementasyon tuzaklari): `remaining_qty` search `>` desteklemez (client-side filtre); `product_uom`→`product_uom_id`, `detailed_type`→`type`+`is_storable`; C3 kapali-formu kod-okuma ister; tek-MO cekirdek kisit degil konvansiyon; kapanis girisi server-action 460 (KOSULMADI).
- pp-06'ya devir: staging artiklari (`PP01-TEST`, `PP01E-`, 2 adet @0 kirlilik) sonraki kosularca bilinmeli; byproduct-dagitim + lotlu-B zincir olcumu pilot kapsaminda.
- Worktree: acilmadi (arastirma/olcum salt-okunur + uzak); birakilacak workspace YOK.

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
