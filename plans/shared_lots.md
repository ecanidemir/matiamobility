# Paylasilmis lot/seri zorunlulugu (TR+US ortak)

Tarih: 2026-11-19. Durum: onayli (kullanici: "her zaman ortak lot/seri").
Hedef: 19'da ayni (ad, urun) ile TR+US cift kayit uretilemesin.

## 1. Cekirdek dayanak (staging kaynak kod, `stock/models/stock_lot.py:103-122`)

- `_check_unique_lot`: (urun, ad) icin sirketsiz kayit + sirketli kayit YAN YANA duramaz
  (hata verir); iki FARKLI sirketli kayit serbest (mevcut 1061 ciftin sebebi).
- `_compute_company_id`: urune sirket verilirse lotu da sirketler (ileride delik).
- `_check_company_auto = True`: capraz sirket yazimi zaten bloklu.

## 2. Temizlik (tek seferlik, staging)

- `scripts/merge_shared_lots.py` (XML-RPC tasima, dry-run: 2482 satir) +
  `scripts/merge_shared_lots.sql` (tek transaction: repoint + sifir-kontrol +
  sil + sirketsizlestir). Kazanan: cok referansli, esitlikte TR.
- Siralama onemli: once normalize (harita duzeltmesi bitti), sonra merge.

## 3. Onleme (kalici, `matiamobility_inventory`)

- `stock.lot.create` override (`@api.model_create_multi`): ayni (ad, urun)
  aktif kayit varsa onu paylasima acip DONDUR (yeni acilmaz); yoksa her zaman
  `company_id=False` ile ac. Tum uretim yollari (Generate Serial, fis, API) kapsanir.
- `write` guard: sirket yazimi, ayni (ad, urun) baska aktif kayit varsa UserError.
- Test (3 adet, post_install): capraz-sirket reuse, dogustan paylasimli, sirket yazimi.
- i18n: 1 yeni UserError mesaji EN+TR.
- Bump: 19.0.1.2.7 -> 2.8 (model degisikligi) -> staging otomatik -u.

## 4. Sira

1. Merge SQL staging'de (onayli) -> sifir cift teyidi.
2. Guard kod + test + bump -> PR -> CI -> main -> staging -u.
3. Staging canli teyit: TR+US ayni seri uretimi tek kayitta birlesiyor.
4. Prod: once import (`--prod`), sonra merge SQL (prod), sonra guard upgrade'i.
