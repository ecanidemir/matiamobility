"""M2 lokasyon: 15 internal -> 19 (ebeveyn-oncelikli). NCR haric (NCR oturumu).

Kullanim: py -3 scripts/migrate_from_15/m2_locations.py [--prod] [--write]
Log: scratch/m2_loc_<target>.log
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

l15 = m15.execute_kw(d15, i15, p15, "stock.location", "search_read", [[]],
                     {"fields": ["name", "complete_name", "usage", "company_id", "active"],
                      "limit": 5000, "context": {"active_test": False}})
l19 = {l["complete_name"]: l["id"] for l in m19.execute_kw(
    DB, i19, pwd, "stock.location", "search_read", [[]],
    {"fields": ["complete_name"], "limit": 5000, "context": {"active_test": False}})}
co19 = {c["name"]: c["id"] for c in m19.execute_kw(
    DB, i19, pwd, "res.company", "search_read", [[]], {"fields": ["name"], "limit": 10})}
want = [l for l in l15
        if l.get("usage") == "internal" and l.get("active")
        and l.get("complete_name") not in l19
        and "NCR" not in (l.get("complete_name") or "")]
# esdegerlik: 15 "Physical Locations/Subcontracting Location" = 19 "Subcontracting"
for l in want:
    if l.get("complete_name") == "Physical Locations/Subcontracting Location":
        co = l["company_id"][1] if l.get("company_id") else None
        match = [lid for lid, c in ((27, 1), (26, 2)) if co19.get(co) == c]
        if match:
            l19[l["complete_name"]] = match[0]
want = [l for l in want if l.get("complete_name") not in l19]
want.sort(key=lambda l: (l["complete_name"] or "").count("/"))
print(f"acilacak: {len(want)}", flush=True)
if not WRITE:
    print("DRY-RUN: yazma yapilmadi.", flush=True)
else:
    ok, fail = 0, []
    log = open(f"scratch/m2_loc_{TARGET}.log", "a", encoding="utf-8")
    for l in want:
        full = l["complete_name"]
        parent_full = full.rsplit("/", 1)[0] if "/" in full else None
        pid = l19.get(parent_full) if parent_full else False
        if parent_full and not pid:
            fail.append((l["id"], f"ebeveyn-yok {parent_full}"))
            continue
        co = l["company_id"][1] if l.get("company_id") else None
        try:
            nid = m19.execute_kw(DB, i19, pwd, "stock.location", "create",
                                 [{"name": l["name"], "usage": "internal",
                                   "location_id": pid or False,
                                   "company_id": co19.get(co) if co else False,
                                   "active": True}])
            if isinstance(nid, list):
                nid = nid[0]
            l19[full] = nid
            log.write(f"{l['id']} -> {nid}\n")
            ok += 1
        except Exception as e:
            fail.append((l["id"], str(e)[:150]))
    log.close()
    print(f"YAZMA: ok={ok} fail={len(fail)}", flush=True)
    for t, e in fail[:15]:
        print(f"  FAIL {t}: {e}", flush=True)
