"""M2 rota onarimi: product_selectable ac + master rotayi urunlere yaz.

19 BULGUSU: product_selectable=False rotalar write'ta sessizce duser
(M2'de 1157 urunun rotasi bos kalmis). Once ilgili rotalar acilir.

Kullanim:
  py -3 scripts/migrate_from_15/m2_routes.py [--prod] [--write]
"""
import csv
import os
import sys
import xmlrpc.client

WRITE = "--write" in sys.argv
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
