# Rework Finish: labor + work note into wizard

## Amac
Tamir isinde Bitir'e basinca acilan pencerede iscilik suresi ve Yapilan Is ve Sonuc da doldurulsun; formda bu iki alan duzenlenemez (bitmis iste salt-okunur gorunur).

## Kapsam (matiamobility_qc)
- `wizards/ncr_rework_finish_wizard.py`: YENI `labor_hours` (Float, required) + `work_note` (Text, required); `default_get` prefill; `action_confirm_finish` dogrular + job'a yazar + `action_finish` cagirir.
- `wizards/ncr_rework_finish_wizard_views.xml`: 2 yeni alan + banner metni guncelleme.
- `views/ncr_rework_views.xml`: `labor_hours` + `work_note` readonly display (`readonly="1"`, `invisible="not ..."`, placeholder kaldirilir).
- `i18n/tr.po`: yeni wizard alan occurrence'lari + guncel banner; yeni msgid yok (tum stringler mevcut).
- `tests/test_ncr_lifecycle.py`: `_finish_job` wizard uzerinden labor/work gecirir.
- Manifest: 19.0.1.3.204 -> 19.0.1.3.205 (view/kod icin staging otomatik -u).

## Kabul
- Bitir penceresi labor + work + verify_note + verify_verdict ister; bos birakilirsa "Before finishing, fill in" UserError.
- Formda labor/work duzenlenemez; bitmis iste okunur gorunur.
- `lint_i18n --strict` 0/0, `check_manifest_bump` temiz.
