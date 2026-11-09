import csv, os, sys, xmlrpc.client, collections

WRITE = "--write" in sys.argv
TARGET = "staging" if "--prod" not in sys.argv else "prod"
BASE = {"staging": "https://test-matia.cloudpepper.site", "prod": "matia.cloudpepper.site"}[TARGET]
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
m19 = xmlrpc.client.ServerProxy(f"{BASE}/xmlrpc/2/object")
c19 = xmlrpc.client.ServerProxy(f"{BASE}/xmlrpc/2/common")
try:
    i19 = c19.authenticate(DB, user, pwd, {})
except Exception:
    i19 = c19.authenticate(DB, user, pwd)
print(f"hedef: {TARGET}", flush=True)

plog, tlog = {}, {}
with open("scratch/m4_import_staging.log", encoding="utf-8") as f:
    for line in f:
        a, b = line.strip().split(" -> ")
        plog[int(a)] = int(b)
with open("scratch/m2_import_staging.log", encoding="utf-8") as f:
    for line in f:
        a, b = line.strip().split(" -> ")
        tlog[int(a)] = int(b)
print(f"partner-eslesme: {len(plog)}, urun-eslesme: {len(tlog)}", flush=True)

fg19 = m19.execute_kw(DB, i19, pwd, "product.supplierinfo", "fields_get", [],
                      {"attributes": ["string", "type", "selection"]})
print("19supp alanlar:", sorted([k for k, v in fg19.items() if v["type"] in ("many2one", "char", "float", "integer", "date") and not k.startswith(("message", "activity", "create", "write", "__"))]), flush=True)
fgpl = m19.execute_kw(DB, i19, pwd, "product.pricelist.item", "fields_get", [],
                      {"attributes": ["string", "type", "selection"]})
print("19item applied:", fgpl.get("applied_on", {}).get("selection"), flush=True)
print("19item compute:", fgpl.get("compute_price", {}).get("selection"), flush=True)

si = m15.execute_kw(d15, i15, p15, "product.supplierinfo", "search_read", [[]],
                    {"fields": ["name", "product_tmpl_id", "product_uom", "price", "min_qty",
                                "delay", "currency_id", "company_id", "date_start", "date_end"],
                     "limit": 3000})
uoms = collections.Counter(s["product_uom"][1] if s.get("product_uom") else "-" for s in si)
print(f"supplierinfo: {len(si)}, uom dagilimi: {dict(uoms)}", flush=True)
u19 = {u["name"]: u["id"] for u in m19.execute_kw(
    DB, i19, pwd, "uom.uom", "search_read", [[]], {"fields": ["name"], "limit": 50})}
print("19-da olmayan uom:", sorted(set(u for u in uoms if u != "-" and u not in u19)) or "YOK", flush=True)
cur19 = {}
for cc in m19.execute_kw(DB, i19, pwd, "res.currency", "search_read", [[]],
                          {"fields": ["name", "active"], "limit": 100}):
    cur19[cc["name"]] = (cc["id"], cc["active"])
need_cur = collections.Counter(s["currency_id"][1] for s in si if s.get("currency_id"))
print(f"para dagilimi: {dict(need_cur)}, 19 karsiligi: {[(k, cur19.get(k, 'YOK')) for k in need_cur]}", flush=True)
miss_p, miss_t, miss_u = 0, collections.Counter(), 0
for s in si:
    if not s.get("name") or s["name"][0] not in plog:
        miss_p += 1
    if not s.get("product_tmpl_id") or s["product_tmpl_id"][0] not in tlog:
        miss_t[s["product_tmpl_id"][0] if s.get("product_tmpl_id") else 0] += 1
    if s.get("product_uom") and s["product_uom"][1] not in u19:
        miss_u += 1
print(f"eslesmeyen tedarikci: {miss_p}, eslesmeyen urun-satiri: {sum(miss_t.values())} ({len(miss_t)} urun), eslesmeyen uom: {miss_u}", flush=True)
if not WRITE:
    print("DRY-RUN: yazma yapilmadi.", flush=True)
