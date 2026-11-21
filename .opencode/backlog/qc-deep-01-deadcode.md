---
id: qc-deep-01-deadcode
title: QC olu kod taramasi — guvenli sil + draft
kind: implementation
status: done
priority: 2
scope: matiamobility_qc (models, wizards, views, static, reports, i18n)
---

## Execution
- worker: general, sessionID: ses_e0324f97dffefbvUanPYrjSSmh (completed)
- branch: qc-deep-01-deadcode, worktree: C:\Users\enes\.local\share\opencode\worktree\9311e7\wt-qc-deep-01-deadcode (active — retained pending CI green + merge decision)
- base: 712467e (origin/main)
- delivery SHA: ea26ad02dbead9aea50f1209b0d3e46060b47a74 (pushed to origin/qc-deep-01-deadcode, CI expected via qc-* trigger)
- reviewer: direct checks (trivial 1-line unused-import removal per delivery rules; independent review not required — justification below)

## Verification (orchestrator, at exact SHA ea26ad0, tree clean)
- `python -m py_compile matiamobility_qc/wizards/ncr_location_audit_wizard.py` → 0
- `python scripts/lint_i18n.py --strict` → 0 hata, 0 uyarı
- `python scripts/check_manifest_bump.py` → temiz (bump yok — doğru, kod-only)
- XML parse 28/28 OK
- Worker: saf-Python `test_ncr_legacy_parse` 12/12 OK; Odoo TransactionCase suite koşulmadı (local runner yok, staging yasak — iddia edilmedi)
- Review kararı: 1 satır ölü import silme = formatting-only sınıfı → direkt check yeterli; bağımsız reviewer açılmadı.

## Evidence (worker report)
- SİLİNDİ: `wizards/ncr_location_audit_wizard.py:11` kullanılmayan `_` importu (0 referans, AST+grep kanıtlı).
- DRAFT (silinmedi): `ncr_gate.js` isBlank/isTextBlank ikizi → 02; `ncr_rework bom_qty` alanı → 02+ (bump+upgrade ister); `ncr.py capa_rationale` stored → 02+ (şema kararı); `tr.po` ~292 naive orphan (split-literal false-positive) → split-literal-aware exact audit gerekir; XML ID'ler + Odoo magic metotlar + test_* canlı (mechanism refs) → işlem yok; `except: pass` savunma amaçlı → işlem yok.
- Sonuç: kod tabanı sıkı — güvenli subset bilerek minik; zorlamak kural ihlali olurdu.

## Next
- CI (`odoo19-tests/test`) YESIL: run 44877601275 success, 3m1s (dal).
- ENTEGRE EDİLDİ (kullanıcı onayı 2026-11-21): `main` = `1ad92a5` (01 fast-forward `ea26ad0`; hedef başı sabit `712467e` idi, senkron gerekmedi). Kapılar merge-SHA'da tekrar yeşil (lint 0/0, bump temiz). Push `main` yapıldı → webhook code-pull tetikler (beklenen). Worktree kaldırıldı (doğrulandı); dal `origin/qc-deep-01-deadcode` korunuyor.
- Siradaki: staging otomatik `-u` (06 bump'ı var) + prod Apps Upgrade manuel (kullanıcıda).

## Objective
Kullanılmayan / ulaşılamayan / çift tanımlı kodu bul ve güvenli olanı sil. Riskli olan silinmez, draft olarak işaretlenir.

## Acceptance
- Tarama: kullanılmayan import/fonksiyon/alan/view kaydı/menu/action, yorumda kalmış bloklar, eşleşmeyen `tr.po` msgid'leri (stale), kullanılmayan JS/SCSS.
- Güvenli silme kuralları: referansı 0 bulunan + test/CI yeşili + `lint_i18n --strict 0/0` + py_compile + XML parse + `check_manifest_bump` temiz.
- Her silinen için gerekçe (nerede arandı, ne bulundu) bilette kanıtlanır.
- Riskli adaylar SİLİNMEZ; `draft:` listesi olarak bilette kalır, karar kullanıcıya döner.
- Kapılar: CI `test` yeşili zorunlu; `lint-report` bilgilendirici.

## Non-goals
- Davranış değişikliği yok. Yeniden adlandırma/refactor bu bilette YOK (02'nin işi).

## Constraints
- Dal + CI; staging `-u` ve prod write YOK. Stored alan silinirse sema kuralı işler (orphan kolon zararsız notu + bump).
- HOT i18n kuralı: kaynak EN, `tr.po` TR; her kayıtta `#. module:` + `#:` occurrence.
- Commit SADECE bu işin dosyaları.

## Dependencies
- 00-baseline envanterine dayanır. 02 ile aynı dosyada çakışırsa seri çalışır.
