---
issue: 17
id: qc-ncr-placeholders
title: Yol gosterici placeholder metinleri (oneri + karsilanmayan sart)
kind: implementation
status: done
---

## Objective
Raporlayan Onerisi ve Karsilanmayan Sart alanlarina ne yazilacagini anlatan silik sablon metni (EN+TR).

## Acceptance
- corrective_proposal: "I suggest ... because ... / Expected outcome: ..." + TR.
- spec_not_met: "Drawing ... / paragraph ... : unmet requirement ..." + TR.
- Adverse placeholder aynen (zaten tutarli).
- Sadece view + tr.po + manifest 19.0.1.3.70; kapi lint 0/0 + XML.

## Execution
- worker: general (suggestion placeholder text)
- sessionID: ses_e20849a82ffeWKtCYB8pJCBMGQ
- base SHA: b3a8bf049febcaed8ad5afb4a7081f14b14c173d
- commit: 1c3291e (push YOK)
- reviewer: odoo-reviewer, sessionID ses_e208213eaffeGekX72AnIIrNQ5 — BLOKLAYICI YOK
- push: b3a8bf0..1c3291e done (gates re-run pre-push: diff-stat 3 dosya, lint 0/0, XML OK)
- next: staging panel Update now + `-u matiamobility_qc` + TR/EN placeholder teyit (kullanicida); sonra done

- KAPANIS 2026-12-11: kod stagingde canli teyitli, ekran teyidi kullanici feragatiyle atlandi.
