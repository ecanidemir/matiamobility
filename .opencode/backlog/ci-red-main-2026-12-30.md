---
id: ci-red-main-2026-12-30
title: Main CI kırmızı (qc ncr_lifecycle + supplier_xml testleri) — fix-forward gerekli
kind: implementation
status: done
---

## Objective
Main'de `odoo19-tests` test job'ı kırmızı; yeşil olmadan yeni merge yok (learnings CI kapısı). Kök neden bulunup fix-forward ile yeşile çekilecek.

## Kanıt (2026-12-30)
- Run `52766120718` (head `8764812`, docs/config-only commit): lint-report ✓, test ✗.
- Ebeveyn run `52764536141` (head `43fcc27`) de failure — kırmızı bu temizlikten önce de vardı; `43fcc27..8764812` diff'inde modül kodu yok.
- Düşen testler:
  - `matiamobility_qc.tests.test_ncr_lifecycle`: `TestReceiptReturnBadgeRefresh` 2 ERROR (lambda 2 arg aldı, 3 verildi) + `matiamobility_ncr_decision_history_sequence_unique` unique ihlali.
  - `matiamobility_base.tests.test_supplier_xml_wizard`: parser FAIL'leri (`'' != '12345678950'`, `KeyError: 'VKN'`) + wizard FAIL'leri ("A purchase journal is required" — taze CI DB'sinde purchase journal fixture eksik olabilir).

## Acceptance
- Yeni fix-forward dalından main'e koşuda test job yeşil (run ID + 3 job sonucu bu bilete işlenir).

## Execution (2026-12-30)
- Worker: general, `opencode-go/muse-ember-1.1`, session `ses_d38b4cc01ffeOWta7IvyymndBL` ("general - muse-ember-1.1 - ci-red-fixforward").
- Workspace: ana checkout (sequential, tek yazar); branch `qc-ci-red-dec30`, baz `8764812`.
- Worker iki tur üst üste yarıda kesildi (ikinci elden sonuç: kök nedenler bulundu, fix uygulanmadı) → **parent-takeover** (memory #98 deseni). Parent: parser fix (`schemeID` ID elementinden; yerel repro kırmızı→yeşil kanıtı), QC 4 lambda mock fix'i, wizard journal find-or-create, bump'lar (base .2.8, qc .586). Commit'ler: `32e4f68`, `07a17f8`.
- Review: code-reviewer `ses_d38b28bc3ffez6JwAFDYDduE4A`, diff `8764812..07a17f8` — **ONAY, bloklayıcı bulgu yok** (parser fix doğru/güvenli, mock fix complete, journal PP04 deseniyle birebir, bump'lar mevcut, i18n ihlali yok). Tek koşul: merge öncesi GitHub CI test job yeşili.
- Not: duplicate-key ERROR satırı CI toplam hesabına göre geçen `test_duplicate_sequence_rejected` testinin beklenen UniqueViolation logudur; koşuda FAIL listesinde olmadığı teyit edilecek.
- Not: fix'lere ait 3 errors-log satırı çalışma ağacında ayrıca duruyor (görev dışı modified dosyalarla birlikte parent ele alacak).

## Kapanış kanıtı (2026-12-30)
- Ek düzeltme (branch CI run `52767900709` kalan 2 ERROR): `tag_ids` alanı yok → `category_id` (staging fields_get kanıtlı), commit `cbcae78`, corrective review ONAY (aynı reviewer oturumu).
- Branch CI: run `52769008058` (head `cbcae78`) — test ✓ planning ✓ lint-report ✓ (569 test, 0 failed/error).
- Main'e entegrasyon: paralel memory commit'leri nedeniyle cherry-pick yolu kullanıldı (`32e4f68`→`15e890c`, `07a17f8`→`7c7e849`, `cbcae78`→`14a98bf`); local main'deki `a350184` aynı push'a dahil.
- Main CI: run `52770041738` (head `14a98bf`) — **3 job yeşil** (test ✓ planning ✓ lint-report ✓). Bilet done.
- Duplicate-key: yeşil koşularda FAIL listesinde yok — beklenen constraint testi gürültüsü teyit edildi; modele dokunulmadı.
