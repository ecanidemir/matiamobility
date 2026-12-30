---
id: planning-fix-critical-4
title: Plan 4 kritik hesap duzeltmesi
kind: implementation
status: done
---

## Objective
Denetimdeki (planning-calc-audit) 4 KRİTİK bulgunun en uygun şekilde düzeltilmesi.

## Scope (4 madde)
1. Son-alış sızıntısı (`procurement_summary.py:115-122`): domain yalnız `purchase`+`done` hallerine daraltılacak (taslak/gönderilmiş/onay-bekleyen hariç). Kendi üretilen taslak RFQ'nun kendi fiyatını geri okutması böylece kapanacak.
2. `_mo_covers_line` fail-safe yönü (`procurement_fulfill.py:38-58`): `except` dalı `False` olacak (güvenli yön = yeni MO öner); mümkünse "UoM çözülemedi, manuel kontrol" notu.
3. `unknown` route sessiz-düşürme (`procurement_fulfill.py:644-650,690,790`): satırda tutar 0 + "rotasız — toplama dahil değil" işareti + ayrı sayaç; sessizlik kalkacak, toplam davranışı korunacak.
4. Sessiz `0.0` kur yolu (`_last_buy_vals` + `_own_try` + `_planning_override_try` + `_planning_fx_rate`): kur hatasında `False`/None + satır notu ("kur yok — fiyat doğrulanamadı") + `unpriced` gibi ayrı sayım; downstream `False`'u çökmeden taşıyacak.

## Acceptance
- Her madde için önce failing test, sonra düzeltme (TDD).
- `lint_i18n --strict` 0/0 (yeni metinler EN + `tr.po` TR), `check_manifest_bump` temiz, yeni testler yeşil.
- Stok hareketi yok, 15'e yazma yok, prod'a dokunulmadı. Push yok.

## Execution
- Worker: general (ses_dbff8eaccffefJoFExkmhkhE5e, completed, delivery a38281f, pushsuz)
- Reviewer: code-reviewer (ses_dbff06bdcffe1pH2T2qDtIqqc7, pending)
- Branch/worktree: fix/planning-critical-4 @ C:/work/20-projects/odoo/wt-planning-critical-4 (temiz, 13 dosya +554/−45)
- Starting revision: 3b9b1b0
- Correction round (reviewer 2 blocker): implementer session resumed 2026-12-04; KARAR: skip+not davranışı kalıyor (çözülemeyen UoM'da otomatik MO yok), biletin "yeni MO öner" cümlesi geçersiz.
