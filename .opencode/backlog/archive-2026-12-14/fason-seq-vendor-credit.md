---
id: fason-seq-vendor-credit
title: IN kapisi fasoncu-stok mahsubu (havuz ham)
kind: implementation
status: done
priority: 2
scope: matiamobility_purchase
depends_on: fason-seq-res-block
---

## Objective
Kapı A yalnızca PO-kapsamlı RES netine bakıyordu; fasoncuda başka zincirden kalan havuz stok (kanıt: staging'de RAC7K038 `Subcontracting` lokasyonda 28040 mm, ilgili PO neti 0) fazladan RES'e zorlardı. Düzeltme (yalnız fail-open yönünde): ihtiyaç, PO neti + fasoncu-lokasyon serbest stoku toplamına karşı ölçülür. Fiziksel kapsama değişmez kural korunur: fasoncuda hiç ham yoksa IN yine bloklanır.

## Acceptance
- WHTR/IN/26-00272 benzeri: fasoncuda yeterli havuz varsa IN açılır (blok yok).
- Fasoncuda stok yoksa ve PO neti yetmiyorsa blok mesajı aynen (yeni mesajda fasoncu stoku da görünür).
- Mevcut muafiyetler aynen; yeni stored alan yok. `lint_i18n --strict` 0/0, `py_compile` temiz, bump staging otomatik `-u` için.

## Execution
- Worker: coordinator-inline (subagent infra down; reviewer code-reviewer çalışıyor).
- Workspace: C:\work\20-projects\odoo\wt-fason-seq-ingate, branch feat/fason-seq-vendor-credit from origin/main (800516d).
- Delivery SHA: cad41ff (3 files).
- Checks at SHA: py_compile OK, `lint_i18n --strict matiamobility_purchase` 0/0, pre-commit full-repo 0/0, CI odoo19-tests run 48278098125 success.
- Review: reviewer ses_da5b580baffeMn5Q1IVgYQiPPy (reviewer - fason-seq-vendor-credit), revision cad41ff, clean tree. No blocking issues, 6/6 acceptance met. 2 polish (DB-side SUM aggregation; try/except fail-open on quant read) disposition: ACCEPTED as non-blocking follow-ups, no code change (quant search mirrors unguarded inventory-block pattern; exception path theoretical). Reviewed revision == integration candidate.
- Integration: origin/main fast-forward 800516d..cad41ff (no force, target re-read, unchanged). Integrated SHA cad41ff verified. Main CI run 48278960808 success on cad41ff.
- Staging upgrade 9.14 2026-12-09: manual -u (auto-upgrade had not run), service active, DB 19.0.1.9.14.
- Rerun on 9.14: block test PASS-1 (PO/26-00179 -> IN/26-00275, new message "sent 0 + 0 at subcontractor of 2 Units", residue 0); probe sweep: RAC7K038 line cleared by vendor credit (28040 mm pooled), genuine shortfalls still flagged (26-00270 38+0/40, 26-00268 31+0/35), covered 26-00262 + normal receipts 0 shortfalls, no collector errors.
- Workspaces released: wt-fason-seq-research + wt-fason-seq-ingate removed (both clean, verified); remote branches retained as durable refs. /tmp server scripts + local temp files deleted.
- Status: done. Residual (fail-open, low risk): partial-IN pass and return-net live paths covered by sweep+review, exercised naturally by real receipts; polish follow-ups recorded in review dispositions.
