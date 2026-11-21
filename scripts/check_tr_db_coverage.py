#!/usr/bin/env python3
# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""DB-duzeyli ceviri kapsama denetimi — matiamobility QC sayfalarinda gorunen metin GERCEKTEN Turkce mi?

Neden var (2026-11-21 dersi): `lint_i18n.py` yalnizca kaynak kod -> `tr.po`
msgid eslesmesini denetler. Ama Odoo ceviriyi KAYIT bazinda uygular
(`#:` occurrence) ve derlenmis ceviriyi DB'de tutar (`ir.ui.view.arch_db->{lang}`,
`ir.model.fields` JSONB). Po %100 iken DB bayat kalabilir:
  1. eksik occurrence: msgid var ama o kayda baglayan `#:` satiri yok
     (yeni wizard alani/aksiyon eklenince olur; lint yakalamaz);
  2. bayat dugum: degisen view metninde Odoo eski DB degerini "ozel ceviri"
     sayip po'yu ezer (keep-existing-wins); normal `-u` ile duzelmez,
     `--i18n-overwrite` gerekir (ayri onayli canli islem).

Kullanim (salt-okunur; DB'ye yazmaz):
    # staging sunucusunda (odoo DB erisimi olan kullaniciyla):
    sudo -u postgres python3 scripts/check_tr_db_coverage.py -d test-matia
    # veya po yolunu vererek:
    python3 scripts/check_tr_db_coverage.py -d test-matia --po /yol/matiamobility_qc/i18n/tr.po

Cikis: FLABEL/FHELP/SEL/ACTMENU/VTERM satirlari + ozet. `PO-OK` = po'da
ceviri VAR ama DB'de YOK (import/bayat sorunu); `PO-MISSING` = po'da da yok
(yeni msgid veya cekirdek-modulun string'i). Cekirdek `mail.thread` /
`mail.activity.mixin` alanlari (message_*, activity_*, create_uid, ...) ile
`res.users` teknik tasiyicilari bilerek po-disidir (cekirdek cevirir); raporda
ayiklanmadi, degerlendirirken eleyin.

Cikis kodu: 0 tum QC kayitlari Turkce (PO-OK gap yok), 1 eksik var.
"""

import argparse
import glob
import os
import re
import subprocess
import sys

UNIT_SEP = chr(31)
REC_SEP = chr(30)


def run_psql(db, sql):
    cmd = (['sudo', '-u', 'postgres', 'psql', '-d', db, '-tA',
            '-F', UNIT_SEP, '-R', REC_SEP, '-v', 'ON_ERROR_STOP=1', '-c', sql]
           if os.geteuid() == 0 else
           ['psql', '-d', db, '-tA',
            '-F', UNIT_SEP, '-R', REC_SEP, '-v', 'ON_ERROR_STOP=1', '-c', sql])
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print('SQLERR: ' + r.stderr.strip().replace('\n', ' | ')[:300])
        return []
    out = r.stdout
    if out.endswith(REC_SEP + '\n'):
        out = out[:-(len(REC_SEP) + 1)]
    elif out.endswith('\n'):
        out = out[:-1]
    if out.endswith(REC_SEP):
        out = out[:-1]
    return out.split(REC_SEP) if out else []


def norm(s):
    return ' '.join((s or '').split())


def load_po(po_path):
    text = open(po_path, encoding='utf-8').read()
    po = {}
    for b in re.split(r'\n\s*\n', text):
        mid, mstr, mode, occs = '', '', None, []
        for ln in b.splitlines():
            s = ln.strip()
            if s.startswith('msgid '):
                mode = 'id'
                mid = ''.join(re.findall(r'"((?:[^"\\]|\\.)*)"', s))
            elif s.startswith('msgstr '):
                mode = 'str'
                mstr = ''.join(re.findall(r'"((?:[^"\\]|\\.)*)"', s))
            elif s.startswith('"') and mode == 'id':
                mid += ''.join(re.findall(r'"((?:[^"\\]|\\.)*)"', s))
            elif s.startswith('"') and mode == 'str':
                mstr += ''.join(re.findall(r'"((?:[^"\\]|\\.)*)"', s))
            elif s.startswith('#:'):
                occs.append(s[2:].strip())
        if mid:
            po.setdefault(norm(mid), []).append({'str': mstr, 'occs': occs})
    return po


def tag_for(po, en):
    e = po.get(norm(en))
    if e and any(v['str'] for v in e):
        return 'PO-OK'
    return 'PO-MISSING'


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('-d', '--db', default='test-matia')
    ap.add_argument('--po', default='')
    ap.add_argument('--module', default='matiamobility_qc')
    args = ap.parse_args()

    po_path = args.po or sorted(glob.glob(
        os.path.join('matiamobility_qc', 'i18n', 'tr.po')) + glob.glob(
        os.path.join('*', 'matiamobility_qc', 'i18n', 'tr.po')))[0]
    po = load_po(po_path)
    print('PO=' + po_path + ' ENTRIES=' + str(len(po)))
    mod = args.module
    gaps_actionable = 0

    # ---- 1. field labels/help ----
    rows = run_psql(args.db,
        "SELECT m.model || chr(31) || f.name || chr(31) || coalesce(f.field_description->>'en_US','')"
        " || chr(31) || coalesce(f.field_description->>'tr_TR','')"
        " || chr(31) || coalesce(f.help->>'en_US','') || chr(31) || coalesce(f.help->>'tr_TR','')"
        " FROM ir_model_fields f JOIN ir_model m ON m.id=f.model_id"
        " JOIN ir_model_data d ON d.model='ir.model.fields' AND d.res_id=f.id AND d.module='%s'" % mod)
    fl = fh = 0
    for r in rows:
        p = r.split(chr(31))
        if len(p) != 6:
            continue
        model, fname, en_l, tr_l, en_h, tr_h = p
        if en_l and not tr_l:
            t = tag_for(po, en_l)
            print('FLABEL|%s.%s|%s|%s' % (model, fname, t, en_l[:110]))
            fl += 1
            gaps_actionable += (t == 'PO-OK')
        if en_h and not tr_h:
            t = tag_for(po, en_h)
            print('FHELP|%s.%s|%s|%s' % (model, fname, t, en_h[:110]))
            fh += 1
            gaps_actionable += (t == 'PO-OK')
    print('FIELDGAPS label=%d help=%d rows=%d' % (fl, fh, len(rows)))

    # ---- 2. selection labels ----
    srows = run_psql(args.db,
        "SELECT m.model || chr(31) || f.name || chr(31) || coalesce(s.value,'')"
        " || chr(31) || coalesce(s.name->>'en_US','') || chr(31) || coalesce(s.name->>'tr_TR','')"
        " FROM ir_model_fields_selection s JOIN ir_model_fields f ON f.id=s.field_id"
        " JOIN ir_model m ON m.id=f.model_id"
        " JOIN ir_model_data d ON d.model='ir.model.fields' AND d.res_id=f.id AND d.module='%s'" % mod)
    sg = 0
    for r in srows:
        p = r.split(chr(31))
        if len(p) != 5:
            continue
        model, fname, val, en_l, tr_l = p
        if en_l and not tr_l:
            t = tag_for(po, en_l)
            print('SEL|%s.%s=%s|%s|%s' % (model, fname, val, t, en_l[:90]))
            sg += 1
            gaps_actionable += (t == 'PO-OK')
    print('SELGAPS=%d selrows=%d' % (sg, len(srows)))

    # ---- 3. actions + menus (ir_act_window table name in Odoo 19) ----
    am = 0
    for tbl, imodel, kind in (('ir_act_window', 'ir.actions.act_window', 'act'),
                              ('ir_ui_menu', 'ir.ui.menu', 'menu')):
        arows = run_psql(args.db,
            "SELECT '%s' || chr(31) || coalesce(a.name->>'en_US','') || chr(31) || coalesce(a.name->>'tr_TR','')"
            " FROM %s a JOIN ir_model_data d ON d.model='%s' AND d.res_id=a.id AND d.module='%s'"
            % (kind, tbl, imodel, mod))
        for r in arows:
            p = r.split(chr(31))
            if len(p) != 3:
                continue
            _, en_l, tr_l = p
            if en_l and not tr_l and re.search(r'[A-Za-z]{3,}', en_l):
                t = tag_for(po, en_l)
                print('ACTMENU|%s|%s|%s' % (kind, t, en_l[:90]))
                am += 1
                gaps_actionable += (t == 'PO-OK')
    print('AMGAPS=%d' % am)

    # ---- 4. view terms: po msgstr must occur in view tr arch ----
    vrows = run_psql(args.db,
        "SELECT d.module || '.' || d.name || chr(31) || coalesce(v.arch_db->>'tr_TR','<NOTR>')"
        " || chr(31) || coalesce(v.arch_db->>'en_US','<NOEN>')"
        " FROM ir_ui_view v JOIN ir_model_data d ON d.model='ir.ui.view'"
        " AND d.res_id=v.id AND d.module='%s'" % mod)
    archs = {}
    enarchs = {}
    for r in vrows:
        p = r.split(chr(31), 2)
        if len(p) == 3:
            archs[p[0]] = p[1]
            enarchs[p[0]] = p[2]
    byview = {}
    for k, v in po.items():
        for blk in v:
            for o in blk['occs']:
                m = re.match(r'model_terms:ir\.ui\.view,arch_db:([\w.]+)', o)
                if m:
                    byview.setdefault(m.group(1), []).append((k, blk['str']))
    tot = 0
    for xmlid in sorted(byview):
        tr = archs.get(xmlid)
        if tr is None:
            print('VIEWMISS|%s|no-db-record' % xmlid)
            continue
        if tr == '<NOTR>':
            print('VIEWMISS|%s|no-tr-arch' % xmlid)
            gaps_actionable += 1
            tot += 1
            continue
        en = enarchs.get(xmlid, '')
        en_noterms = re.sub(r'<!--.*?-->', '', en, flags=re.S)
        for k, mstr in byview[xmlid]:
            if not mstr:
                continue
            if k not in en_noterms and k.replace('&', '&amp;') not in en_noterms:
                print('ORPHAN|%s|%s' % (xmlid, k[:110]))
                continue
            if (mstr not in tr and mstr.replace('&', '&amp;') not in tr
                    and mstr.replace("'", '&#39;') not in tr):
                print('VTERM|%s|%s' % (xmlid, k[:130]))
                gaps_actionable += 1
                tot += 1
    print('VTERMTOTAL=%d' % tot)
    print('ACTIONABLE-PO-OK-GAPS=%d' % gaps_actionable)
    print('DONE')
    return 0 if gaps_actionable == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
