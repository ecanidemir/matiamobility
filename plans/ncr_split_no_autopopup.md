# NCR split: otomatik popup kaldirma

## Amac
Karar olarak Split secilip Submit Decision'a basilinca split wizard'inin
otomatik acilmamasi; karar `split` olarak kaydedilip NCR formuna donulmesi,
bolme isinin header'daki "Split by Decision" butonuyla beklenmesi.

## Kapsam
- `matiamobility_qc` SADECE `wizards/ncr_decide_wizard.py` (split dali:
  `ncr.write(vals)` aynen, donus NCR form action) + docstring'ler + 1 test.
- View degisikligi YOK: `ncr_views.xml:44` butonu zaten
  `state == 'submitted' and decision == 'split'` iken gorunur; banner
  `submitted_split` (`ncr.py:1180`) bu iki-adimli akisi zaten destekler.

## Neden bu yorum
- "Karar verildi olsun" = `decision=split` NCR'a yazilir, state `submitted`
  kalir. `decided`'a erken gecis mumkun DEGIL:
  `_check_state_requirements("decided")` split'te `child_ids` ister
  (`ncr.py:3167`); split confirm (`ncr_split_wizard.py:502`) bunun icin
  `decided`'i cocuklarla birlikte yazar.
- Split dali zaten decide-gate'i bypass ediyordu (cocuk yokken gate gecemez);
  tek degisiklik donus action'i. Validasyon split confirm'deki
  `_check_split_ready`'de aynen kalir.

## Kabul kriteri
- Submit(split) -> NCR formuna donus, `decision == 'split'`,
  `state == 'submitted'`, split wizard ACILMAZ.
- Header "Split by Decision" butonu gorunur sartlari aynen
  (submitted + split + splittable + cocuksuz).
- `test_decide_split_returns_to_form_without_auto_popup` yesil.
- `lint_i18n --strict` 0/0, `check_manifest_bump` temiz (schema yok, bump yok).
