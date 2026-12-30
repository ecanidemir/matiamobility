---
issue: 12
id: qc-ncr-form-layout-eval-contain
title: Degerlendirme + Muhafaza sekmeleri yerlesim revizyonu
kind: implementation
status: done
---

## Objective
Kullanici karari (15.11.2026): 2 sekmenin okunabilirlik revizyonu — yildiz dogrulugu, sablon yazilar, baglantili alan siralamasi, karar-damga gizleme, 2-sutun duzen. Mantik degisikligi YOK (kosullar/gate'ler aynen).

## Accept
- regulatory_reporting + investigation_required: gercekten zorunlu degilse yildiz kalkar.
- regulatory_ref + scope_note: sablon placeholder (EN+TR).
- investigation_note dogrudan investigation_required altinda; baglantili bloklar bitisik.
- decider_id/decide_date: akistan gizli, karar sonrasi gorunur bolumde.
- Kosullu acilanlar 2-sutunda (col=4 deseni); kosul metinleri birebir korunur.
- Kapilar: lint strict 0/0 + XML; review BLOKLAYICI YOK; push ayri onayli.

## Execution
- worker: general (eval+containment layout), sessionID ses_e1f179a4bffe01JPrBc3XVJAn8
- base: c0cac29 (remote main) -> hedef 1.3.86
- reviewer: ses_e1f1324a3ffewkG9dkKEm6dzJv (BLOKLAYICI YOK; 3 POLISH not)
- 15.11 gece: is bitti ama worker shell'i blokluydu (commit YOK) -> parent devraldi: HEAD/remote `c0cac29` esit + 3 dosya kirli teyidi; kapilar: lint qc 0/0 + repo 0/0, XML OK; `git add` SADECE 3 dosya + commit `c2ffc73` (hook 0/0). Review sonrasi push + staging `-u` + restart + ekran teyidi (TR/EN).
- 15.11 gece: review BLOKLAYICI YOK (yildiz-gate tutarli, damga cift-tanim yok, kosul/gate celiskisi yok, i18n dogru, mantik degisikligi yok). Parent teyitleri: diff 3 dosya + lint 0/0 + XML OK + hook -> push `c0cac29..c2ffc73` done (remote `c2ffc73`). Siradaki: staging `-u` + restart + ekran teyidi (kullanici: yildizsiz 2 bayrak, 2 sablon, Karar Kaydi gorunurlugu, 2-sutun kapanislar).
- 16.11 gece 6 YILDIZ DENETIMI (kullanici): containment_actions, distributed_affected, advisory_required, advisory_no_reason, customer_notification_required, supplier_notified + segregated gizleme. Is: ses_e1f179a4bffe01JPrBc3XVJAn8 (qc 1.3.87). Hukum: 5'i KALDIR (bayraklar gate-disi, cocuklar yildizli kalir), advisory_no_reason (c) DOKUNMA (kosullu-gercek zorunlu), (b) secilmedi (gate degisikligi YOK); segregated `invisible="1"` (arch'ta kalir, JS aynen). Commit `54af245` (2 dosya, push YOK). Parent kapilari: diff 2 + lint 0/0 + XML OK. Review'de (ses_e1eb76a32ffemKBnQFmY1I3J5x).
- 16.11 gece: review BLOKLAYICI YOK (5 bayrak gate-disi kanitli, no_reason yildizi dogru, segregated kopma yok, Odoo19 konvansiyon; 3 POLISH not). Parent teyitleri: diff 2 dosya + yabanci-dosya 0 + lint qc/full 0/0 + XML OK -> push `c2ffc73..54af245` done (remote `54af245`). Siradaki: staging `-u` + restart + ekran teyidi.

- KAPANIS 2026-12-11: kod stagingde canli teyitli, ekran teyidi kullanici feragatiyle atlandi.
