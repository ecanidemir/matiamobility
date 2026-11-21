---
id: qc-deep-09-harden
title: QC derin inceleme tur-2 bulgulari — gate/soya dayali sertlestirme (9 madde)
kind: implementation
status: done
priority: 10
scope: matiamobility_qc (ncr.py, ncr_line.py, qc_gate.py, ncr_concession_wizard akışı, ncr_gate.js hariç — JS paritesi 08-r2'de kapandı)
---

## Execution (DONE — merged 2026-11-21)
- worker: general, sessionID: ses_e001f733fffegJwWiZOoZr62um (completed)
- branch: qc-deep-09-harden, worktree: released after verified removal (branch `origin/qc-deep-09-harden` preserved)
- base: 0c3aa76 → integrated: `main` = `1a5ac16` (fast-forward, hedef sabit, force YOK; kapılar merge-SHA'da yeşil, push `main` done)
- delivery SHAs: 7fad9f9 (CI red 1 hata) + 1a5ac16 (test-fix + message polish + bump 215; CI YEŞİL 44951804591)
- reviewer: 4 tur temiz, red-flag sweep temiz. 09 KAPANDI — 9 bulgu + testler uygulandı.
- reviewer: code-reviewer, sessionID: ses_e000fb967ffeyvm5OhgSyO3Cux (completed — NO BLOCKING FINDINGS, 9/9 verified; 1 optional polish: tracked-case message branching; red-flag sweep clean)
- CI: run 44951804591 SUCCESS 3m17s (SHA 1a5ac16) — YEŞİL.
- Merge EDİLDİ (kullanıcı onayı 2026-11-21): `1a5ac16` → `main` (fast-forward; bump 215 → staging otomatik `-u` alır; prod Apps Upgrade manuel).

## Verification (orchestrator, at exact SHA 7fad9f9, tree clean)
- `py_compile` 0; `lint_i18n --strict` 0/0; `check_manifest_bump` temiz (bump 213→214 sonrası); XML 28/28; legacy-parse 12/12 OK.
- TransactionCase 7 yeni test koşulmadı (runner yok — iddia edilmedi). Base == origin/main (0c3aa76), 6 dosya, +929/-63.
- Kullanıcı kararları (2026-11-21): 9 bulgu tek bilet; #3 düzeltilmiş kapsam = soy-toplamı ile sınırla (split akışı korunur).

## Items (hepsi testli, davranış değişikliği içerir — ayrı review + CI + staging teyidi)
1. (Orta) `ncr_part` lineage guard `track_stock`'tan bağımsız + parent şirket eşleşmesi; tracked çocuk split-wizard veya geçerli removed-line'a bağlanır.
2. (Orta) Draft `segregated=True` damgası submit-ctx'e bağlanır; submit `segregate_move_id` varlığına bakar.
3. (Orta, DÜZELTİLMİŞ) QC-gate bridge: check'e bağlı kapanmış NCR SOYU (parent + split çocukları) toplam karar miktarı (UoM-çevrimli, ürün/lot) check miktarına ulaşmadan kapı açılmaz. Kullanıcı akışı (split ile 2 stok + 8 hurda) aynen çalışır.
4. (Orta) `_check_concession_write`'a wizard önkoşulları (pass-first + açık-iş-yok) taşınır.
5. (Düşük) Finish-mirror actor ilgili işin operatörüne + iş-state (done) koşuluna bağlanır.
6. (Düşük) `ncr_rework_round` muafiyeti round-reset alan kümesi + `current+1` içeriğiyle sınırlanır.
7. (Düşük) `_check_closing_docs_link` lot + move/scrap-origin (NCR adı / segregate soy) eşleşmesi ister.
8. (Düşük) mirror msgid'e `ncr.py` `#:` occurrence; lint çok-occurrence denetimi teyidi.
9. (Düşük) 3 hijyen: closing-docs docstring confirmed dili; ölü `continue` kalkar; exists() cache-key sonrasına.

## Testler (review listesinden, her biri 1 cümlelik senaryo)
- Tracked-çocuk bypass (ncr_part ctx + parent_id, track_stock varsayılan) → UserError.
- Forged segregated damga → submit ayırmayı atlayamaz (move_id varlığı).
- Soy-toplamı eksikken bridge kapalı; tamamken açık (split çocuklu senaryo).
- Fail-verdict + açık-işte conditional write → UserError.
- Yabancı move damgası → UserError.

## Acceptance
- Her madde + testi; `py_compile` + `lint_i18n --strict` 0/0 + bump (models/ değişir) + XML + node --check + legacy 12/12; TransactionCase runner yoksa skip (iddia yok); CI yeşili; review bloklayıcısız.
- No-go: JS değişikliği yok; manifest sırası korunur; prod/staging teması yok.

## Dependencies
- 00–08 kapalı (base 0c3aa76). Staging davranış teyidi merge sonrası kullanıcıda.
