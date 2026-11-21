---
id: qc-deep-04-security
title: QC guvenlik — ACL, record rule, sudo, manager guard
kind: analysis
status: done
priority: 5
scope: security/*, res_users_qc.py, tüm sudo/write/context-muafiyetleri
---

## Execution
- worker: general, sessionID: ses_e031bb58bffeSfI3lbbpMAQU9i (completed, pure analysis — no commit)
- branch: qc-deep-04-security, worktree: C:\Users\enes\.local\share\opencode\worktree\9311e7\wt-qc-deep-04-security (removed after verified removal — HEAD 712467e clean, report preserved below)
- base: 712467e (origin/main)
- reviewer: n/a (analysis report, no code)

## Evidence (worker report 2026-11-21)
- Rol modeli: raportör draft-only (`ncr.py:2932` blanket gate — forged-ctx fail-closed); manager submitted/decided; sysadmin manager-eşdeğeri (+manager-grant/migration-token tekeli); teknisyen atanmış iş + `ncr_finish` aynası (içerik-denetime dayalı, bilerek).
- sudo(): 19 nokta tarandı — S1–S7/S11–S17 okuma (doğru), S9 dar 2-alan sudo-write + S10 guard-then-sudo (doğru), S8/P1 field-sınırlı sudo önerisi (düşük), S18/P2 audit-wizard dış sudo yanıltıcı ama delik değil (salt-okunur snapshot). `with_user()` YOK; sudo-write S9/S10+test dışında YOK.
- Context-muafiyetleri: TÜM `ncr_*`/`qc_*` anahtarları write-içi rol/içerik re-check'li — ctx tek başına yetmiyor (display-only 2 istisna: `skip_produce_wizard` log bayrağı, `active_test`). `ncr_migration` su/sysadmin ister.
- ACL: manifest groups→csv→rules sırası doğru; CSV 70 satır (raportörde unlink yok, wizard transient unlink=0, res.users manager read-only); tek record-rule `rule_qc_check_company` (NCR/line cross-company okunabilir — bilinçli tasarım).
- Bulgular (NEW-ticket önerisi, burada fix YOK): F1 Medium — docstring "draft or submitted" der ama raportör submitted iptal edemez (manager-only); niyet teyidi ister. F2 Low — cross-company okuma artığı (vendor/description); kabul mü kural mı — ürün kararı. F3 Low — `user_visible_lot_ids` her sudo-quant çağrısında uygulanıyor mu (grep+t est). F4 Low — sudo-fetch NCR'de chatter/badge recompute (kozmetik daraltma). F5 Low — `ncr_part` çocuğunda track_stock False→True negatif testi önerisi. F6 docs — test-only migration+sudo kalıbına "kopyalama" uyarısı.
- Delik bulunamadı: guard'sız exemption, eşleşmesiz unlink, manager'ın eksik kaldığı sysadmin-yolu yok.
- Check: AST-OK 31 dosya (parse-only); lint/bump/suite bu analizde koşulmadı (iddia edilmedi).

## Objective
Yetki modelini elden geçir: raportör/manager/sysadmin sınırları, sudo'lu yazımlar, context-muafiyetleri, record rule'lar.

## Acceptance
- Her `sudo()` için gerekçe + kapsam daraltma notu (mümkünse `sudo(field)` / kayıt-seti daraltma önerisi).
- Her context-muafiyeti (`ncr_segregate`, `ncr_finish`, `ncr_concession`, vb.) için forged-ctx RPC denemesi kapalı mı, tablo halinde.
- `ir.model.access.csv` + `ir.rule` + grup XML sırası (manifest CSV-grup sırası HOT deseni) doğrulanır.
- `ResUsersQc.write` dar-yazım kuralı (yalnız 2 anahtar sudo) korunur; `name`/grup sızıntısı testi yeşil.
- Kod değişikliği YOK; bulgular öneri + test-açığı olarak yazılır.

## Dependencies
- 00 ve 03 ile koordineli.
