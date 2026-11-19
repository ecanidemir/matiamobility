---
id: ic-price-sync
title: PO fiyat değişikliğinin karşı SO'ya yayılması (OCA sync genişletme)
kind: implementation
status: done
---

## Prod DONE (2026-11-16, worker kanıtlı — GEÇER)
- Yedek 01a1e04f complete; -u exit 0; installed 19.0.1.2.2; TR+US sale_auto True; log 0 ERROR. Spot OK, test belgesi yok.

## Objective
Kullanıcı onayı (2026-11-15): onaylı PO'da fiyat değişince bağlı SO'ya da yazılsın (miktar yayılıyor, ürün ekleniyor, yalnız fiyat eksik). OCA `_get_purchase_sale_line_sync_fields` hook'unu genişlet.

## Acceptance
- price_unit PO→SO yayılır (SO sale iken; OCA state politikası korunur — taslak-SO kilidi aynen)
- Çift-dil kapısı, lint strict 0; review sonrası staging teyidi; prod Upgrade ayrı onaylı

## Scope
- matiamobility_intercompany only (purchase order line sync override). OCA kodu, wizard, guard, v2 kuralı değişmez.

## Execution
- worker: general (price sync implement)
- sessionID: ses_e205713d2ffe4LFd0FKlHglFpJ (general - ic price sync implement, DONE 2026-11-15: commit 94b0261, push yok, 16/16 stub, lint 0/0)
- reviewer: ses_e204fa326ffe080nFgCLRAtaA1 (code-reviewer - ic price sync review, DONE: MERGEABLE, bloklayıcı yok; 1 simplifikasyon adayı .id karşılaştırması)
- Entegrasyon DONE (main 9e78b23: ab4c749 üstü cherry-pick, .id dahil, checks temiz, push yeşil).
- Staging DONE (4. vaka dahil 3/3: aynı-kur yayıldı, taslak-kilit aynen, farklı-kur fiyat durur + warning; -u exit 0; stored alan YOK).
## Re-entrancy düzeltmesi DONE + staging YEŞİL (matris 4/4)
- (a) otomatik sale SO + fiyat aynen, (b) OUT done → IN sync + validate, (c) fiyat 42→43 yayıldı, (d) taslak-kilit aynen. Cleanup temiz, ayarlar True/True.
- next: prod Upgrade (AYRI ONAYLI): 1.2.0 → 1.2.2 tek Upgrade + v2 ayarları (sale_auto True) aynen uygulanacak
- base SHA: 1f1960f (bayrak-merge sonrası main; NOT: 94b0261 paralel ab4c749 üstünde, içerik %100 3 IC dosyası)
