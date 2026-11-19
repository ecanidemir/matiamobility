---
id: ic-prod-install
title: Prod OCA + intercompany install (upgrade'e hazırlık)
kind: implementation
status: done
---

## DONE (2026-11-14, prod worker kanıtlı)
- Yedek: `01a1da0a` complete 12:31 UTC ~122.6 MB (kurulum öncesi).
- Attach: OCA/multi-company.git 19.0, dirs ikili, modül 01a1da0d, webhook=true auto_upgrade=false. Kod değişimi yok.
- Kurulum: purchase_sale_inter_company 19.0.1.0.2 + account_invoice_inter_company 19.0.1.0.6 (86→88) + matiamobility_intercompany 19.0.1.1.0 (88→89), latest==installed, servis active, ERROR/Traceback 0.
- v2 ayar tablosu TR/US birebir (so_from_po True, sale_auto_validation False, karşı-bağlam id 4/3, Tedarikçi Para Birimi boş).
- NOT: kurulan IC 1.1.0 = MUST-1+MUST-2 DÜZELTME ÖNCESİ kod (reviewer FIX-THEN-INSTALL). Düzeltmeler ic-fixes'te sürüyor; bitince staging upgrade + hedefli re-test + prod Upgrade gerekli.

## Blocker (2026-11-14, prod worker kanıtlı, prod'a DOKUNULMADI)
- HEAD 09e06a0 + IC diff boş (devam koşulu OK), pin docs/thirdparty.md'den alındı.
- Çelişki: staging managed'de multi-company YOK, staging+prod'da OCA ikilisi kurulu değil; plans/discovery'deki "staging kurulu + 17/17 yeşil" şu an geçersiz (01:03 refresh şüphesi).
- Hüküm: staging referansı yok hükmünde; kör prod kurulumu yanlış olur. Yedek/attach/kurulum YAPILMADI.

## Objective
Kullanıcı talimatı (2026-11-14): staging'de eksik çıkan ilgili modül prod'a da yüklensin, upgrade'e hazır olsun. Kapsam: OCA purchase_sale_inter_company + account_invoice_inter_company (multi-company@19.0, staging'deki ile aynı pin) ve matiamobility_intercompany 19.0.1.1.0.

## Acceptance
- Prod'da önce taze yedek (CloudPepper backup listesinde görünür)
- OCA multi-company prod'a git-attach (staging ile aynı commit/pin) + Apps listede görünür
- purchase_sale_inter_company + account_invoice_inter_company prod'da installed (logda Traceback yok)
- matiamobility_intercompany prod'da installed + şirket ayarları staging referansıyla eşit (so_from_po, sale_auto_validation, Tedarikçi Para Birimi BOS, karşı-bağlam listeler)
- Verify: modül versiyonları + -u sonrası servis active + logda ERROR 0
- İade otomasyonu YOK (kilitli karar sürer)

## Scope
- Prod write BU biletle onaylı (kullanıcı mesajı). Staging OCA teşhisi (ic-oca-attach) paralel sürüyor; aynı kök neden prod'a uygulanır, çelişirse durup sor.
- matiamobility_intercompany kod değişimi YOK (1.1.0 aynen). Kod değişirse dur.

## Execution
- worker: general (prod install)
- sessionID: ses_e25f94f0fffeIaoNhbkwre8Wkh (general - ic prod oca install)
- workspace: main checkout, base 09e06a0 (IC diff yok varsayımı verify'de teyitli)
- next: verify sonrası prod parity raporu
