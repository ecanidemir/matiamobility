---
id: replenish-stale-code-audit
title: Bayat/yanlis replenishment onlemleri kod denetimi
kind: research
status: done
parent: prod-replenishment-143-audit
---

## Objective
Gelen/giden hareketler dogru/zamaninda islenmediginde bayat ve yanlis replenishment olusmasini onleyecek mevcut kod onlemlerinin yeterliligini denetlemek; bosluklari onceliklendirilmis onlem planina cevirmek.

## Acceptance
- Mevcut guard/automasyon envanteri dosya/satir kanitiyla (inventory, purchase, qc, manufacturing/planning, intercompany, base).
- M2CHWN02 vakasindaki koku nedenlerle eslesme: hangi onlem neden calismadi/kapsamadi.
- Onlem onerileri: onleyici (validation guard) / tespit edici (exception raporu-cron) / surec (kural) ayrimi + oncelik.
- Kod degisikligi yok (denetim); prod yazma yok.

## Execution
- Baslangic: 2026-12-30, parent tarama + odoo-reviewer bagimsiz denetim.
- Reviewer session: ses_d3963e6bcffeSaJeWun5ByhfPg (odoo-reviewer, muse-ember-1.1) — calisiyor.
- Parent notu: pp-07 IN receipt gate 2026-12-14'te prod'a indi (oncesi demand-fallback'li hali vardi); M2CHWN02'deki 7 Ara kabul ondan once. pp-07 takip notu: grup cozumu sub_mos[:1] riski acik.
- Reviewer raporu: MEVCUT ONLEMLER YETERLI DEGIL. 3 kor nokta: (1) bilesen kapisi yalniz button_validate + fail-open (res_oversupply_wizard.py:695-708) + sent/vendor cift sayim (592-619); (2) subcontractor MO kontrollerden muaf (mrp_production.py:610-612) + genis muafiyetler (inventory stock_move.py:265-274); (3) tespit edici katman yok (base cron yalniz TCMB/Nilvera).
- Parent dogrulamasi: 3 kritik iddia yerinde okundu ve teyit edildi (fail-open continue'lari, subcontractor wizard bypass, is_inventory/sub_locs muafiyeti).
- Oneri sirasi: P1-5 exception cron (once) -> P0-2 cift sayim -> P0-1 choke-point shadow->block -> P0-4 MO kapatma guardi. Detay kullaniciya sunuldu.
- Next: kullanici oncelik secimi; kod degisikligi yapilmadi.
- Onceki bulgular: docs/replenishment-rapor-2026-12-30.md; M2CHWN02 SBC-00644-002 vakasi (backlog/prod-replenishment-m2chwn02-mo-audit.md).
