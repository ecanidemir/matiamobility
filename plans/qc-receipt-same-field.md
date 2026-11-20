# Plan: NCR vendor-return receipt = source transfer (tekrar sorma)

## Ariza
- Staging `WHTR/NCR/26-00080-3`: `picking_id = WHTR/IN/26-00198` secili iken karar wizard'i `Vendor Return Receipt` (`receipt_picking_id`) alanini bos gosterip tekrar soruyor.
- Beklenti: kaynak transfer onayli giris fisi ise ayni kayit kullanilsin, ikinci kez sorulmasin.

## Kok neden (kod-kanitli)
- `models/ncr.py::_effective_return_receipt()`: `picking_id` done+incoming ise onu doner, yoksa `receipt_picking_id` doner.
- Gate `_check_vendor_return_eligible()` bos `receipt_picking_id` vals'ini direkt fail veriyordu (kaynak yeterli olsa bile); CI'daki yeni test bunu yakaladi.
- `wizards/ncr_decide_wizard.py::default_get` + `wizards/ncr_redecide_wizard.py::default_get` yalniz `parent.receipt_picking_id` kopyaliyor; kaynak done-incoming olsa bile wizard bos aciliyor.
- Sonuc: kayit da patliyordu (bos submit fail), gorunum de yanlisti (bos alan tekrar sorar).

## Duzeltme (SADECE 4 dosya + manifest + test)
1. `models/ncr.py::_check_vendor_return_eligible`
   - `vals` bos receipt tasiyorsa kaynak done-incoming ise kaynak sayilir (once bos deger direkt fail veriyordu).
2. `wizards/ncr_decide_wizard.py`
   - `default_get`: `receipt_picking_id = parent._effective_return_receipt().id or False`
   - `_decide_vals`: wizard degeri `ncr.picking_id` ile ayniysa `False` yaz (kaynak sayar, DB'de cift bag olusmaz; kapida ayni sonuc).
   - Docstring'e "kaynak sayar" notu.
2. `wizards/ncr_redecide_wizard.py`
   - `default_get`: ayni effective prefill.
   - `action_confirm_redecide`: ayni normalizasyon (kaynakla ayniysa `False` gonder).
3. `tests/test_ncr_lifecycle.py`
   - YENI `test_decide_wizard_prefills_source_receipt`: done-incoming kaynakli NCR'da wizard `receipt_picking_id` kaynagin id'si ile acilir; submit karari gecer; NCR'de `receipt_picking_id` bos kalir ve `_effective_return_receipt()` kaynagi doner.
4. `__manifest__.py`: `19.0.1.3.203 -> 19.0.1.3.204` (models degisikligi + staging otomatik `-u` tetiklemek icin).

## Bilerek yapilmayanlar
- Yeni alan/yeni gorunum kosulu YOK (minimal duzeltme; cift-alan gizleme ayri is olur).
- `help` metinleri degismedi (i18n churn yok).
- NCR formuna `receipt_picking_id` eklenmedi (alan yalniz karar aninda anlamli; iz Close sekmesinde `x_receipt_return_id` ile gorunur).

## Kapi
- `py_compile` + XML parse + `lint_i18n --strict` 0/0 + `check_manifest_bump` temiz.
- Stored alan YOK (pencere riski yok) ama kod degisikligi icin `-u matiamobility_qc` SART (staging otomatik).
- Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
