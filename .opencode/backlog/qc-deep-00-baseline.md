---
id: qc-deep-00-baseline
title: QC derin inceleme — envanter, olcum ve risk haritasi
kind: analysis
status: done
priority: 1
scope: matiamobility_qc tamamı + temas noktaları (mrp_production.py, stock_picking.py, stock_scrap.py, picking/production views) salt-okunur
---

## Execution
- worker: explore, sessionID: ses_e03288cc1ffeCKfW5s4hNYzv6c (completed)
- branch: qc-deep-00-baseline, worktree: C:\Users\enes\.local\share\opencode\worktree\9311e7\wt-qc-deep-00-baseline (removed after verified removal — no code, report preserved below)
- base: 712467e (origin/main, verified HEAD 712467ed82c18d28135c147a4731d0c3a25107d4)
- reviewer: n/a (analysis report, no code)

## Evidence (2026-11-21, explore report)
- 62 dosya envanterlendi: ncr.py 5337 satır / 93 top-level metot (action_* 9, _check_* 19, _prepare_* 6); ncr_rework.py 1593 satır / 34 metot (action_* 4, _check_* 8). En uzun: write ~387, _check_state_requirements ~311, create ~238, _check_phase_lock ~194.
- Risk sırası: write/phase/state çekirdeği → stok-icra kümesi (_segregate_stock/_make_internal_move/_prepare_execution_picking) → rework _execute/_rotate_finished_lot → cross-document gate'ler (mrp/picking/scrap) → wizard'lar → views/JS → security/i18n.
- Temas: mrp button_mark_done hard close-gate; picking button_validate/_action_done fail-fast + badge refresh (swallow-all); scrap do_scrap badge refresh; header butonlar display-only.
- Uyumluluk: models.Constraint her yerde, _sql_constraints 0; ACL adı doğru; tree/attrs/states yok; manifest reports-before-views sırası bilinçli (forward-ref fix) — korunacak.
- Belirsizlik: 01–07 detay kapsamı teyitli sayıldı; satır uzunlukları next-def delta (±birkaç satır); DB/MCP doğrulama yapılmadı (yetki dışı).

## Objective
Otonom derin incelemenin karar tabanını kur: modülün tam envanterini çıkar, büyüklük/complexity ölç, riskli alanları haritala. Sonraki 01–07 biletleri bu haritaya göre çalışır; ölçmeden refactor yok.

## Acceptance
- Envanter listesi: her model/wizard/view/static/test/i18n dosyası + satır sayısı + sorumluluğu (1 cümle).
- Ölçümler: ncr.py (~5640) ve ncr_rework.py (~1707) için fonksiyon sayısı, en uzun 10 fonksiyon, `_check_*`/`action_*` sayımı, view başına alan sayısı.
- Risk haritası: state-machine merkezleri, stok oynatan noktalar (submit/segregate/close/rework consume), sudo/write guard'ları, stored alan listesi.
- Temas noktaları: manufacturing/inventory override'larının QC'ye etkisi 1 paragrafta.
- Çıktı bu bilete eklenir; 01–07'nin sırası bu bulguyla kesinleşir.

## Non-goals
- Kod değişikliği YOK (sadece okuma + rapor). Davranışa dokunulmaz.

## Constraints (kullanıcı kararı 21.11)
- Kapsam: QC + temas noktaları salt-okunur. manufacturing/inventory'ye yazma YOK.
- Yetki: dal + CI, staging `-u` YOK, prod write YOK. Salt-okunur staging okuma (psql/fields_get/arch_db) serbest.
- Ölçüm komutları non-interaktif; secret loglanmaz.

## Dependencies
- Yok (ilk bilet). 01–07 buna bağımlı.
