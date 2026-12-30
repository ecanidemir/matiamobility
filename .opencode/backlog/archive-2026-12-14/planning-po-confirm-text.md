---
id: planning-po-confirm-text
title: PO needs_confirm diyalog metni duzeltmesi (taze-ac varsayilani)
kind: implementation
status: done
---

## Objective
Kullanıcı kararı (2026-12-04): PO tarafı aynen kalacak (manuel havuz duruyor); yalnız `needs_confirm` onay diyaloğu metni "taze aç" varsayımına göre düzeltilecek (UX sürtünmesi).

## Result (2026-12-04)
- `b3991c0` (SADECE metin: 2 `needs_confirm` mesajı + tr.po + test + bump 2.12→2.13). Review approve (mantık sızmamış, çeviri tutarlı).
- Entegre: `main 62ac13d → b3991c0` fast-forward + push OK. CI: run 47361304816 conclusion SUCCESS (wait_ci ile aynı turda teyit). Bilet KAPANDI.

## Scope
- `needs_confirm` akışındaki diyalog metni (`_rfq_add_lines`/`action_create_supplier_rfq` çevresi + JS çağrı yeri): "güncelle ya da yeni aç" sorusu taze-aç varsayılanını yansıtacak.
- Davranış değişikliği YOK (havuz, tek-satır kuralı, link invariantı aynen).
- Yeni metin varsa EN + `tr.po` TR (occurrence'lı).

## Acceptance
- Metin taze-aç varsayımıyla tutarlı; davranış aynı.
- `lint_i18n --strict` 0/0, `check_manifest_bump` temiz. Stok/prod etkisi yok. Push yok.

## Execution
- Worker: general (ses_dbe6a6f8cffevRy3doqcg2uyFy)
- Branch/worktree: TBD by worker (taban 62ac13d, main kirli korunacak)
- Starting revision: 62ac13d
