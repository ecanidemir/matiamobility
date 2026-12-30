---
id: ic-so-auto-approve
title: Karşı SO otomatik onaylı açılsın (sale_auto_validation=True)
kind: implementation
status: done
---

## Uzlaştırma (2026-12-14, orchestrator): bu biletin True ayarı sonradan AŞILDI
- 2026-11-26 SO→PO yeniden tasarımı (discovery.md): karşı PO taslak + ELLE onay → otomatik onay artık istenmiyor.
- Canlı (salt-okunur): staging ve prod, TR+US `sale_auto_validation=False`; intercompany modülü 19.0.1.3.5. Ayar kasıtlı olarak kapalı; geri açma YOK.

## Prod DONE (2026-11-16, worker kanıtlı — GEÇER, ic-price-sync paketiyle birlikte)
- TR+US sale_auto_validation True (diğer ayarlar aynen). Kilitli 10.11 kararı resmen revize edildi.

## Objective
Kullanıcı kararı (2026-11-15, kilitli 10.11 kararını REVİZE eder): wizard onaylı PO açmaya devam; satıcı şirketlerde `sale_auto_validation=True` olacak → karşı SO otomatik onaylı açılır, sync direkt çalışır.

## Acceptance
- Staging TR+US `sale_auto_validation` True; wizard ile uçtan uca teyit (onaylı PO → otomatik onaylı SO → OUT/IN senkronu)
- Satıcının manuel kontrol adımı kalktığı kullanıcıya beyanlı (bilinçli)
- Prod geçişi ayrı onaylı

## Scope
- Config write (res.company). Kod değişimi YOK. 15'e yazma YOK.

## Staging YEŞİL (2026-11-16, worker kanıtlı, matris 4/4)
- -u 1.2.2 temiz (exit 0, ERROR 0, active). (a) otomatik sale + fiyat aynen, (b) OUT done → IN sync, (c) 42→43 yayıldı, (d) taslak-kilit aynen. Cleanup temiz, TR/US True/True.
- next: prod Upgrade (AYRI ONAYLI)
