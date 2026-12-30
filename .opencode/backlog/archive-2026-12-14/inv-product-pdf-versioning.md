---
id: inv-product-pdf-versioning
title: Ürün PDF revizyon geçmişi (güncel + salt-okunur liste)
kind: implementation
status: done
---

## Objective
SON KARAR: PDF'ler Odoo server'da. Değişimde eski sürüm arşive düşer (v1, v2... + tarih, salt-okunur); buton hep günceli açar; geri yükleme YOK (V1). Admin kontrolü: yalnız `base.group_system` yükler/siler; diğerleri salt-okunur açar. Upload düğmesi non-admin'e gizli (JS yaması).

## Acceptance (staging canlı teyitli 2026-11-20)
- Yeni PDF → önceki `active=False` arşive; güncel tek kayıt; geçmiş satırları salt-okunur açılır/indirilir.
- Admin-only create/write/unlink (record-level `AccessError` EN+TR, flip-in+flip-out+None kapalı); sale/mrp akışları bozulmaz.
- Upload kanban düğmesi non-admin'e gizli (`t-if="canUploadProductPdf"`, fail-closed); server kilidi backstop.
- Geçmiş satırında Open düğmesi (yeni sekme) + "Oluşturan" sütunu kaldırıldı. Popup önizleme DEĞERLENDİRİLDİ ve REDDEDİLDİ (core fileViewer mount ister; ~50 satır özel istemci + riskli lifecycle; sekme kalıcı).
- Manifest 19.0.1.2.9 (staging otomatik -u tetikler). `lint_i18n --strict` 0/0.

## Execution
- worker: general ses_e0740707cffetTNuLYhlFRmGhY — branch `inv-product-pdf-versioning` → e4366e2 (tasarım: active=False arşiv, yeni model yok) → d60081d (B1/B2/O1-O4) → 715a7e9 (B3-alt: arşiv isim-tabanlı) → 5506a2b (B1-union) → rebase 29d2a19 → push.
- reviewer: code-reviewer ses_e0732aa33ffefpDbj0bViuQlNy (fresh ses_e0732aa33ffefpDbj0bViuQlNy) — 3 BLOCKING + 7 opsiyonel; hepsi kapandı, APPROVED.
- UI tightening: XML `groups` imkansız (Owl render) → JS yaması 54508d1 → rebase 09e8dcf → APPROVED → push.
- History Open: 14022d6 → rebase e5a3cef → APPROVED → push.
- LIVE ACCEPTANCE (user, staging): non-admin Upload gizli + engel mesajı; admin yükler → güncel değişir + v1 arşiv → versioning DONE.
- Origin main: `29d2a19` + `09e8dcf` + `e5a3cef` (sibling merge'lerle birlikte).

## Open (USER)
- History Open teyiti (staging): satır Open + yeni sekme + sütun gitmiş mi?
- Prod: Apps Upgrade + prod `--write` (ayrı onay).
