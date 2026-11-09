"""M2 urun import: v8 baz + 15 verisi -> 19 (staging/prod). Varsayilan dry-run, yazma yok."""
import csv, os, sys, xmlrpc.client, collections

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
i15 = xmlrpc.client.ServerProxy(f"{u15}/xmlrpc/2/common").authenticate(d15, w15, p15, {})
assert i15, "15 auth fail"
m19 = xmlrpc.client.ServerProxy(f"{BASE}/xmlrpc/2/object")
i19 = xmlrpc.client.ServerProxy(f"{BASE}/xmlrpc/2/common").authenticate(DB, user, pwd, {})
assert i19, f"19 {TARGET} auth fail"
print(f"hedef: {TARGET} uid={i19}", flush=True)

rows = [r for r in csv.DictReader(open("scratch/m2_master_1174_v8.csv", encoding="utf-8-sig"), delimiter=";")
        if r["durum"] != "tasinmaz"]
print(f"migratable: {len(rows)}", flush=True)
tids = [int(r["template_id"]) for r in rows]

F = ["name", "default_code", "type", "tracking", "uom_id", "sale_ok", "purchase_ok",
     "description", "description_purchase", "list_price", "taxes_id", "supplier_taxes_id", "route_ids"]
src = {}
for k in range(0, len(tids), 200):
    for t in m15.execute_kw(d15, i15, p15, "product.template", "read", [tids[k:k+200]], {"fields": F}):
        src[t["id"]] = t

cat19 = {c["name"]: c["id"] for c in
         m19.execute_kw(DB, i19, pwd, "product.category", "search_read", [[]], {"fields": ["name"], "limit": 30})}
uom19 = {u["name"]: u["id"] for u in
         m19.execute_kw(DB, i19, pwd, "uom.uom", "search_read", [[]], {"fields": ["name"], "limit": 50})}
print(f"19 kategori: {cat19}", flush=True)
missing_uom = {src[t]["uom_id"][1] for t in tids if src[t].get("uom_id") and src[t]["uom_id"][1] not in uom19}
print(f"19-da olmayan birim: {missing_uom or 'YOK'}", flush=True)

CATMAP = {"Finished Goods": "Finished Goods", "Semi-Finished": "Semi-Finished",
          "Raw-Critical": "Raw-Critical", "Raw-Commodity": "Raw-Commodity",
          "Spare Parts": "Spare Parts", "Shop Supplies": "Shop Supplies"}
TAXMAP_S = {77: 31, 1: 31}
TAXMAP_P = {81: 34, 19: 34}
ROUTE = {"Buy": [9], "Manufacture": [4]}

exist = {e["default_code"]: e["id"] for e in
         m19.execute_kw(DB, i19, pwd, "product.template", "search_read",
                        [[["default_code", "!=", False]]], {"fields": ["default_code"], "limit": 3000})}
print(f"hedefte mevcut kod: {len(exist)}", flush=True)

payloads, skip, errs = [], 0, []
for r in rows:
    tid = int(r["template_id"])
    t = src.get(tid)
    if not t:
        errs.append((tid, "15-te yok"))
        continue
    if t.get("default_code") in exist:
        skip += 1
        continue
    hed = r["hedef_kategori"]
    vals = {
        "name": t["name"], "default_code": t.get("default_code"),
        "categ_id": cat19[CATMAP[hed]],
        "uom_id": uom19[t["uom_id"][1]],
        "tracking": t.get("tracking") or "none",
        "type": "service" if t.get("type") == "service" else "consu",
        "is_storable": t.get("type") == "product",
        "sale_ok": hed in ("Finished Goods", "Semi-Finished"),
        "purchase_ok": bool(t.get("purchase_ok")),
        "active": r["durum"] == "aktif",
        "lot_valuated": (t.get("tracking") in ("lot", "serial")),
    }
    if hed == "Finished Goods" and False:
        pass
    # N2 US-only
    if "yalnizca-US" in (r.get("not") or "") and r["kural"] == "N":
        vals["company_id"] = 2
    else:
        vals["company_id"] = False
    if t.get("description"):
        vals["description"] = t["description"]
    if t.get("description_purchase"):
        vals["description_purchase"] = t["description_purchase"]
    if (t.get("list_price") or 0) not in (0, 1.0):
        vals["list_price"] = t["list_price"]
    st = [TAXMAP_S[x] for x in (t.get("taxes_id") or []) if x in TAXMAP_S]
    if st:
        vals["taxes_id"] = [(6, 0, st)]
    pt = [TAXMAP_P[x] for x in (t.get("supplier_taxes_id") or []) if x in TAXMAP_P]
    if pt:
        vals["supplier_taxes_id"] = [(6, 0, pt)]
    rt = (r.get("rota") or "")
    if rt.startswith("Manufacture"):
        vals["route_ids"] = [(6, 0, [4])]
    elif rt.startswith("Buy"):
        vals["route_ids"] = [(6, 0, [9])]
    payloads.append((tid, vals))

print(f"payload: {len(payloads)}, atlanan-mevcut: {skip}, hata: {errs[:10]}", flush=True)
c = collections.Counter()
for _, v in payloads:
    c[(v["categ_id"], v["active"])] += 1
print(f"dagilim (kat,aktif): {dict(c)}", flush=True)

if not WRITE:
    print("DRY-RUN: yazma yapilmadi. Ornek payload:", flush=True)
    import json
    print(json.dumps(payloads[0][1], default=str)[:600], flush=True)
else:
    ok, fail = 0, []
    log = open(f"scratch/m2_import_{TARGET}.log", "w", encoding="utf-8")
    for tid, vals in payloads:
        try:
            nid = m19.execute_kw(DB, i19, pwd, "product.template", "create", [vals])
            log.write(f"{tid} -> {nid}\n")
            ok += 1
        except Exception as e:
            fail.append((tid, str(e)[:200]))
    print(f"YAZMA: ok={ok} fail={len(fail)}", flush=True)
    for t, e in fail[:20]:
        print(f"  FAIL {t}: {e}", flush=True)
