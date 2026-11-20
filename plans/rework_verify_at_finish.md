# Rework verification moves to job finish

## Amac
Dogrulama NCR basligindan kalkar, is bitimine tasinir: bitiren teknisyen
muayene bulgusu + hukum girer (Ge358? no — Gecti/Kaldi), NCR Tamir sekmesi
ayna gorur, yonetici okuyup Record New Decision'a basar. Start Next Repair
Round kalkar (yeni tur = rework ile yeni karar). Sartli Gecti taviz
wizard'iyla yonetici tarafindan verilir.

## Kararlar (kullanici onayli)
- Bitiren kaydeder (verified_by = bitiren, otomatik).
- Hukum is bazinda; NCR hukum kurali: bir Kaldi varsa Kaldi.
- Bitirmede Sartli Gecti yok (Gecti/Kaldi); taviz ayri wizard.
- NCR alanlari salt-okunur ayna olarak durur (sema degisikligi NCR'da yok).
- Kapanistaki yonetici + farklilik kurali kalkar (bitirenin hukmu yeter).

## Kapsam (matiamobility_qc)
- YENI `ncr_rework.verify_note` (Text) + `verify_verdict` (pass/fail) stored
  (sema -> bump sart).
- YENI `ncr_rework_finish_wizard` (bulgu zorunlu + hukum zorunlu) ->
  confirm: job'a yazar + `action_finish()` + NCR ayna (`ncr_finish` ctx).
- YENI `ncr_concession_wizard` (gerekce + mevzuat onayi zorunlu) ->
  confirm (manager): trio + verdict=conditional + approver=self
  (`ncr_concession` ctx + faz muafiyeti).
- NCR `_mirror_rework_verification(finished_job)`: ayna alanlari gunceller
  (notlar birlesik, verified_by = son bitiren, date = bugun, hukum kurali).
- write(): `ncr_finish` ctx VERIFY_FIELDS muafiyeti (icerik re-dogrulamali);
  `ncr_concession` ctx muafiyeti (manager, decided rework).
- Kapanis kapisi: yonetici/farklilik kontrolleri dustu; fail mesaji
  "yeni karar" diline cevrilir. Checklist satiri ayni sekilde.
- Resolver: `rework_verify` yalniz legacy (bitmis ama hukumsuz is) +
  tam-iptal turlerde; yeni akis uretmez. Save Verification butonu durur
  (legacy gorunurluk aynen). `rework_fail` etiketi "Record new decision".
- SILINEN: Start Next Repair Round butonu + `action_rework_round`.
- Job form Finish butonu -> finish wizard (action).
- Manifest: 2 yeni wizard view + access satirlari + bump. tr.po: yeni +
  guncellenen + stale temizligi.

## Kabul kriteri
- Bitirme wizard'siz mumkun degil (bulgu + hukum zorunlu); job'da kayitli.
- Gecti -> ready_close -> Close; Kaldi -> rework_fail -> Record New
  Decision -> rework yeni tur acar (round+1), scrap da secilebilir.
- Sartli Gecti yalniz taviz wizard'iyla (trio sartiyla kapanir).
- Legacy (hukumsuz bitmis is) Save Verification ile kapanabilir.
- `lint_i18n --strict` 0/0, `check_manifest_bump` temiz, yeni testler yesil.
