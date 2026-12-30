---
id: pp-23-cache-badge
title: Planlama agacinda onbellek rozeti (cache_used UI)
kind: implementation
status: done
priority: 2
scope: matiamobility_planning (static OWL + tr.po; backend bayragi pp-19'da entegre)
---

## Objective
pp-19'da eklenen `cache_used` bayragini plan ekraninda goster: onbellekten
gelen gorunumde "Cached view" rozeti + Rebuild yonlendirmesi. Sadece gosterge,
davranis degisikligi yok (rozet yokken ekran birebir ayni).

## Acceptance
- Rozet yalniz cache_used=True iken gorunur; normal akis etkilenmez.
- `python scripts/lint_i18n.py --strict` temiz; XML gecerli; bagimsiz review onaysiz entegrasyon yok.
- Sema/manifest degisikligi yok.
- Tarayici dogrulamasi staging'de kullanici tarafindan yapilacak (bu ortamda OWL render yok).

## Execution
- Coordinator inline implementation.
- Branch: fix/pp-23-cache-badge (main@f187358'den).
- Delivery commit: 3e4788a (3 dosya: js+xml+tr.po).
- Checks: `XML_OK`, `lint_i18n --strict` 0 hata/0 uyari (modul).
- Review: code-reviewer session ses_d8afe85acffeXc0hWAzCSUMLxm completed, no blocking issues.
  Dogrulanan: state disiplini (tek yazici applySummary, rebuild temizler),
  OWL sozdizimi + dosya gelenekleri, i18n (2 kayit, tire uyumu),
  falsy/absent guvenligi. Not: tooltip dil degisiminde anlik cevrilmez
  (dosyadaki tum title'larla ayni); staging gorsel kontrol kullanicida.
  Disposition: bulgu yok, duzeltme aynen kabul.
- Integrated: 2026-12-14, kullanici onayi ("ok") ile `git push origin main` f187358..3e4788a.
  Checks at SHA: modul diff bos, `lint_i18n --strict` 0 hata.
  Saf kod + tr.po (manifest bump yok); prod'da modul upgrade gerekmez.
  Staging gorsel kontrol (rozet gorunurlugu) kullanicida.
