---
id: pylint-env-translation
title: pylint-odoo prefer-env-translation (819 uyari) - kademeli gecis
kind: research
status: queued
---

## Objective

`pylint-odoo` 10.0.12, model metotlari icinde `_("...")` yerine `self.env._("...")`
kullanimini oneriyor (Odoo 18+ API). Mevcut borc: **819 uyari**.

Toplu donusum YAPILMADI cunku:

- 819 satirlik mekanik diff, review edilemez.
- `self` olmayan baglamlar (field tanimlari, `_description`, lambda default'lari)
  `self.env._` kullanamaz; koru korune degistirmek kirar.
- `scripts/lint_i18n.py` her iki formu da destekliyor; davranis farki yok.

## Yaklasim

- Modul modul, kucuk PR'lar (base -> inventory -> purchase -> qc -> manufacturing -> planning).
- Yalniz `self` erisimi olan metotlar; field/name baglamlari `_()` kalir.
- Her PR sonrasi `lint_i18n --strict` 0/0 ve mevcut testler yesil.
- Uyari sayisi 0'a inince CI'daki `pylint` adimi `|| true` kaldirilarak bloklayici yapilir.

## Accept

- `prefer-env-translation` uyari sayisi 0.
- `lint_i18n --strict` 0 hata / 0 uyari.
- CI pylint adimi bloklayici.
