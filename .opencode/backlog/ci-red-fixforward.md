---
id: ci-red-fixforward
title: Kirmizi main fix-forward (purchase currency.compare + QC env._ + test_13 lot guard)
kind: implementation
status: done
priority: 1
scope: matiamobility_purchase, matiamobility_qc, matiamobility_manufacturing
---

## Objective
`mfg-serial-qty-unlock` CI'si kirmizi main'e takildi (run 49310992945:
0 failed, 71 error). Hepsi dal-disi, main'de zaten kirmizi (8e485b5 ve
oncesi tum main kosulari failure). Unlock merge'i icin main'i yesile cevir.

## Teshis (2026-12-14, orchestrator)
1. **69 purchase error** — `purchase_price_correction.py` (609,635,715,822)
   `currency.compare(...)` cagrisi; Odoo 19'da `res.currency.compare` YOK
   (`AttributeError`). Dogru API `compare_amounts` (DeepWiki odoo/odoo 19.0
   + proje referansi `odoo-reference/models/base.md:1331` ile dogrulandi;
   UoM `.compare` aynen durur).
2. **1 QC error** — `ncr_create_wizard.py:868,909` `self.env._("...", source=...)`;
   Odoo 19'da ilk positional parametre `source` oldugu icin
   `TypeError: multiple values for argument 'source'`. Placeholder+kwarg
   `origin` olacak; tr.po msgid guncellenecek.
3. **1 manufacturing error** — `test_13_inline_lot_pick`: confirm akisinda
   `set_qty_producing()` satirlari picked plan satirina cevirdikten SONRA
   `_check_consumed_lot_availability` kosuyor; canli own-reserved payi
   artik rezervasyonu yansitmiyor -> yanlis pozitif. Cozum: confirm-oncesi
   rezervasyon snapshot'i (`_snapshot_reserved_lots`), kontrolde
   `min(snapshot, lot_toplam_rezerve)` tavani. Genuine rezervasyon gecer,
   sismirilmis miktar takilir (test_15 aynen kirmizi kalir).
   Miktar buyuyemez (run <= remaining guard'li), o yuzden guvenli.

## Acceptance
- CI `test` job yesil (tum moduller), lint/planning yesil.
- Davranis degisikligi: kaldirilan yanlis-pozitif disinda uretim/stok kapilari aynen.
- `mfg-serial-qty-unlock` bu dal yesil main'e rebase edildikten sonra merge.

## Execution
- Branch: `qc-ci-red-fixforward` @ origin/main 3e4788a (ayri worktree).
- Cozum (parent-direct; subagent arizasi suruyor, review ATLANDI):
  purchase `compare_amounts` x4 + QC `origin=` x2 + tr.po + lot guard snapshot.
- Modul version bump (staging auto `-u` tetikler): purchase .24->.25,
  qc .252->.253, manufacturing .72->.73.
- Kapilar (commit oncesi): `py_compile` OK; `lint_i18n --strict` 0/0
  (pre-commit hook da gecti); `check_manifest_bump.py` exit 0; XML parse OK.
- Delivery commit: `7229e8b` (push edildi, PUSH_EXIT=0).
- CI round 1: run 49314845854 conclusion=failure — 71 error -> 2 error.
  Kalan: `test_17_credit_note_reverse_topup` x2. Kok neden: pp-10 (bugun,
  3979258) guard'i invoice-only yapinca refund reversal bloklanmis (onceki
  crash maskeliyordu; latent bug). Cozum: guard `prefer_invoices=False`
  (commit `1054425`, SKIP_MANIFEST_BUMP=1, push edildi). Reversal sonrasi
  pool sifirlanir, duplicate imkansiz (booking_covered).
  CI round 2: run 49316895459 conclusion=SUCCESS (GREEN).
- Merge: main FF 3e4788a -> 1054425 (push edildi).
- Main CI YESIL (run 49317959961, success) — kapi tamam.
- Worktree `ci-red-fixforward` kaldirildi (git worktree remove OK).
- Merge: main FF 3e4788a -> 1054425 (push edildi).
  SIRA: main CI yesil -> unlock rebase+bump(.74) -> unlock CI -> merge.
  Main CI izleniyor (shell sh_2751a3eb9001ONG6Xh8pBsFlbj).
- NOT: manufacturing manifest cakismasi — unlock dali da .73'e bump'lamisti.
  Fix-forward once merge edilecek; unlock rebase + .74'e re-bump gerekecek.
- Modul version bump (staging auto `-u` tetikler): purchase/qc/manufacturing patch +1.
- Review: subagent arizasi surerse parent-direct + kayit (ayni unlock karari).
