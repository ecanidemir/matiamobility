# -*- coding: utf-8 -*-
"""Migrate partner tax offices from matiamobility_base to the Nilvera field.

Source: res.partner.x_vergi_dairesi_id -> l10n.tr.tax.office (code as
zero-padded GIB code, e.g. "034288").
Target: res.partner.l10n_tr_tax_office_id ->
l10n_tr_nilvera_einvoice_extended.tax.office (code as int, e.g. 34288).

Mapping is by numeric code (int("034288") == 34288). A few non-Istanbul
offices have different codes in the extended registry; those are mapped
by base code to the extended record verified by name (see FALLBACK).

Only partners whose target field is empty are touched. Dry-run by
default; pass --apply to write. Credentials come from process env
(MATIAMOBILITY_ODOO_USERNAME / MATIAMOBILITY_ODOO_PASSWORD) and are
never printed.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
from smoke_lib import Smoke  # noqa: E402

TARGETS = {
    'prod': ('https://matia.cloudpepper.site', 'matia.cloudpepper.site'),
    'staging': ('https://test-matia.cloudpepper.site', 'test-matia'),
}

# base int code -> extended tax.office CODE, verified by office name.
# (Extended registry drops the province prefix outside Istanbul:
#  base 006253 Kavaklidere V.D. -> ext code 253, base 001103 Feke -> 103,
#  base 006260 Ulus V.D. -> 260, base 001252 Yuregir -> 252.
#  Resolved by code, never by database id, so the script stays valid
#  on any database where registry ids may differ.)
FALLBACK = {
    6253: 253,
    1103: 103,
    6260: 260,
    1252: 252,
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--target', choices=sorted(TARGETS), default='staging')
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()

    user = os.environ.get('MATIAMOBILITY_ODOO_USERNAME', '')
    pwd = os.environ.get('MATIAMOBILITY_ODOO_PASSWORD', '')
    if not user or not pwd:
        print('FAIL env eksik (MATIAMOBILITY_ODOO_USERNAME/PASSWORD)')
        return 2
    url, db = TARGETS[args.target]
    s = Smoke(url, db, user, pwd)
    print('AUTH:', s.auth(), '| target:', args.target, '| mode:', 'APPLY' if args.apply else 'DRY-RUN')

    partners = s.call('res.partner', 'search_read',
                      [[['x_vergi_dairesi_id', '!=', False],
                        ['l10n_tr_tax_office_id', '=', False]]],
                      {'fields': ['name', 'vat', 'x_vergi_dairesi_id']})
    print('x-only partners:', len(partners))

    base_ids = sorted({p['x_vergi_dairesi_id'][0] for p in partners if p.get('x_vergi_dairesi_id')})
    code_by_id = {}
    if base_ids:
        for rec in s.call('l10n.tr.tax.office', 'search_read',
                          [[['id', 'in', base_ids]]],
                          {'fields': ['code', 'name']}):
            code_by_id[rec['id']] = rec
    int_codes = sorted({int(str(r['code'])) for r in code_by_id.values() if str(r['code']).isdigit()})

    ext_by_code = {}
    search_codes = sorted(set(int_codes) | set(FALLBACK.values()))
    if search_codes:
        for rec in s.call('l10n_tr_nilvera_einvoice_extended.tax.office', 'search_read',
                          [[['code', 'in', search_codes]]],
                          {'fields': ['code', 'name']}):
            ext_by_code[int(rec['code'])] = rec

    matched, unmatched, applied = 0, [], 0
    for p in partners:
        base_ref = p.get('x_vergi_dairesi_id') or [None, '']
        base = code_by_id.get(base_ref[0]) or {}
        try:
            code_int = int(str(base.get('code', '')))
        except ValueError:
            code_int = None
        ext = ext_by_code.get(code_int) if code_int is not None else None
        if not ext and code_int in FALLBACK:
            ext = ext_by_code.get(FALLBACK[code_int])
        ext_id = ext['id'] if ext else None
        if ext_id:
            matched += 1
            print('MATCH  %s (vat=%s) base %s/%s -> ext id=%s (%s code=%s)' % (
                p['name'][:45], p.get('vat') or '-', base.get('code'), base_ref[1],
                ext_id, ext.get('name'), ext.get('code')))
            if args.apply:
                s.call('res.partner', 'write', [[p['id']], {'l10n_tr_tax_office_id': ext_id}])
                applied += 1
        else:
            unmatched.append(p['name'])
            print('UNMATCHED %s (vat=%s) base %s/%s' % (
                p['name'][:45], p.get('vat') or '-', base.get('code'), base_ref[1]))

    print('SUMMARY matched=%d unmatched=%d applied=%d' % (matched, len(unmatched), applied))
    if args.apply and applied:
        after = s.call('res.partner', 'search_read',
                       [[['l10n_tr_tax_office_id', '!=', False]]],
                       {'fields': ['id']})
        print('VERIFY core-filled partners now:', len(after))
    return 0


if __name__ == '__main__':
    sys.exit(main())
