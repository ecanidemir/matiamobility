---
id: qc-deep-05-performance
title: QC performans — ORM, N+1, compute, index
kind: analysis
status: done
priority: 6
scope: compute/depends, search/read_group kullanımı, _read_group dağılımları, liste view'ları
---

## Execution
- worker: general, sessionID: ses_e0318c4b7ffeoskhC4WA2zx1WK (completed, pure analysis — no commit)
- branch: qc-deep-05-performance, worktree: C:\Users\enes\.local\share\opencode\worktree\9311e7\wt-qc-deep-05-perf (removed after verified removal — HEAD 712467e clean, report preserved below)
- base: 712467e (origin/main)
- reviewer: n/a (analysis report, no code)

## Evidence (worker report 2026-11-21)
- depends tam: `execution_status` tüm okuduklarını kapsıyor (receipt-ötesi done-hareketler tasarım gereği depends'lenemez → picking `_notify_*` manuel refresh ile telafi, doğru). Related-stored'lar depends istemez. `rework_type`/`verdict` x2many kapsıyor. Stale-stored boşluğu YOK.
- compute_sudo: yalnız `x_is_ncr_manager` + `bom_name` (doğru). Loop-içi search/browse'lar tek-kayıt buton/gate yolları; liste maliyeti minimal (`execution_status` stored=0 query).
- Kod değişimi YOK (bilerek): her aday en fazla 1 cache-hit kazandırır veya gate-yanına dokunur.
- Draft'lar → 08'e eklendi: D1 `mapped` hoist (hijyen), D2 domain daraltma (gate-kanıt ister), D3 GERÇEK N+1 (`stock_spare_location_ids` satır-başı 2 lokasyon araması → depo-bazlı memo, tasarım bileti), D4 `execution_status` receipt-dalı çapraz-NCR tazelik notu (test önerisi), D5 `_make_internal_move` tekrarlı dict anahtarları (hijyen).
- Check: py_compile OK, lint 0/0, bump temiz, XML 28/28; Odoo suite koşulmadı (runner yok — iddia edilmedi).
- Orchestrator kararı: D3 tasarım+test ister (08'e), D1/D2/D5 gelecek kod-dokunuşla paketlenir, D4 test-önerisi 08'de.

## Objective
Yavaş noktaları ölç ve düşük-riskli ORM iyileştirmelerini uygula; index/sema gerektirenler draft kalır.

## Acceptance
- `@api.depends` tamlığı (stale-stored riski) + `compute_sudo`/`store` kararları tablo halinde.
- N+1 taraması: loop-içi `browse/search/read` + `ensure_one` + `mapped` fırsatları; `search_read`/`read_group(__count)` deseni (HOT: limit+offset'siz sayım YOK).
- Liste/form view'larında gereksiz `optional`/`column_invisible` dışı ağır alanlar işaretlenir.
- Uygulama SADECE davranışsız mikro-iyileştirmeler (prefetch, `mapped`, domain daraltma); stored/index/sema değişimi `draft:` kalır (deploy-penceresi kuralı).
- Kapılar: py_compile + lint 0/0 + CI yeşili; performans iddiası sayı değil ölçümle (önce/sonra query sayısı).

## Dependencies
- 00 sonrası; 02 ile aynı dosyada seri çalışır.
