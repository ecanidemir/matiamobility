---
id: qc-independent-acceptance-936d6ee
title: matiamobility_qc NCR+tamir bağımsız kabul denetimi (936d6ee)
kind: verification
status: done
---

## Objective
Salt-okunur kod denetimi + staging'de AUDIT- önekli canlı senaryolar. Kod/DB değiştirme yok (staging AUDIT senaryoları hariç); prod'a dokunulmaz. Odak yalnız akışı engelleyen/yarım bırakan/yanlış kayıt üreten gerçek hatalar; güvenlik sertleştirme değil.

## Base
- HEAD 936d6ee (doğrulandı 2026-12-21), manifest 19.0.1.3.397
- Çalışma ağacı: qc dışı kirli dosyalar mevcut (backlog/errors-log); denetim qc dosyalarını değiştirmez.

## Kabul
- Envanter tablosu: aksiyon | koşul | zincir | çalışıyor/sorunlu
- Senaryo sonuçları kayıt no + stok öncesi/sonrası kanıtıyla
- Bulgular KRİTİK/MAJOR/MİNÖR, dosya:satır + senaryo + etki + kod kanıtı; doğrulanamayan işaretli
- Form↔PDF fark listesi, "sorun bulunamadı" başlıklarına 1 cümle kanıt
- Bilinen maddeler yeniden bulgu yazılmaz, yalnız hâlâ öyle oldukları teyit edilir.

## Execution
- Parent: base doğrulama + sentez (§6-§9)
- Worker A (zincir envanteri): explore, ses_d6726a493ffefQHkqMjC9DJgg2, model opencode-go/muse-ember-1.1 — running
- Worker B (derin denetim son düzeltmeler + print statik): odoo-reviewer, ses_d6726a481ffeSFh8Yr038C26xk, model opencode-go/muse-ember-1.1 — round1-2 reads done, candidates open (A3 greedy/relink/guard, A1 split-child preseed); round3 final-verdict instruction issued (narrow remaining reads only)
- Worker C (staging AUDIT senaryoları + PDF render): general, ses_d6726a476ffexDARMpBjpVEttb — script yazdı+koştu, engel: MATIA_ODOO_STAGING_* stale (odoobulut). PARENT TAKEOVER: creds MATIAMOBILITY_ODOO_* (test-matia uid2 OK); script bugları düzeltildi (read/write/method çift-sarma, snap genexp, marshal-Fault success sayımı, scrap_qty alanı, stock.move.name kaldırma, HTTP pdf render). Final koşu run15: 18 PASS; serial run14 PASS (00255); S2 repair->split probe2/3 ile tamamlandı (parent 00270 closed, auto-close kanıtlı). Kanıt: scratch/audit_qc_run15.txt, scratch/audit_ncr_WHTR_NCR_26-00278.html/pdf, scratch/audit_ncr_00259.html/pdf. AUDIT kayıtları staging'de bırakıldı (silinmedi).

## Final bulgular (parent doğruladı)
- MAJOR guard: preliminary-sıfır+pending-yok → return_picking_id=False (7127) + boş-picking guard (7865) done primary damgasız; sonraki rescue tam-miktar picking → çift hareket riski. Kod kanıtlı, canlı repro doğrulanamadı.
- MAJOR relink: pending_pickings[:1] (7125) katkısız pending'e stamp → close kilidi, manager stamp temizlemeden rescue ilerlemez.
- MAJOR split-child preseed: create 2504-2521 yalnız manager+parent-state+context; içerik/havuz kanıtı yok, submitted+segregated doğar (forge; UI wizard toplamları doğruluyor 431-448).
- MINOR: bulk iki-satır azaltmada stale sibling_claim under-return (ncr_line 698-756); ardışık increase yanlış ret; pending greedy lot tahsisi (7102-7118); lot'suz duplicate link (merge koşulu doğrulanamadı); redecide message_post try dışı (5936-5957, yalnız yanıltıcı hata); print Evidence URL-tip attachment kaybı.
- Doğru çıkanlar: forged direct-write havuz kanıtı şart; vendor fallback paritesi; remaining_by_key ana yol + None yolu; rework cancel metni; tüm görünürlük alanları tanımlı; canlı 5 karar/split/tamir/roller/seriler PASS.
- Worker A (zincir envanteri): explore, ses_d6726a493ffefQHkqMjC9DJgg2 — round1 view/JS done; round2 server bodies mostly read; round3 tools-exhausted partial (create/write gates, known(2) confirmed). PARENT TAKEOVER remainder (2026-12-21): A1 closed (rework write:634 transition+button gates; _execute sole caller finish:1127 → confirm text accurate), A3 closed (decide wizard 262-356 sequence), A4 closed (empty units→list w/ picking defaults; qc_check.create:164 requires live picking, draft-only), A5 fields exist, x_next_step split-parent ready_close reachable (1595-1601), wizards pick/evidence/nomaterial/overuse/create/split confirms read, qc_plan approve/edit + qc_check finish/open read, criterion dups confirmed (74 recs, 6 dup names), cancelled gate 7176-7266 read. Residual candidate: redecide message_post outside try (5936-5957) — MINOR at most (txn rollback protects state).
- Base note: HEAD advanced 936d6ee→9c2e409 (docs/qc_repair_* only; parent-verified `git diff 936d6ee..HEAD -- matiamobility_qc` EMPTY) — qc line numbers stable.
