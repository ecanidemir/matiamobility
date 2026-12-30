---
id: pp-18-qc-fixes
title: QC duzeltme paketi (ncr.py 7 + qc_gate/QcCheck 4)
kind: implementation
status: done
priority: 1
scope: matiamobility_qc (ncr, ncr_rework, qc_check, qc_gate, mrp_production gate)
---

## Objective
pp-15 Q1+Q2 bulgularindan kod duzeltmeleri (urun karari bekleyen Q2-6 haric):
ncr (1) redecide deadlock (split-cocuk kapsami); (2) write parent/child korumasi;
(3) `name` faz kilidi; (4) segregate-link miktar karsilastirma;
(5) dort guard'da float_compare; (6) splittable UoM donusumu;
(7) legacy_html sanitize + faz kilidi;
qc (1) uretim QC check lot muafiyeti; (2) action_finish in_progress guard;
(4) done check write kilidi; (5) yonetici bypass bildirimi.

## Acceptance
- Her madde tetikte dogru davranir, normal akis etkilenmez (fail-closed korunur).
- `python -m py_compile` + `python scripts/lint_i18n.py --strict` temiz; bagimsiz review onaysiz entegrasyon yok.
- Sema/manifest degisikligi yok (sanitize alan ozelligidir, kural degismez).

## Execution
- Coordinator inline implementation.
- Branch: fix/pp-18-qc-fixes (main@04c5007'den).
- Delivery commit: 1fc7107 (4 py + tr.po).
  ncr: split-cocuk ayirimi (3 gate + pre-check), write guard (parent/child+name+legacy),
  segregate qty, 4x float_compare, splittable UoM, legacy sanitize;
  Q2: MO lot muafiyeti, finish guard, done write lock, bypass note.
  tr.po guncellendi (4 yeni kayit). Q2-6 (inactive plan lifecycle) URUN KARARI bekliyor.
- Checks: `py_compile` OK, `lint_i18n --strict` 0 hata/0 uyari.
- Review: code-reviewer session ses_d8b3aac6dffe0ecihFH7hCxSOK completed, no blocking issues.
  Dogrulanan: split-cocuk kapsami (close/autoclose bilerek tum cocuklarda),
  decide_vals guard disi, segregate UoM, 4x float_compare, splittable,
  legacy sanitize+guard, MO muafiyeti, done whitelist, finish guard, bypass note.
  Polish (aksiyon yok): finish mesaji bitmis iste hafif yanlis; legacy cok-urun UoM cevrim kenari.
  Disposition: bulgu yok, duzeltme aynen kabul.
- Integrated: 2026-12-14, kullanici onayi ("ok") ile `git push origin main` 04c5007..1fc7107.
  Checks at SHA: modul diff bos, `py_compile` OK, `lint_i18n --strict` 0 hata.
  Saf kod + tr.po degisikligi (manifest bump yok); prod'da modul upgrade gerekmez.
