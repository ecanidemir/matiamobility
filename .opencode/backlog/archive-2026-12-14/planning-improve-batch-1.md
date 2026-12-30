---
id: planning-improve-batch-1
title: Plan iyilestirme paketi (phantom netleme + update fiyat + kur etiketi)
kind: implementation
status: done
---

## Objective
Denetimdeki ORTA bulgulardan kullanıcı onaylı 3 madde: (1) phantom stoğun netlenmesi, (2) update-modunda fiyat tazeliği, (3) para hücrelerine kur-tarihi etiketi.

## Scope (3 madde)
1. Phantom netleme (`procurement_explode.py:302-304,861-862` + ikinci nokta): phantom ürün `net=demand` ile stoktan düşmüyor → stoğu varsa `net=max(0,demand-avail)` düşülecek (pool_map `_own=0` tutarlılığıyla). UI'da davranış değişikliği notu.
2. Update fiyat tazeliği (`procurement_rfq.py:290-319`): `update` modunda miktar artarken fiyat eski kalıyor → fiyat değişmişse ya yeni satır ya chatter'a "fiyat güncellenmedi (eski X, güncel Y)" notu + kullanıcıya seçim (en azından not; satır açma kararını implementasyon doğrulasın).
3. Kur-tarihi etiketi: aynı ekrandaki `last_price_usd` (alış-günü kuru) vs `unit_price/subtotal` (bugünkü kur) vs TRY karşılıkları hangi kurla hesaplandığı hücrede yazacak (örn. "Oca kuru" / "bugünkü kur") + retained/rolled/subtotal ayrımı tek cümle açıklama. Ekran + Excel kapsanacak (ölçülü: etiket metinleri EN + `tr.po` TR).

## Acceptance
- Her maddeye önce failing test, sonra düzeltme (TDD).
- `lint_i18n --strict` 0/0, `check_manifest_bump` temiz, yeni testler yeşil.
- Phantom stoğu olan planda fazla sipariş bitiyor; revizede fiyat farkı görünür; kur tarihi belirsizliği kapanıyor.
- Stok hareketi yok, 15'e yazma yok, prod'a dokunulmadı. Push yok.

## Execution
- Worker: general (ses_dbfd7be7fffeWj7AbQTbM7w8bB, completed, delivery 72a6ee8, pushsuz)
- Reviewer: code-reviewer (ses_dbfcb514affeo9imyiIaNgRNcs, pending)
- Branch/worktree: feat/planning-improve-batch-1 @ C:/work/20-projects/odoo/wt-planning-improve-batch-1 (temiz, 9 dosya +500/−56)
- Starting revision: 0e2ee65
