---
id: pp-02-muhasebe-karari
title: Fiyat-farki muhasebelesme karari (periodic AVCO)
kind: analysis
status: done
priority: high
scope: muhasebe + purchase/inventory/mrp etkilesimi
---

## Kapanis (orchestrator 2026-11-26) — status → done
- Uzman toplu tur (19 ONAY + 2 DUZELT) + onceki 2-8. turlar + Metin-1 ile karar TAMAM: dagilim (elde-kalan→stok, tuketilen→COGS, yevmiye yok), FX kurali (646/656), KDV-haric+iskonto tabani, kredi-notu tersi, kilit engeli, tek-adim yetki, net-delta ters LC, hurda→fire, kapanis aynen, PPV **712/712.01 expense_direct_cost**.
- KULLANICI KARARI: uzman B1-B3 hükmü Ek cevabinin yerini tutar → pp-04 + pp-05 ACILDI. Muhasebeci Ek cevabi gelirse uzlasma icin tekrar bakilacak (ayri not).

## Objective
Fatura kesinlesince farkin nereye yazilacagini (stok degeri vs COGS/gider, PPV/Landed Cost, kapanis girisi) muhasebeci + diger model teyidiyle netlestir.

## Acceptance
- AVCO + `periodic` kategorilerde (Finished/Semi/Raw-*/Spare) fatura-farki dagilimi yazili: elde kalan → stok, tuketilmis/satilmis → COGS/gider (ayri yevmiye YOK; diger-model teyitli 2026-11-25); `action_close_stock_valuation` etkisi dahil.
- Standard `Price Difference` hesabinin bu yapida oynadigi rol (yok) + Landed Cost'un rolu (var) acik; hesap plani degisikligi gerekiyorsa liste halinde (degisiklik bu bilette uygulanmaz).
- F1 kurali geregi diger model teyidi alindigi kayitli (tarih + karar).
- Doviz karari (2026-11-25): maliyete giren = fatura tutari (fatura kuru) − tahmini tutar (kabul kuru); odeme kuru farki finansal kur farki (muhasebeci teyidiyle kesinlesir).
- Diger aciklar KAPANDI (diger-model sartli onayi, 2026-11-25): vergi haric taban + indirilemeyen vergiler dahil; kredi notu negatif delta (miktarsiz satir paydayi sisirmez); kapali donem kod-ici engel (`fiscalyear_lock_date`+`tax_lock_date`); pp-05 ters-kayit kurali (kosulu YOK — ozel kosul kaldirildi, karar T0 recompute'unda; 7. tur); yetki karari verildi (ayri muhasebe onayi YOK). Sartlar: avans filtresi, agirlikli ortalama, receipt-LC tam havuz, cost_share, visited_mo_ids (hepsi pp-05/pp-01'e islendi).
- Kapsam: yalniz TR (anglo=false/TRY) + kurulu lc/stock journal'lar + kilit tarihleri; US kapsam disi.
- pp-05'in geriye-donuk yazimina onay sarti yazili (donem/kapanis/audit sinirlari).

## Notes
- Bloke edici degilse pp-03 yurür; pp-04/pp-05 bu karara uyar.
- Stok hareketi yok, 15'e yazma yok.
- Orchestrator checkpoint (2026-11-25): 2–8. turlar + uzman capraz-dogrulama plana islendi; KAPANIS muhasebeci Ek cevabini (PPV hesap adi) bekliyor — gelmeden pp-04/pp-05'e gecis YOK. pp-03, pp-01 alan karari cikana kadar zemin kesfiyle ilerliyor.
- Soru metinleri hazir: `plans/pp-02-muhasebeci-sorular.md` (muhasebeci, her soruda oneri var) + `plans/pp-02-diger-model-sorular.md` (diger model); kullanici diger modele kendisi soracak, cevabi getirince islenecek.
- Muhasebeci karari (2026-11-25): Metin-1'de 6. madde haric tumu Evet; 6. madde icin ayri muhasebe Validate onayi YOK (tek adim: onizleme + onayi butonu basan kullanici yapar).
- Diger-model 2. tur ALINDI (2026-11-25, kisa format): 4 onay + 3 duzeltme; duzeltmeler islendi (LC basina tek MO, sifir-alti korumasi, round(False); alan adlari canli semada dogrulandi). pp-02 girdileri guncel — orchestrator kapatir.
- 9. tur sorular (pp-01 sonrasi kalan gri alanlar, KISA format): `plans/pp-02-diger-model-sorular-9.md` (8 madde: C3 kapali-formu, negatif LC, byproduct dagilimi, miktarsiz satir, yari-kesilme re-run, unbuild, lotlu-B, kapanis kalemi); kullanici iletecek, cevap gelince pp-05'e islenecek.
- TOPLU soru paketi (2026-11-26, kullanici talebi): `plans/pp-02-uzman-toplu-sorular.md` (21 madde: A1-A10 onayli kurallar celiski kontrolu + B1-B3 acik muhasebe + C1-C8 acik teknik). Muhasebeci Metin-1 + Ek + onceki uzman capraz-dogrulama icinde birlesti; tekrarsiz. Kullanici uzman modele verecek.
- UZMAN TOPLU TUR ALINDI (2026-11-26): 19 ONAY + 2 DUZELT (A3 ifade + A7 davranis). Kapananlar: PPV hesabi **712 / 712.01 `expense_direct_cost`** (B1 — Ek-1 kapandi), vergi tabani + istisna (B2), negatif-fark sigani (B3), C1-C8 (C1 kod yolu + C5 no-commit kisiti + C8 kapanis hesaplari dahil). Detay: plan §9.7. A7 degisikligi plan §8.5'e + pp-05'e islenecek.
- KARAR BEKLIYOR (kullanici): uzman B1-B3 hükümleri muhasebeci Ek cevabinin yerini tutar mi (pp-04/pp-05 acilsin mi), yoksa muhasebeci imzasi mi beklenecek?
- 3. tur sorular (kapsam-cakismasi + defternellesme + on-kosul, KISA format): `plans/pp-02-diger-model-sorular-3.md`; kullanici iletecek, cevap gelince islenecek.
- Diger-model 8. tur ALINDI (2026-11-25, final mikro-tur): 2 onay + 1 duzeltme hukumleri (kilit metodu imzasi, PPV teknik kisit, tek-transaction rollback); duzeltmeler islendi.
- Muhasebe sorularinin UZMAN capraz-dogrulamasi ALINDI (2026-11-25): 1 duzeltme + 2 onay; SONUC: PPV hesabi EXPENSE (710/712, 150 YASAK); tevkifat istisnasi (indirilemeyen KDV); sigdir+uyar COGS-azaltici etki. Kalan: PPV hesap ADI/acilisi (muhasebeci) + staging kanitlari.
- Diger-model 3. tur ALINDI (2026-11-25, kisa format): 2 onay + 5 duzeltme; duzeltmeler islendi (cift-sayim YOK teyidi, d'nin taraflari `balance`/ilk `price_unit`, yalniz `purchase_line_id`, unbuild kapsam disi, FIFO sorgu stratejisi, on-kosul listesi). Cost-line hesap adi guncel KARAR: 710/712 EXPENSE (150 YASAK — 9. tur duzeltmesi).
- Diger-model 4. tur ALINDI (2026-11-25, kisa format): 5 onay + 3 duzeltme; duzeltmeler islendi (tahmini baz = receipt `move.price_unit` + registry icerigi; fason-lokasyon duzeltmesi `is_subcontracting_location` YOK → `usage=internal` yeterli; lotlu B'de lot-bagi birincil). `hard_lock_date`/`purchase_lock_date` canli semada DOGHRULANDI (onceki "YOK" notu yanlisti, filtre hatasiydi). Kalan: cost-line hesap adi (muhasebeci).
- 4. tur sorular (kalan gri alanlar, KISA format): `plans/pp-02-diger-model-sorular-4.md`; kullanici iletecek, cevap gelince islenecek.
- 5. tur sorular (son gri alanlar, KISA format): `plans/pp-02-diger-model-sorular-5.md`; kullanici iletecek, cevap gelince islenecek.
- Diger-model 5. tur ALINDI (2026-11-25, kisa format): 4 onay + 4 duzeltme; duzeltmeler islendi (LC tarihi = fatura `date`i; yan urunde `by_current_cost_price`; phantom kurali; ozel sifir-delta kurali YOK; no-registry + `description` etiketi).
- 6. tur sorular (sadelestirme turu — kod SILDIMEYE yonelik, KISA format): `plans/pp-02-diger-model-sorular-6.md`; kullanici iletecek, cevap gelince islenecek.
- Diger-model 6. tur ALINDI (2026-11-25, sadelestirme turu): 2 onay + 4 duzeltme; SONUC: phantom dalı + pay hesabi + registry modeli DÜŞTÜ (sema degisikligi sifirlandi); FIFO sinirli yuruyuse indi; sifir-alti katı blok → sigdir+uyar. pp-02 girdileri guncel — orchestrator kapatir.
- Diger-model 7. tur ALINDI (2026-11-25, implementasyon esigi): 2 onay + 5 duzeltme; duzeltmeler islendi (ic-ice transfer yuruyus disi; OTV dahil/tevkifat haric; PPV-disi LC'ler recompute disi; kilit kapsamı dar; tek Onayla sirali validate). Kalan: PPV hesap adi (muhasebeci) + staging kanitlari.
- 7. tur sorular (implementasyon esigi, KISA format): `plans/pp-02-diger-model-sorular-7.md`; kullanici iletecek, cevap gelince islenecek.
- Muhasebeciye EK sorular (PPV hesap adi + vergi tabani + sifir-alti kurali): `plans/pp-02-muhasebeci-ek-sorular.md`; kullanici iletecek.
- Diger-model 8. tur sorular (final mikro-tur, KISA format): `plans/pp-02-diger-model-sorular-8.md`; kullanici iletecek, cevap gelince islenecek.
- Muhasebe sorularinin UZMAN versiyonu (capraz-dogrulama, KISA format): `plans/pp-02-diger-model-muhasebe-sorulari.md`; kullanici iletecek, cevap gelince muhasebeci cevabiyla karsilastirilip islenecek.
- Ek sorular (gri alan + birim, KISA format): `plans/pp-02-diger-model-ek-sorular.md`; kullanici iletecek, cevap gelince pp-01/pp-05'e islenecek.
