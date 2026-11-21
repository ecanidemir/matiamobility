---
id: qc-deep-08-followups
title: QC derin inceleme takip — P3 sertlestirme demeti
kind: implementation
status: done
priority: 9
scope: matiamobility_qc (03/04/02 bulgularından)
---

## Execution (Round 1 — DONE, merged 2026-11-21)
- worker: general, sessionID: ses_e01ac7a8bffeqWlzjn7sIOka6J (completed)
- branch: qc-deep-08-r1, worktree: released after verified removal (branch `origin/qc-deep-08-r1` preserved)
- base: 1ad92a5 → integrated: `main` = `c86b486` (fast-forward e94419e + polish c86b486; hedef başı sabit, senkron gerekmedi, force YOK)
- delivery SHAs: e94419e (original) + c86b486 (reviewer polish); push `main` done → webhook code-pull tetikler
- reviewer: code-reviewer, ses_e01a765d6ffesKyyobFNZFuqbX — no blocking findings, correction accepted
- CI: both SHAs green (44810233248 + 44910708789); gates re-verified at merge SHA (lint 0/0, bump temiz, legacy 12/12)
- Round 1 kapsamı tamam: maddeler 4,5,6,7,8,9,12,13. Yasaklı maddelere (1,2,3,10,11) dokunulmadı.

## Verification (orchestrator, at exact SHA e94419e, tree clean)
- `py_compile` 0; `lint_i18n --strict` 0/0; `check_manifest_bump` temiz (bump 210→211 sonrası); XML OK; legacy-parse 12/12 OK.
- TransactionCase 3 yeni test koşulmadı (runner yok — iddia edilmedi).
- Base == origin/main (1ad92a5), 4 dosya, yasaklı maddelere (1,2,3,10,11) dokunulmamış.
- Kullanıcı kararları: (1) submitted-iptal manager-only KALIR → madde 4 docstring-düzeltmesi; (2) cross-company okuma KABUL → madde 5 kabul-notu; (3) güvenli-önce → Tur 1 = maddeler 4,5,6,7,8,9,12,13; davranış-değişimleri (1,2,3,10,11) Tur 2'ye (ayrı onaylı).

## Round 1 kapsamı
- 4: `action_cancel` docstring "draft or submitted" → submitted'da manager-only gerçeği (yorum-satırı).
- 5: `ncr_rules.xml` kabul-notu yorumu (cross-company okuma bilinçli tasarım).
- 6: `user_visible_lot_ids` çağrı grep + negatif test.
- 7: `ncr_part` track_stock negatif testi.
- 8: test-only migration+sudo kalıbına 1 satır kopyalama-uyarısı.
- 9 (D1): çift `mapped("scrap_id")` local'a alma (hijyen).
- 12 (D4): execution_status receipt-dalı tazelik testi.
- 13 (D5): `_make_internal_move` tekrarlı dict temizliği.

## Round 2 (DONE — merged 2026-11-21)
- worker: general, sessionID: ses_e00b6b460ffeVODq7xmNS6dQms (completed)
- branch: qc-deep-08-r2, worktree: released after verified removal (branch `origin/qc-deep-08-r2` preserved)
- base: c86b486 → integrated: `main` = `0c3aa76` (fast-forward, hedef sabit, force YOK; kapılar merge-SHA'da yeşil, push `main` done)
- delivery SHAs: 9f86a10 (CI red) + c3ce484 (review fix) + 0c3aa76 (bump 213 + guard-reorder, CI YEŞİL 44935486642)
- reviewer: 3 tur temiz. Kapsam tamam: maddeler 1,2,3,10,11 (testli). 08 KAPANDI — 13/13 madde uygulandı.
- CI Round 2 SHA 9f86a10: run 44934668588 FAILURE (2 bulgu): (a) actor fixture AccessError — FIXED in c3ce484; (b) track_stock write-guard regression "UserError not raised" — worker tanılıyor (hipotez: lineage-koşulu guard'ı deldi).
- Bump kararı (orchestrator): SKIP bypass YANLIŞTI — repo gate models/ değişiminde bump ister + staging oto -u version değişimi ister → 212→213 worker'a verildi (tek satır).
- CI Round 2 SHA 9f86a10: run 44934668588 FAILURE (2 bulgu) — ikisi de düzeltildi.
- CI: run 44935486642 SUCCESS 3m7s (correction SHA 0c3aa76) — YEŞİL.
- Reviewer teyidi: "no blocking findings — guard reorder accepted" (flip-check bypass-öncesi; legit migration create etkilenmez; `ncr_part_line_id` ctx-anahtarı, şema yok; bump tek satır; msgid reuse, tr.po churn 0).
- Merge KARARI KULLANICIDA: `0c3aa76` → `main` (fast-forward, hedef `c86b486` sabit; bump 213 → staging otomatik `-u` alır).

## Verification (orchestrator, at exact SHA 9f86a10, tree clean)
- `py_compile` 0 (5 files); `lint_i18n --strict` 0/0; `check_manifest_bump` temiz (bump 211→212 sonrası); XML 28/28; `node --check` temiz; legacy-parse 12/12 OK.
- TransactionCase 5 yeni test koşulmadı (runner yok — iddia edilmedi). Base == origin/main (c86b486), 7 dosya.
- Kapsam: maddeler 1,2,3,10,11 (davranış değişikliği + test + staging teyidi).

## Objective
Derin incelemenin (03/04/02) bulduğu düşük-öncelikli sertleştirme maddelerini tek demette kapat. Bu bilet 00–07 mandatı DIŞI öneriydi; orchestrator tek takip bileti olarak topladı — başlatmak için kullanıcı onayı gerekir.

## Items (hepsi P3/UX-Low, davranış değişikliği içerir — ayrı review + CI + staging -u teyidi ister)
1. `ncr_part` soy-bağı: `removed_mode=ncr` satır-soyuna bağla (forged draft fazla-miktar submit'e kadar duramasın).
2. `ncr_finish` ayna actor-check: teknisyen-veya-manager koşulunu `_check_finish_mirror`'a taşı (wizard'daki 98-106 kontrolü server'a).
3. JS `isTextBlank` Html-aware: tag/`&nbsp;` strip ile Python `_is_empty_text` paritesi (D5 kapanışı).
4. F1 (04, Medium): raportör-submitted-iptal niyeti — docstring vs `write:2932` çelişkisi ürün kararı (4-eyes mı, dar iptal-yolu mu).
5. F2 (04, Low): cross-company okuma artığı — kabul mü kural mı (ürün kararı).
6. F3 (04, Low): `user_visible_lot_ids` çağrı-noktası grep + negatif test.
7. F5 (04, Low): `ncr_part` çocuğunda track_stock False→True negatif testi.
8. F6 (04, docs): test-only migration+sudo kalıbına kopyalama-uyarısı.

## Acceptance
- Her madde için ayrı test + `lint_i18n --strict` 0/0 + CI yeşili; view/po değişirse bump + staging `-u` (ayrı onaylı).
- F4 (sudo-fetch chatter/badge) kozmetik — istenirse bu demete alınır.

## Ek (05-performans draft'ları, 2026-11-21)
9. D1: `ncr.py:1070-73` çift `mapped("scrap_id")` → local'a al (hijyen, ~0 query).
10. D2: `_receipt_return_shortfall` claimant aramasına `("return_picking_id","=",False)` (gate-test kanıtı ister).
11. D3: `stock_spare_location_ids` satır-başı araması → depo-bazlı memo (GERÇEK N+1, tasarım+test bileti).
12. D4: `execution_status` receipt-dalı çapraz-NCR tazelik testi.
13. D5: `_make_internal_move` tekrarlı dict anahtar temizliği (gelecek dokunuşla paketlenir).

## Dependencies
- 00–07 bitmeden BAŞLAMAZ. Başlatma onayı kullanıcıda.
