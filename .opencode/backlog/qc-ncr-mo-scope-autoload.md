---
id: qc-ncr-mo-scope-autoload
title: MO NCR wizard state-bazli otomatik kapsam + lot prefill + buton kaldirma
kind: implementation
status: done
---

## Objective
MO'dan NCR acarken kapsam MO durumundan otomatik gelsin; mo_scope alani ve Yukle butonlari kalksin; lot/seri bilgisi hareket satirlarindan dogrudan dolsun ve kilitli olsun; iptal MO'da NCR butonu gizlensin.

## Acceptance
- draft/confirmed MO'da sihirbaz bilesenleri (move_raw_ids) yukler; to_close/done'da mamulu (move_finished_ids); progress'te yalniz henuz tuketilmemis/stokta kalan bilesen satirlari.
- `mo_scope` alani + `action_load_finished` / `action_load_components` + ilgili butonlar ve tr.po karsiliklari kalkar.
- Lot/seri varsa move_line'lardan (urun, lot, birim) kirilimli satir olarak dogrudan gelir; lot hucreleri readonly/kilitli (bosken dropdown calisir).
- cancel MO'da Open NCR butonu gorunmez (view invisible).
- Kapilar: fields_get/canli kaynak teyidi + lint strict 0/0 + py_compile + XML parse; review BLOKLAYICI YOK; push/staging -u ayri onayli.
- Stok/15 yazisi YOK; commit SADECE bu isin dosyalari.

## Execution
- base: b386a1b (matiamobility_qc 19.0.1.3.121)
- worker: general, sessionID ses_e11656325ffex83LJTSIAQHujK (completed 18.11)
- commit: 94c3074 (push YOK), dal qc-ncr-mo-scope-autoload
- worktree: C:/work/20-projects/odoo/wt-qc-ncr-mo-scope (active, `git status` temiz)
- kapilar (worker kanitli): lint strict 0/0 (modul + full-repo 8 modul), py_compile OK, XML OK, stale 0
- acik: saf-Python simulasyon 19/19 (runtime yok); staging -u + manuel matris parent'ta
- reviewer: code-reviewer, sessionID ses_e112e3245ffeB34erdQpJ3dhEy (completed 18.11)
- HUKUM: BLOKLAYICI YOK (statik). 1 MAJOR runtime-dogrulama sart (asagida) + 3 POLISH (ertelenebilir).
- parent teyitleri: HEAD 94c3074 OK; lint strict 0/0 (8 modul) OK; py_compile OK; XML parse OK; diff +126/-93 OK; stale 0 OK
- MAJOR-1 (progress kismi-tuketim miktar tavani): progress kolu done/cancel-disi filtreler ama full_qty her zaman tam-talep; kismi tuketimde (20/40) kalan-hesabi YOK, tek tavan depo toplami. Staging'de kismi-progress MO ile kanitlanmadan PROD'A TASINMAZ. Olası duzeltme: hamle kalani (demand-done) ile full_qty/Fill All sinirlama (staging kanitlarsa ayri is).
- POLISH-1 (lot swap): RPC ile baska gecerli lota cevirme guard'dan gecer (yalniz silme bloklu); help vaadiyle uyumsuz ama guvenlik degismezi korunur. Erteleme onerisi: help yumusatma veya server guard (ayri is).
- POLISH-2 (cancel confirm RPC bypass): action_confirm MO state'i tekrar kontrol etmez; dusuk risk. Erteleme onerisi: confirm basi cancel kontrolu (ayni msgid, tr.po degismez).
- POLISH-3 (yetersiz-stok mesaji cozum cumlesi yok): kaynak degistirme onerisi eklenebilir.
- next: push + staging -u + manuel matris (6 state x lot/kilit x cancel, TR/EN) — KULLANICI ONAYI BEKLENIYOR
- 18.11 STAGING GECER (onayli): push b386a1b..94c3074 done (remote main = 94c3074); disk 1.3.122; ilk -u SerializationFailure (concurrent, transient) -> retry exit 0; 2 ERROR-hit benign @class WARNING (onceki); DB 19.0.1.3.122 installed; servis active
- runtime prob (staging shell, salt-okunur): N_PROGRESS=2 (137-001 5adet, 137-002 40adet; ikisi de qty_produced=0 -> tuketim yok, tam-talep teklifi DOGRU); kismi-tuketimli (qty_produced>0) progress MO staging'de YOK -> MAJOR-1 vakasi gozlenemedi; tavan depo-guardi calisiyor. HUKUM: MAJOR-1 su an blok degil (gozlenebilir vaka yok); kismi-MO cikarsa matris tekrarlanacak, gerekirse kalan-tavan ayri is
- SIRADAKI (kullanicida): staging UI matris (draft/confirmed=bilesen, to_close/done=mamul, cancel=buton gizli, lot kilit, TR/EN) + prod Upgrade ayri onayli
