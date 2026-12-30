---
id: pylint-env-translation
title: pylint-odoo prefer-env-translation (819 uyari) - kademeli gecis
kind: research
status: done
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

## Sonuc (2026-12-14, orchestrator) - DONE
- Baseline yeniden olculdu: 970 uyari/68 dosya (biletteki 819 bayat). Modul bazli commit'ler: base 38002af, inventory a9584b0, purchase b7e9768, qc febf8cc, manufacturing d89edba, planning 1f5aced + CI/config 0562ece (main'e push edildi).
- Donusum konum-tam: 970 cagri `self.env._()`; kapsam analizi (AST) sonrasi `self` bagli olmayan yerler duzeltildi: 25 `env._`/`env_sudo._`, 2 `company.env._`, 42 satir `_()` + `# pylint: disable-next=prefer-env-translation` (sinif govdesi `models.Constraint`, env parametresiz controller yardimcilari, staticmethod'lar - biletin "field/name baglamlari `_()` kalir" ilkesi).
- Kapilar: pylint-odoo 10.0.12 tum `matiamobility_*` -> 0 W8161; AST kapsam kontrolu 0 kapsam disi; py_compile 175 dosya OK; `lint_i18n --strict` 0/0.
- Review: code-reviewer oturumu `ses_d8e621d87ffebGxTlJE7y17Vsj`. Tur 1 BLOKLAYICI: donusum kapsam-farkinda degildi (sinif govdesi/modul fonksiyonu/staticmethod'da `self.env._` -> NameError) -> kapsam duzeltmesi. Tur 2: bloklayici yok.
- Staging (test-matia, 0562ece deploy): registry yukleme `odoo-bin --stop-after-init` EXIT=0, ERROR/NameError yok. Hedefli test dumani: planning TestRateLabels, purchase TestResOversupplyMulti, qc TestNcrProductPdf YESIL.
  - Bilinen ortam hatalari (kod disi): manufacturing test_07/test_12 -> staging'de `mrp_operation` `reservation_method=manual` (otomatik rezerv yok); qc TestReworkCrossCompanyBom setUpClass -> `res_partner.group_rfq` zorunlu ozel kolonu.
- CI: `pylint-odoo` adimi bloklayici (`set -o pipefail`, `|| true` kaldirildi). `.github/**` izni kullanici onayiyla `opencode.json`'a eklendi.
