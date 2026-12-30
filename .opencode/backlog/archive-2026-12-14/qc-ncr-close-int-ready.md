---
id: qc-ncr-close-int-ready
title: Kapanışta açılan INT emirleri ready açılsın
kind: implementation
status: done
---

## Objective
NCR kapanışında açılan INT transfer emirleri `ready` (onaylı) durumda açılmalı. Kullanıcı bulgusu (staging, 2026-11-23): kapatma denemesinde INT `waiting` açıldı.

## Acceptance
- Kapanış yolunda açılan HER INT (normal close + kurtarma/rescue + re-decide sonrası yeniden kurulum) `confirmed/ready` durumda açılır; taslak/waiting kalmaz.
- Karar anında açılan transfer davranışı değişmez (zaten confirm'li).
- Neden waiting kaldığı kök-neden raporunda kanıtlı (hangi create/confirm adımı atlanıyor).
- `lint_i18n --strict` 0/0, py_compile OK, ilgili test CI'da yeşil.
- Stok hareketi YOK (test yok, rollback'li test yok), 15'e yazma YOK, prod'a DOKUNULMADI.

## Execution
- worker: general (close INT ready teşhis+düzeltme)
- sessionID: ses_df5f92f6fffe18HhUQp9c1Q5ps
- base SHA: 01c2085
- branch: qc-ncr-close-int-ready
- next: staging otomatik -u sonrası kullanıcı teyidi (Ready açılışı); sonra prod Apps Upgrade (ayrı onaylı). Kod: DONE.
