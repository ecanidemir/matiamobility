"""Kapanis: acik PO/MO/SO 15 -> 19 taslak olarak. Varsayilan dry-run.

Kural: kalan miktar tasinir (kismi uretim/teslimat sifir); Hizmet/Service
satirlari duser; vergiler eslemeli (81/19->34, 82->35, 132->23, 133->24,
satis 77->31); odeme kosullari ad ile; fiyat listesi ad ile.

Kullanim:
  py -3 scripts/migrate_from_15/m4_cutover.py [--prod] [--write]
Loglar: scratch/m4_cut_{po,mo,so}_<target>.log
"""
import os
import sys
import collections
import xmlrpc.client

WRITE = "--write" in sys.argv
TARGET = "staging" if "--prod" not in sys.argv else "prod"
BASE = {"staging": "https://test-matia.cloudpepper.site", "prod": "https://matia.cloudpepper.site"}[TARGET]
DB = {"staging": "test-matia", "prod": "matia.cloudpepper.site"}[TARGET]
u15 = os.environ.get("MATIA_ODOO_URL", "").rstrip("/")
d15 = os.environ.get("MATIA_ODOO_DB", "")
w15 = os.environ.get("MATIA_ODOO_USERNAME", "")
p15 = os.environ.get("MATIA_ODOO_PASSWORD", "")
user = os.environ.get("MATIAMOBILITY_ODOO_USERNAME", "")
pwd = os.environ.get("MATIAMOBILITY_ODOO_PASSWORD", "")
m15 = xmlrpc.client.ServerProxy(f"{u15}/xmlrpc/2/object")
c15 = xmlrpc.client.ServerProxy(f"{u15}/xmlrpc/2/common")
try:
    i15 = c15.authenticate(d15, w15, p15, {})
except Exception:
    i15 = c15.authenticate(d15, w15, p15)
assert i15, "15 auth fail"
m19 = xmlrpc.client.ServerProxy(f"{BASE}/xmlrpc/2/object")
c19 = xmlrpc.client.ServerProxy(f"{BASE}/xmlrpc/2/common")
try:
    i19 = c19.authenticate(DB, user, pwd, {})
except Exception:
    i19 = c19.authenticate(DB, user, pwd)
assert i19, f"19 {TARGET} auth fail"
print(f"hedef: {TARGET}", flush=True)


def load_map(path):
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            a, b = line.strip().split(" -> ")
            out[int(a)] = int(b)
    return out


plog = load_map("scratch/m4_import_staging.log")
tlog = load_map("scratch/m2_import_staging.log")
# stale partner tamiri (M4 temizliginde silinen kopyalar -> ayni adli gercek kart)
_sids = set(m19.execute_kw(DB, i19, pwd, "res.partner", "search", [[]],
                           {"context": {"active_test": False}, "limit": 5000}))
_stale = sorted({a for a, b in plog.items() if b not in _sids})
if _stale:
    _names = {r["id"]: r["name"] for r in m15.execute_kw(
        d15, i15, p15, "res.partner", "read", [_stale], {"fields": ["name"]})}
    for _pid in _stale:
        _cand = m19.execute_kw(DB, i19, pwd, "res.partner", "search_read",
                               [[["name", "=", _names[_pid]]]],
                               {"fields": ["name"], "limit": 2,
                                "context": {"active_test": False}})
        if _cand:
            plog[_pid] = _cand[0]["id"]
print(f"partner: {len(plog)} stale-tamir, urun: {len(tlog)}", flush=True)
if TARGET == "prod":
    s2p_p = load_map("scratch/s2p_partner.log")
    s2p_t = load_map("scratch/s2p_product.log")
    plog = {a: s2p_p[b] for a, b in plog.items() if b in s2p_p}
    tlog = {a: s2p_t[b] for a, b in tlog.items() if b in s2p_t}
    for pid15 in (1, 12):
        if pid15 not in plog:
            nm = m15.execute_kw(d15, i15, p15, "res.partner", "read",
                                [[pid15]], {"fields": ["name"]})[0]["name"]
            cand = m19.execute_kw(DB, i19, pwd, "res.partner", "search_read",
                                  [[["name", "=", nm]]],
                                  {"fields": ["name"], "limit": 2,
                                   "context": {"active_test": False}})
            if cand:
                plog[pid15] = cand[0]["id"]
cur19 = {c["name"]: c["id"] for c in m19.execute_kw(
    DB, i19, pwd, "res.currency", "search_read", [[]],
    {"fields": ["name"], "limit": 100})}
co19 = {c["name"]: c["id"] for c in m19.execute_kw(
    DB, i19, pwd, "res.company", "search_read", [[]], {"fields": ["name"], "limit": 10})}
co15 = {c["id"]: c["name"] for c in m15.execute_kw(
    d15, i15, p15, "res.company", "search_read", [[]], {"fields": ["name"], "limit": 10})}
uom19 = {u["name"]: u["id"] for u in m19.execute_kw(
    DB, i19, pwd, "uom.uom", "search_read", [[]], {"fields": ["name"], "limit": 100})}
uom15 = {u["id"]: u["name"] for u in m15.execute_kw(
    d15, i15, p15, "uom.uom", "search_read", [[]], {"fields": ["name"], "limit": 100})}
pt19 = {p["name"]: p["id"] for p in m19.execute_kw(
    DB, i19, pwd, "account.payment.term", "search_read", [[]],
    {"fields": ["name"], "limit": 40})}
pl19 = {p["name"]: p["id"] for p in m19.execute_kw(
    DB, i19, pwd, "product.pricelist", "search_read", [[]],
    {"fields": ["name"], "limit": 20})}
# 15 adlarinda para soneki var ("Price List (USD)"); arsiv "Pricelist USD"
# listesi de ayni para birimli "Price List"e baglanir.
PLMAP = {"Pricelist TRY (TRY)": "Pricelist TRY", "Price List (USD)": "Price List",
         "Pricelist USD (USD)": "Price List"}
PTAX = {81: 34, 19: 34, 82: 35, 132: 23, 133: 24}
STAX = {77: 31}
var19 = {}
need19 = sorted(set(tlog.values()))
for k in range(0, len(need19), 300):
    for v in m19.execute_kw(DB, i19, pwd, "product.product", "search_read",
                            [[["product_tmpl_id", "in", need19[k:k + 300]]]],
                            {"fields": ["product_tmpl_id"], "limit": 2000,
                             "context": {"active_test": False}}):
        var19.setdefault(v["product_tmpl_id"][0], v["id"])


def var2t15(ids):
    out = {}
    ids = list(ids)
    for k in range(0, len(ids), 300):
        for v in m15.execute_kw(d15, i15, p15, "product.product", "read",
                                [ids[k:k + 300]], {"fields": ["product_tmpl_id"]}):
            if v.get("product_tmpl_id"):
                out[v["id"]] = v["product_tmpl_id"][0]
    return out


def co_of(rec):
    c = rec.get("company_id")
    return co19.get(co15.get(c[0])) if c else False


# ---------- PO ----------
pos = m15.execute_kw(d15, i15, p15, "purchase.order", "search_read",
                     [[["state", "in", ["purchase", "done"]]]],
                     {"fields": ["name", "partner_id", "company_id", "currency_id",
                                 "payment_term_id", "date_order"],
                      "limit": 500})
pols = m15.execute_kw(d15, i15, p15, "purchase.order.line", "search_read",
                      [[["order_id", "in", [p["id"] for p in pos]]]],
                      {"fields": ["order_id", "product_id", "product_qty", "qty_received",
                                  "price_unit", "product_uom", "taxes_id", "name"],
                       "limit": 5000})
pv2t = var2t15({l["product_id"][0] for l in pols if l.get("product_id")})
po_payloads, po_skip = [], collections.Counter()
for p in pos:
    rem = [l for l in pols if l["order_id"][0] == p["id"]
           and (l.get("qty_received") or 0) < (l.get("product_qty") or 0)]
    if not rem:
        continue
    if not p.get("partner_id") or p["partner_id"][0] not in plog:
        po_skip["tedarikci"] += 1
        continue
    cname = p["currency_id"][1] if p.get("currency_id") else None
    if cname not in cur19:
        po_skip["para"] += 1
        continue
    line_cmds = []
    bad = False
    for l in rem:
        t15 = pv2t.get(l["product_id"][0]) if l.get("product_id") else None
        t19 = tlog.get(t15) if t15 else None
        if not t19 or t19 not in var19:
            po_skip["urun"] += 1
            bad = True
            break
        u = uom15.get(l["product_uom"][0]) if l.get("product_uom") else None
        lv = {"product_id": var19[t19],
              "product_qty": (l.get("product_qty") or 0) - (l.get("qty_received") or 0),
              "price_unit": l.get("price_unit") or 0.0}
        if u and u in uom19:
            lv["product_uom_id"] = uom19[u]
        tx = [PTAX[t] for t in (l.get("taxes_id") or []) if t in PTAX]
        miss_tx = [t for t in (l.get("taxes_id") or []) if t not in PTAX]
        if miss_tx:
            po_skip["vergi"] += 1
            bad = True
            break
        lv["tax_ids"] = [(6, 0, tx)]  # 15'te yoksa bos: urunden otomatik gelmesin
        line_cmds.append((0, 0, lv))
    if bad or not line_cmds:
        continue
    v = {"partner_id": plog[p["partner_id"][0]], "company_id": co_of(p),
         "currency_id": cur19[cname], "origin": f"15:{p['name']}",
         "order_line": line_cmds}
    if p.get("date_order"):
        v["date_order"] = p["date_order"]
    pt = p.get("payment_term_id")
    if pt and pt[1] in pt19:
        v["payment_term_id"] = pt19[pt[1]]
    po_payloads.append((p["id"], v))
print(f"PO payload={len(po_payloads)} atlanan={dict(po_skip)}", flush=True)

# ---------- MO ----------
mos = m15.execute_kw(d15, i15, p15, "mrp.production", "search_read",
                     [[["state", "not in", ["done", "cancel"]]]],
                     {"fields": ["name", "product_id", "product_qty", "product_uom_id",
                                 "company_id", "date_deadline"],
                      "limit": 500})
mv2t = var2t15({m["product_id"][0] for m in mos if m.get("product_id")})
mo_payloads, mo_skip = [], collections.Counter()
for m in mos:
    t15 = mv2t.get(m["product_id"][0]) if m.get("product_id") else None
    t19 = tlog.get(t15) if t15 else None
    if not t19 or t19 not in var19:
        mo_skip["urun"] += 1
        continue
    u = uom15.get(m["product_uom_id"][0]) if m.get("product_uom_id") else None
    v = {"product_id": var19[t19], "product_qty": m.get("product_qty") or 1.0,
         "company_id": co_of(m), "origin": f"15:{m['name']}"}
    if m.get("date_deadline"):
        v["date_deadline"] = m["date_deadline"]
    if u and u in uom19:
        v["product_uom_id"] = uom19[u]
    mo_payloads.append((m["id"], v))
print(f"MO payload={len(mo_payloads)} atlanan={dict(mo_skip)}", flush=True)

# ---------- SO ----------
sos = m15.execute_kw(d15, i15, p15, "sale.order", "search_read",
                     [[["state", "in", ["sale", "done"]]]],
                     {"fields": ["name", "partner_id", "company_id", "pricelist_id",
                                 "payment_term_id", "date_order", "commitment_date"],
                      "limit": 500})
sols = m15.execute_kw(d15, i15, p15, "sale.order.line", "search_read",
                      [[["order_id", "in", [s["id"] for s in sos]]]],
                      {"fields": ["order_id", "product_id", "product_uom_qty", "qty_delivered",
                                  "price_unit", "product_uom", "tax_id", "name"],
                       "limit": 5000})
sv2t = var2t15({l["product_id"][0] for l in sols if l.get("product_id")})
so_payloads, so_skip = [], collections.Counter()
for s in sos:
    rem = [l for l in sols if l["order_id"][0] == s["id"]
           and (l.get("qty_delivered") or 0) < (l.get("product_uom_qty") or 0)]
    if not rem:
        continue
    if not s.get("partner_id") or s["partner_id"][0] not in plog:
        so_skip["musteri"] += 1
        continue
    pl = s.get("pricelist_id")
    plname = PLMAP.get(pl[1]) if pl else None
    if pl and not plname:
        so_skip["fiyat-listesi"] += 1
        continue
    line_cmds = []
    bad = False
    for l in rem:
        t15 = sv2t.get(l["product_id"][0]) if l.get("product_id") else None
        t19 = tlog.get(t15) if t15 else None
        if not t19 or t19 not in var19:
            so_skip["urun"] += 1
            bad = True
            break
        u = uom15.get(l["product_uom"][0]) if l.get("product_uom") else None
        lv = {"product_id": var19[t19],
              "product_uom_qty": (l.get("product_uom_qty") or 0) - (l.get("qty_delivered") or 0),
              "price_unit": l.get("price_unit") or 0.0}
        if u and u in uom19:
            lv["product_uom_id"] = uom19[u]
        tx = [STAX[t] for t in (l.get("tax_id") or []) if t in STAX]
        miss_tx = [t for t in (l.get("tax_id") or []) if t not in STAX]
        if miss_tx:
            so_skip["vergi"] += 1
            bad = True
            break
        lv["tax_ids"] = [(6, 0, tx)]  # 15'te yoksa bos: urunden otomatik gelmesin
        line_cmds.append((0, 0, lv))
    if bad or not line_cmds:
        continue
    v = {"partner_id": plog[s["partner_id"][0]], "company_id": co_of(s),
         "origin": f"15:{s['name']}", "order_line": line_cmds}
    if s.get("date_order"):
        v["date_order"] = s["date_order"]
    if s.get("commitment_date"):
        v["commitment_date"] = s["commitment_date"]
    if s.get("date_order"):
        v["date_order"] = s["date_order"]
    if plname:
        v["pricelist_id"] = pl19[plname]
    pt = s.get("payment_term_id")
    if pt and pt[1] in pt19:
        v["payment_term_id"] = pt19[pt[1]]
    so_payloads.append((s["id"], v))
print(f"SO payload={len(so_payloads)} atlanan={dict(so_skip)}", flush=True)

if not WRITE:
    print("DRY-RUN: yazma yapilmadi.", flush=True)
else:
    def run(payloads, model, logname, label):
        done = set()
        try:
            with open(f"scratch/{logname}_{TARGET}.log", encoding="utf-8") as f:
                for line in f:
                    done.add(int(line.strip().split(" -> ")[0]))
        except FileNotFoundError:
            pass
        todo = [(a, v) for a, v in payloads if a not in done]
        ok, fail = 0, []
        log = open(f"scratch/{logname}_{TARGET}.log", "a", encoding="utf-8")
        for n, (sid, vals) in enumerate(todo, 1):
            try:
                nid = m19.execute_kw(DB, i19, pwd, model, "create", [vals])
                if isinstance(nid, list):
                    nid = nid[0]
                log.write(f"{sid} -> {nid}\n")
                ok += 1
            except Exception as e:
                fail.append((sid, str(e)[:200]))
            if n % 100 == 0:
                print(f"  {label}: {n}/{len(todo)} ok={ok} fail={len(fail)}", flush=True)
        log.close()
        print(f"{label} YAZMA: ok={ok} fail={len(fail)}", flush=True)
        for t, e in fail[:10]:
            print(f"  FAIL {t}: {e}", flush=True)

    run(po_payloads, "purchase.order", "m4_cut_po", "PO")
    run(mo_payloads, "mrp.production", "m4_cut_mo", "MO")
    run(so_payloads, "sale.order", "m4_cut_so", "SO")

# ---------- TARIH goturme (15 tarihleri birebir; arsiv rolu icin sart) ----------
# Taslak + arsiv tum belgelerde date_order / date_deadline 15'ten yazilir.
for _model15, _f15, _model19, _f19, _logs in (
        ("purchase.order", "date_order", "purchase.order", "date_order",
         ["m4_cut_po", "m4_arch_po"]),
        ("sale.order", "date_order", "sale.order", "date_order",
         ["m4_cut_so", "m4_arch_so"]),
        ("mrp.production", "date_deadline", "mrp.production", "date_deadline",
         ["m4_cut_mo", "m4_arch_mo"])):
    _map = {}
    for _lg in _logs:
        try:
            with open(f"scratch/{_lg}_{TARGET}.log", encoding="utf-8") as f:
                for _line in f:
                    _a, _b = _line.strip().split(" -> ")
                    _map[int(_a)] = int(_b)
        except FileNotFoundError:
            pass
    if not _map:
        continue
    _n, _fail = 0, []
    _ids15 = sorted(_map)
    for _k in range(0, len(_ids15), 200):
        _chunk = _ids15[_k:_k + 200]
        try:
            _src = {r["id"]: r.get(_f15) for r in m15.execute_kw(
                d15, i15, p15, _model15, "read", [_chunk], {"fields": [_f15]})}
        except Exception:
            continue
        for _sid15 in _chunk:
            _dt = _src.get(_sid15)
            if not _dt:
                continue
            try:
                m19.execute_kw(DB, i19, pwd, _model19, "write",
                               [[_map[_sid15]], {_f19: _dt}])
                _n += 1
            except Exception as e:
                _fail.append((_sid15, str(e)[:120]))
    print(f"TARIH {_model19}: ok={_n} fail={len(_fail)}", flush=True)
    for _t, _e in _fail[:5]:
        print(f"  FAIL {_t}: {_e}", flush=True)

# ---------- ARSIV (kapanmislar: iptal durumda, hareketsiz) ----------
# Kural: taslak yazilmayan HER belge arsivlenir (eslesebilen satirlariyla);
# boylece teslimli-satir + tasinmaz-bekleyen karisimi belgeler de gorunur.
draft_po = set()
try:
    with open(f"scratch/m4_cut_po_{TARGET}.log", encoding="utf-8") as f:
        for line in f:
            draft_po.add(int(line.strip().split(" -> ")[0]))
except FileNotFoundError:
    pass
draft_so = set()
try:
    with open(f"scratch/m4_cut_so_{TARGET}.log", encoding="utf-8") as f:
        for line in f:
            draft_so.add(int(line.strip().split(" -> ")[0]))
except FileNotFoundError:
    pass
arch_po, arch_so, arch_mo = [], [], []
for p in pos:
    if p["id"] in draft_po:
        continue
    if not p.get("partner_id") or p["partner_id"][0] not in plog:
        continue
    cmds = []
    for l in pols:
        if l["order_id"][0] != p["id"]:
            continue
        t15 = pv2t.get(l["product_id"][0]) if l.get("product_id") else None
        t19 = tlog.get(t15) if t15 else None
        if not t19 or t19 not in var19:
            continue
        _lv = {"product_id": var19[t19],
               "product_qty": l.get("product_qty") or 0.0,
               "price_unit": l.get("price_unit") or 0.0}
        _lv["tax_ids"] = [(6, 0, [PTAX[t] for t in (l.get("taxes_id") or []) if t in PTAX])]
        cmds.append((0, 0, _lv))
    if not cmds:
        continue
    cname = p["currency_id"][1] if p.get("currency_id") else None
    _av = {"partner_id": plog[p["partner_id"][0]],
           "company_id": co_of(p),
           "currency_id": cur19.get(cname) if cname else False,
           "origin": f"15-arsiv:{p['name']}", "order_line": cmds}
    if p.get("date_order"):
        _av["date_order"] = p["date_order"]
    arch_po.append((p["id"], _av))
for s in sos:
    if s["id"] in draft_so:
        continue
    if not s.get("partner_id") or s["partner_id"][0] not in plog:
        continue
    cmds = []
    for l in sols:
        if l["order_id"][0] != s["id"]:
            continue
        t15 = sv2t.get(l["product_id"][0]) if l.get("product_id") else None
        t19 = tlog.get(t15) if t15 else None
        if not t19 or t19 not in var19:
            continue
        _lv = {"product_id": var19[t19],
               "product_uom_qty": l.get("product_uom_qty") or 0.0,
               "price_unit": l.get("price_unit") or 0.0}
        _lv["tax_ids"] = [(6, 0, [STAX[t] for t in (l.get("tax_id") or []) if t in STAX])]
        cmds.append((0, 0, _lv))
    if not cmds:
        continue
    _av = {"partner_id": plog[s["partner_id"][0]],
           "company_id": co_of(s),
           "origin": f"15-arsiv:{s['name']}", "order_line": cmds}
    if s.get("date_order"):
        _av["date_order"] = s["date_order"]
    if s.get("commitment_date"):
        _av["commitment_date"] = s["commitment_date"]
    pl = s.get("pricelist_id")
    plname = PLMAP.get(pl[1]) if pl else None
    if plname:
        _av["pricelist_id"] = pl19[plname]
    arch_so.append((s["id"], _av))
mos_done = m15.execute_kw(d15, i15, p15, "mrp.production", "search_read",
                          [[["state", "=", "done"]]],
                          {"fields": ["name", "product_id", "product_qty", "company_id",
                                      "date_deadline"],
                           "limit": 3000})
mov2t = var2t15({m["product_id"][0] for m in mos_done if m.get("product_id")})
for m in mos_done:
    t15 = mov2t.get(m["product_id"][0]) if m.get("product_id") else None
    t19 = tlog.get(t15) if t15 else None
    if not t19 or t19 not in var19:
        continue
    _av = {"product_id": var19[t19],
           "product_qty": m.get("product_qty") or 1.0,
           "company_id": co_of(m),
           "origin": f"15-arsiv:{m['name']}"}
    if m.get("date_deadline"):
        _av["date_deadline"] = m["date_deadline"]
    arch_mo.append((m["id"], _av))
print(f"ARSIV payload: PO={len(arch_po)} SO={len(arch_so)} MO={len(arch_mo)}", flush=True)
if not WRITE:
    print("DRY-RUN: yazma yapilmadi.", flush=True)
else:
    def run_arch(payloads, model, methods, logname, label):
        done = set()
        try:
            with open(f"scratch/{logname}_{TARGET}.log", encoding="utf-8") as f:
                for line in f:
                    done.add(int(line.strip().split(" -> ")[0]))
        except FileNotFoundError:
            pass
        todo = [(a, v) for a, v in payloads if a not in done]
        ok, fail = 0, []
        log = open(f"scratch/{logname}_{TARGET}.log", "a", encoding="utf-8")
        for n, (sid, vals) in enumerate(todo, 1):
            try:
                nid = m19.execute_kw(DB, i19, pwd, model, "create", [vals])
                if isinstance(nid, list):
                    nid = nid[0]
                cancelled = False
                for meth in methods:
                    try:
                        m19.execute_kw(DB, i19, pwd, model, meth, [[nid]])
                        cancelled = True
                        break
                    except Exception as e:
                        # None-donus Fault'u basaridir (xmlrpc-None-marshal);
                        # state yeniden okunarak dogrulanir
                        try:
                            st = m19.execute_kw(DB, i19, pwd, model, "read",
                                                [[nid]], {"fields": ["state"]})[0]["state"]
                        except Exception:
                            st = "unknown"
                        if st in ("cancel", "cancelled"):
                            cancelled = True
                            break
                        err = str(e)[:150]
                if not cancelled:
                    fail.append((sid, err if err else "cancel-dogrulanamadi"))
                    continue
                log.write(f"{sid} -> {nid}\n")
                ok += 1
            except Exception as e:
                fail.append((sid, str(e)[:200]))
            if n % 200 == 0:
                print(f"  {label}: {n}/{len(todo)} ok={ok} fail={len(fail)}", flush=True)
        log.close()
        print(f"{label} YAZMA: ok={ok} fail={len(fail)}", flush=True)
        for t, e in fail[:10]:
            print(f"  FAIL {t}: {e}", flush=True)

    run_arch(arch_po, "purchase.order", ["button_cancel", "action_cancel"],
             "m4_arch_po", "ARSIV-PO")
    run_arch(arch_so, "sale.order", ["action_cancel", "_action_cancel"],
             "m4_arch_so", "ARSIV-SO")
    run_arch(arch_mo, "mrp.production", ["action_cancel"], "m4_arch_mo", "ARSIV-MO")
