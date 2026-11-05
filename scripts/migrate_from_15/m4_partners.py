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
assert i15, "15 auth fail"
m19 = xmlrpc.client.ServerProxy(f"{BASE}/xmlrpc/2/object")
i19 = xmlrpc.client.ServerProxy(f"{BASE}/xmlrpc/2/common").authenticate(DB, user, pwd, {})
assert i19, "19 auth fail"
print(f"hedef: {TARGET}", flush=True)

F = ["name", "vat", "tax_office_id", "street", "street2", "city", "zip",
     "country_id", "state_id", "phone", "mobile", "email", "website",
     "is_company", "company_type", "parent_id", "type", "active", "lang", "comment"]
src = {t["id"]: t for t in m15.execute_kw(d15, i15, p15, "res.partner", "search_read", [[]],
         {"fields": F, "limit": 3000, "context": {"active_test": False}})}
print(f"15 partner: {len(src)}", flush=True)

co19 = {}
for cc in m19.execute_kw(DB, i19, pwd, "res.country", "search_read", [[]],
                         {"fields": ["code"], "limit": 300}):
    co19[cc["code"]] = cc["id"]
co15code = {}
for t in src.values():
    if t.get("country_id") and t["country_id"][0] not in co15code:
        co15code[t["country_id"][0]] = m15.execute_kw(
            d15, i15, p15, "res.country", "read", [[t["country_id"][0]]], {"fields": ["code"]})[0]["code"]
st19 = {}
for s in m19.execute_kw(DB, i19, pwd, "res.country.state", "search_read", [[]],
                        {"fields": ["code", "country_id"], "limit": 5000}):
    cid = s["country_id"][0] if isinstance(s["country_id"], list) else s["country_id"]
    ccode = m19.execute_kw(DB, i19, pwd, "res.country", "read", [[cid]], {"fields": ["code"]})[0]["code"]
    st19[(s["code"], ccode)] = s["id"]
try:
    off19 = {o["code"]: o["id"] for o in m19.execute_kw(
        DB, i19, pwd, "l10n.tr.tax.office", "search_read", [[]], {"fields": ["code"], "limit": 2000})}
    print(f"19 vergi dairesi: {len(off19)} (modul kurulu)", flush=True)
except Exception as e:
    off19 = {}
    print(f"VERGI DAIRESI MODELI YOK (modul stagingde kurulu degil): {str(e)[:100]}", flush=True)
off15code = {}
for t in src.values():
    if t.get("tax_office_id") and t["tax_office_id"][0] not in off15code:
        rec = m15.execute_kw(d15, i15, p15, "account.tax.office", "read",
                             [[t["tax_office_id"][0]]], {"fields": ["code"]})
        off15code[t["tax_office_id"][0]] = rec[0]["code"] if rec else None

logf = f"scratch/m4_import_{TARGET}.log"
existing = {}
try:
    with open(logf, encoding="utf-8") as f:
        for line in f:
            a, b = line.strip().split(" -> ")
            existing[int(a)] = int(b)
except FileNotFoundError:
    pass

def payload(t):
    v = {"name": t["name"] or "?", "is_company": bool(t.get("is_company")),
         "company_type": "company" if t.get("is_company") else "person",
         "type": t.get("type") or "contact", "active": bool(t.get("active", True))}
    for f in ("vat", "street", "street2", "city", "zip", "phone", "email", "website"):
        if t.get(f):
            v[f] = t[f]
    if t.get("mobile") and not v.get("phone"):
        v["phone"] = t["mobile"]  # 19'da mobile alani yok
    if t.get("country_id"):
        cc = co15code.get(t["country_id"][0])
        if cc and cc in co19:
            v["country_id"] = co19[cc]
    if t.get("state_id"):
        st = m15.execute_kw(d15, i15, p15, "res.country.state", "read",
                            [[t["state_id"][0]]], {"fields": ["code", "country_id"]})[0]
        ccode = m15.execute_kw(d15, i15, p15, "res.country", "read",
                               [[st["country_id"][0]]], {"fields": ["code"]})[0]["code"]
        if (st["code"], ccode) in st19:
            v["state_id"] = st19[(st["code"], ccode)]
    if t.get("tax_office_id"):
        cd = off15code.get(t["tax_office_id"][0])
        if cd and cd in off19:
            v["x_vergi_dairesi_id"] = off19[cd]
    return v

order = sorted(src, key=lambda tid: (0 if src[tid].get("is_company") or not src[tid].get("parent_id") else 1, tid))
# kullanici onayi: v2 oneriler aynen uygulanir
dec = {}
try:
    for r in csv.DictReader(open("scratch/m4_partnerler_inceleme_v2.csv", encoding="utf-8-sig"), delimiter=";"):
        if r.get("oneri", "").strip():
            dec[int(r["id15"])] = r["oneri"].strip()
except FileNotFoundError:
    pass
print(f"karar dosyasi: {len(dec)} satir", flush=True)
if WRITE:
    idmap = dict(existing)
    ok, fail, atl = 0, [], 0
    try:
        for tid in order:
            if tid in idmap:
                continue
            o = dec.get(tid, "")
            if o == "TASINMA":
                atl += 1
                continue
            t = src[tid]
            v = payload(t)
            if o == "SIRKET":
                v["is_company"], v["company_type"] = True, "company"
            if o.startswith("ARSIV"):
                v["active"] = False
            if t.get("parent_id") and t["parent_id"][0] in idmap:
                v["parent_id"] = idmap[t["parent_id"][0]]
            try:
                nid = m19.execute_kw(DB, i19, pwd, "res.partner", "create", [v])
            except Exception as e:
                # x_vergi_dairesi_id yoksa (modul kurulu degil) alansiz dene
                if "x_vergi_dairesi_id" in str(e) and "x_vergi_dairesi_id" in v:
                    del v["x_vergi_dairesi_id"]
                    nid = m19.execute_kw(DB, i19, pwd, "res.partner", "create", [v])
                else:
                    raise
            idmap[tid] = nid
            ok += 1
    finally:
        pass
    with open(logf, "w", encoding="utf-8") as f:
        for a, b in idmap.items():
            f.write(f"{a} -> {b}\n")
    print(f"YAZMA: ok={ok} atlanan-tasinmaz={atl} fail={len(fail)}", flush=True)
    for t, e in fail[:20]:
        print(f"  FAIL {t}: {e}", flush=True)
else:
    # dry-run: eslesme raporu
    no_off, no_state, no_co = [], [], []
    for tid in order:
        t = src[tid]
        if t.get("tax_office_id"):
            cd = off15code.get(t["tax_office_id"][0])
            if not cd or cd not in off19:
                no_off.append((t["name"], t["tax_office_id"]))
    print(f"vergi-dairesi eslesmeyen: {len(no_off)}", flush=True)
    for n in no_off[:10]:
        print(f"  {n}", flush=True)
    print("DRY-RUN: yazma yapilmadi.", flush=True)
