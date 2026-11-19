# Plan: tuketim satiri NCR satir duzenine (v2)

## Amac
Harcanan Parcalar satiri, NCR acilisindaki Etkilenen Urunler satirinin
aynisidir: urun, kaynak lokasyon, lot/seri, miktar, eldeki, birim.
TR'de acilan is TR deposunun Stok+Yedek Parca kapsamindan bakar
(NCR ile ayni `stock_spare` yardimcilari).

## Kapsam (matiamobility_qc 19.0.1.3.151 -> 1.3.152)
- `models/ncr_rework.py`:
  - YENI `available_source_location_ids` (M2M, `stocked_location_ids` +
    mevcut kaynak korunur) + `available_qty` ("On Hand",
    kaynak seciliyse `available_qty_at`, bosken kapsam toplami lota
    gore).
  - `_compute_available_lots` -> `stocked_lot_ids` (depo kapsamli);
    `free_lot_ids` root parametresi geri alindi (olu kod olmasin).
  - `auto_source_location_ids` + `plan_auto_consumption` ->
    `stock_spare_location_ids` kapsami (Stok alti + Yedek Parca).
  - Import: `available_qty_at, stocked_location_ids,
    stocked_lot_ids, stock_spare_location_ids`.
- `views/ncr_rework_views.xml`: satir sirasi product, source
  (domain), lot, qty, available_qty (salt-okunur), uom; `bom_qty`
  listeden kaldirildi (alan durur); gizli tasiyicilar eklendi.
- `wizards/ncr_rework_consume_wizard.*`: kaynak domain'i, `On Hand`
  gostergesi, lot listesi ayni kapsama daraldi.
- `i18n/tr.po`: "Available Source Locations" + 2 help + "On Hand"
  + help icin yeni model-anahtarli kayitlar (mevcut TR wording
  kopyalandi); yeni msgid YOK sayilir (kelimeler mevcut).
- `tests/test_ncr_lifecycle.py`: v1 testleri kapsam degisikligiyle
  gecerli (raflar Stok alti); + `available_qty` ve kaynak-domain
  assertion'lari.
- Schema degisikligi YOK (tum yeni alanlar compute store=False) ->
  bump staging otomatik `-u` icin.

## fields_get dogrulamasi
- Onceki plandaki `lot_stock_id`/`usage`/`child_of` gecerli.
- `stock_spare_location_ids`, `stocked_lot_ids`,
  `stocked_location_ids`, `available_qty_at` imzasi koddan okundu
  (`ncr_stock.py`, `ncr_create_wizard.py`); NCR ile birebir ayni
  cagri bicimi kullanildi.

## Ek (ayni surum): forecast ikonu + "satir silin" cumlesi kaldirildi

- Satirda urun yaninda forecast ikonu (`fa-area-chart`, cekirdek
  `stock_forecasted` client action): rezerv/giris/cikis gorunur,
  rezerve eden belge uzerinden kaldirilabilir. Sihirbazda da ayni
  buton.
- Form bilgi metnindeki "Delete rows that need no material."
  cumlesi kaldirildi (miktarsiz satir zaten cekilmiyor, kafa
  karistiriyordu).
- NCR'daki "Repair Instructions" (tamir talimati) tamir isi
  formunda salt-okunur gorunur (related, store yok -> schema
  degisikligi yok, i18n churn yok).
- Miktar girilen satirda cikan parca karari zorunlu: miktar > 0 ise
  Hurda veya Takip NCR secilmeli (kart/karar mesaji mevcut msgid
  ile ayni).
- Cikan parca detaylari otomatik turetilir: karar disinda giris
  yok. Urun/miktar/birim satirdan, lot tamir edilen unite lotundan
  (Bitir aninda `_derive_removed_part`); takip NCR aynen otomatik
  acilir. Form ve sihirbazdan cikan-urun/miktar/birim/lot +
  sistem sutunlari (Takip NCR, Tuketim Hareketi) kaldirildi (model
  ve rapor aynen durur).
## Kabul kriteri

- Satirda: urun | kaynak (depoya gore) | lot | miktar | eldeki |
  birim; eldeki = Bitir kapisinin uyguladigi sayi.
- Kaynak bos Bitir: Stok+Yedek toplami, lota gore, cok konuma
  bolunebilir; kaynagi dolu satir eski gibi.
- `lint_i18n --strict` 0/0, `check_manifest_bump` temiz,
  py_compile + XML temiz.
