---
id: qc-ncr-rework-bom-rows
title: Tuketim BOM-satiri bazli + cikan parca karari + tamirde yeni lot
kind: implementation
status: done
---

## Objective
Tamir tuketim girisi BOM-satiri bazli olsun: her bilesen satirinda Degisen Miktar + tuketilen lot + cikan parca karari (hurda/NCR) + cikan lot; tamir bitiminde lotlu mamul yeni tur-harfli lot alir, serili mamul aynen kalir.

## Acceptance (kullanici kilitli 19.11 + ornek)
- Tuketim listesi BOM bilesenlerinden kurulur: satir = bilesen (+ varyant) + Degisen Miktar (stoktan harcanacak adet, kullanici yazar) + tuketilen lot (bos-stoktan secim) + cikan parca karari (hurda / NCR, satir-bazli secim) + cikan lot.
- Ornek akis: a/241500 cikti -> NCR (cikan lotlu takip NCR'si); yeni a/260300 stoktan tuketildi (tuketim hareketi bu lotla).
- Tamir bitiminde (job finish) mamul lot kurali: serili mamulun serisi AYNEN kalir; lotlu mamul YENI lot alir (`<eskilot><turharfi>`: ilk tamir A, ikinci B...; or. 251200 -> 251200A). Yeni lot `stock.lot` olarak acilir, tamir adedi NCR konumunda eski lottan yeni lota tasinir (stok hareketi, izli); chatter'da eski->yeni izi.
- Mevcut guard'lar (BOM-uyelgi, UoM, lot-sarti, stok, faz kilitleri) satir-bazli aynen + RPC bypass kapali. rework_type otomati aynen.
- Cift-dil EN + tr.po TR. Kapilar: fields_get/canli kaynak (lot create, move, round-harf) + lint strict 0/0 + py_compile + XML parse; review BLOKLAYICI YOK; push/staging -u otomatik modda.
- Commit SADECE bu isin dosyalari. Version 19.0.1.3.139 (1.3.138 execdoc running; manifest/tr.po hunk-disiplini).

## Execution
- base: (baslarken guncel main)
- worker: general, sessionID ses_e0f549bccffeSjCgI0uv9PaY4E (completed; commit ea8cfce, 6 dosya 735+/88-, version 1.3.139)
- worker kapilari: lint 0/0 (8 modul), py_compile + XML 24/24, matris 31/31, fields_get'li
- NOTLAR (worker): stored alanlar VAR (bom_line_id/repaired_lot_id/lot_move_id) -> push->Update->Upgrade pes pese + manuel -u SART; ayni-konum move onayi staging finish testinde teyit edilecek; eski bom-satirsiz satirlar net mesajla durur
- reviewer: code-reviewer (3. tur TEMIZ 19.11: kombine-write, finish-assert, lot-kapisi)
- 19.11 STAGING GECER (1.3.141, otomatik mod): push eb2ea26..5a815bc (remote = 5a815bc); -u exit 0; kolonlar mevcut; servis active
- LOT-FINISH MATRISI GECER (rollback'li, iz YOK): 224500+stok -> finish done + 224500A + move done; stok-yokken ve bom-satirsizken somut bloklar calisti
- KALAN: browser TR/EN + prod Upgrade (onay bekler)
- GECIKMIS RAPOR (eski oturum ses_e0f42a0b, ea8cfce kapsamli, 9cd8a2a oncesi): 3 YENI bulgu — (1) ayni RPC write'ta job_id+bom_line_id birlikte degisirse efektif-cift denetlenmiyor; (2) _check_complete finish'te BOM-uyeligi re-validate etmiyor; (3) lotlu job'da lot_id bosken forged-write done rotasyonsuz geciyor. DURUM: 9cd8a2a'ya karsi teyit BEKLIYOR (2. tur review kapsiyor olabilir; TEMIZ gelirse odakli takip gonderilecek)
