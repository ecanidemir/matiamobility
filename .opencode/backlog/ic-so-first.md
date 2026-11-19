---
id: ic-so-first
title: Intercompany SO-first flow investigation (PO-first reversal?)
kind: research
status: done
---

## Sonuç (2026-11-15, worker kanıtlı, HEAD 2a8d0df)
- PO-first varsayımları: OCA button_approve tetiki + v2 alıcı-birimi + PO→SO fiyat taşıma (+ SO→PO write-back) + OUT→IN receipt sync + buyer-PO wizard.
- OCA SO-tarafı modül YOK (19.0 + 18.0 dal teyitli; sale_purchase_inter_company globalde yok).
- Öneri: PO-first'te kal (custom SO→PO tüm zinciri çöpe atar: ~300 satır sync + wizard + fatura + 1-1.5× test yükü; fiyat dayatması satıcıya geçer).
- Karar (2026-11-15, kullanıcı): PO-first'te KAL. İş kapandı, kod değişimi yok.

## Objective
Kullanıcı önerisi (2026-11-15): transfer SO ile başlasın (taslak), SO onaylanınca karşı şirkette PO açılsın. Mevcut PO-first tasarımın tersine çevrilebilirliğini araştır, seçenek + öneri sun. Kod değişimi YOK.

## Acceptance
- Mevcut modülde PO-first varsayımları haritalı (wizard, purchase_order, sale_order_line, stock_picking sync, v2 para birimi kuralı, OCA davranışları)
- OCA/multi-company@19.0'da SO-tarafı modül var mı (sale_purchase_inter_company?): disk + remote teyitli
- Seçenekler: (a) OCA SO-tarafı modül varsa adaptasyon, (b) custom SO→PO senkronu, (c) mevcut PO-first'te kalma gerekçesi
- Her seçenekte etki: para birimi/fiyat, receipt sync yönü, wizard, fatura zinciri, test yükü + öneri

## Scope
- Repo-only + salt-okunur DB/disk okuma. Staging/prod write YOK. İade manuel kalır.

## Execution
- worker: general (feasibility)
- sessionID: ses_e23648e9dffexa7j182eqbEXLg (general - ic so-first feasibility, running)
- workspace: main checkout (read-only)
- base SHA: launch anında HEAD (worker raporlayacak)
- next: öneri kullanıcı onayına → tasarım bileti
