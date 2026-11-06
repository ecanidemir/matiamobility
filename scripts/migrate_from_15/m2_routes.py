"""M2 rota onarimi: product_selectable ac + master rotayi urunlere yaz.

19 BULGUSU: product_selectable=False rotalar write'ta sessizce duser
(M2'de 1157 urunun rotasi bos kalmis). Once ilgili rotalar acilir.

Ek mod: --resupply-only -> fason BOM bilesenlerine Resupply rotasini
mevcut rotalarin YANINA ekler (15'te 314/315'te var, staging'e yazilmamis).

Kullanim:
  py -3 scripts/migrate_from_15/m2_routes.py [--prod] [--write] [--resupply-only]
"""
import csv
import os
import sys
import xmlrpc.client

WRITE = "--write" in sys.argv
RESUPPLY_ONLY = "--resupply-only" in sys.argv
TARGET = "staging" if "--prod" not in sys.argv else "prod"
BASE = {"staging": "https://test-matia.cloudpepper.site", "prod": "https://matia.cloudpepper.site"}[TARGET]
DB = {"staging": "test-matia", "prod": "matia.cloudpepper.site"}[TARGET]
user = os.environ.get("MATIAMOBILITY_ODOO_USERNAME", "")
pwd = os.environ.get("MATIAMOBILITY_ODOO_PASSWORD", "")


def load_map(path):
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            a, b = line.strip().split(" -> ")
            out[int(a)] = int(b)
    return out


m = xmlrpc.client.ServerProxy(f"{BASE}/xmlrpc/2/object")
c = xmlrpc.client.ServerProxy(f"{BASE}/xmlrpc/2/common")
try:
    uid = c.authenticate(DB, user, pwd, {})
except Exception:
    uid = c.authenticate(DB, user, pwd)
assert uid, f"{DB} auth fail"

u15 = os.environ.get("MATIA_ODOO_URL", "").rstrip("/")
d15 = os.environ.get("MATIA_ODOO_DB", "")
w15 = os.environ.get("MATIA_ODOO_USERNAME", "")
p15 = os.environ.get("MATIA_ODOO_PASSWORD", "")
m15 = xmlrpc.client.ServerProxy(f"{u15}/xmlrpc/2/object")
c15 = xmlrpc.client.ServerProxy(f"{u15}/xmlrpc/2/common")
try:
    i15 = c15.authenticate(d15, w15, p15, {})
except Exception:
    i15 = c15.authenticate(d15, w15, p15)

routes = {r["name"]: r["id"] for r in m.execute_kw(
    DB, uid, pwd, "stock.route", "search_read", [[]],
    {"fields": ["name", "product_selectable"], "limit": 30})}
print(f"rotalar: {routes}", flush=True)
need = ["Manufacture", "Buy", "Resupply Subcontractor on Order"]
missing = [n for n in need if n not in routes]
print(f"eksik rota: {missing or 'YOK'}", flush=True)
if WRITE and not missing:
    ids = [routes[n] for n in need]
    m.execute_kw(DB, uid, pwd, "stock.route", "write",
                 [ids, {"product_selectable": True}])
    print("product_selectable acildi", flush=True)

tmap = load_map("scratch/m2_import_staging.log")
if TARGET == "prod":
    s2p = load_map("scratch/s2p_product.log")
    tmap = {a: s2p[b] for a, b in tmap.items() if b in s2p}
rows = list(csv.DictReader(open("scratch/m2_master_1174_v8.csv", encoding="utf-8-sig"),
                           delimiter=";"))
plan, skip = [], 0
for r in rows:
    tid = int(r["template_id"])
    if tid not in tmap:
        skip += 1
        continue
    rt = (r.get("rota") or "").strip()
    if tid == 1917:
        # M3M2MN10: kullanici karari (uretim + fason-resupply)
        want = [routes[n] for n in ("Manufacture", "Resupply Subcontractor on Order")]
    elif rt.startswith("Manufacture"):
        want = [routes["Manufacture"]]
    elif rt.startswith("Buy"):
        want = [routes["Buy"]]
    else:
        continue
    plan.append((tmap[tid], want))
print(f"plan={len(plan)} atlanan-master-disi={skip}", flush=True)
if RESUPPLY_ONLY:
    plan = []
    print("resupply-only: ana plan atlandi", flush=True)
if not WRITE:
    print("DRY-RUN: yazma yapilmadi.", flush=True)
else:
    ok, fail = 0, []
    for n, (nid, want) in enumerate(plan, 1):
        try:
            m.execute_kw(DB, uid, pwd, "product.template", "write",
                         [[nid], {"route_ids": [(6, 0, want)]}])
            ok += 1
        except Exception as e:
            fail.append((nid, str(e)[:150]))
        if n % 300 == 0:
            print(f"  ilerleme: {n}/{len(plan)} ok={ok} fail={len(fail)}", flush=True)
    print(f"YAZMA: ok={ok} fail={len(fail)}", flush=True)
    chk = m.execute_kw(DB, uid, pwd, "product.template", "search_count",
                       [[["route_ids", "!=", False]]])
    print(f"rotali urun: {chk}", flush=True)

# ---------- Resupply eki (fason bilesenler) ----------
if True:
    sub = m15.execute_kw(d15, i15, p15, "mrp.bom", "search_read",
                         [[["active", "=", True], ["type", "=", "subcontract"]]],
                         {"fields": ["id"], "limit": 1000})
    slines = m15.execute_kw(d15, i15, p15, "mrp.bom.line", "search_read",
                            [[["bom_id", "in", [b["id"] for b in sub]]]],
                            {"fields": ["product_id"], "limit": 5000})
    var_ids = list({l["product_id"][0] for l in slines if l.get("product_id")})
    var2t = {}
    for k in range(0, len(var_ids), 300):
        for v in m15.execute_kw(d15, i15, p15, "product.product", "read",
                                [var_ids[k:k + 300]], {"fields": ["product_tmpl_id"]}):
            if v.get("product_tmpl_id"):
                var2t[v["id"]] = v["product_tmpl_id"][0]
    comp19 = sorted({tmap[t] for t in {var2t[i] for i in var_ids if i in var2t} if t in tmap})
    print(f"fason-bilesen hedef: {len(comp19)}", flush=True)
    if not WRITE:
        if not RESUPPLY_ONLY:
            print("DRY-RUN: resupply yazilmadi (--resupply-only ile ayri calisir).", flush=True)
    else:
        rsid = routes.get("Resupply Subcontractor on Order")
        ok2, fail2, already = 0, [], 0
        for n, nid in enumerate(comp19, 1):
            cur = m.execute_kw(DB, uid, pwd, "product.template", "read",
                               [[nid]], {"fields": ["route_ids"]})[0].get("route_ids") or []
            if rsid in cur:
                already += 1
                continue
            try:
                m.execute_kw(DB, uid, pwd, "product.template", "write",
                             [[nid], {"route_ids": [(4, rsid)]}])
                ok2 += 1
            except Exception as e:
                fail2.append((nid, str(e)[:150]))
            if n % 100 == 0:
                print(f"  resupply ilerleme: {n}/{len(comp19)} ok={ok2} fail={len(fail2)}", flush=True)
        print(f"RESUPPLY: ok={ok2} zaten={already} fail={len(fail2)}", flush=True)
