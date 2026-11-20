# Transfer emirleri: kararda onaylı açılış + kapanış kurtarma düzeltmesi

## Amaç
1. Karar transferleri (internal/outgoing) **taslak yerine onaylı (confirmed)** açılsın — depo ana ekranda yakalasın.
2. **Tamir kararı yalnızca tamir işi açar**; iade transferi tamir kararında AÇILMAZ.
   Tamir geçip mal sağlam çıkınca yönetici Yeni Karar ile iade kararı verir,
   transfer o zaman açılır (kodda zaten böyle: re-decide akışı).
3. Kapanıştaki kurtarma (`_prepare_missing_execution_documents`) aynı-transaction
   yarat+denetle döngüsünü kessin (26-00079'daki hayalet INT artışı).

## Kapsam (SADECE `matiamobility_qc`)
- `models/ncr.py`: `_prepare_execution_picking` sonunda `action_confirm()` + chatter;
  `_prepare_scrap`/`_prepare_missing_execution_documents` bool döner;
  `action_close` kurtarma ürettiyse doğrulamadan dön + `_open_execution_documents`
  action'ini döner; tamirde eksik transferde kapanış "önce iade kararı ver" der
  (kurtarma yaratmaz); rework dalı SADECE iş açar.
- `tests/test_ncr_lifecycle.py`: 3 yeni test (tamirde transfer yok;
  hurda kurtarma kalıcı + kapanır; tamir-pass → iade kararı → onaylı INT → kapat).
- `i18n/tr.po`: 3 yeni kayıt + 5 "draft/taslak" metni "ready/hazır" diline (EN + TR,
  `#. module:` + `#:` occurrence'li).
- `__manifest__.py`: bump (staging otomatik `-u` için).

## Bilerek değişmeyenler
- Hurda emirleri taslak kalır (kapsam dışı).
- Fiş-iadeli tedarikçi iadesinde picking yok (fişin standart Return akışı aynen).
- Miktar/lot satırları aynen (miktar 0, tamirde lot boş — oto-rezervasyon deligi kapalı kalır).
- `write` tarafındaki `closed` kapısı aynen (sahte kapatma koruması).
- Rozet (`execution_status`) sadece `done` ayirir — onaylı açılış rozeti bozmaz.
- Re-decide eski transferi iptal eder (done ise bloklar, aynen).

## Kabul
- `action_decide` (rework) sonrası `return_picking_id` boş + işler açık.
- `action_decide` (return_stock) sonrası transfer `draft` değil.
- Kurtarma üreten `action_close`: NCR `decided` kalır, belge DB'de vardır, dönüş action'dır.
- Tamir-pass NCR'de `action_close` "önce iade kararı" der; iade kararı sonrası onay + kapatma çalışır.
- Kapılar: `lint_i18n --strict` 0/0, `check_manifest_bump` temiz, py_compile temiz, CI yeşil.
