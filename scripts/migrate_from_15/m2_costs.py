"""M2 maliyet: 15 ir.property standard_price -> 19 (sirket-bazli). Varsayilan dry-run."""
import os, sys, xmlrpc.client, collections

MODE = "trial" if "--trial" in sys.argv else ("write" if "--write" in sys.argv else "dry")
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
i15 = xmlrpc.client.ServerProxy(f"{u15}/xmlrpc/2/common").authenticate(d15, w15, p15, {})
m19 = xmlrpc.client.ServerProxy(f"{BASE}/xmlrpc/2/object")
i19 = xmlrpc.client.ServerProxy(f"{BASE}/xmlrpc/2/common").authenticate(DB, user, pwd, {})
assert i15 and i19, "auth fail"

log = {}
with open("scratch/m2_import_staging.log", encoding="utf-8") as f:
    for line in f:
        a, b = line.strip().split(" -> ")
        log[int(a)] = int(b)
print(f"import log: {len(log)}", flush=True)

props = m15.execute_kw(d15, i15, p15, "ir.property", "search_read",
                       [[["name", "=", "standard_price"]]],
                       {"fields": ["res_id", "company_id", "value_float"], "limit": 5000})
print(f"15 maliyet property: {len(props)}", flush=True)
var2t = {}
vids = list({p["res_id"].split(",")[1] for p in props if p.get("res_id")})
for k in range(0, len(vids), 300):
    for v in m15.execute_kw(d15, i15, p15, "product.product", "read", [[int(x) for x in vids[k:k+300]]],
                            {"fields": ["product_tmpl_id"]}):
        if v.get("product_tmpl_id"):
            var2t[v["id"]] = v["product_tmpl_id"][0]
cost = collections.defaultdict(dict)
for p in props:
    if not p.get("res_id"):
        continue
    vid = int(p["res_id"].split(",")[1])
    t15 = var2t.get(vid)
    co = p["company_id"][0] if p.get("company_id") else 0
    if t15 and t15 in log:
        cost[(log[t15], co)] = p["value_float"]
print(f"eslesen (19tid,sirket): {len(cost)}", flush=True)
by_co = collections.Counter(co for _, co in cost)
print(f"sirket dagilimi: {dict(by_co)} (1=TR, 2=US)", flush=True)
zero = sum(1 for v in cost.values() if not v)
print(f"sifir degerli: {zero}", flush=True)
# 2026-11-07 bulgusu: tek sirkette maliyeti olan urunde diger sirket
# okumasi fallback ile obur sirketin degerini gosteriyor -> eksik
# sirket acikca 0.0 yazilir (BLOKOR-2 duzeltmesi).
_fill = 0
for tid in set(log.values()):
    for co in (1, 2):
        if (tid, co) not in cost:
            cost[(tid, co)] = 0.0
            _fill += 1
print(f"eksik-sirket 0.0 doldurma: {_fill}", flush=True)

def set_company(co):
    m19.execute_kw(DB, i19, pwd, "res.users", "write", [[2], {"company_id": co}])

def read_cost_vid(vid, co):
    set_company(co)
    try:
        return m19.execute_kw(DB, i19, pwd, "product.product", "read", [[vid]],
                              {"fields": ["standard_price"]})[0]["standard_price"]
    finally:
        set_company(1)

# 19 template -> varyant eslesmesi
_vtids = list(log.values())
vmap = {}
for k in range(0, len(_vtids), 200):
    for v in m19.execute_kw(DB, i19, pwd, "product.product", "search_read",
                            [[["product_tmpl_id", "in", _vtids[k:k+200]]]],
                            {"fields": ["product_tmpl_id", "active"], "limit": 500,
                             "context": {"active_test": False}}):
        vmap[v["product_tmpl_id"][0]] = v["id"]
print(f"varyant eslesme: {len(vmap)}", flush=True)
if MODE == "dry":
    print("DRY-RUN: ornekler (19tid, sirket, deger, varyant):", flush=True)
    for k in list(cost)[:10]:
        print(f"  {k}: {cost[k]} vid={vmap.get(k[0], '-')}", flush=True)
elif MODE == "trial":
    picks = []
    for (tid, co) in cost:
        if len(picks) >= 3:
            break
        if (tid, co) not in [(p[0], p[1]) for p in picks]:
            picks.append((tid, co))
    for tid, co in picks[:3]:
        vid = vmap.get(tid)
        print(f"deneme tid={tid} vid={vid} co={co}", flush=True)
        try:
            set_company(co)
            m19.execute_kw(DB, i19, pwd, "product.product", "write", [[vid], {"standard_price": cost[(tid, co)]}])
            back = m19.execute_kw(DB, i19, pwd, "product.product", "read", [[vid]],
                                  {"fields": ["standard_price"]})[0]["standard_price"]
            set_company(1)
            print(f"TRIAL {tid}/vid{vid}/sirket{co}: yazilan={cost[(tid, co)]} okunan={back} {'OK' if back == cost[(tid, co)] else 'UYUSMUYOR'}", flush=True)
        except Exception as e:
            set_company(1)
            import traceback as _tb
            print(f"TRIAL FAIL {tid}: {_tb.format_exc()[-1500:]}", flush=True)
elif MODE == "write":
    ok, fail = 0, []
    try:
        for co in (1, 2):
            set_company(co)
            for (tid, c), val in cost.items():
                if c != co:
                    continue
                vid = vmap.get(tid)
                if not vid:
                    fail.append((tid, co, "varyant yok"))
                    continue
                try:
                    m19.execute_kw(DB, i19, pwd, "product.product", "write", [[vid], {"standard_price": val}])
                    ok += 1
                except Exception as e:
                    fail.append((tid, co, str(e)[:150]))
    finally:
        set_company(1)
    print(f"YAZMA: ok={ok} fail={len(fail)}", flush=True)
    for t, c, e in fail[:20]:
        print(f"  FAIL {t}/{c}: {e}", flush=True)
