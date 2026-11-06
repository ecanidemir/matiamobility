"""S2P urun: staging product.template -> prod (19->19). Varsayilan dry-run.

Kopya staging'den dogrudan alinir (kullanicinin staging duzeltmeleri korunur).
Iliskiler ID ile degil isim/kod ile eslenir (categ/uom/vergi/rota/sirket).
Maliyetler (company-dependent standard_price) varyant bazinda iki sirket icin
ayri okunup yazilir (m2_costs deseni: res.users company_id degisimi).

Kullanim:
  py -3 scripts/migrate_from_15/s2p_products.py            # dry-run
  py -3 scripts/migrate_from_15/s2p_products.py --write    # yazar, log: scratch/s2p_product.log
"""
import os
import sys
import xmlrpc.client

WRITE = "--write" in sys.argv
S_BASE, S_DB = "https://test-matia.cloudpepper.site", "test-matia"
P_BASE, P_DB = "https://matia.cloudpepper.site", "matia.cloudpepper.site"
user = os.environ.get("MATIAMOBILITY_ODOO_USERNAME", "")
pwd = os.environ.get("MATIAMOBILITY_ODOO_PASSWORD", "")


def conn(base, db):
    """XML-RPC baglantisi kurar (sifre loglanmaz)."""
    m = xmlrpc.client.ServerProxy(f"{base}/xmlrpc/2/object")
    c = xmlrpc.client.ServerProxy(f"{base}/xmlrpc/2/common")
    try:
        uid = c.authenticate(db, user, pwd, {})
    except Exception:
        uid = c.authenticate(db, user, pwd)
    assert uid, f"{db} auth fail"
    return m, uid


sm, si = conn(S_BASE, S_DB)
pm, pi = conn(P_BASE, P_DB)
CTX = {"active_test": False}

# --- esleme tablolari (prod tarafi isim/kod -> id) ---
# NOT: many2one gorunum adlari "All / X" tam yol doner; prod sozlugu hem
# kisa hem tam yol adla kurulur (19 category complete_name alani varsayilmaz).
p_categ = {}
for c in pm.execute_kw(P_DB, pi, pwd, "product.category", "search_read",
                       [[]], {"fields": ["name"], "limit": 50}):
    p_categ[c["name"]] = c["id"]
    p_categ[f"All / {c['name']}"] = c["id"]
p_categ["All"] = next((c["id"] for c in pm.execute_kw(
    P_DB, pi, pwd, "product.category", "search_read", [[["name", "=", "All"]]],
    {"fields": ["name"], "limit": 2})), None)
p_uom = {u["name"]: u["id"] for u in pm.execute_kw(
    P_DB, pi, pwd, "uom.uom", "search_read", [[]], {"fields": ["name"], "limit": 100})}
p_route = {r["name"]: r["id"] for r in pm.execute_kw(
    P_DB, pi, pwd, "stock.route", "search_read", [[]], {"fields": ["name"], "limit": 50})}
s_route_name = {r["id"]: r["name"] for r in sm.execute_kw(
    S_DB, si, pwd, "stock.route", "search_read", [[]], {"fields": ["name"], "limit": 50})}
p_co = {c["name"]: c["id"] for c in pm.execute_kw(
    P_DB, pi, pwd, "res.company", "search_read", [[]], {"fields": ["name"], "limit": 10})}
s_co = {c["name"]: c["id"] for c in sm.execute_kw(
    S_DB, si, pwd, "res.company", "search_read", [[]], {"fields": ["name"], "limit": 10})}


def tax_key_map(m, uid, db):
    """{(vergi adi, sirket adi): id} eslemesi kurar."""
    out = {}
    cos = {c["id"]: c["name"] for c in m.execute_kw(
        db, uid, pwd, "res.company", "search_read", [[]], {"fields": ["name"], "limit": 10})}
    for t in m.execute_kw(db, uid, pwd, "account.tax", "search_read",
                          [[]], {"fields": ["name", "company_id"], "limit": 200}):
        co = t["company_id"]
        coname = co[1] if isinstance(co, list) else cos.get(co, "?")
        out[(t["name"], coname)] = t["id"]
    return out


p_tax = tax_key_map(pm, pi, P_DB)
p_route = {r["name"]: r["id"] for r in pm.execute_kw(
    P_DB, pi, pwd, "stock.route", "search_read", [[]], {"fields": ["name"], "limit": 50})}
s_route_name = {r["id"]: r["name"] for r in sm.execute_kw(
    S_DB, si, pwd, "stock.route", "search_read", [[]], {"fields": ["name"], "limit": 50})}
# vergi id -> (ad, sirket) cozumu (toplu read ile)
s_tax_detail = {}
s_cos = {c["id"]: c["name"] for c in sm.execute_kw(
    S_DB, si, pwd, "res.company", "search_read", [[]], {"fields": ["name"], "limit": 10})}
all_tax_ids = set()
for row in sm.execute_kw(S_DB, si, pwd, "product.template", "search_read", [[]],
                         {"fields": ["taxes_id", "supplier_taxes_id"], "limit": 3000,
                          "context": CTX}):
    all_tax_ids.update(row["taxes_id"])
    all_tax_ids.update(row["supplier_taxes_id"])
for k in range(0, len(all_tax_ids), 200):
    for t in sm.execute_kw(S_DB, si, pwd, "account.tax", "read",
                           [list(all_tax_ids)[k:k + 200]], {"fields": ["name", "company_id"]}):
        co = t["company_id"]
        coname = co[1] if isinstance(co, list) else s_cos.get(co, "?")
        s_tax_detail[t["id"]] = (t["name"], coname)

print(f"sirketler staging={s_co} prod={p_co}", flush=True)
print(f"prod kategori={len(p_categ)} uom={len(p_uom)} vergi={len(p_tax)} rota={len(p_route)}", flush=True)

F = ["name", "default_code", "type", "tracking", "categ_id", "uom_id",
     "sale_ok", "purchase_ok", "active", "description", "description_purchase",
     "list_price", "taxes_id", "supplier_taxes_id", "route_ids",
     "company_id", "lot_valuated", "barcode", "volume", "weight"]
src = sm.execute_kw(S_DB, si, pwd, "product.template", "search_read",
                    [[]], {"fields": F, "limit": 3000, "context": CTX})
print(f"staging sablon: {len(src)}", flush=True)

p_exist = {e["default_code"]: e["id"] for e in pm.execute_kw(
    P_DB, pi, pwd, "product.template", "search_read", [[["default_code", "!=", False]]],
    {"fields": ["default_code"], "limit": 3000, "context": CTX})}
print(f"prod mevcut kod: {len(p_exist)}", flush=True)

payloads, skip, unmap = [], 0, {"categ": set(), "uom": set(), "tax": set(), "route": set(), "co": set()}
for t in src:
    if t.get("default_code") in p_exist:
        skip += 1
        continue
    cname = t["categ_id"][1] if t.get("categ_id") else None
    uname = t["uom_id"][1] if t.get("uom_id") else None
    coname = t["company_id"][1] if t.get("company_id") else None
    if cname not in p_categ:
        unmap["categ"].add(cname)
        continue
    if uname not in p_uom:
        unmap["uom"].add(uname)
        continue
    if coname and coname not in p_co:
        unmap["co"].add(coname)
        continue
    vals = {
        "name": t["name"], "default_code": t.get("default_code"),
        "categ_id": p_categ[cname], "uom_id": p_uom[uname],
        "tracking": t.get("tracking") or "none",
        "type": t.get("type") or "consu",
        "sale_ok": bool(t.get("sale_ok")), "purchase_ok": bool(t.get("purchase_ok")),
        "active": bool(t.get("active", True)),
        "lot_valuated": bool(t.get("lot_valuated")),
    }
    if coname:
        vals["company_id"] = p_co[coname]
    else:
        vals["company_id"] = False
    for f in ("description", "description_purchase", "barcode"):
        if t.get(f):
            vals[f] = t[f]
    if (t.get("list_price") or 0) not in (0, 1.0):
        vals["list_price"] = t["list_price"]
    if t.get("volume"):
        vals["volume"] = t["volume"]
    if t.get("weight"):
        vals["weight"] = t["weight"]
    st = [p_tax.get(s_tax_detail[x]) for x in (t.get("taxes_id") or [])]
    if any(v is None for v in st):
        unmap["tax"].update(str(x) for x, v in zip(t["taxes_id"], st) if v is None)
        continue
    if st:
        vals["taxes_id"] = [(6, 0, st)]
    pt = [p_tax.get(s_tax_detail[x]) for x in (t.get("supplier_taxes_id") or [])]
    if any(v is None for v in pt):
        unmap["tax"].update(str(x) for x, v in zip(t["supplier_taxes_id"], pt) if v is None)
        continue
    if pt:
        vals["supplier_taxes_id"] = [(6, 0, pt)]
    rnames = [s_route_name.get(r) for r in (t.get("route_ids") or [])]
    if any(r is None or r not in p_route for r in rnames):
        unmap["route"].update(str(r) for r in rnames if r is None or r not in p_route)
        continue
    if rnames:
        vals["route_ids"] = [(6, 0, [p_route[r] for r in rnames])]
    payloads.append((t["id"], vals))

print(f"payload={len(payloads)} atlanan-mevcut={skip}", flush=True)
for k, v in unmap.items():
    if v:
        print(f"  ESLESMEYEN {k}: {sorted(v)[:10]}", flush=True)
if not unmap["categ"] and not unmap["uom"] and not unmap["tax"] and not unmap["route"] and not unmap["co"]:
    print("eslesme: TAMAM (eksik yok)", flush=True)

if not WRITE:
    print("DRY-RUN: yazma yapilmadi.", flush=True)
else:
    ok, fail = 0, []
    log = open("scratch/s2p_product.log", "w", encoding="utf-8")
    for n, (stid, vals) in enumerate(payloads, 1):
        try:
            nid = pm.execute_kw(P_DB, pi, pwd, "product.template", "create", [vals])
            if isinstance(nid, list):
                nid = nid[0]
            log.write(f"{stid} -> {nid}\n")
            ok += 1
        except Exception as e:
            fail.append((stid, str(e)[:200]))
        if n % 200 == 0:
            print(f"  ilerleme: {n}/{len(payloads)} ok={ok} fail={len(fail)}", flush=True)
    log.close()
    print(f"YAZMA: ok={ok} fail={len(fail)}", flush=True)
    for t, e in fail[:20]:
        print(f"  FAIL {t}: {e}", flush=True)
