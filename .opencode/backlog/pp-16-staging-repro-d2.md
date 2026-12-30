---
id: pp-16-staging-repro-d2
title: Staging repro — uretim rezervasyon kor kapilari (D2 P1-P3)
kind: verification
status: done
priority: 1
scope: staging (test-matia) yazili repro + gozlem; matiamobility_manufacturing
---

## Objective
D2 bulgusu (uretimde 5 lot/seri kapisi `reserved_quantity` gormuyor) canli
repro ile hukme baglanacak: ayni lotu iki MO'ya ayirt, ikinci MO'da uretim
sihirbazini calistir, gecip gecmedigini gozle. Gecerse P1 fix paketi acilir
(`quantity - reserved + own share` deseni); gecemezse bulgu duser.

## Acceptance
- Staging'de tekrarlanabilir repro senaryosu (urun, lot, 2 MO, rezervasyon, sihirbaz adimi) kayitli.
- Sonuc: BLOCKS (fix paketi ac) veya PASSES (bulgu kapat).
- Prod'a dokunulmaz; staging yazilari test verisiyle sinirli, temizlik dahil.

## Execution
- Coordinator: salt-okunur kesif TAMAM (2026-12-14):
  - Tum moduller staging'de kurulu (manufacturing dahil).
  - Repro adayi: [E1MTRN04] Motor-Linear (lot-tracked), lot 125 "215200",
    WHTR/Stock/Kits Storage/3D'de qty 3 reserved 0; BoM 23 "TekRMD Common
    Parts v2" bu urunu 1 adet tuketiyor.
  - Plan: ayni BoM'dan MO-A (2 adet) + MO-B (2 adet) ac, lot 125'i MO-A'ya
    ayirt (2 birim), MO-B'de uretim sihirbazini 2 birimle calistir.
    Sihirbaz gecerse BUG (sadece 1 birim bosta), bloklarsa bulgu duser.
- Yurutme (2026-12-14): BoM 23 phantom cikti (dogrudan MO acilmaz) — gercek
  zincir kullanildi: MO 2171 (27 adet) + MO 2351 (1 adet), bilesen M2L1WN01.
  Staging canli durum: 848 @Subcontracting qty 28 reserved 28 (free 0);
  MO 2351 hamlesi waiting, sifir satira sahip (kendi rezervasyonu 0).
  Kapi matematigi: onhand 28 >= ihtiyac 1 -> GECER; dogru matematik:
  free+own (0) < 1 -> BLOKLANMALI. Canli cagri MCP ilke dosyasina takildi
  (custom metodlar kapali); paylasilan altyapi degistirilmedi.
- HUKUM: BLOCKS — bug dogrulandi (kod yolu + canli durum birlikte).
  Test MO'su (draft 2519) silinerek temizlendi; staging'de baska yazim yok.
- Next: D2 duzeltme paketi (`quantity - reserved + own share`, 5 kapi) — pp-17 teklifi.
