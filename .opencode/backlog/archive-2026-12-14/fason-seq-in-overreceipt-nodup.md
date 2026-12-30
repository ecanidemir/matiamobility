---
id: fason-seq-in-overreceipt-nodup
title: Fazla teslimde mevcut IN satiri buyutulsun, yeni satir acilmasin
kind: implementation
status: done
priority: 2
scope: matiamobility_purchase
depends_on: fason-seq-in-overreceipt-openmo
---

## Ariza (kullanici, staging IN/26-00285, T2KCNN03: talep 15, giris 30)
Fazla-teslim wizard'i PO'yu +15 buyutunce (40->55, chatter kanitli) standart senkron +15'lik YENI IN satiri acti (talep 15). Sonuc: eski satir 15/30 + yeni satir 15/?? = kafa karistirici cift sayim gorunumu. Beklenti: mevcut satir talep 15->30 olsun, yeni satir acilmasin.

## Kok neden (cekirdek-kanitli, purchase_stock 169-263)
`_create_or_update_picking` -> `_get_qty_procurement`: acik hamleler TALEP (`product_uom_qty`), bitmisler YAPILAN (`quantity`) ile sayilir. Fazla satirin talebi 15'te kaldigi icin senkron +15'i eksik sanip yeni hamle acar; halbuki yapilan 30 zaten onu kapsar.

## Cozum (dar)
Wizard confirm'da PO write'TAN ONCE fazla-teslim satirlarinin talebi yapilana esitlenir (`move.product_uom_qty = move.quantity`, ayni UoM — donusumsuz). Boylece senkron eksik bulamaz, yeni satir acilmaz; tek satir talep=yapilan olur. Sira: guard'lar -> satir taleplerini buyut -> PO write -> MO buyut -> chatter (mevcut).
Guvenlik: hamle yazimi `raw_material_production_id` olmayan satirlarda `_run_procurement` tetiklemez; `_sync_subcontracting_productions` satir degisikliginde degil, satir olusumunda calisir (mevcut satirda tetiklenmez); Gate A/oversupply matematigi yapilan uzerinden aynen.

## Acceptance
- Fazla teslim onayi sonrasi ayni IN fisinde YENI hamle ACILMAZ; fazla satirin talebi yapilana esitlenir (15/30 -> 30/30).
- PO + MO buyumesi aynen (onceki davranis korunur); RES ihtiyaci MO olcegiyle buyur (yeni RES fis ACILMAZ — tasarim).
- Kismi/tam teslim, cok-satirli fis, Units-disi/MO'suz dallar aynen (guard'lar degismedi).
- Staging E2E (revert'li, validate YOK): qty2 PO -> IN'de 5 gir -> wizard acilir -> onayla -> YENI hamle YOK, satir 2->5, PO 2->5, MO buyudu -> tekrar validate denemesi Kapı A'da bloklanir (RES yok) -> purge -> residue 0.
- `lint_i18n --strict` 0/0 (yeni metin YOK), `py_compile` temiz, yeni stored alan yok, bump staging otomatik `-u` icin.

## Execution
- Worker: coordinator-inline (subagent infra down; reviewer code-reviewer calisiyor).
- Workspace: C:\work\20-projects\odoo\wt-fason-seq-inover2b, branch feat/fason-seq-in-overreceipt-nodup.
- Delivery SHA: 5c9062c (42cf3ce fix + 46a9620 move-scoped alignment + 5c9062c help i18n; manifest 9.23).
- Checks at SHA: py_compile OK, lint --strict 0/0, pre-commit 0/0, CI run 48559169316 success.
- Review: code-reviewer ses_d9fdf0ebfffe92lBw95hfmdXaK. Round 1 (42cf3ce): mergeable yes + 3 polish. Round 2 (5c9062c): all 3 addressed, mergeable yes, no blocking.
- Integration: origin/main fast-forward 5befaf7..5c9062c (target re-read, unchanged). Main CI run 48560498483 success on 5c9062c.
- Staging upgrade 9.23 (manual -u, service active). Staging E2E FULL PASS (TEST-NODUP, M3H1PB05, qty 2, done 5): wizard opened (demand 2 received 5 new_po 5 new_mo 8) -> confirm -> exactly ONE open IN move (demand aligned 5/5, no second line created), PO 5, open MO 8 == wizard target. Residue 0 (psql ground truth). Zero validation, RES untouched.
- Workspace: released (worktree removed, dir gone, remote branch kept).
- Status: done.
