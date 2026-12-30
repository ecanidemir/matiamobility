---
id: pp-15-qc-planning-audit
title: 3. dalga denetim — QC + planning
kind: verification
status: done
priority: 2
scope: matiamobility_qc + matiamobility_planning (tum modeller + wizardlar)
---

## Objective
pp-11 D dalgasinin kalan kapsami: QC ve planning modullerinde ayni
gozle mantik denetimi (gercek hata, fail-closed blok, guvenlik, UoM,
i18n, import). ncr.py buyuk oldugu icin iki parca.

## Acceptance
- 3 bagimsiz review tamamlanir, bulgulari bilete islenir.
- Kod degisikligi YOK; duzeltmeler ayri onayli is.

## Execution
- Q1 (ncr.py): reviewer ses_d8b4d5ef0ffeCFRZ0HC7HUx9Rz DONE (7 bulgu:
  1 deadlock: rework-cocugu split sayilip yeniden-karar kilitleniyor;
  2 write parent_id/child_ids korumasiz; 3 `name` faz kilidi disinda;
  4 segregate-link miktar kontrolsuz (fail-late); 5 dort guard'da ham float
  karsilastirma (hayalet kalinti); 6 splittable toplami birimsiz;
  7 sanitize=False legacy_html stored-XSS + faz kilidi yok. 6 suphe S1-S6).
- Q2 (qc rest): DONE (5 bulgu, 1 geri cekildi — pp-15'te kayitli).
- P1 (planning): reviewer ses_d8b4d5eeaffePZi0rzUUbrnMZ4 DONE (6 bulgu — pp-15'te kayitli).
- Next: bulgu sentezi -> paket karari.
- Kapanis (2026-12-14): 3 review tamamlandi; bulgular pp-18 (QC 7+4) ve pp-19
  (planlama 6) paketleriyle entegre edildi. Kalan: inaktif plan lifecycle
  (urun karari, pp-20'de kilit cozumuyle karsilandi), Q2-6 ayni kapsamda.
