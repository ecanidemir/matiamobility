# NCR split: karar decided'a gecer, bolme butonla beklenir

## Amac
Karar olarak Split secilip Submit Decision'a basilinca split wizard'i
OTOMATIK ACILMASIN; NCR `decided` duruma gecsin ve bolme isi header'daki
"Split by Decision" butonuyla beklesin.

## Kapsam
- `matiamobility_qc` SADECE `wizards/ncr_decide_wizard.py` (split ozel
  dali silindi, tum kararlarla ayni yol), `models/ncr.py` (decide
  gate + `action_open_split`), `wizards/ncr_split_wizard.py` (confirm
  guard + yardim), `views/ncr_views.xml` (buton kosulu), `i18n/tr.po`
  (2 msgid guncelleme + 1 stale dusus), test, manifest bump.

## Neden bu sekilde
- `decided` erken gecis gate'i engelliyordu: decide gate split'te
  `child_ids` istiyordu (`ncr.py`). Kaldirildi; cocuk kapsama sarti
  kapanista duruyor (`_check_close_split` -> `_check_split_quantities`,
  cocuksuz decided parent Close'ta "does not add up" yer).
- `decision` `_PHASE3_FIELDS`'ta oldugu icin decided sonrasi karar
  kilitli kalir (split olarak sabitlenir); `_prepare_decision_moves`
  split'te zaten erken donuyordu (belge uretilmez).
- Buton `submitted + decided` ikisinde gorunur (legacy submitted+split
  kayitlar da bolunebilir); confirm guard da ikisini kabul eder.
- Banner `children_pending` (`ncr.py` resolver) cocuksuz decided
  split'i zaten destekler.

## Kabul kriteri
- Submit(split) -> `decision == 'split'`, `state == 'decided'`,
  cocuk yok, NCR formuna donus, split wizard ACILMAZ.
- Header "Split by Decision" butonu decided split cocuksuzda gorunur.
- Cocuksuz decided split Close'ta bloklanir.
- `test_decide_split_returns_to_form_without_auto_popup` yesil.
- `lint_i18n --strict` 0/0, `check_manifest_bump` temiz (view arch
  degisti -> bump 19.0.1.3.180, staging otomatik -u icin).
