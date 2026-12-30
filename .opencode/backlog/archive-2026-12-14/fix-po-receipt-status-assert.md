---
id: fix-po-receipt-status-assert
title: receipt_status liste assertion'ı arch biçimiyle uyuşmuyor
kind: bug
status: done
priority: low
scope: matiamobility_purchase tests
---

## Entegrasyon (orchestrator 2026-11-26) — TAMAMLANDI
- Hedef basi sabit; fast-forward `2af247c..a6f2317` (review temiz), kapilar merge-SHA'da yesil, tek push main içinde (`2af247c..3d329fd`, ci cherry-pick dahil).
- Dogrulama: purchase-tag staging kosusuna devredildi (iki duzeltmeyi birlikte kapsar).
- Dal temizligi: `fix/po-receipt-status-assert` silindi (merged). `chore/ci-test-tags` (`12a45a3`) DURUYOR — cherry-pick ile uygulandi (`3d329fd`), icerik main'de; `-D` safety-net engelli, zorlanmadi. Worktree'leri (`fix-integrate`, `ci-test-tags`) non-force kaldirildi.

## Execution (orchestrator 2026-11-26)
- Worker: general, session `ses_de9333c9dffe5xcWHbhjTlsn2K` (model muse-spark), dal `fix/po-receipt-status-assert` (main `2af247c` tabanli). Test-only, push YOK.
- TESLIM (`a6f2317`): semantik parse assertion (tırnak-biçimsiz); red/green scratch-kanitli; kapilar yesil (py, lint 0/0, bump temiz, error-log 156).
- REVIEW TEMIZ (dar, bagimsiz): 4/4 kapandi → entegrasyona uygun.
- ENTEGRASYON SIRALI (worktree `fix-integrate`, main `2af247c`): fix dali fast-forward `a6f2317` + kapilar yesil; ci commit cherry-pick `3d329fd` (icerik ayni, tek satir). ci REVIEW YURUYOR (dar, bagimsiz). Temiz cikarsa: kapi tekrari → push main (tek push).
- Next: teslim → (gerekirse dar review) → pp-03 sonrasi SIRAYLA entegrasyon (`ci-test-tags`ten ONCE: tag kapsami genisleyince CI bu testi sececek).

## Objective
`TestPoReceiptStatus.test_list_view_shows_receipt_status` arch'ta `name="receipt_status"` + `"show"` arıyor; kurulu arch xpath-attribute setter (`views/purchase_order_views.xml:52-56`, tek tırnak) olduğu için ıskalıyor. Test CI'da hiç koşmadığı için (test-tags boşluğu) ilk kez manuel koşuda yüzeye çıktı.

## Acceptance
- Assertion arch biçiminden bağımsız hale gelir (xpath-formu veya semantik kontrol: alan listede görünür varsayılanıyla).
- İlgili purchase testleri yeşil; işlev değişikliği yok (sütun zaten doğru çalışıyor).
- Kapılar: py_compile, lint_i18n --strict 0/0, bump temiz.

## Notes
- Keşif (2026-11-26, pp-03 teşhisi madde 4): iki dosya da pp-03 diff'inde yok; pre-existing. pp-03 branch'ine dokunulmadı.
- `ci-test-tags-purchase-gap` kapanınca bu test CI'da koşmaya başlayacak — o zamana kadar düzeltilmeli.
