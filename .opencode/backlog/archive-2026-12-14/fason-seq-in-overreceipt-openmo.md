---
id: fason-seq-in-overreceipt-openmo
title: IN fazla-teslim wizard'i acik MO'yu bulsun (cok-MO zincir)
kind: implementation
status: done
priority: 1
scope: matiamobility_purchase
depends_on: fason-seq-in-overreceipt
---

## Ariza (kullanici, staging IN/26-00284: talep 15, teslim 25, PO/26-00088 T2SCNN01)
Fazla teslim dogrudan dogrulandi; wizard acilmadi, PO buyumedi, RES adimi uretilmedi.

## Kok neden (saha-kanitli, salt-okunur staging)
`_collect_in_overreceipt` `len(sub_mos) != 1` ise atliyor. Gercek zincirlerde satir basina birden cok MO normaldir (bitmis + acik karisik: staging'de 1481. satirda -002(1,done) -003(10,done) -006(done) -009(25,done) + yeni aciklar). Sonuc: wizard gercek hayatta neredeyse HIC acilmiyor.

## Cozum (dar)
Tek MO sarti yerine TEK ACIK MO sarti: `confirmed/progress` filtrele, sayi 1 ise onunla devam et (collect + confirm'da ayni cozumleme; confirm'da tutarsizlik/muhteliflik UserError -> elle cozum). Sifir acik MO (zincir kapanmis) -> atla (Gate A/elle akisa duser). Cok acik MO (belirsiz) -> atla (Gate A'ya duser).

## Acceptance
- Staging E2E (revert'li, validate YOK): cok-MO'lu satirda fazla teslim -> wizard ACILIR (yeni PO/MO dogru), onay -> PO+acik MO buyur + IN acik kalir.
- Tek-MO davranisi aynen; fason-disi/BOM'suz/taslak/muaf dallar aynen (fail-open).
- `lint_i18n --strict` 0/0 (yeni metin YOK), `py_compile` temiz, yeni stored alan yok, bump staging otomatik `-u` icin. Mevcut testler yesil.

## Execution
- Worker: coordinator-inline (subagent infra down; reviewer code-reviewer calisiyor).
- Workspace: C:\work\20-projects\odoo\wt-fason-seq-inover2, branch feat/fason-seq-in-overreceipt-openmo from origin/main HEAD (re-read at start).
- Delivery: implement -> gates -> commit+push -> wait_ci (dispatch) -> review (code-reviewer) -> merge -> main CI -> staging upgrade + staging E2E.
- Delivery SHA: 247f766. CI run 48538318251 success; review code-reviewer ses_da036a2f1ffeMeeRhZofAvfF6R mergeable-yes (removed state check subsumed confirmed). Merged: origin/main fast-forward 46fcc12..247f766; main CI run 48539604698 success.
- Staging verification: 9.24 upgrade sonrasi TEST-GROW-UNIFY E2E'de sihirbaz yolu PASS (tek IN satiri, PO 5, MO 8) ve IN/26-00284 vakasinda sihirbazin acildigi kullanici tarafinda teyitli (PO +15 buyudu, chatter kayitli).
- Workspace released (wt-fason-seq-inover2 kaldirildi; dal origin'de kalici ref olarak duruyor).
