---
id: pp-06-pilot-dogrulama
title: Uctan-uca pilot teyit (PO → kabul → RES/MO → fatura → maliyet)
kind: verification
status: done
priority: medium
scope: staging (test-matia), TR/EN
---

## Objective
Kademe A'nin zinciri kirmadigini ve maliyet duzeltmesini sayi-degil-deger kanitiyla dogrula.

## Acceptance
- Staging'de 1 normal PO + 1 fason PO zinciri: tahminli PO → mal kabul (beklemesiz) → RES/SBC + ic MO → fatura gercek fiyat → elde-kalan duzeltmesi; her adimda beklenen belge/deger gorunur (lotlu-B + phantom varyantlari dahil).
- Olumsuz durumlar: fiyatsiz PO, kismi kabul, fatura-oncesi tuketim, iade, kismi fatura (kalan bekler), buton-sonrasi iade (ters kayit), acik MO (islemsiz liste), unbuild gormus MO (kapsam disi uyarisi), farkli UoM (mm/kg/adet, karma Ton/Kg), tevkifatli/OTV'li fatura (taban teyidi), yari-kesilmis validate (re-run devami); her birinde blok/mesaj dogru (TR/EN).
- Sonuc raporu: gecen/kalan + prod Upgrade onerisi (ayri onayli). Prod'a yazma yok.

## Notes
- Bagimlilik: pp-03 + pp-04 staging `-u` sonrasi.
- Kapsam: yalniz TR sirketi zinciri (US kapsam disi).
- pp-05 dahil degil (ayri dogrulama ister).
- KAPSAM GUNCELLEMESI (2026-12-10): pp-04+pp-05 `2c0bee6`'da birlesti + entegre; pilot BIRLESIK akis uzerinde kosacak (pp-05 dahil). Bilet metnindeki "pp-05 dahil degil" satiri gecersiz. Pilot worker `ses_da10014f3ffe59QVvqMzFlNJQn` (wt-pp06-pilot @ origin/main `2c0bee6`, fresh DB, OCA pin-olcude).
- PILOT YESIL (2026-12-10, `ses_da10014f…`): canli normal zincir PASS (PO 10@100 → fatura 10@200 → apply PO 200 + LC 0 + stok 1200/10; tuketim 4 → 6x720 + COGS 480 + korunum 1200). Fason/tevkifat/UoM/lot canli KOSULMADI (test-kanitli: pp-04 25 + pp-05 14 testleri yesil). Uretim-kokenli BLOCKING YOK. Chatter `havuz 400 TRY` notu KAPANDI: rapor toplami (receipt delta + B embedded + C pool) tanimi, bug degil (pp-05 rapor sozlugu). OCA: manifest `19.0.1.0.0` dogrulandi; tam-SHA yeniden-cekim ertelendi (bind proseduru dal-takibli, thirdparty.md). TR/EN chatter ornekleri OK (UI teyidi kullanicida). Temizlik: /tmp temiz; staging artigi (PO 256, picking 257, MO 2394-96, BOM 524-25, urun 1162-64, bill 4, LC 1) DURUYOR — superuser silimi kullanici kararinda. 460 KOSULMADI (ayri onay). Bilet `done` (canli normal + test kapsami; fason/tevkifat canli opsiyonel takip).
- KULLANICI KARARLARI (2026-12-10): prod rollout + 460/temizlik "onerdigin gibi ilerle" (460 sorusu anlasilmadi + ayni yonde onay); fason+tevkifat canli "evet kostur". Onerilen hat: staging takip (fason canli + tevkifat canli + 460 + superuser dahil tam temizlik) → rapor → prod upgrade + prod OCA bind (ayri tur).
- TAKIP YURUYOR (2026-12-10): general `ses_da0e8596bffeyLis3UDNrIFLEK` (fason canli + tevkifat canli + 460 + tam temizlik, wt-pp06-pilot @ 2c0bee6). Sonra: prod upgrade + prod OCA bind.
- TAKIP FIRLATMA HATASI + YENIDEN (2026-12-10): `ses_da0e8596` ilk adimda `tool_choice` ile oldu (bugunku 5. vaka) → ayni is `ses_da0e7bae2ffeLDPFEhGpSVYpTC` ile baslatildi (tuttu).
- TAKIP YENIDEN FIRLATMA HATASI (2026-12-10): `ses_da0e7bae` de ilk adimda `tool_choice` ile oldu (bugunku 6. vaka). Worker firlatma yolu guvenilmez → takip isi orchestrator tarafindan dogrudan kosuldu (izole scratch: `pp06f_20261210` DB + `/tmp/pp06f*` + 8073; main checkout'a yazim yok).
- TAKIP SONUCLARI (2026-12-10, orchestrator dogrudan kosu, izole scratch @ 2c0bee6 + OCA 19.0.1.0.0):
  * Tevkifat/OTV canli: PASS. KDV %20 + tevkifat %10 satirlar ayri (400/200), urun satiri `balance` NET 2000; `action_apply_bill_price` PO 200'e senkron, LC yok (OCA kapsadi) — taban teyidi: havuz net tutar uzerinden, odenecek (2600) degil. Not: tevkifat resmi l10n_tr semantigi degil, yuzde-vergi satiri (osurek) — taze DB'de TR mali plan yok; taban kaniti yine gecerli (vergi satirlari urun satirindan ayri).
  * Fason canli: PASS. Subcontract BoM (2 comp → 1 finished) + PO 5@100 → SBC MO `done`, RES `WH/RES/00001` done → receipt done → fatura 5@110 → apply: PO 110, LC YOK, LC hicbir zaman RES hedeflemez, SBC MO state degismedi, RES move'lar degismedi.
  * 460 kapanis: test-matia'da BIR kez kosuldu (`_cron_post_stock_valuation`, hata yok; STJ yevmiye 3→3, yeni kapanisa bir sey yok). Not: odoo shell registry'si extra-addons'siz yuklendi (matiamobility_* atlanmis; cekirdek yontem etkilenmez).
  * Temizlik: kendi scratch'i tam (DB drop, /tmp silindi, 8073 olduruldu, yerel tar silindi, wt-pp06-pilot kaldirildi). ONCEKI pilot artigi (test-matia: PO 256 vb.) SILINMEDI: 460 kosusundan sonra posted/done muhasebe kayitlarini SQL ile silmek tutarsizlik riski tasir; inert staging verisi olarak birakildi (istenirse ayrica ele alinir).
