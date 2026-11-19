---
id: ic-code-review
title: Intercompany module independent review
kind: verification
status: done
---

## Objective
matiamobility_intercompany 19.0.1.1.0 için bağımsız odoo-reviewer denetimi; MUST-FIX vs öneri ayrımı, her bulgu canlı kanıtlı.

## Acceptance
- Tüm değişen dosyalar (models/*.py, views/*.xml, security CSV, i18n) mapping + rules + merits pass ile incelenir
- Her bulgu: dosya/satır + hata senaryosu + düzeltme + guideline bölümü veya judgement
- Reviewer iddiaları canlı kod/kaynakla doğrulanır (geçmişte 2 halüsinasyon vardı: tr.po + CSV)

## Scope
- Repo-only, DB yazımı yok. İade otomasyonu kapsam dışı (kilitli karar: manuel).
- Reviewer: odoo-reviewer subagent, fresh session

## Execution
- worker: odoo-reviewer
- sessionID: ses_e25fab0cfffeKbfLZ7JMfCxDFU (odoo-reviewer - ic module review, DONE 2026-11-14)
- workspace: main checkout (read-only)
- base SHA: 09e06a0 (updated from 4eab302; QC-only delta, IC files unchanged presumed - verify on resume)
- Hüküm: FIX-THEN-INSTALL. MUST-1 (dış savepoint all-or-nothing, stock_picking.py:64-67+127-148) + MUST-2 (sudo'lu location, sale_order_line.py:20-30). NOTE-1 yüksek öncelik (wizard message_post/form ACL, reçeteli doğrulama bekliyor).
- next: MUST-1+MUST-2 ic-fixes'e taşındı; prod bu düzeltmeler + NOTE-1 doğrulamasından sonra
