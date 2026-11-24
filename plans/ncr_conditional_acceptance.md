# NCR Conditional Acceptance (Şartlı Kabul)

## Amaç
- Reporter Suggestion Type: `Return to Stock` (Stoğa İade) + `Concession` (Taviz) → tek seçenek `Conditional Acceptance` / `Şartlı Kabul`.
- Decision Result: `Accept Under Concession` / `Tavizle Kabul` → `Conditional Acceptance` / `Şartlı Kabul`.
- Key `return_stock` korunur (logic, split, history, transfer akışı aynen); sadece etiket değişir.
- Mevcut `corrective_proposal_preset='conditional'` kayıtlar `return_stock`'a taşınır.

## Kapsam
- `matiamobility_qc` SADECE.
- Değişen: `models/ncr.py` (decision + preset), `models/ncr_decision_history.py`, `wizards/ncr_decide_wizard.py`, `wizards/ncr_redecide_wizard.py`, `wizards/ncr_split_wizard.py` (docstring + qty field string/help), `views/ncr_views.xml` (filtre), `i18n/tr.po`, migration `19.0.1.3.237/pre-migrate.py`, `tests/test_ncr_lifecycle.py` (etiket assertion), manifest bump 236→237.
- Değişmeyen: karar mantığı (`_check_concession`, transfer, close), `rework_verdict conditional` / `Conditional Pass`, concession wizard (ayrı legacy akış).

## Kabul
- Yeni NCR formunda öneri türünde tek Şartlı Kabul seçeneği; karar listesinde Şartlı Kabul.
- `lint_i18n --strict` 0 hata; `check_manifest_bump` temiz; py_compile + XML parse temiz.
- Stok hareketi YOK; 15'e yazma YOK; prod'a DOKUNULMADI.
