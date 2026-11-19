---
id: ic-verify-staging
title: Intercompany staging re-verification (17/17 + wizard)
kind: verification
status: done
---

## Unblock (2026-11-14)
- OCA attach + 3 modül staging'e kuruldu (ic-oca-attach DONE). Verify resume: önce modül versiyonları + şirket ayar tablosu, sonra 17/17 rollback'li.

## Resume-2 bulgu (2026-11-14, verify worker kanıtlı)
- Modüller installed (89): OCA 19.0.1.0.6 + 19.0.1.0.2 (1 patch ileride, NOTE) + IC 1.1.0.
- v2 yapılandırma UYGULANMAMIŞ: so_from_po False (beklenen True), sale_auto_validation True (beklenen False), karşı-bağlam listeler ters (TR-bağlam US→id 2 TRY, US-bağlam TR→id 1 USD). Prob: PO onayında SO-FOUND [].
- Matris BLOKLU (17 koşulmadı, FAIL yok). Sıradaki: v2 remediasyon + matris.

## DONE (2026-11-14, 17/17 PASS)
- v2 config commitli (TR/US so_from_po True, sale_auto_validation False, karşı-bağlam id 4/3, Tedarikçi Para Birimi BOŞ).
- S1-S8 + S9-S11 + S12-S13 + W1-W3: 17/17 PASS, hepsi rollback'li, LEAK 0, iz 0, prod'a dokunulmadı.
- purchase 19.0.1.0.2 davranış farkı gözlenmedi. S9 vergi notu: bill supplier_taxes_id'den alır (OCA kuralı, dokümante).

## Blocker (2026-11-14, verify worker kanıtlı)
- Staging'de OCA `multi-company` attach'ı YOK: managed 2 modül (matiamobility.git + OCA/web.git), diskte multi-company 0, DB'de purchase_sale_inter_company + account_invoice_inter_company KAYITSIZ, res_company'de OCA kolonları YOK. 17/17 koşulamadı (0 PASS/0 FAIL, iz 0).
- 01:03 refresh attach'ı kırmadı; attach zaten yoktu + refresh sonrası şirket-ayar satırları gitti.
- Staging installed: base 2.2.2, inventory 1.2.1, manufacturing 1.2.50, planning 1.2.3, purchase 1.9.0, qc 1.3.25; IC uninstalled; toplam 86 installed.

## Objective
Re-run the documented intercompany staging matrix on test-matia without code change, confirm green or list regressions. Staging-only, rollback'li, iz bırakmadan.

## Acceptance
- S1-S8 + S9-S11 + W1-W3 senaryoları (plans/intercompany_transfer.md §Test) rollback'li koşulur, her biri PASS/FAIL ile raporlanır
- Staging modül versiyonları (matiamobility_intercompany + 2 OCA) ve şirket ayarları (so_from_po, sale_auto_validation, pricelist/currency) teyit edilir
- Prod'a dokunulmaz, 15'e yazılmaz, stok hareketi kalıcı olmaz

## Scope
- Salt-okunur + odoo-bin shell (savepoint/rollback). Kod/worktree yazımı yok.
- Referans: plans/intercompany_transfer.md, scratch/ic_scenarios*.py deseni

## Execution
- worker: general (staging verify)
- sessionID: ses_e25fab0d1ffeuVhi10kYhTIGco (general - ic staging verify 17/17, completed revision-gate)
- workspace: main checkout (read-only, no edits)
- base SHA: 09e06a0 (main, 2026-11-14; was 4eab302, +1 QC-only 1.3.25)
- staging blocker 2026-11-14: matiamobility_intercompany install fails, purchase_sale_inter_company missing on staging (user report)
- next: resume same session with 09e06a0 + OCA diagnosis in parallel; then merge into ic-fixes scope
