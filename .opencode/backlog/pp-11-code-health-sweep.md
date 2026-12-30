---
id: pp-11-code-health-sweep
title: Kod sagligi supurmesi (statik + canli log + sema varsayimlari)
kind: verification
status: done
priority: 1
scope: repo geneli (matiamobility_* moduller + canli staging/prod sinyalleri)
---

## Objective
Kullanicinin "kodumuz saglikli ve tikir tikir calismali" beklentisine karsilik
sistematik supurme: statik kapilar, canli hata loglari, pp-09 suphelerinin
canli-dogrulamasi, denetlenmemis modullerin review kapsami, P1 duzeltme plani.

## Acceptance
- (A) Statik: `compileall`, `lint_i18n`, `lint_error_log` yesil.
- (B) Canli: staging+prod son loglarda tekrarlayan traceback yok (veya listeli).
- (C) pp-09 supheleri (S1-S6 price, S1-S4 cost, R1 supheleri) canli salt-okunur ile hukumlu.
- (D) Denetlenmemis moduller (inventory, manufacturing, qc, base, planning) review'a girdi.
- (E) P1+suphe sonuclari oncelikli takip planina donustu, kullanici onayi alindi.

## Execution
- (A) Statik: `compileall` (6 modul) OK, `lint_i18n` 0 hata, `lint_error_log` temiz.
- (B) Canli log: prod 30 eslesme — hepsi 11:19-11:20 arasi tek patlama, `can't adapt type 'NewId'`
  (cekirdek lot formu, kaydedilmemis lotun hareket gecmisi sorgusu). Kullanim sirasi:
  picking satir duzenleme -> move detay -> lot formu. Bizim kod degil (core sorgu, bizim
  lot eklentisi sadece arsiv One2many). Tekrar yok, staging temiz. Aksiyon yok;
  tekrar ederse kullaniciya "lotu once kaydet" notu.
- (C) pp-09 suphe canli-dogrulamalari: siradaki.
- (D) Review wave 2: D1 inventory ses_d8b84bde3ffe1zz6yHa0UB6Fs7 DONE (10 bulgu:
  1 security `action_cleanup_empty_lines` sudo-unlink grup kontrolsuz;
  2-7 correctness: PDF kapisi mimetype disi, unreserve paylasimli-hareket,
  validate-sonucu gozardi, parent/child cift-sayim, lot-usable sisirme, company filtresi yok;
  8-9 maintainability: kullanilmayan import, N+1; 10 skill-first notu. Supheler ayri listede).
  D2 manufacturing ses_d8b84bde2ffeXbt96O2omyp1vS DONE (no blocking; 3 potansiyel
  P1-P3: rezervasyon gormeyen 5 lot/seri kapisi, seri-otodoldurum UoM, sifirlanan
  yan-urunde picked=True; 3 polish L1-L3; 5 suphe S1-S5),
  D3 intercompany+base ses_d8b84bddcffeoXibD1zCDO6K0I DONE (10 bulgu:
  1 bug: ayni-isimli lot farkli-id'de spurious "already holds lot";
  2 SO-kaynakli satirda PO->SO yanlis-yon miktar sync;
  3 cross-company AccessError (sudo bir satir gec);
  4 olu `errors` sayaci (hep "0 failed");
  5 satis lotunun sessiz paylasima acilmasi;
  6 urun-degisiminde UoM/tax takibi yok;
  7 musteri-lokasyonu bosken fallback yok;
  8 backfill gunxsirket tekrarli arama;
  9 olu `_` import + Turkce log metni (polish);
  10 un-sudoed kur aramasi -> duplicate-rate riski. 6 suphe S1-S6).
- (E) SENTEZ: P0 pp-10 ile entegre (DONE). P1 paket onerisi:
  fiyat-duzeltme 8'li (R3), uretim kapilari repro-sonrasi (D2 P1-P3), envanter 7'li (D1 1-7),
  sirketler-arasi 1-3 + kucukler (D3). Supheler staging salt-okunur/repro ile hukum bekliyor.
  QC + planning 3. dalga olarak kaldi.
- Kod degisikligi YOK (bu bilet salt dogrulama); duzeltmeler ayri onayli is.
- Kapanis (2026-12-14): (A) statik yesil; (B) canli log: prod'da tek cekirdek NewId
  patlamasi + staging'de 2 MCP kesif sorgu hatasi (harici etki yok); (C) Faz A
  suphelerinin cogu dustu, 2'si pp-22 ile duzeltildi; (D) tum review dalgalari
  paketlere donustu ve entegre edildi. Ertelenenler (bilinen risk/kabul):
  rezervasyon yarisi + cift-bitirme kilitsizligi (kilit maliyeti urun karari ister),
  karisik-UoM toplu duzenleme (analizle dustu), agac UI (pp-23 rozeti yapildi,
  tam gecersiz kilma UI isi olarak kaldi).
- Next: kullanici paket secimi -> pp-12+ takip implementasyon.
