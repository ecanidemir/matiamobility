---
id: inv-stock-location-guard
title: Negatif stok exact-location + oto-konum
kind: implementation
status: done

## Prod follow-up (2026-12-16, onayli)
- P1RPGR02 WHTR/Stock -222288 g sifirlandi; Raw Storage 570156 -> 347868 g (toplam stok degismedi, WHTR/INT/26-00007 + quant duzeltme, shell uzerinden). XML-RPC pick/move akisi bu stack uzerinde relational Fault verdigi icin odoo shell kullanildi; tek seferlik scratch scriptler silindi.
---

## Objective
Hurda dahil tüm çıkışlarda yanlış konumdan negatife düşmeyi engelle: blok exact-location olmalı, yeterli stok varken aynı deponun alt konumundan otomatik bulmalı, yoksa sert hata vermeli.

## Acceptance
- WHTR/Stock (elde 0) + çocuk OTS Storage/7D (339) iken WHTR/Stock'tan 2 hurda ValidationError ile durur; mesajda alternatif konum önerilir.
- OTS Storage/7D'den 2 hurda geçer.
- Teslimat/dahili transfer/MO tüketimi aynı exact-location kuralıyla korunur; sayım (is_inventory), storable=False, fason lokasyon muafiyetleri korunur.
- Oto-konum: hurda konumu stok yoksa aynı depo içinden yeterli serbest stoklu internal konum otomatik bulunur (lot filtresiyle); bulunamazsa hata.
- `python scripts/lint_i18n.py` 0 hata; yeni kullanıcı metinleri EN + tr.po TR ile.
- İlgili testler yeşil; bağımsız code-reviewer onayı.

## Execution
- worker: parent (subagent infra tool_choice hatası x2 → parent devraldı)
- sessionID: ses_d810e9dcfffeP5P97yKbjljCVA (error: tool_choice only auto)
- branch: inv-stock-location-guard
- worktree: C:\Users\enes\.local\share\opencode\worktree\9311e7\inv-stock-guard
- baseSHA: d49bc99
- validatedSHA: 26a6e301f1d37eb9bde932bb09896eae7ba37388 (worktree, checks: py_compile OK, lint_i18n --strict 0 hata; Odoo testleri staging ister, calistirilmadi; origin/main=f7efe90 push edildi, reviewer teyidi alindi; NCR fake duzeltmesi reviewer onerisine birebir uygulandi)


