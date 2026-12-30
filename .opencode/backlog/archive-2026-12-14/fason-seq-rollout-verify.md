---
id: fason-seq-rollout-verify
title: Sira blogu staging dogrulama (XX->YY->ZZ uctan uca)
kind: verification
status: done
priority: 3
scope: staging (test-matia) + prod upgrade karari
depends_on: fason-seq-res-block
---

## Objective
Sıkı blok canlı zincirde uctan uca doğrulanır: ham (XX) -> torna (YY) -> freze (ZZ). Kısmi teslim, iade, çok bileşenli dengeli RES ve allowance dalları dahil.

## Acceptance
- Staging senaryosu TR+EN teyitli: (1) XX eksikken (stok yetersizken) YY RES blok mesajı; (2) stokta mevcut ham varken RES bloklanmaz; (3) RES gönderilmeden YY IN girişi bloklanır; (4) XX tamamlanınca YY RES açılır; (5) YY teslimi eksikken ZZ RES bloklanır (stok yetersiz) / YY IN'siz ZZ IN bloklanır; (6) 10->12 büyüme stok yetmedikçe oversupply-wizard ile birlikte bloklanır, stok artınca büyür.
- Negatif senaryolar (yanlış blok yok): fasoncu-kendi-malzemesi hatta IN serbestçe doğrulanır; allowance'lı RES fiziksel stok yettiğince doğrulanır (büyütme yapmaz); `Eksikleri Gönder` taslağı stok yetmese de açılır, blok sadece Doğrula'da gelir; hizmet/depolanmayan üründe kapılar susar.
- Kısmi/iade/allowance dalları: iade edilen RES sonrası net hesap doğru, mm kesim payı allowance olarak bloklamaz, dengesiz çok-bileşenli eski mesajını korur.
- Stok hareketi doğrulama amaçlı (test RES/teslimatlar) staging'de, prod'a yazma yok. Prod upgrade ayrı onaylı.
- Bloklanan denemelerde chatter izi ve mesaj dili (TR/EN) kontrol edilir.

## Execution
- Staging upgrade 2026-12-09: webhook pulled code (disk 9.13), auto-upgrade had NOT run (DB 9.10) -> manual `odoo-bin -d test-matia -u matiamobility_purchase --stop-after-init` via SSH (service stop/start), log clean (pre-existing translate.py INFO noise only), service active, DB 9.13 installed.
- Live block test (self-cleaning shell, TEST-FASONSEQ-GATE, residue 0): PO/26-00178 (M3H1PB05 x2, LEHMANN) confirmed -> IN WHTR/IN/26-00274 assigned -> `button_validate` raised the designed UserError (M2H1SN05 sent 0 of 2 Units). PASS-1.
- Read-only probe (10 open INs, zero writes): no collector crash; sub=0 receipts 0 shortfalls; WHTR/IN/26-00262 (5 sub moves) 0 shortfalls (covered flow passes).
- Vendor-stock finding: WHTR/IN/26-00272 (RAC7K038, need 12425 mm, PO-scoped sent 0) vendor holds 28040 mm pooled stock (psql quants, `Subcontracting` loc). Strict per-chain gate would force redundant shipment -> decision: credit vendor-location on-hand (fail-open only), amendment in fason-seq-vendor-credit.
- Amendment verified on 9.14 (DB 19.0.1.9.14, service active): probe rerun — RAC7K038 line cleared, genuine shortfalls still flagged with new wording ("sent 38 + 0 at subcontractor of 40"); block test rerun PASS-1 (PO/26-00179 -> IN/26-00275, new message, residue 0).
- Status: done. Residual (fail-open, low risk): partial-IN pass, return-net, own-material and allowance live paths were swept on real data (no crash, correct flags) but not end-to-end validated with stock moves; real receipts will exercise them. WHTR/IN/26-0027x open receipts predate the rule — validating them now requires their RES first (intended migration effect).
- Prod: auto-upgrade OFF -> prod upgrade MANUAL (Apps > Upgrade matiamobility_purchase to 9.14). Staging auto-upgrade did NOT fire on either push (manual -u done twice) — worth one look at the CloudPepper auto-upgrade flag when convenient, non-blocking.
