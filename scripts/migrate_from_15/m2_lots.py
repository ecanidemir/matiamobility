"""M2 lot/seri: 15 stock.production.lot -> 19 stock.lot. Varsayilan dry-run.

Kullanim: py -3 scripts/migrate_from_15/m2_lots.py [--prod] [--write]
Log: scratch/m2_lot_<target>.log
"""
import os
import sys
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


tlog = load_map("scratch/m2_import_staging.log")
if TARGET == "prod":
    s2p_t = load_map("scratch/s2p_product.log")
    tlog = {a: s2p_t[b] for a, b in tlog.items() if b in s2p_t}
co19 = {c["name"]: c["id"] for c in m19.execute_kw(
    DB, i19, pwd, "res.company", "search_read", [[]], {"fields": ["name"], "limit": 10})}
co15 = {c["id"]: c["name"] for c in m15.execute_kw(
    d15, i15, p15, "res.company", "search_read", [[]], {"fields": ["name"], "limit": 10})}

lots, seen = [], 0
while True:
    batch = m15.execute_kw(d15, i15, p15, "stock.production.lot", "search_read",
                           [[]], {"fields": ["name", "product_id", "company_id", "ref"],
                                  "limit": 1000, "offset": seen,
                                  "context": {"active_test": False}})
    if not batch:
        break
    lots.extend(batch)
    seen += len(batch)
print(f"15 lot: {len(lots)}", flush=True)
vids = list({l["product_id"][0] for l in lots if l.get("product_id")})
var2t = {}
for k in range(0, len(vids), 300):
    for v in m15.execute_kw(d15, i15, p15, "product.product", "read",
                            [vids[k:k + 300]], {"fields": ["product_tmpl_id"]}):
        if v.get("product_tmpl_id"):
            var2t[v["id"]] = v["product_tmpl_id"][0]
need19 = sorted({tlog[var2t[v]] for v in vids if var2t.get(v) in tlog})
var19 = {}
for k in range(0, len(need19), 300):
    for v in m19.execute_kw(DB, i19, pwd, "product.product", "search_read",
                            [[["product_tmpl_id", "in", need19[k:k + 300]]]],
                            {"fields": ["product_tmpl_id"], "limit": 2000,
                             "context": {"active_test": False}}):
        var19.setdefault(v["product_tmpl_id"][0], v["id"])
tmap15 = {v: tlog[var2t[v]] for v in vids if var2t.get(v) in tlog}
payloads, skip = [], {"urun-yok": 0}
for l in lots:
    v15 = l["product_id"][0] if l.get("product_id") else None
    t19 = tmap15.get(v15)
    if not t19 or t19 not in var19:
        skip["urun-yok"] += 1
        continue
    co = co15.get(l["company_id"][0]) if l.get("company_id") else None
    vals = {"name": l["name"], "product_id": var19[t19],
            "company_id": co19.get(co) if co else False}
    if l.get("ref"):
        vals["ref"] = l["ref"]
    payloads.append((l["id"], vals))
print(f"payload={len(payloads)} atlanan={skip}", flush=True)
if not WRITE:
    print("DRY-RUN: yazma yapilmadi.", flush=True)
else:
    done = set()
    try:
        with open(f"scratch/m2_lot_{TARGET}.log", encoding="utf-8") as f:
            for line in f:
                done.add(int(line.strip().split(" -> ")[0]))
    except FileNotFoundError:
        pass
    payloads = [(s, v) for s, v in payloads if s not in done]
    ok, fail = 0, []
    log = open(f"scratch/m2_lot_{TARGET}.log", "a", encoding="utf-8")
    for n, (sid, vals) in enumerate(payloads, 1):
        try:
            nid = m19.execute_kw(DB, i19, pwd, "stock.lot", "create", [vals])
            if isinstance(nid, list):
                nid = nid[0]
            log.write(f"{sid} -> {nid}\n")
            ok += 1
        except Exception as e:
            fail.append((sid, str(e)[:150]))
        if n % 800 == 0:
            print(f"  ilerleme: {n}/{len(payloads)} ok={ok} fail={len(fail)}", flush=True)
    log.close()
    print(f"YAZMA: ok={ok} fail={len(fail)}", flush=True)
    for t, e in fail[:10]:
        print(f"  FAIL {t}: {e}", flush=True)
