# NCR: submitted yerine decided (form)

- Amac: form ustundeki Reporting grubundaki `submitted_by` / `submit_date`
  alanlari kaldirilir; ayni konuma `decider_id` / `decide_date` gelir.
  Gerekce: NCR'i acan kisi submit etmeden birakamadigi icin reported =
  submitted oluyor; karar bilgisi daha degerli.
- Kapsam (SADECE `views/ncr_views.xml`, view-only, schema YOK):
  1. Reporting grubu: `submitted_by` + `submit_date` satirlari silinir,
     yerine `decider_id` + `decide_date` konur (her durumda gorunur;
     karar verilene kadar bos durur - eski submitted davranisiyla ayni).
  2. 3. Decide sekmesindeki "Decision Record" separator + grubu kaldirilir
     (ust baslikla birebir ayni iki alani gosterdigi icin tekrar olurdu).
- Degismeyenler: model alanlari (`submitted_by`/`submit_date` damgasi
  `action_submit`'ta aynen yazilir, gecmis kayitlar korunur), server
  guard/stamp mantigi, rapor (`reports/ncr_report.xml` aynen - form
  kapsami disi), liste/arama/pivot gorunumleri.
- Canli `fields_get` (staging, `matiamobility.ncr`): 6 alan da mevcut ve
  string'ler EN - `Reported By`, `Report Date`, `Submitted By`,
  `Submission Date`, `Decided By`, `Decision Date`. Yeni alan adi YOK,
  ezber yok. Yeni kullanici metni YOK -> `tr.po` degismez.
- Kapi: `lint_i18n --strict` 0/0, XML parse, `check_manifest_bump`
  temiz (models/ degismedigi icin bump sarti YOK; staging otomatik `-u`
  tetiklemek icin patch bump verilir).
- Kabul: formda ustte Reported + Decided gorunur, Submitted hicbir
  form konumunda yoktur; Decide sekmesinde tekrar yoktur (TR/EN).
