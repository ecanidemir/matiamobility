# Plan: taviz onay alanlarini kaldir (no-approval concession)

## Istek (kullanici, onayli)
`Tavizi Onaylayan` (concession_approved_by) ve `Musteri / Mevzuat Onayi Alindi`
(customer_regulatory_ok) alanlari kalksin; karari kaydeden yonetici zaten
onaylayan kisidir, ikinci imza/kutucuk gerekmiyor.

## Karar
- `matiamobility_ncr.concession_approved_by` + `customer_regulatory_ok`
  stored alanlar SILINIR (sema degisikligi -> manifest bump 19.0.1.3.206 -> .207; araya giren kardes .204/.205/.206'lar yuzunden numara yukseltilmistir).
- `Tavizi Onayla` butonu (`action_approve_concession`) ve `ncr_concession_approve`
  context'i SILINIR (tek isi approver damgasiydi).
- Taviz kapisi (`_check_concession` + `_check_concession_write` + redecide
  return_stock dali + JS `ncr_gate.js` iki dal) YALNIZ gerekce
  (`concession_justification`) ister. Karari kaydeden = onaylayan (decider_id
  zaten damgali).
- `Record Concession` wizard'i YASAR: gerekce yazar + Conditional Pass kurar
  (musteri kutusu kalkar). Decide/redecide/verify wizard'larindaki ilgili
  alanlar + 3 form gorunumundeki satirlar + raporun 2 satiri kalkar.
- Rapor: `Concession Justification` + `Decided By` satirlari aynen (onay izi
  karari kaydeden kisi olur).
- Gerekce (`concession_justification`) ZORUNLU kalir (decide/close/redecide/
  conditional kapilari aynen).

## Kabul kriteri
- Formda/raporda/wizard'larda iki alan ve Tavizi Onayla butonu yok (TR/EN).
- return_stock karar + gerekce ile kapanir (onaysiz); gerekcesiz kapanmaz.
- Conditional Pass gerekce ile kapanir; gerekcesiz kapanmaz.
- `lint_i18n --strict` 0/0, `check_manifest_bump` temiz, py_compile + XML OK,
  ilgili testler guncel.
