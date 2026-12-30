---
id: fason-seq-res-block
title: RES sira blogu - oncul teslimat olmadan fasona gonderim yok
kind: implementation
status: done
priority: 2
scope: matiamobility_purchase
depends_on: fason-seq-chain-research
---

## Objective
Araştırma hükmüne göre Faz-1 = yalnızca IN tarafı kapısı (Kapı A). Gerekçe: RES tarafı (Kapı B) `_action_done` negatif-stok bloğuyla zaten kapalı (`matiamobility_inventory/models/stock_move.py:129-136,138-286`); yeni RES-seviyesi blok YOK. `stock.picking.button_validate` içine `incoming` fason dalı: kümülatif IN ihtiyacı (BOM x IN, UoM HALF-UP, iade netli) kümülatif RES done netini aşarsa `UserError` ile durdur. Otomatik zincir (BOM + `production_group` + origin zinciri mevcut helper'larla), tüm fason PO'lar, miktarsal kontrol, stoktaki mevcut ürün RES'i engellemez (değişiklik yok).

## Acceptance
- RES gönderilmeden (veya gerekenden az gönderilmişken) PO YY'nin IN girişi doğrulanmak isteniyor -> blok mesajı (EN+TR): hangi mamul, hangi bileşen, gönderilen net / gerekli / eksik.
- Kısmi: RES 6/10 gönderildiyse IN 6 açılır, IN 10 bloklanır. RES iadesi neti düşürür, sonraki IN bloklanır.
- Fasoncu-kendi-malzemesi hat (SBC'de ham hamle yok) + fason BOM'suz + `is_storable=False`/`service`/`combo` + fason-dışı IN: kapı susar, yanlış blok yok.
- Mevcut davranışlar korunur: oversupply-wizard (dengeli/allowance), iade sonrası eksik takibi, atanmış fişe dokunmama, negatif-stok bloğu ile çakışma yok (Kapı A `super()` öncesi, wizard yalnızca internal dalda).
- `Eksikleri Gönder` taslak kurmaya devam eder (stok bakmaz); blok yalnızca Doğrula anında.
- `lint_i18n --strict` 0 hata (EN kaynak + tr.po TR, `#. module:` + `#:` occurrence), `py_compile` temiz, yeni stored alan yok. Bump staging otomatik `-u` için.
- Mevcut davranışlar korunur: oversupply-wizard (dengeli/allowance), iade sonrası eksik takibi, atanmış fişe dokunmama, negatif-stok bloğu ile çakışma yok.
- `lint_i18n --strict` 0 hata (EN kaynak + tr.po TR, `#. module:` + `#:` occurrence), `py_compile` temiz, yeni stored alan yok. Bump staging otomatik `-u` için.

## Execution
- Worker: coordinator-inline EXCEPTION (subagent infra down: 2x tool_choice error on explore+general, 2026-12-09). Implementation done in parent; independent `code-reviewer` review retried before integration (delivery rule stands — no merge without review).
- Workspace: C:\work\20-projects\odoo\wt-fason-seq-ingate, branch feat/fason-seq-in-gate.
- Starting revision: 02a5831 (origin/main, CI green run 48262750851).
- Delivery SHA: 800516d (branch feat/fason-seq-in-gate, 4 files, worktree wt-fason-seq-ingate).
- Checks at SHA: py_compile OK, `lint_i18n --strict matiamobility_purchase` 0/0, pre-commit full-repo lint 0/0, `check_manifest_bump` clean, CI odoo19-tests run 48275249348 success (manual dispatch, branch does not match push branches).
- Integration: origin/main fast-forward 02a5831..800516d (no force, target re-read before push, unchanged). Integrated SHA 800516d verified. Main CI run 48276148130 success on 800516d.
- Status: done (reviewed + integrated + main green). Staging functional verification continues in fason-seq-rollout-verify.

## Exclusions
- Manuel RES'e ayrı sert yasak bu işte yok (uyarı/blok aynı mesaj).
- Rapor/view değişikliği yok (gerekmedikçe). Fason-dışı transferlere dokunma yok.
- Fasoncunun kendi malzemesi (RES beklenmeyen hat): IN kapısından muaf, RES kapısı zaten oluşmaz. Yanlış blok yasak.
- Allowance fiziksel stoktan muaf değil; sadece PO/MO büyütmesi muaf (mevcut wizard davranışı aynen).
- `service`/`combo` + `is_storable=False` ürünler her iki kapıdan muaf.
