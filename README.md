# matiamobility — Odoo 19 CE (temiz proje)

[![odoo19-tests](https://github.com/ecanidemir/matiamobility/actions/workflows/odoo19-tests.yml/badge.svg?branch=main)](https://github.com/ecanidemir/matiamobility/actions/workflows/odoo19-tests.yml)

> Kaynak proje (Odoo 15 arşiv + export): `C:\work\20-projects\odoo\matia`
> Göç planı: `../matia/plans/odoo19_migration.md`

## Kalite kapıları (otomatik)

| Kapı | Nerede | Ne yapar |
| --- | --- | --- |
| i18n | pre-commit + CI | `scripts/lint_i18n.py --strict`: kaynak İngilizce, `i18n/tr.po` Türkçe tam |
| Manifest bump | pre-commit | `scripts/check_manifest_bump.py`: `matiamobility_<mod>/` altında kod/asset (tests/ dahil) staged değişip index'teki `__manifest__.py` version HEAD ile aynı kalırsa commit durur (`SKIP_MANIFEST_BUMP=1` acil kaçış) |
| Convention testi | CI | `matiamobility_base/tests/test_conventions.py`: `<tree>`, `attrs=`, `states=`, gerçek `_sql_constraints`, `tr.po` varlığı |
| Testler | CI | Odoo 19 + PostgreSQL 16, `--test-tags /matiamobility_base,/matiamobility_qc,/matiamobility_manufacturing`; `planning` ayrı job |

CI: `.github/workflows/odoo19-tests.yml` — `push` (`main`, `qc-*`), PR ve manuel tetikleme.

## Server (CloudPepper, 2026-11-04)
- IP: 199.247.4.124 (fra), Debian 13, sistem Python 3.13.5
- Site: `matia.cloudpepper.site` (CloudPepper site adı; proje klasörü `matiamobility`)
- SSH: `ssh -i .ssh\id_ed25519 root@199.247.4.124` (repo kökünden; key ACL kilitli, `.env`'de `SSH_*` ile aynı)
- Source: `/var/odoo/matia.cloudpepper.site/src`
- Logs: `/var/odoo/matia.cloudpepper.site/logs`
- Config: `/var/odoo/matia.cloudpepper.site/odoo.conf`
- Venv: `/var/odoo/matia.cloudpepper.site/venv/bin/python3`
- Odoo 19.0, servis `active` (2026-11-04 teyitli)
- Shell: `cd /var/odoo/matia.cloudpepper.site && sudo -u odoo venv/bin/python3 src/odoo-bin shell -c odoo.conf`

## Düzen (argerobotik modeli)

- `matiamobility_base/` — ortak teknik altyapı (ileride).
- `matiamobility_archive/` — salt-okunur 15 arşivi (ileride, F4/F5).
- `scripts/migrate_from_15/` — 15'ten okuyup 19'a yazan import scriptleri.
- `.ssh/` — CloudPepper SSH anahtarı (`id_ed25519`).
