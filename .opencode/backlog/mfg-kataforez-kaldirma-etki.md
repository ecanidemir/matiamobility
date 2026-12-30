---
id: mfg-kataforez-kaldirma-etki
title: M3T2PB16/18 kataforez adimi kaldirma - acik PO/MO etki analizi
kind: research
status: done
---

## Kapanis (2026-12-14, kullanici onayli)
- Hedef tamamlandi: M3T2PB16/18'de kataforez kaldirildi (kaynak->boya), 775 toplam 43 (14+29) + 390 toplam 34 (10+24), kataforez kodlari arsivlendi.
- Devreden takipler: (1) 776 kaynagi icin MO 2374 + sayim; (2) 776 hayaleti (-14/+14) sonraki fiziki sayimda duzeltilecek; (3) PO/26-00121 satir 1511 (4x M3MTPB03) normal akisinda.

## Objective
M3T2PB16 (Indoor Tail 1 Painting) ve M3T2PB18 (Outdoor Tail 3 Painting) BOM'larindan kataforez adimini kaldirip kaynaktan sonra direk boyamaya gecmenin acik PO/MO'lara etkisini cikar ve guvenli gecis plani oner.

## Zincir (prod, 2026-12-14)
- BOM 495 `[M3T2PB16] Painting` (subcontract, NAKE 351): satir 1432 = 1x `[M3T2PB06] Cataphoresis` (product 389)
- BOM 496 `[M3T2PB18] Painting` (subcontract, NAKE 351): satir 1433 = 1x `[M3T2PB08] Cataphoresis` (product 774)
- BOM 356 `[M3T2PB06] Cataphoresis` (subcontract, NAKE 351): satir 1179 = 1x `[M2T2WN01] Welding` (product 391)
- BOM 358 `[M3T2PB08] Cataphoresis` (subcontract, LEHMANN 106): satir 1181 = 1x `[M2T2WN02] Welding` (product 776)
- Hedef degisiklik: 495 satiri 389->391, 496 satiri 774->776 (kaynak direk boyama).
- BOM'lar repo kodunda yok (grep 0); canli veri, UI degisikligi, manifest bump/deployment yok.

## Acik isler (prod)
- MO WHTR/MO/26-00100-002 (id 2380): Welding 391 qty24 confirmed, tuketim 0.
- MO WHTR/SBC/26-00876-002 (id 2429): Cataphoresis 389 qty24 confirmed (NAKE); ham 53902 = 24x Welding 391, tuketim 0. PO/26-00121 satir 1512 (34 adet, 10 teslim, kalan 24) ile eslesiyor.
- MO WHTR/MO/26-00047-002 (id 2374): Welding 776 qty20 confirmed.
- MO WHTR/SBC/26-00779 (id 2170): Cataphoresis 774 qty34 confirmed (LEHMANN); ham 51861 = 34x Welding 776, 14 tuketilmis (partially_available). PO/26-00077 satir 1409 (34 adet, 0 teslim) ile eslesiyor.
- PO/26-00121 (NAKE, purchase): satir 1512 M3T2PB06 34/10; satir 1659 M3T2PB08 14/14 (tam teslim, kapatilabilir).
- PO/26-00077 (LEHMANN, purchase): satir 1409 M3T2PB08 34/0.
- Acik Painting PO/MO YOK (tum painting satirlari cancel; MO yok).

## Kural
BOM degisikligi geriye donuk islemez: acik MO'da bom_id + move_raw_ids, acik PO'da product_id donmustur. Degisiklik yalniz yeni MO/PO'da gecerli olur.

## Secenekler
- A (temiz gecis, onerilen): acik kataforez islerini eski akisla bitir (ozellikle kismi teslimli/tuketimli olanlari), BOM'u sonra degistir; yeni MO/PO yeni akistan acar. Ara stokta kataforezli parca kalirsa tuketilir.
- B (iptal + yonlendir): henuz tuketim/teslim olmamis kataforez MO/PO'yu iptal edip welding stogunu direk painting'e yonlendir. Kismi islerde (1512, 2170) lot/miktar mutabakati sart; ambiguitede hard-stop.
- Vendor notu: 358 LEHMANN, 495/496 NAKE. Kataforez kalkinca LEHMANN isleri biter; NAKE'a welding gider. Iptal edilecek LEHMANN PO'su icin mutabakat gerekir.

## PO/26-00121 duzeltme notu (2026-12-14, kullanici beyanı)
- PO/26-00121 kataforez kodlariyla acilmis; olmasi gereken paint kodlariymis (1512: 389 degil 390; 1659: 774 degil 775).
- PO durumu purchase; in-place urun degisimi yok (done move 220 var). Duzeltme = kalan receipt iptali + bagli MO iptali + dogru kodla YENI PO.
- Picking 220 (done): 35x524 + 10x389 + 14x774 teslim alindi (stokta durur, gecmis korunur).
- Picking 295 (assigned, hazir): 4x524 + 24x389 bekliyor. 24x389 satiri MO 2429 (24x389, tuketim 0) ile eslesiyor.
- 1511 (M3MTPB03, 39/35) bu ailenin disinda; dokunulmayacak.
- Kullanicinin "43" talebi netlesmedi: 774 (kataforez) mi 775 (paint) mi? Yeni PO miktari bunu bekliyor.

## Kararlar (2026-12-14, kullanici)
- 43 = M3T2PB18 paint (775) 43 adet; yeni NAKE paint PO'sunda yazilacak. Kataforeze adet eklenmez.
- Prod'a henuz dokunma (iptal/BOM/arsiv icin onay yok). Plan paylasildi, icra onay bekliyor.
- Arsiv kapsami: urun + BOM (BOM 356/358 pasif, urun 389/774 arsiv).
- Stoktaki 10x389 + 14x774 bekletilecek.

## Icra kaydi (2026-12-14)
- Adim 1 TAMAM (dogrulamali): MO 2429 `cancel` (uretim 0; ham 53902 cancel, 24x391 rezervasyonu dustu — stoktan cikmamisti) + receipt move 53899 `unlink` (picking 295 artik sadece 53898/4x524; satir 1512: 34/10, kalan talep yok).
- Adim 2 TAMAM (dogrulamali): LEHMANN'a FIILEN SEVKIYAT YOKMUS (kullanici beyan) — vendor mutabakati kalkti, sadece bilgi verilecek. MO 2170 `cancel` (uretim 0; ham 51861 cancel) + receipt move 51703 `unlink` (3 move-line ile birlikte silindi; picking 306 diger ~39 move ile assigned duruyor; satir 1409: 34/0, kalan talep yok; PO/26-00077'nin diger 29 satirina dokunulmadi).
- Yontem notu: stock.move.action_cancel Odoo 19'da YOK (AttributeError) — politika dosyasindaki yanlis girdi temizlendi; tek satir kaldirma = unlink (assigned + done degil).
- Picking 295'e DOKUNMAYIN uyarisi gecerli: 53898 (4x524) assigned bekliyor, normal akisiyla teslim alinacak.
- ACIK NOKTA (stok duzeltmesi): 776 hayalet kayit duruyor — Production -14 / Subcontracting +14 (rezervasyon 0). Kullanici karari: simdi ellemiyoruz, sonraki fiziki sayimda duzeltilecek. LEHMANN'a "34'luk 774 talebi kapandi, sevkiyat yapilmayacak" bilgisi verilecek.
- Adim 3 TAMAM (taslak): Yeni paint PO `PO/26-00183` (id 260, NAKE, draft) acildi — satir 1669: 775x14 (1892.15), satir 1670: 390x10 (2417.85). Fiyatlar pricelist default; confirm ONCESI kullanici kontrol edecek. Confirm ESKI BOM ile yapilacak (degisimden once) — sira kritik.
- Adim 4 TAMAM (confirm, kullanici yapti): PO `purchase` oldu. Uretilenler (ESKI BOM, dogru): MO 2451 (10x390, bom 495) + MO 2450 (14x775, bom 496), ikisi de confirmed; ham 54003 (10x389) + 54000 (14x774) `waiting`. Resupply picking `WHTR/RES/26-00476` (Stock->Subcontracting, 10+14) confirmed — depo valide edecek, sonra boyali teslimat gelecek.
- Teslimat TAMAM (kullanici onayladi): picking IN/26-00293 `done`; MO 2450 (14) + MO 2451 (10) `done`; satirlar 1669: 14/14, 1670: 10/10.
- Adim 5a TAMAM (BOM degisimi, dogrulamali): satir 1432: 389->391 (BOM 495 artik kaynak tuketiyor); satir 1433: 774->776 (BOM 496 artik kaynak tuketiyor). Stoktaki 389/774 sifirlandi (10+14 tuketildi).
- Adim 5b TAMAM (taslak): Yeni parti PO `PO/26-00184` (id 261, NAKE, draft) — satir 1671: 775x29, satir 1672: 390x24. UYARI: fiyatlar 200/150 geldi (onceki PO'da 1892/2417 idi) — placeholder gorunuyor, confirm ONCESI kullanici duzeltecek. Confirm ayrica kaynak arzi (391: MO2380 24 + serbest; 776: MO2374 20 + geri cekilecek 14) hazir olunca yapilacak.
- Adim 5d TAMAM (confirm, kullanici yapti — fiyatlar duzeltildi): PO `purchase`. Uretilenler (YENI BOM, dogru): MO 2452 (29x775, bom 496) + MO 2453 (24x390, bom 495), ikisi de confirmed; ham 54008 (29x776) + 54011 (24x391) `waiting`; resupply picking 312 (54012/54013) hazir. OPERASYONEL NOT: 776 arzinda 14 hayalet sayima bagli — depo, kaynak uretimi (2374) + sayimla kapatacak.
- Adim 5c TAMAM (arsiv, dogrulamali): BOM 356 + 358 pasif; product.template 389 + 774 arsiv (varsayilan aramada gorunmuyor, gecmis korunur). Yeni BOM satirlari saglam: 495->391, 496->776.
- PO/26-00121 son durum (2026-12-14): 1511 (M3MTPB03, 39/35) kalan 4 picking 295'te assigned — normal akisla teslim alinacak, bu isin disinda, DOKUNULMADI. 1512 (389, 34/10) kalan talep yok — kapandi. 1659 (774, 14/14) tam — kapandi. PO'nun kendisi acik kalir (1511 kismina kadar).
- Yetim RES temizligi (2026-12-14, dogrulamali): RES/26-00452'deki 24x391 (move 53187, iptal MO 2429'un artik talebi) + RES/26-00475'teki 20x776 (move 53188, iptal MO 2170'in artik talebi = 14 hayalet + 20) etkisizlestirildi. Yontem: unlink zincir bagindan dolayi reddedildi ("Baska bir isleme bagli...") — talep 0 yazildi, paylasimli picking'ler (259: 52697 4x durur; 304: diger ~19 move durur) korundu.
0. Freeze: yeni kataforez talebi acma. Yeni paint PO'yu taslak hazırla ama BOM degismeden CONFIRM ETME (yoksa eski BOM ile kataforez isteyen MO uretir).
1. PO/26-00121 temizligi (satir bazinda): picking 295'teki SADECE 24x389 (move 53899) iptal (4x524/1511 durur) -> MO 2429 iptal (tuketim 0, temiz) -> satir 1512 kalan kapanir; 1659 (14/14) kapali. PO'nun kendisi kapanmaz.
2. PO/26-00077 satir 1409 temizligi (satir bazinda, PO kapanmaz): picking 306'daki SADECE move 51703 (34x774) iptal (diger ~39 move durur) + MO 2170 iptal. 14 WIP icin LEHMANN mutabakati sart (islenmediyse geri cek, islendiysa teslim al). Diger 29 satira dokunulmaz.
3. Yeni NAKE paint PO: 775x43 (+390 ihtiyac kadar). BOM degisiminden SONRA confirm.
4. BOM: 495 satir 1432: 389->391; 496 satir 1433: 774->776. Dogrulama: taslak MO ile komponent kontrol (confirm etmeden sil).
5. Arsiv (en son): BOM 356/358 pasif, sonra product.template 389/774 arsiv. Stok ve gecmis korunur.
- Uyari: 43x775 icin 43x776 welding gerekir; guncel kaynak arz (MO 2374 qty20 + subcontracting 14 rezerve) yetersiz gorunuyor — confirm oncesi kaynak uretim plani netlesmeli.
- 1511 (M3MTPB03) bu isin disinda. Data degisikligi: restart/deploy/bump yok.

## Iade secenegi degerlendirmesi (2026-12-14, kullanici sorusu)
- Oneri gecerli ve en temiz yol: teslim alinmis kataforezleri (10x389 + 14x774, picking 220) NAKE'e IADE et + kalan 24x389 receipt + MO 2429 iptal + dogru kodla TEMIZ paint PO (775x43 + 390 ihtiyac) ac.
- Sartlar: (1) NAKE iade kabulu (fason iscilik bedeli/credit note — muhasebe etkisi var, diger model/muhasebe teyidi sart, proje kurali), (2) LEHMANN WIP 14 bu plana DAHIL DEGIL (ayri vendor, ayri mutabakat).
- Kritik uyari: kataforez iadesi KAYNAGI geri getirmez (welding MO'larda tuketildi). Yeni 43x775 icin 43x776 sifirdan gerekir; mevcut kaynak arz yetersiz gorunuyor (776: MO20 + 14 rezerve; 391: stok 0, MO24). Yeni PO confirm'i kaynak plani netlesmeden yapilMAmali.
- Iade sonrasi PO satirlarinda alinan miktar duser, stok duser; gecmis (done move) korunur, silinmez.

## PO/26-00077 kapsam duzeltmesi (2026-12-14, kullanici uyarisi)
- PO/26-00077'de 30 satir var; bize ait TEK satir 1409 (774, 34/0). Diger 29 satir (baska urunler, cogunlukla kismi teslimli) aynen devam eder — PO'nun kendisi ASLA iptal edilmeyecek.
- Satir 1409'un talebi paylasimli picking 306'da (assigned): SADECE move 51703 (34x774) iptal edilir, diger ~39 move'a dokunulmaz.
- Bagli MO 2170 (bom 358) iptal; 14 WIP (move 51861) vendor mutabakatiyla cozulur (islenmediyse geri cek, islendiysa teslim al).
- Kural: iptal/degisiklik HER ZAMAN exact ID + satir bazinda; PO kapatma YOK.

## Hedef (2026-12-14, kullanici)
- Son durum: M3T2PB18 paint (775) toplam 43 (14 geldi) + M3T2PB16 paint (390) toplam 34 (10 geldi).
- "Geldi" = bugun stokta kataforez olarak duran 14x774 + 10x389. Odoo'da 774/389 olarak alinan miktar paint satirina TASINAMAZ; donusum ancak ESKI BOM ile son bir boyama partisiyle olur (496: 14x774->14x775, 495: 10x389->10x390).
- Aritmetik: 775: 14 (son eski parti) + 29 (yeni BOM) = 43. 390: 10 (son eski parti) + 24 (yeni BOM) = 34.
- Sonuc: 1409 satirinin 34/0 talebi yeni akista ise yaramaz (774 biriktirir) — SADECE move 51703 + MO 2170 iptal (PO'nun ostu satirlarina dokunulmaz) + 14 bare welding geri cekme gerekir. NAKE 295'teki 24x389 + MO 2429 iptal (24x391 serbest kalir, 24x390 yeni partiye yeter). 776 ihtiyaci 29: MO 2374 (20) + geri cekilen 14 = 34, yeterli (+5 artar).
- Iade secenegi (yukarida) rafa kalkti: 10+14 iade edilmeyecek, son eski partiyle paint'e donecek.

## Kaynak geri kazanimi (gecerli)
- Kapli teslimatlar (10x389 + 14x774): FIZIKSEL olarak kaynaga cevrilemez (kataforez kaplama geri alinamaz); son eski partiyle paint'e donusur.
- Henuz islenmemis kaynak: MO 2429'un 24x391'i hic cikmamis (move 53902 qty 0) — MO iptalinde rezervasyon cozulur, stokta kalir, ek islem gerekmez. LEHMANN'daki 14x776 fason lokasyonda hala kaynak kodlu (move 51861 qty 14) — vendor islemediyse geri cekilebilir (ic transfer), islendiysa ya bitir-teslim al ya iade.
