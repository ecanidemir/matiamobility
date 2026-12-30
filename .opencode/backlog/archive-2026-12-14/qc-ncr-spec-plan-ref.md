---
id: qc-ncr-spec-plan-ref
title: Spec metni kalkiyor, plan adi/revizyonu otomatik referans oluyor
kind: implementation
status: done
---

## Execution
- worker: general (spec-plan-ref implementasyonu)
- sessionID: ses_df7413c09ffeXkuvZ2ciWX12Cq
- base SHA: 82e39ed
- delivery commits: 26c526d + 9dd05f2 (B1+P1) + 89a0d09 (pre-existing groups_id typo, main'den geliyordu)
- reviewer: odoo-reviewer, sessionID ses_df73c96f7ffekfMZxp8sSWL07E — B1 bloklayıcı kapandı, düzeltme diff'i TAMAM, yeni bloklayıcı yok
- CI: 45193055492 KIRMIZI (pre-existing typo) -> 45193974166 YEŞİL -> main fast-forward 82e39ed..89a0d09, push edildi; dal silindi (uzak+yakın)
- next: staging otomatik -u sonrası kullanıcı teyidi; sonra prod Apps Upgrade (ayrı onaylı). Kod: DONE.

## Objective
`spec_not_met` serbest-metin alani kaldiriliyor; yerine NCR acilisinda gecerli olan aktif Inspection Plan'in adi + revizyonu otomatik referans olarak yaziliyor ve salt-okunur saklaniyor. Plan revizyona ugrasa bile NCR'daki referans donuk kaliyor (mevcut `plan_id`/`plan_version` freeze mantigi korunuyor/genisletiliyor).

## Scope
- `matiamobility_qc/models/ncr.py` (spec/plan alanlari, `_freeze_plan`, `_compute_available_plans`, submit/phase kilitleri, `need()` kapilari)
- `matiamobility_qc/views/ncr_views.xml` (Report sekmesi plan referans gorunumu; spec alani kaldiriliyor)
- `matiamobility_qc/reports/ncr_report.xml` (spec satiri kaldiriliyor / plan referansi gosteriliyor)
- `matiamobility_qc/i18n/tr.po`, `__manifest__.py` (bump, staging otomatik `-u` tetikler)
- Arama/filtre/pivot'ta spec referansi varsa temizleniyor.

## Acceptance
- NCR formunda Material Specification Reference metin kutusu YOK; Inspection Plan + Revision salt-okunur referans olarak gorunuyor (plansi olan urunde otomatik dolu, plansizda bos).
- Tek urun + aktif plan varsa `plan_id`/`plan_version` server tarafinda ataniyor ve sonradan plan revize edilse bile NCR'daki deger degismiyor; mevcut `plan_id`/`plan_version` degisikliginde `qc_freeze_plan` disi yazim reddi aynen duruyor.
- Eski `spec_not_met` verisi icin cozum raporda belirtiliyor (varsayilan: kolon orphan birakilir, veri kaybi yok; karar degisirse migration ile tasiyabilir).
- `python scripts/lint_i18n.py --strict` 0/0, py_compile OK, XML parse OK, `check_manifest_bump` temiz.
- Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.

## Dependencies
- Bagimsiz; once bu is kosar (formun Report bolgesine diger isler dokunmaz).
- Siradaki: qc-ncr-decide-popup -> qc-ncr-impact-tab -> qc-ncr-segregate-hide (hepsi `ncr.py`/`ncr_views.xml`'e dokundugu icin SIRALI kosar, paralel YOK).
