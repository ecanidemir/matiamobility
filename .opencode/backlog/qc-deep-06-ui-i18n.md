---
id: qc-deep-06-ui-i18n
title: QC UI + ceviri — gorunum, DB kapsama, TR/EN gorsel
kind: implementation
status: done
priority: 7
scope: views/*.xml, static/src/js+scss, reports, i18n/tr.po, arch_db derlenmiş çeviri
---

## Execution
- worker: general, sessionID: ses_e03168085ffexJL5eVG97A1pEQ (completed)
- branch: qc-deep-06-ui-i18n, worktree: C:\Users\enes\.local\share\opencode\worktree\9311e7\wt-qc-deep-06-ui18n (active — retained pending review + CI + merge decision)
- base: 712467e (origin/main)
- delivery SHA: c342ecc785ed5575cd2910f62e0ce67ecac1d1f6 (pushed to origin/qc-deep-06-ui-i18n, CI expected via qc-* trigger)
- reviewer: code-reviewer, sessionID: ses_e03101ceaffecc7H89RHv4dCly (completed — NO BLOCKING FINDINGS; 5+ spot-checks map occurrences to real report literals; manifest only bump; isBlank untouched; full byte-diff/CRLF unverifiable from reviewer sandbox — shell denied — no churn evidence in visible content)

## Verification (orchestrator, at exact SHA c342ecc, tree clean)
- `lint_i18n --strict` → 0/0; `check_manifest_bump` → temiz; XML parse 28/28 OK; `node --check` both JS clean.
- Base == origin/main (712467e), 2 files +72/-1.

## Evidence (worker report 2026-11-21)
- FIX: `tr.po` +71 `#:` occurrence (report_ncr 43 + report_qc_check 28 benzersiz terim) — kayıtsız msgid'ler DB'ye bağlanmıyordu, basılı PDF'ler İngilizce kalıyordu (1.3.204 sınıfı). Yeni msgid YOK, ifade değişikliği YOK, msgstr'lara dokunulmadı, CRLF korundu.
- Bump 209→210 (po reload `-u` ister → staging otomatik alır).
- Exact-match: 236/236 kaynak eşleşti, PREFIX-ONLY 0, MISSING 0; 01'in "292 orphan" şüphesi false-positive çıktı. View/wizard/menu/JS: 0 boşluk. Raporlardaki 71 boşluk kapatıldı, re-audit 0.
- Görünüm/JS: tree/attrs/states yok; carrier/no_open/no_create/optional doğru; 32 required-star + JS parity; stray toast/log yok.
- Atlandı: `check_tr_db_coverage.py` (canlı staging ister — yasak); Odoo suite (runner yok — iddia edilmedi). DB re-audit post-`-u` işidir.
- NOT: `isTextBlank` Html-blindness'a DOKUNULMADI (08 madde 3'ün işi).

## Next
- Reviewer: TEMİZ. CI YEŞİL (run 44878867644).
- ENTEGRE EDİLDİ (kullanıcı onayı 2026-11-21): `main` = `1ad92a5` (merge-commit `eb9220d`, 01 üstüne; divergent dallar --no-ff ile, force YOK). Kapılar merge-SHA'da tekrar yeşil. Push `main` yapıldı. Worktree kaldırıldı (doğrulandı); dal korunuyor.
- Siradaki: staging otomatik `-u` (bump 209→210, po reload ister) + basılı PDF Türkçe teyidi (TR/EN) + prod Apps Upgrade manuel (kullanıcıda).

## Objective
Form/liste/rapor görünümünü sadeleştir ve TR/EN'i ekranda gerçekten doğrula (.po yeterliliği + DB derlenmiş hali + görsel).

## Acceptance
- View taraması: `col` düzeni, `column_invisible` vs `invisible` (HOT liste-boolean deseni), `no_open`/`no_create` M2O linkleri, `optional="hide"` fazlalıkları, mobil taşmalar.
- JS: `ncr_user_toggle`, `ncr_gate`, `ncr_rework_open` — çekirdek deseninden sapma yok, `node --check` temiz, gereksiz toast/log yok.
- i18n: `lint_i18n --strict 0/0` + exact-eşleşme (ön-ek değil birebir) + occurrence-generator 0 eksik; `scripts/check_tr_db_coverage.py` salt-okunur staging çaprazı (aksiyon adı + seçim + alan help + view düğümü); keep-existing sınıfı not edilir, overwrite YOK (ayrı onaylı).
- TR/EN ekran kanıtı: kritik formlar (NCR form, karar wizard'ı, tamir işi) için dil başına görünüm notu; metin değişimi EN-kaynak + TR-karşılık birlikte.
- Kapılar: XML parse + lint 0/0 + bump kuralı (view/po değişirse bump, staging otomatik -u bu koşuda YOK — kod dalda kalır).

## Non-goals
- Davranış/guard değişikliği YOK (06 sadece görünüm + metin).

## Dependencies
- 00 envanteri + 01 sonrası (stale msgid temizliği üstüne).
