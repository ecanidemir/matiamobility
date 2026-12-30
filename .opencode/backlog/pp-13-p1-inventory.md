---
id: pp-13-p1-inventory
title: P1 paket 2 — envanter dogruluk duzeltmeleri (D1)
kind: implementation
status: done
priority: 1
scope: matiamobility_inventory (guards, reservation, UoM/ortalama, company scope)
---

## Objective
pp-09/pp-11 D1 bulgularindan davranis duzeltmeleri (security D1-1 pp-12'de yapildi):
(a) PDF kapisi mimetype disi dosyalari engelliyor -> yalniz PDF'e daralt;
(b) unreserve paylasimli hareketin tumunu cozuyor -> tam-eslesen harekete daralt;
(c) `button_validate()` sonucu gozardi -> action donerse satirlar done isaretlenmez;
(d) negatif-stok ust/alt lokasyon cift-sayimi -> hiyerarsik toplama;
(e) lot-usable sisirmesi (lotsuz stok) -> kanit yoksa yalniz lot;
(f) quant aramalarinda company filtresi yok -> hareketin sirketi disindakiler atilir;
(g) polish: kullanilmayan import, N+1 batch, (stock_lot yorumu degisiklik yok).

## Acceptance
- Her madde tetikte dogru davranir, normal akis etkilenmez (fail-closed korunur).
- `python -m py_compile` + `python scripts/lint_i18n.py --strict` temiz; bagimsiz review onaysiz entegrasyon yok.
- Sema/manifest degisikligi yok.

## Execution
- Coordinator inline implementation.
- Branch: fix/pp-13-p1-inventory (main@f84c3a0'dan).
- Delivery commit: 20c1b08 (6 py + tr.po).
  (a) pdf gate mimetype; (b) unreserve exact-tuple + mesaj; (c) validate sonucu;
  (d) hiyerarsik toplama; (e) lot-only usable; (f) company filtresi;
  (g) import + batch. tr.po guncellendi (3 yeni kayit).
- Checks: `py_compile` OK, `lint_i18n --strict` 0 hata/0 uyari.
- Review: code-reviewer session ses_d8b649884ffeXCQJXW2XbhKfri — 1 blocking
  (falsy-mimetype bypass), diger maddeler temiz. Follow-up d974db3 ile kapatildi
  (reviewer'in verdigi cozum aynen uygulandi; davranis degisikligi yok, yorum yok).
- Checks: `py_compile` OK, `lint_i18n --strict` 0 hata/0 uyari (tum commitlerde).
- Integrated: 2026-12-14, kullanici onayi ("ok") ile `git push origin main` f84c3a0..d974db3.
  Checks at SHA: modul diff bos, `py_compile` OK, `lint_i18n --strict` 0 hata.
  Saf kod + tr.po (manifest bump yok); prod'da modul upgrade gerekmez.
  Not: D1-1 stock_quant guard pp-12'de entegre edilmisti (f84c3a0 icinde).
