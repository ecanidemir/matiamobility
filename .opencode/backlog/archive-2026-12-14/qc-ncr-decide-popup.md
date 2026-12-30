---
id: qc-ncr-decide-popup
title: Decide popup sadelestirme (concession kalkiyor, repair'da gerekce gizli)
kind: implementation
status: done
---

## Execution
- worker: general (decide-popup sadeleştirmesi)
- sessionID: ses_df72f9459ffedeUais0abra1xH
- base SHA: 89a0d09
- delivery commits: be4a5d4 + cfd57b5 (CI'ın yakaladığı eski test referansı temizliği)
- reviewer: odoo-reviewer, sessionID ses_df720747effejEumTvCQyZID88 — BLOKLAYICI YOK (bypass deliği yok, migration idempotent, i18n tamam)
- CI: 45198431226 KIRMIZI (eski test kalkmış wizard alanını yazıyordu) -> 45199323051 YEŞİL -> main fast-forward 89a0d09..cfd57b5, push edildi; dal silindi
- Ara-durum: risk hiçbir kapıda istenmiyor; Close kapısı qc-ncr-impact-tab ile geliyor.
- next: staging otomatik -u sonrası kullanıcı teyidi; sonra prod Apps Upgrade (ayrı onaylı). Kod: DONE.

## Objective
Decide popup (ve redecide/verify/concession wizard'lari) sadelestiriliyor: `Risk Assessment` alani kalkip Impact sekmesine tasiniyor (alan duzenlemesi impact isinde, bu is wizard tarafini temizliyor); `Accept Under Concession` seciminde `concession_justification` alani kalkıyor, tek gerekce `decision_note` oluyor; `Repair` seciminde `Decision Justification` gizleniyor, zorunlu gerekce `Evaluation of any Adverse Effect` olup icerigi `decision_note` alanina da kopyalaniyor.

## Scope
- `matiamobility_qc/wizards/ncr_decide_wizard.py`, `ncr_redecide_wizard.py`, `ncr_verify_wizard.py`, `ncr_concession_wizard.py` (+ view XML'leri)
- `matiamobility_qc/models/ncr.py` (`concession_justification` alan kaldirma, `_check_state_requirements` decide/close kapilari, `_decide_vals`/redecide confirm kopyalama mantigi, migration)
- `matiamobility_qc/views/ncr_views.xml` (Decide sekmesi concession/repair gorunum kosullari), rapor, `i18n/tr.po`, `__manifest__.py` (bump)
- Kullanici karari: `concession_justification` modelden SILINIR; mevcut veri migration ile `decision_note`'a eklenir (uzerine yazmadan, bos degilse ayirac ile).

## Acceptance
- Tum karar tiplerinde popup'ta `Risk Assessment` YOK.
- Concession seciminde `Concession Justification` alani YOK (wizard + NCR formu + rapor); gate yalniz `decision_note` ister; eski concession kayitlarinin gerekcesi `decision_note`'ta korunur (migration kanitli).
- Repair seciminde `Decision Justification` gizli; `rework_adverse_effect` zorunlu ve yazilan icerik NCR `decision_note`'una da kopyalanir (tekrar yazilmaz).
- `lint_i18n --strict` 0/0 (stale msgid temizligi dahil), py_compile + XML parse OK, `check_manifest_bump` temiz, yeni/guncellenen testler CI'da yesil.
- Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.

## Dependencies
- qc-ncr-spec-plan-ref SONRASI kosar (ayni `ncr.py`/view dosyalarinda cakisma olmamasi icin; SIRALI, paralel YOK).
- qc-ncr-impact-tab ile ayni gate fonksiyonuna dokunur; impact isi bu isin uzerine rebase olur.
