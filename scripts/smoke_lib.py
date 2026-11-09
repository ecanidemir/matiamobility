# -*- coding: utf-8 -*-
"""smoke_lib.py — ortak staging smoke iskeleti (stdlib only, salt-okunur + opsiyonel cleanup'li write).

Kullanim:
    from smoke_lib import Smoke
    s = Smoke.from_env()                       # SMOKE_URL/DB/USER/PWD (veya MATIA_ODOO_STAGING_*)
    s.check('module', lambda: s.mod_state('matiamobility_planning'))
    s.check('actions', lambda: s.client_action_tags('matiamobility_planning.', 3))
    sys.exit(s.summary())

Kurallar:
- Secret: yalnizca process env'den okunur, ASLA yazdirilmaz/loglanmaz.
- Cikti: `PASS <ad>: <detay>` / `FAIL <ad>: <Exc>: <mesaj>` + final ozeti.
- Write yapan check'ler created kayitlari finally ile temizler.
"""
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import urllib.error
import xmlrpc.client

TIMEOUT = 180
# Import yan etkisi: process-global socket default'unu degistirir.
# xmlrpc ServerProxy acik timeout almaz, bu globale bel baglar (bilincli).
socket.setdefaulttimeout(TIMEOUT)

_CRED_URL = re.compile(r"://[^@/\s]+@")


def _redact(text):
    """Hata mesajindaki kimlikli URL'leri maskeler (user:pass@host -> ***@host)."""
    return _CRED_URL.sub("://***@", text)


class Smoke:
    """Tek oturumluk smoke calistirici. `results` True/False listesi tasir."""

    def __init__(self, base, db, user, pwd):
        self.base = base.rstrip('/')
        self.db = db
        self.user = user
        self.pwd = pwd
        self.results = []
        self.common = xmlrpc.client.ServerProxy(
            '{}/xmlrpc/2/common'.format(self.base), allow_none=False)
        self.models = xmlrpc.client.ServerProxy(
            '{}/xmlrpc/2/object'.format(self.base), allow_none=False)
        self.uid = None
        self.cookie = None
        self._fg_cache = {}

    @classmethod
    def from_env(cls, url_names=('SMOKE_URL', 'MATIA_ODOO_STAGING_URL'),
                 prefix='SMOKE', staging_prefix='MATIA_ODOO_STAGING'):
        """Env'den kur. Eksikse FAIL + exit(2). Degerler dondurulmez, yazdirilmaz."""
        url = ''
        for n in url_names:
            if os.environ.get(n):
                url = os.environ.get(n)
                break
        db = os.environ.get(prefix + '_DB', os.environ.get(staging_prefix + '_DB', ''))
        user = os.environ.get(prefix + '_USER', os.environ.get(staging_prefix + '_USERNAME', ''))
        pwd = os.environ.get(prefix + '_PWD', os.environ.get(staging_prefix + '_PASSWORD', ''))
        if not url or not db or not user or not pwd:
            print('FAIL env: url/db/user/pwd eksik')
            sys.exit(2)
        return cls(url, db, user, pwd)

    # ---- baglanti ----

    def call(self, *a, **k):
        """models.execute_kw kisayolu."""
        return self.models.execute_kw(self.db, self.uid, self.pwd, *a, **k)

    def auth(self):
        """XML-RPC authenticate. Basarida uid dondurur, degilse RuntimeError."""
        self.uid = self.common.authenticate(self.db, self.user, self.pwd, {})
        if not self.uid:
            raise RuntimeError('auth rejected')
        return 'uid=%s db=%s' % (self.uid, self.db)

    def version(self):
        try:
            return self.common.version().get('server_version', '?')
        except Exception:
            raise RuntimeError('version unreachable')

    def http_login(self):
        """Web session login; cookie'yi saklar (coklu Set-Cookie'de session_id'yi secer)."""
        payload = json.dumps({'jsonrpc': '2.0', 'method': 'call',
                              'params': {'db': self.db, 'login': self.user,
                                         'password': self.pwd},
                              'id': 1}).encode('utf-8')
        req = urllib.request.Request(self.base + '/web/session/authenticate',
                                     data=payload,
                                     headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read().decode('utf-8'))
            try:
                raw_cookies = resp.headers.get_all('Set-Cookie') or []
            except AttributeError:
                raw_cookies = [resp.headers.get('Set-Cookie', '')]
            cookie = ''
            for rc in raw_cookies:
                if 'session_id=' in rc:
                    cookie = rc.split(';')[0]
                    break
            if not cookie and raw_cookies:
                cookie = raw_cookies[0].split(';')[0]
        if not body.get('result', {}).get('uid'):
            raise RuntimeError('web login failed')
        self.cookie = cookie
        return 'session ok'

    # ---- check iskeleti ----

    def check(self, name, fn):
        try:
            detail = fn()
            print('PASS %s: %s' % (name, detail))
            self.results.append(True)
        except Exception as exc:
            print('FAIL %s: %s: %s' % (name, type(exc).__name__, _redact(str(exc))[:250]))
            self.results.append(False)

    def summary(self):
        ok = self.results.count(True)
        print('---- %d/%d PASS ----' % (ok, len(self.results)))
        return 1 if self.results.count(False) else 0

    # ---- hazir iddialar (sekil degil, icerik) ----

    def mod_state(self, module, must_be='installed'):
        ids = self.call('ir.module.module', 'search',
                        [[['name', '=', module]]], {'limit': 1})
        if not ids:
            raise RuntimeError('module record missing (Apps List?)')
        st = self.call('ir.module.module', 'read',
                       [[ids[0]], ['state', 'installed_version']])[0]
        if st['state'] != must_be:
            raise RuntimeError('state=%s' % st['state'])
        return 'installed %s' % st.get('installed_version')

    def _model_fields(self, model):
        """Model fields_get memoize (oturumda model basina tek RPC)."""
        if model not in self._fg_cache:
            try:
                self._fg_cache[model] = self.call(
                    model, 'fields_get', [], {'attributes': ['type']})
            except Exception:
                raise RuntimeError('model missing')
        return self._fg_cache[model]

    def model_fields(self, model):
        return '%d fields' % len(self._model_fields(model))

    def client_action_tags(self, tag_prefix, expected_count):
        ids = self.call('ir.actions.client', 'search', [[['tag', 'like', tag_prefix]]])
        recs = self.call('ir.actions.client', 'read', [ids, ['tag']]) if ids else []
        tags = sorted(r['tag'] for r in recs)
        if len(tags) != expected_count:
            raise RuntimeError('expected %d, got %s' % (expected_count, tags))
        return ','.join(t.split('.')[-1] for t in tags)

    def menus_present(self, names):
        ids = self.call('ir.ui.menu', 'search', [[['name', 'in', list(names)]]])
        if len(ids) < len(names):
            raise RuntimeError('only %d/%d menus' % (len(ids), len(names)))
        return '%d menus' % len(ids)

    def sequence_present(self, code):
        n = self.call('ir.sequence', 'search_count', [[['code', '=', code]]])
        if n < 1:
            raise RuntimeError('sequence missing')
        return 'sequence present'

    def field_absent(self, model, field):
        """Kaldirilmis-alan iddiasi: alan VARSA fail (ezber kalmis demektir)."""
        f = self._model_fields(model)
        if field in f:
            raise RuntimeError('%s unexpectedly present on %s' % (field, model))
        return '%s absent ok' % field

    def field_present(self, model, field):
        f = self._model_fields(model)
        if field not in f:
            raise RuntimeError('%s MISSING on %s' % (field, model))
        return '%s present ok' % field

    # ---- HTTP export / sayfa ----

    def _http_headers(self):
        if not self.cookie:
            raise RuntimeError('no http session (http_login first)')
        return {'Cookie': self.cookie}

    def post_xlsx(self, path, payload):
        data = urllib.parse.urlencode({'data': json.dumps(payload)}).encode('utf-8')
        req = urllib.request.Request(self.base + path, data=data, headers=dict(
            self._http_headers(), **{'Content-Type': 'application/x-www-form-urlencoded'}))
        with urllib.request.urlopen(req, timeout=120) as resp:
            blob = resp.read()
            ctype = resp.headers.get('Content-Type', '')
        if blob[:2] != b'PK':
            raise RuntimeError('not xlsx magic ctype=%s len=%d' % (ctype, len(blob)))
        return '%d bytes %s' % (len(blob), ctype.split(';')[0])

    def get_xlsx(self, path):
        req = urllib.request.Request(self.base + path, headers=self._http_headers())
        with urllib.request.urlopen(req, timeout=120) as resp:
            blob = resp.read()
        if blob[:2] != b'PK':
            raise RuntimeError('not xlsx magic len=%d head=%r' % (len(blob), blob[:60]))
        return '%d bytes' % len(blob)

    def get_html(self, path):
        req = urllib.request.Request(self.base + path, headers=self._http_headers())
        with urllib.request.urlopen(req, timeout=120) as resp:
            blob = resp.read()
        if b'<table' not in blob and b'<html' not in blob.lower():
            raise RuntimeError('no html table len=%d' % len(blob))
        return '%d bytes html' % len(blob)

    def expect400(self, path, payload):
        data = urllib.parse.urlencode({'data': json.dumps(payload)}).encode('utf-8')
        req = urllib.request.Request(self.base + path, data=data, headers=dict(
            self._http_headers(), **{'Content-Type': 'application/x-www-form-urlencoded'}))
        try:
            with urllib.request.urlopen(req, timeout=60):
                raise RuntimeError('expected 400 got 200')
        except urllib.error.HTTPError as e:
            if e.code != 400:
                raise RuntimeError('expected 400 got %d' % e.code)
        return '400 ok'

    def expect404(self, path):
        req = urllib.request.Request(self.base + path, headers=self._http_headers())
        try:
            with urllib.request.urlopen(req, timeout=60):
                raise RuntimeError('expected 404 got 200')
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise RuntimeError('expected 404 got %d' % e.code)
        return '404 ok'


def open_tunnel(local_port, remote_port, key, host, timeout_s=30):
    """SSH -L tuneli acar, port dinlenene kadar bekler. Popen dondurur (finally'de terminate)."""
    tun = subprocess.Popen(
        ['ssh', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=no',
         '-o', 'ConnectTimeout=15', '-N', '-L',
         '%d:127.0.0.1:%s' % (local_port, remote_port),
         '-i', key, host])
    ok = False
    for _ in range(timeout_s):
        time.sleep(1)
        try:
            s = socket.create_connection(('127.0.0.1', local_port), timeout=2)
            s.close()
            ok = True
            break
        except OSError:
            if tun.poll() is not None:
                break
    if not ok:
        tun.terminate()
        raise RuntimeError('tunnel failed rc=%s' % (tun.poll(),))
    return tun
