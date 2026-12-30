---
id: qc-ncr-decision-history
title: Karar geçmişi NCR'da ve raporda görünsün
kind: implementation
status: done
---

## Objective
Her kaydedilen karar (ilk karar + her re-decide) NCR'da struttur yapıda saklanacak ve rapor çıktısında geçmiş olarak görünecek. Şu an tekil alanlar (`decision`/`decision_note`/`decider_id`/`decide_date`) her seferinde eziliyor; 3 tur tamirde yalnız son karar görünüyor. Kullanıcı kararı (2026-11-24): her aşamanın kararı + bilgileri kayıtlı olacak, log ve raporda geçmiş görünecek.

## Acceptance
- YENİ `matiamobility.ncr.decision.history` (ad öneri): `decision`, `decision_note`, `decider_id`, `decide_date`, tur bilgisi (`rework_round` anlık değeri), varsa `return_type`/transfer bağı. Her `action_decide` + her `action_redecide` (split dahil?) bir satır yazar; satırlar salt-okunur (elle yazım bloklu).
- Mevcut tekil alanlar aynen çalışır (son kararın aynası); kapılar değişmez.
- Mevcut decided NCR'lar için migration: güncel karar değerleri ilk geçmiş satırı olarak taşınır (26-00089 dahil, veri kaybı yok).
- Formda salt-okunur liste (yeri: Close sekmesi veya yeni History bölümü — raporda görünür bölümle tutarlı) + rapor çıktısında kronolojik geçmiş bölümü (TR/EN).
- `lint_i18n --strict` 0/0, py_compile + XML OK, yeni testler (2 tur: satır sayısı/içerik + migration taşıması) CI'da yeşil.
- Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.

## Execution
- worker: general (decision history)
- sessionID: ses_df582beb3ffedqKlePH8YT9Mo2
- base SHA: 97efac7
- branch: qc-ncr-decision-history
- next: staging otomatik -u sonrası form+rapor teyidi; sonra prod Apps Upgrade (ayrı onaylı). Kod: DONE.
