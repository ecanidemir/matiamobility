---
id: fason-seq-in-overreceipt
title: IN fazla teslim wizard'i (5 beklenirken 15 gelirse PO+MO buyut)
kind: implementation
status: done
priority: 2
scope: matiamobility_purchase
depends_on: fason-seq-vendor-credit
---

## Objective
Fason IN girisinde yapilan miktar talebi asarsa (orn. talep 5, yapilan 15, fazla +10): dogrulama durur, wizard sorar — "5 bekleniyordu, 15 giriyorsun; PO +10 buyuyecek (+fiyat etkisi) ve SBC MO buyuyecek, RES ihtiyaci olusacak. Onayliyor musun?" Onayda PO satiri + SBC MO buyur, chatter'a yaz, IN dogrulamasini duraklat (RES once dogrulanmali). Mevcut RES-fazla-gonderim wizard'inin IN tarafindaki simetrisi.

## Acceptance
- Yapilan > talep olan fason IN satirinda wizard acilir (tekil/coklu: coklu fis ayni guard).
- Fason-disi giris, fason BOM'suz, MO'suz/cok-MO'lu, taslak PO: wizard ACILMAZ (Kapı A'ya duser veya standart akis).
- Onay guard'lari: PO purchase; tek SBC MO; MO confirmed/progress; `qty_produced == 0`; grupta done RES/ham yok (karisik done/acik olceklendirme yasak -> "elle coz" mesaji); yeni PO > mevcut (bayat wizard korumasi).
- Onay sonrasi: PO satir +10 (standart write, giris hamleleri senkron), MO `change.production.qty` ile buyur (ham talebi olceklenir), PO+MO+IN chatter. Yeni RES fis ACILMAZ (mevcut RES talebi MO olcegiyle buyur); mesaj: "once RES'i dogrula, sonra IN'i tekrar dogrula". IN dogrulamasi ayni cagrida DEVAM ETMEZ.
- `Eksikleri Gonder` ve Kapı A ile cakisma yok: wizard Kapı A'dan ONCE calisir (fazla once buyutulur, kapsama sonra bakilir).
- Fiyat: fazla adet x `price_unit` chatter'da (oversupply `amount_delta` deseni).
- `lint_i18n --strict` 0/0 (EN + tr.po TR + occurrence), `py_compile` temiz, yeni stored alan yok. Bump staging otomatik `-u` icin.

## Exclusions
- Fason-disi fazla teslim (standart Odoo davranisi, dokunma yok).
- Units-disi mamulde buyutme YOK (Kapı A mesaji cikar, elle cozum).
- MO uretime baslamissa / grupta done ham varsa buyutme YOK (manuel cozum mesaji).
- Otomatik RES dogrulama YOK (stok hareketi kullanici eliyle).

## Execution
- Worker: coordinator-inline (subagent infra down; reviewer code-reviewer calisiyor).
- Workspace: C:\work\20-projects\odoo\wt-fason-seq-inover, branch feat/fason-seq-in-overreceipt from origin/main HEAD (re-read at start).
- Delivery: implement -> gates -> commit+push -> wait_ci (dispatch) -> review (code-reviewer ses_da0aede43ffeJ3RSob5V11VhNC) -> merge -> main CI -> staging upgrade + staging E2E (kucuk adet, cancel-cleanup, residue 0).
- Delivery SHA: 6f35c86 (c188532 feature + 8101c50 UoM fix + manifest bump 9.16).
- Checks at SHA: py_compile OK, `lint_i18n --strict matiamobility_purchase` 0/0, pre-commit full-repo 0/0, CI odoo19-tests run 48515768907 success. NOTE: first CI run 48514726704 FAILED on pp-04 tests (`AttributeError: 'stock.move' object has no attribute 'product_uom_id'`) — MY bug in `_collect_in_overreceipt` (`move.product_uom_id` vs `move.product_uom`), fixed in 8101c50; repo-wide grep confirms no other `move.product_uom_id` misuse.
- Review round 2 (corrective 6f35c86..48c5b81, same reviewer): clean, mergeable yes. Blocking collision resolved, 3 polish applied behavior-preservingly.
- Delivery SHA: 48c5b81 (review fixes + manifest 9.17). Checks at SHA: py_compile OK, lint --strict 0/0, CI run 48517002407 success.
- Review round 3 (crash-fix 48c5b81..21339aa, same reviewer): clean, mergeable yes. float_compare matches RES twin; no other misuse.
- Integration: origin/main fast-forward 48c5b81..21339aa (target re-read, unchanged). Main CI run 48520174387 success on 21339aa.
- Staging upgrade 9.18 (manual -u, service active). Staging E2E FULL PASS (TEST-FASONSEQ-INOVER, M2K1WN03, qty 2 done 5): wizard opened (demand 2 received 5 extra 3 new_po 5.0 new_mo 8.0); confirm grew PO 2->5 + MO 2->8, back to IN form; IN stayed open (assigned); ground-truth psql residue 0/0/0 (in-shell residue_pk=1 was a counting artifact, DB clean). Zero stock moves.
- Workspace released: wt-fason-seq-inover removed (git unregistered + dir deleted; remote branch retained as durable ref).
- Status: done.
