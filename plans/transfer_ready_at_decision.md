# Transfer emirleri: kararda onaylı açılış + kapanış kurtarma düzeltmesi

## Amaç
1. Karar transferleri (internal/outgoing) taslak yerine **onaylı (confirmed)** açılsın — depo ana ekranda yakalasın.
2. Tamir (rework) kararı da transferi **karar anında** açsın (tamir bitiminde/kapanışta değil).
3. Kapanıştaki kurtarma (`_prepare_missing_execution_documents`) aynı-transaction yarat+denetle döngüsünü kessin (26-00079'daki hayalet INT artışı).

## Kapsam (SADECE `matiamobility_qc`)
- `models/ncr.py`: `_prepare_execution_picking` (sonuna `action_confirm()` + chatter),
  `_prepare_decision_moves` (rework dalına picking ekle), `_prepare_scrap` (bool dön),
  `_prepare_missing_execution_documents` (bool dön), `action_close` (kurtarma ürettiyse
  doğrulamadan dön + belgeyi açan action dön), YENİ `_open_execution_documents`,
  docstring güncellemeleri (draft -> ready).
- `tests/test_ncr_lifecycle.py`: 2 yeni test (rework kararda onaylı transfer;
  kurtarma kalıcı olur + ikinci kapanış kapatır).
- `i18n/tr.po`: 2 yeni kayıt (EN + TR, `#. module:` + `#:` occurrence'li).
- `__manifest__.py`: bump (staging otomatik `-u` için).

## Bilerek değişmeyenler
- Hurda emirleri taslak kalır (kapsam dışı).
- Fiş-iadeli tedarikçi iadesi: picking yok, fişin standart Return akışı aynen.
- Miktar/lot satırları aynen (miktar 0, tamirde lot boş) — oto-rezervasyon deligi kapalı kalır.
- `write` tarafındaki `closed` kapısı aynen (sahte kapatma koruması).
- Rozet (`execution_status`) sadece `done` ayrımı yapar — onaylı açılış rozeti bozmaz.

## Kabul
- `action_decide` (rework, stoklu) sonrası `return_picking_id.state != 'draft'`.
- Kurtarma üreten `action_close`: NCR `decided` kalır, transfer DB'de vardır, dönüş action'dır;
  transfer onaylanınca ikinci `action_close` kapatır.
- Kapılar: `lint_i18n --strict` 0/0, `check_manifest_bump` temiz, py_compile temiz, CI yeşil.
