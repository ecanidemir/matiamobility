---
id: sale-so-lines-limit-200
title: SO satır listesinde 1-40 sınırını MO gibi 200 yap
kind: implementation
status: done
---

## Objective
Kullanıcı (2026-12-18): "SO, PO gibi emirlerde 1-40 arası gösteriliyor, bunu MO larda sanırım 200 yapmıştık aynı şekilde yapalım."

## Bulgular (orchestrator, 2026-12-18)
- MO bileşen listesi (`move_raw_ids`): `limit=200` — `matiamobility_manufacturing/views/mrp_production_views.xml:32-35`.
- Transfer (`move_ids`): `limit=200` — `matiamobility_inventory/views/stock_picking_views.xml:20-32` (commit `1d42ee4`, 2026-12-08).
- PO (`order_line`): `limit=200` — `matiamobility_purchase/views/purchase_order_views.xml:142-154` (aynı commit `1d42ee4`). Staging `ir.ui.view` 1633 `purchase.order.form.lines.limit` aktif mevcut; prod MCP sorgusu da aynı kaydı döndü. PO'da kod tarafı eksik yok.
- SO (`order_line`): limit YOK — `matiamobility_sale/views/sale_order_views.xml` yalnız fiyat butonu içerir. Bu, kullanıcının gördüğü 1-40 kesintisinin (örn. SO/26-00093, 62 satır) kök nedeni.
- Canlı çekirdek kanıtı (staging, `sale.view_order_form`): `order_line` alanı içinde `<list string="Sales Order Lines" editable="bottom" ...>` var (form sonrası) → `//field[@name='order_line']/list` xpath'i tek eşleşme verir, PO deseni aynen uygulanabilir.
- Kök neden (2026-12-08 kanıtı): gömülü x2many `<list>` limit taşımazsa web katmanı 40'a düşürür (`field.js: limit: archInfo.limit || 40`); "sınırsız" yok.
- `matiamobility_sale` henüz staging/prod'a kurulu değil (bkz. `sale-so-price-apply` Next step: Apps > Install); view bu modülde olacağı için Install ile birlikte gelir.

## Acceptance
- `matiamobility_sale` SO formunda `order_line/list` `limit=200` inherit view'ı; MO/PO/transfer ile aynı değer ve yorum deseni.
- Manifest bump: `19.0.1.0.0 -> 19.0.1.0.1` (view data değişikliği; staging auto-upgrade yalnızca bump ile `-u` yapar — modül kurulu olmadığı sürece bump yine de doğru sürüm kaydıdır).
- Yeni kullanıcı metni yok → `i18n/tr.po` değişmez; `lint_i18n --strict` 0 hata.
- XML parse + `check_manifest_bump` + `git diff --check` yeşil; commit dalda, SHA kanıtlı.
- Bağımsız review (code-reviewer) bloklayıcısız; dal CI yeşil → main merge → main CI yeşil.

## Execution
- Workspace: `../wt-so-lines-limit` (branch `qc-so-lines-limit-200`, taban `031df2d`) — active
- Worker: general / `opencode-go/muse-ember-1.1` (kullanıcı talimatı 2026-12-18: her zaman Ember, GPT yok) / `ses_d76921931ffeeVynyb8flKeffC`
- Teslim commit: `fa7ce20910d3735507b342b53051292ef79b14ef` (2 dosya; XML parse OK, lint_i18n --strict 0/0, check_manifest_bump exit 0, hook geçti; orchestrator diff'i bağımsız okudu, ağaç temiz)
- Reviewer: code-reviewer / `opencode-go/muse-ember-1.1` / `ses_d7691604dffe2j2NGgIPa6uZv0` — incelenen revizyon `fa7ce20`. Hüküm: bloklayıcı YOK, düzeltme gerekmiyor (xpath tek eşleşme, inherit/bump/adlandırma doğru). Kapanış smoke'u: modül kurulumu/-u sonrası >40 satırlı SO'da 200 sınırı doğrulanacak (modül henüz kurulu değil, bkz. sale-so-price-apply Install adımı).
- Kapsam dışı: PO tarafında değişiklik yok (zaten 200); canlıda PO hâlâ 40 görünüyorsa neden (tarayıcı cache / prod upgrade) ayrıca ele alınır, bu biletin kanıtıyla kullanıcıya bildirilir.

## Teslim (2026-12-18)
- Dal CI: run `50309627750` (`qc-so-lines-limit-200` @ `fa7ce20`) — test/planning/lint-report 3/3 success.
- Entegrasyon: main `031df2d -> fa7ce20` fast-forward, `git push origin main` (aynı SHA, CI'da doğrulanmış ağaç).
- Main CI: run `50310285703` — 3/3 success.
- Workspace: `../wt-so-lines-limit` RETAINED — oturumlar ana checkout'a taşındı (doğrulandı) ancak `git worktree remove` Permission denied (bilinen orphan deseni); git kaydı düştü, dizin diskte kilitli. Dal `qc-so-lines-limit-200` local+origin'de `fa7ce20` ile korundu; sonraki oturumda remove tekrar denenmeli.
- Canlıya etki: push ile kod iki diske de geldi; `matiamobility_sale` kurulu olmadığından kayıtlı davranış değişmedi. Görünürlük için modül Install gerekir (`sale-so-price-apply` Next step). Install sonrası smoke: >40 satırlı SO'da (örn. SO/26-00093, 62 satır) listenin tamamının görünümü.
