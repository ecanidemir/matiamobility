# matiamobility — Odoo 19 CE (temiz proje)

[![odoo19-tests](https://github.com/ecanidemir/matiamobility/actions/workflows/odoo19-tests.yml/badge.svg?branch=main)](https://github.com/ecanidemir/matiamobility/actions/workflows/odoo19-tests.yml)

> Kaynak proje (Odoo 15 arşiv + export): `C:\work\20-projects\odoo\matia`
> Göç planı: `../matia/plans/odoo19_migration.md`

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
