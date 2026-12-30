---
id: planning-company-scoped-netting
title: Uretim yerine gore stok netleme (sirket bazinda)
kind: implementation
status: done
---

## Objective
TR'de üretilecek ürünün ihtiyacı yalnız TR stoğundan düşsün; US'deki yedek stok (örn. joystick, cıvata) TR ihtiyacını eritmesin, yoksa TR MO'sunda bileşen eksik kalıyor.

## Decisions (kullanıcı, 2026-12-04)
- Kapsam: Prices sayfasındaki ürün-bazlı US/TR seçimi (`price.override location`) yeniden kullanılsın — yeni alan/ekran yok, daha basit.
- Diğer depo stoğu ekranda BİLGİ olarak görünsün (örn. TR ihtiyacının yanında "US'de 50 var"); transfer kararı kullanıcıda.
- Konum boş olan ürünlerde: mevcut havuz davranışı korunacak mı, varsayılan ne olacak — implementasyon öncesi kodda teyit edilecek (location bugün satınalma-kapsamı için kullanılıyor; üretim-yeri anlamıyla çakışma kontrolü şart).

## Acceptance
- Konumu TR olan ürünün neti yalnız TR serbest stoğundan düşer; US stoğu bilgi kolonunda durur (ve tersi).
- Konumsuz üründe davranış değişmez (mevcut havuz).
- `lint_i18n --strict` 0/0, `check_manifest_bump` temiz, yeni testler yeşil.
- Stok hareketi yok, 15'e yazma yok, prod'a dokunulmadı. Push yok.
- Sıra: planning-fix-critical-4 merge'ünden SONRA başla (aynı dosyalar — çakışma yasağı).

## Execution
- Worker: general (ses_dbfe94c54ffewBhLYdQ4EUOx44, completed, delivery 0e2ee65, pushsuz)
- Reviewer: code-reviewer (ses_dbfe4d171ffe3fBCmFYifsNCJe, approve — blocking yok)
- Branch/worktree: feat/planning-company-netting @ C:/work/20-projects/odoo/wt-planning-company-netting (7 dosya +105/−14)
- Starting revision: ab8701b (fix-4 merge sonrası — çakışma kalktı)

## Result (2026-12-04)
- Entegre: `main ab8701b → 0e2ee65` fast-forward + `push origin main` OK (local=origin=0e2ee65).
- Worktree: RETAINED — `git worktree remove` Permission denied; dal 0e2ee65'te duruyor, delil git'te güvende (merge'lü + push'lu). Staging teyidi kullanıcıda (joystick örneği).
