# QC check uretimi: Yeni butonu + tek-satir direkt form

- Amac: (1) transferdeki "QC Checks" listesindeki Yeni butonunu geri
  getir (menu'deki "Yeni yok" kurali global xpath eklenti oldugu icin
  transfer akisini da olduruyordu); (2) tek planli satirli firste buton
  direkt doldurulmus formu acsin (MO'daki `action_open_qc_check` deseni).
- Kapsam (`matiamobility_qc` 19.0.1.3.222 -> 3.223):
  1. `views/qc_views.xml`: `view_qc_check_list_no_create` kaydi SILINDI
     (forward-ref NOTE'uyla birlikte); `action_qc_check` (menu)
     `view_ids` birakti, yerine `context={'create': False}` aldi
     (menu'de Yeni yok, transferde var); check formu `create="0"` birakti
     (Yeni -> form -> kaydet yolu acildi).
  2. YENI `migrations/19.0.1.3.223/post-migrate.py`: yetim no-create
     view satirini `unlink` eder (XML silmek DB satirini dusurmez;
     idempotent, bulamazsa no-op). Bu migration OLMAZSA staging'de
     eklenti DB'de yasamaya devam eder, Yeni yine gelmez.
  3. `models/stock_picking.py`: `action_open_qc_checks` tek planli
     birimde bul-yoksa-yarat + direkt form acar (urun/lot/miktar/birim
     on-doldurulmus, plan snapshot kayitta donar; ikinci tik ayni
     taslagi acar, kopya uretmez); cok birimde liste aynen (context
     default'larla Yeni calisir). Birim = (urun, lot) + aktif planli
     sablon; miktar = gerceklesen varsa o, yoksa talep.
  4. Test: YENI `TestQcCheckDirectForm` (tek satir -> form + kayit +
     planda donmus revizyon; ikinci tik ayni kayit; iki urun -> liste).
- Kapsam-disi (bilerek): MO butonu aynen (zaten direkt form); check
  form alanlari/validasyon aynen; gate kurali aynen; rapor/liste
  kolonlari aynen.
- Canli dogrulama: prod'da E1TRRN15 sablonunda plan YOK (beklendigi gibi;
  staging'e yazilmis). Staging log kaniti: tiklamada `get_views` +
  `web_search_read` 200, traceback YOK -> sayfa saglikli bos liste
  (kayit yok) + Yeni butonu yok (bug). Staging DB'ye bakilamadi
  (env'deki staging URL bayat `staging-matia.odoobulut.com` 404;
  guncel `test-matia.cloudpepper.site` icin kimsede parola denenmedi).
  Buton gorunurlugu (`x_has_qc_plan`) aktif planin sablonla estigini
  kanitlar; kriter sayisi kayitta gorunur (bos plan kayitta
  "has no criteria" der - kurulum hatasi aninda belli olur).
- Kapi: py_compile + XML + `lint_i18n --strict` 0/0 (yeni kullanici
  metni YOK -> `tr.po` degismez) + `check_manifest_bump` temiz
  (migrations/ var -> bump SART, verildi). CI'da kosacak.
- Kabul: tek satirli firste buton planli formu direkt acar; cok
  satirlida liste + calisan Yeni; menude Yeni yoklugu korunur.
