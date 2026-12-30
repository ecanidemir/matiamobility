---
id: ci-test-tags-purchase-gap
title: CI test job purchase/inventory testlerini seçmiyor
kind: bug
status: done
priority: high
scope: .github/workflows/odoo19-tests.yml
---

## Entegrasyon (orchestrator 2026-11-26) — TAMAMLANDI
- Siralama kisiti saglandi (fix once): cherry-pick `3d329fd`, dar review UYGUN, kapilar yesil, tek push main (`2af247c..3d329fd`).
- Dogrulama: purchase-tag staging kosusuna devredildi (tag secimini fiilen kanitlar).

## Delivery (orchestrator 2026-11-26)
- Worker tamamlandi: dal `chore/ci-test-tags` @ `12a45a3` (worktree `.../ci-test-tags`, taban main `0a3f986`; push YOK).
- Diff: tek satir (`:69` tags += `,/matiamobility_inventory,/matiamobility_purchase`); planning job aynen; workflow disi tasma yok.
- Dogrulama: YAML parse OK; install↔tag eslesmesi MATCH (5/5); lint_i18n 0/0. Tam CI kosumu kota yuzunden yapilmadi.
- SIRALAMA KISITI (bloklayici): bu dal tek basina merge EDILMEZ — tag kapsami genisleyince CI ilk kez `test_list_view_shows_receipt_status` (BILINEN KIRMIZI, bilet `fix-po-receipt-status-assert`) + purchase/inventory testlerini secer. Once `fix-po-receipt-status-assert` + pp-03 yesili, sonra bu dalin review + merge'i. Review henuz istenmedi (entegrasyon zamani).

## Objective
`test` job'u `matiamobility_purchase` ve `matiamobility_inventory` modüllerini kuruyor ama `--test-tags` yalnız `/matiamobility_base,/matiamobility_qc,/matiamobility_manufacturing` — bu modüllerin testleri hiç çalışmıyor. pp-03'ün 12 yeni testi bu yüzden CI'da doğrulanamaz.

## Acceptance
- Workflow test komutunda `--test-tags /matiamobility_base,/matiamobility_qc,/matiamobility_manufacturing,/matiamobility_inventory,/matiamobility_purchase` (veya eşdeğer kapsam) olur.
- Branch/dalda workflow_dispatch run'ı `test` job'unda purchase testlerinin çalıştığını gösterir (kredi yoksa staging sunucusunda aynı komutla değer-kanıtı).
- Mevcut yeşil testler regrese uğramaz; yeni seçilen modüllerin testleri kırmızı çıkarsa ayrı biletle düzeltilir.

## Notes
- Keşif (2026-11-26): `.github/workflows/odoo19-tests.yml:63-69`; aynı eksiklik pp-04/pp-05 testleri için de geçerli.
- pp-03 manuel doğrulaması bu biletin kapanmasını BEKLEMEZ — worker doğru `--test-tags /matiamobility_purchase` ile ek koşum yapıyor (bkz. pp-03 Execution).
- Deploy: workflow değişikliği kod-only; bump gerekmez, main push sonrası etkili olur.
