"""M3 BOM import: 15 -> 19 (staging/prod). Varsayilan dry-run.

Kapsam (kullanici onayli): yalnizca AKTIF 506 BOM + satirlari + operasyonlar
+ 6 is merkezi. Arsiv 13 BOM tasinmaz. Taseronu eslesmeyen fason BOM
BEKLETILIR (yazilmaz, listelenir).

Kullanim:
  py -3 scripts/migrate_from_15/m3_bom.py                 # staging dry-run
  py -3 scripts/migrate_from_15/m3_bom.py --write         # staging yazar
  py -3 scripts/migrate_from_15/m3_bom.py --prod [--write]
Loglar: scratch/m3_wc_<target>.log, scratch/m3_bom_<target>.log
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
    """'a -> b' log dosyasini {int: int} sozluge cevirir."""
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            a, b = line.strip().split(" -> ")
            out[int(a)] = int(b)
    return out


plog = load_map("scratch/m4_import_staging.log")
tlog = load_map("scratch/m2_import_staging.log")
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

# stale partner tamiri (m2_supp_price deseni)
sexist = set(m19.execute_kw(DB, i19, pwd, "res.partner", "search", [[]],
                            {"context": {"active_test": False}, "limit": 5000}))
stale_pids = sorted({a for a, b in plog.items() if b not in sexist})
fixed = 0
for pid in stale_pids:
    nm = m15.execute_kw(d15, i15, p15, "res.partner", "read",
                        [[pid]], {"fields": ["name"]})[0]["name"]
    cand = m19.execute_kw(DB, i19, pwd, "res.partner", "search_read",
                          [[["name", "=", nm]]],
                          {"fields": ["name"], "limit": 2,
                           "context": {"active_test": False}})
    if cand:
        plog[pid] = cand[0]["id"]
        fixed += 1
print(f"partner: {len(plog)} stale-tamir={fixed}/{len(stale_pids)}, urun: {len(tlog)}", flush=True)

co19 = {c["name"]: c["id"] for c in m19.execute_kw(
    DB, i19, pwd, "res.company", "search_read", [[]], {"fields": ["name"], "limit": 10})}
co15 = {c["id"]: c["name"] for c in m15.execute_kw(
    d15, i15, p15, "res.company", "search_read", [[]], {"fields": ["name"], "limit": 10})}
uom19 = {u["name"]: u["id"] for u in m19.execute_kw(
    DB, i19, pwd, "uom.uom", "search_read", [[]], {"fields": ["name"], "limit": 100})}
uom15 = {u["id"]: u["name"] for u in m15.execute_kw(
    d15, i15, p15, "uom.uom", "search_read", [[]], {"fields": ["name"], "limit": 100})}

# ---------- is merkezleri ----------
wc15 = m15.execute_kw(d15, i15, p15, "mrp.workcenter", "search_read",
                      [[["active", "=", True]]],
                      {"fields": ["name", "company_id", "time_start", "time_stop",
                                  "time_efficiency", "capacity", "costs_hour"],
                       "limit": 50})
wc19 = {w["name"]: w["id"] for w in m19.execute_kw(
    DB, i19, pwd, "mrp.workcenter", "search_read", [[]],
    {"fields": ["name"], "limit": 50, "context": {"active_test": False}})}
print(f"15 aktif WC: {len(wc15)}, hedefte mevcut: {len(wc19)}", flush=True)
wc_missing = [w["name"] for w in wc15 if w["name"] not in wc19]
print(f"  acilacak WC: {wc_missing or 'YOK'}", flush=True)

# ---------- BOM ----------
bom = m15.execute_kw(d15, i15, p15, "mrp.bom", "search_read",
                     [[["active", "=", True]]],
                     {"fields": ["type", "product_tmpl_id", "product_qty", "product_uom_id",
                                 "company_id", "code", "picking_type_id", "consumption",
                                 "subcontractor_ids"],
                      "limit": 3000})
print(f"15 aktif BOM: {len(bom)}", flush=True)
print("  tip:", dict(collections.Counter(b["type"] for b in bom)), flush=True)
pt15 = {}
for b in bom:
    if b.get("picking_type_id"):
        pt15[b["picking_type_id"][0]] = pt15.get(b["picking_type_id"][0], b["picking_type_id"][1])
print(f"  picking-tipleri: {set(pt15.values()) or 'YOK'}", flush=True)

lines = m15.execute_kw(d15, i15, p15, "mrp.bom.line", "search_read",
                       [[["bom_id", "in", [b["id"] for b in bom]]]],
                       {"fields": ["bom_id", "product_id", "product_qty", "product_uom_id",
                                   "sequence", "operation_id"],
                        "limit": 5000})
by_bom = collections.defaultdict(list)
for ln in lines:
    by_bom[ln["bom_id"][0]].append(ln)
print(f"  satir: {len(lines)}, operasyon-bagli satir: "
      f"{sum(1 for ln in lines if ln.get('operation_id'))}", flush=True)
ops = m15.execute_kw(d15, i15, p15, "mrp.routing.workcenter", "search_read",
                     [[["bom_id", "in", [b["id"] for b in bom]]]],
                     {"fields": ["bom_id", "name", "workcenter_id", "sequence",
                                 "time_cycle", "time_mode"],
                      "limit": 1000})
by_bom_op = collections.defaultdict(list)
for o in ops:
    by_bom_op[o["bom_id"][0]].append(o)
print(f"  operasyon: {len(ops)}, operasyonlu BOM: {len(by_bom_op)}", flush=True)
byprod = m15.execute_kw(d15, i15, p15, "mrp.bom.byproduct", "search_count",
                        [[["bom_id", "in", [b["id"] for b in bom]]]])
print(f"  yan-urun satiri: {byprod}", flush=True)

# varyant cozumu (hedefte tek varyant varsayimi dogrulanir)
var_map, multi = {}, []
need19 = list({tlog[b["product_tmpl_id"][0]] for b in bom if b.get("product_tmpl_id") and b["product_tmpl_id"][0] in tlog})
for k in range(0, len(need19), 300):
    for v in m19.execute_kw(DB, i19, pwd, "product.product", "search_read",
                            [[["product_tmpl_id", "in", need19[k:k + 300]]]],
                            {"fields": ["product_tmpl_id"], "limit": 2000,
                             "context": {"active_test": False}}):
        var_map.setdefault(v["product_tmpl_id"][0], []).append(v["id"])
multi = [t for t, vs in var_map.items() if len(vs) > 1]
print(f"  hedef varyant: tek={sum(1 for vs in var_map.values() if len(vs) == 1)} "
      f"coklu={len(multi)} eslesmeyen-sablon={len(need19) - len(var_map)}", flush=True)

payloads, held, skip = [], [], collections.Counter()
for b in bom:
    tid15 = b["product_tmpl_id"][0] if b.get("product_tmpl_id") else None
    if not tid15 or tid15 not in tlog:
        skip["urun-yok"] += 1
        continue
    sub = [plog[p] for p in (b.get("subcontractor_ids") or []) if p in plog]
    miss_sub = [p for p in (b.get("subcontractor_ids") or []) if p not in plog]
    if miss_sub:
        held.append((b["id"], tid15, miss_sub))
        continue
    u = uom15.get(b["product_uom_id"][0]) if b.get("product_uom_id") else None
    if u not in uom19:
        skip["uom-yok"] += 1
        continue
    co = co15.get(b["company_id"][0]) if b.get("company_id") else None
    vals = {"product_tmpl_id": tlog[tid15], "product_qty": b.get("product_qty") or 1.0,
            "product_uom_id": uom19[u], "type": b.get("type") or "normal",
            "active": True,
            "company_id": co19.get(co) if co else False}
    if b.get("code"):
        vals["code"] = b["code"]
    if sub:
        vals["subcontractor_ids"] = [(6, 0, sub)]
    payloads.append((b["id"], vals))
print(f"BOM payload={len(payloads)} bekleyen-taseron={len(held)} atlanan={dict(skip)}", flush=True)
for bid, tid, ms_ in held[:15]:
    print(f"  BEKLEYEN BOM15={bid} urun15={tid} eksik-taseron={ms_}", flush=True)
# satir-urun kapsama kontrolu (varyant -> sablon -> tlog)
var_ids = list({ln["product_id"][0] for ln in lines if ln.get("product_id")})
var2t = {}
for k in range(0, len(var_ids), 300):
    for v in m15.execute_kw(d15, i15, p15, "product.product", "read",
                            [var_ids[k:k + 300]], {"fields": ["product_tmpl_id"]}):
        if v.get("product_tmpl_id"):
            var2t[v["id"]] = v["product_tmpl_id"][0]
line_tids = collections.Counter(var2t.get(ln["product_id"][0]) for ln in lines if ln.get("product_id"))
line_miss = {t: n for t, n in line_tids.items() if t not in tlog}
print(f"satir-urun cesidi={len(line_tids)} eslesmeyen={len(line_miss)}", flush=True)
for t, n in list(line_miss.items())[:10]:
    print(f"  SATIR-ESLESMEYEN urun15={t} satir={n}", flush=True)

if not WRITE:
    print("DRY-RUN: yazma yapilmadi.", flush=True)
