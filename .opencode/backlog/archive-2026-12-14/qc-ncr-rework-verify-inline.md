---
id: qc-ncr-rework-verify-inline
title: Tamir işinde doğrulama formda, popup kalkıyor
kind: implementation
status: done
---

## Objective
Tamir işi formunda Verification Findings + Verification Verdict alanları doğrudan düzenlenebilir olacak; bitirme için açılır pencere (finish wizard) gerekmeyecek. Kullanıcı kararı kesin: popup yok.

## Acceptance
- İş formunda bulgu (metin) + hüküm (Pass/Fail) alanları `in_progress` durumunda düzenlenebilir (yetki: mevcut teknisyen/manager kuralı aynen); `done/cancelled`'da kilitli.
- Finish butonu wizard açmaz; formdaki değerlerle doğrudan bitirir. İkisi boşsa bitirme net mesajla bloklanır (TR/EN, mevcut mesajlar yeniden kullanılır).
- Finish wizard akışı kalkar: buton `action_finish`'e bağlanır; wizard model/view/action kullanılmıyorsa KALDIRILIR (ölü kod yok; kayıt + access + view temizliği dahil). Başka çağıran varsa raporda yazılır, wizard durur.
- NCR aynası (`_mirror_rework_verification`) + close kapıları + rapor aynen çalışır (kaynak aynı alanlar).
- `lint_i18n --strict` 0/0, py_compile + XML + node OK, ilgili testler CI'da yeşil.
- Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.

## Execution
- worker: general (rework verify inline)
- sessionID: ses_df5dde248ffewMJbaAlNW4cbaK
- base SHA: 04263d0
- branch: qc-ncr-rework-verify-inline
- next: staging otomatik -u sonrası kullanıcı teyidi; sonra prod Apps Upgrade (ayrı onaylı). Kod: DONE.
