"""M2 supplierinfo + pricelist import: 15 -> 19 (staging/prod). Varsayilan dry-run.

Kapsam (kullanici onayli):
- supplierinfo: 1563 satirdan 1549 tasinir; 14 satir duser (7 tasinmaz-urun +
  7 master-disi arsiv urun). Urun eslesmesi yoksa satir atlanir.
- pricelist: 2 aktif liste (TRY 2 satir, USD 121 satir), hepsi sabit fiyat;
  arsiv liste + ~177 arsiv satir tasinmaz. 15'teki tutarsiz etiket
  (3_global + urun dolu) 19'da 1_product olarak yazilir.
- 19'da `product.supplierinfo.product_uom_id` VARDIR (writable) ->
  15 `product_uom` adi 19 id'sine cevrilip yazilir (m/kg->mm/g hatasi
  duzeltmesi, 2026-11-07). `delay` her zaman yazilir (0 dahil);
  `product_code` varsa tasinir.

Kullanim:
  py -3 scripts/migrate_from_15/m2_supp_price.py              # staging dry-run
  py -3 scripts/migrate_from_15/m2_supp_price.py --write      # staging yazar
  py -3 scripts/migrate_from_15/m2_supp_price.py --prod       # prod dry-run
  py -3 scripts/migrate_from_15/m2_supp_price.py --prod --write
Loglar: scratch/m2_supp_<target>.log, scratch/m2_pl_<target>.log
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
    # 15 -> staging -> prod zinciri kurulur
    s2p_p = load_map("scratch/s2p_partner.log")
    s2p_t = load_map("scratch/s2p_product.log")
    plog = {a: s2p_p[b] for a, b in plog.items() if b in s2p_p}
    tlog = {a: s2p_t[b] for a, b in tlog.items() if b in s2p_t}
    # zincir-disi: staging'de atlanan klon-orijinaller (sirket kartlari 1/6)
    # prod'da ayni ID ile mevcuttur; 15'teki karsiliklari ad ile baglanir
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
print(f"partner-eslesme: {len(plog)}, urun-eslesme: {len(tlog)}", flush=True)

# stale partner tamiri: M4 temizliginde silinen kopyalar yerine ayni addaki
# gercek kart bulunur (15pid 1->TR sirket, 12->US sirket gibi); bulunamazsa
# satir duser. Urun tarafinda stale yok (dog-rulanmis).
sexist = set(m19.execute_kw(DB, i19, pwd, "res.partner", "search", [[]],
                            {"context": {"active_test": False}, "limit": 5000}))
stale_pids = sorted({a for a, b in plog.items() if b not in sexist})
fixed, dropped_p = 0, []
if stale_pids:
    names15 = {r["id"]: r["name"] for r in m15.execute_kw(
        d15, i15, p15, "res.partner", "read", [stale_pids], {"fields": ["name"]})}
    for pid in stale_pids:
        cand = m19.execute_kw(DB, i19, pwd, "res.partner", "search_read",
                              [[["name", "=", names15[pid]]]],
                              {"fields": ["name"], "limit": 2,
                               "context": {"active_test": False}})
        if cand:
            plog[pid] = cand[0]["id"]
            fixed += 1
        else:
            dropped_p.append(pid)
print(f"stale-partner: {len(stale_pids)} tamir={fixed} dusen={len(dropped_p)}", flush=True)

co19 = {c["name"]: c["id"] for c in m19.execute_kw(
    DB, i19, pwd, "res.company", "search_read", [[]],
    {"fields": ["name"], "limit": 10})}
co15 = {}
for c in m15.execute_kw(d15, i15, p15, "res.company", "search_read", [[]],
                        {"fields": ["name"], "limit": 10}):
    if c["name"] in co19:
        co15[c["id"]] = co19[c["name"]]
print(f"sirket eslesme: {len(co15)}", flush=True)

cur19 = {c["name"]: c["id"] for c in m19.execute_kw(
    DB, i19, pwd, "res.currency", "search_read", [[]],
    {"fields": ["name"], "limit": 100})}

# ---------- supplierinfo ----------
si = m15.execute_kw(d15, i15, p15, "product.supplierinfo", "search_read", [[]],
                    {"fields": ["name", "product_tmpl_id", "price", "min_qty",
                                "delay", "currency_id", "company_id",
                                "date_start", "date_end", "sequence",
                                "product_uom", "product_code"],
                     "limit": 3000, "context": {"active_test": False}})
print(f"15 supplierinfo: {len(si)}", flush=True)
uom19 = {u["name"]: u["id"] for u in m19.execute_kw(
    DB, i19, pwd, "uom.uom", "search_read", [[]],
    {"fields": ["name"], "limit": 100})}
payloads, skip = [], {"urun-yok": 0, "tedarikci-yok": 0, "para-yok": 0, "uom-yok": 0}
for s in si:
    tid = s["product_tmpl_id"][0] if s.get("product_tmpl_id") else None
    pid = s["name"][0] if s.get("name") else None
    if not tid or tid not in tlog:
        skip["urun-yok"] += 1
        continue
    if not pid or pid not in plog:
        skip["tedarikci-yok"] += 1
        continue
    cname = s["currency_id"][1] if s.get("currency_id") else None
    if cname not in cur19:
        skip["para-yok"] += 1
        continue
    v = {"partner_id": plog[pid], "product_tmpl_id": tlog[tid],
         "price": s.get("price") or 0.0, "currency_id": cur19[cname],
         "company_id": co15.get(s["company_id"][0]) if s.get("company_id") else False,
         "delay": s.get("delay") or 0}
    if s.get("min_qty"):
        v["min_qty"] = s["min_qty"]
    if s.get("product_uom") and s["product_uom"][1] in uom19:
        v["product_uom_id"] = uom19[s["product_uom"][1]]
    elif s.get("product_uom"):
        skip["uom-yok"] += 1
        continue
    if s.get("product_code"):
        v["product_code"] = s["product_code"]
    if s.get("date_start"):
        v["date_start"] = s["date_start"]
    if s.get("date_end"):
        v["date_end"] = s["date_end"]
    if s.get("sequence"):
        v["sequence"] = s["sequence"]
    payloads.append((s["id"], v))
print(f"supp payload={len(payloads)} atlanan={skip}", flush=True)

# ---------- pricelist ----------
pls = m15.execute_kw(d15, i15, p15, "product.pricelist", "search_read",
                     [[["active", "=", True]]],
                     {"fields": ["name", "currency_id"], "limit": 20})
print(f"15 aktif liste: {[(p['id'], p['name']) for p in pls]}", flush=True)
items = m15.execute_kw(d15, i15, p15, "product.pricelist.item", "search_read",
                       [[["pricelist_id", "in", [p["id"] for p in pls]],
                         ["active", "=", True]]],
                       {"fields": ["pricelist_id", "product_tmpl_id", "compute_price",
                                   "fixed_price", "min_quantity"],
                        "limit": 500})
print(f"15 aktif item: {len(items)}", flush=True)
pl_payloads = [(p["id"], {"name": p["name"],
                          "currency_id": cur19[p["currency_id"][1]],
                          "company_id": False, "active": True})
               for p in pls if p.get("currency_id") and p["currency_id"][1] in cur19]
item_payloads, item_skip = [], 0
plid15 = [p["id"] for p in pls]
for it in items:
    tid = it["product_tmpl_id"][0] if it.get("product_tmpl_id") else None
    if not tid or tid not in tlog:
        item_skip += 1
        continue
    item_payloads.append((it["id"], it["pricelist_id"][0],
                          {"applied_on": "1_product", "product_tmpl_id": tlog[tid],
                           "compute_price": "fixed",
                           "fixed_price": it.get("fixed_price") or 0.0,
                           "min_quantity": it.get("min_quantity") or 0.0}))
print(f"pl liste={len(pl_payloads)} item payload={len(item_payloads)} item-atlanan={item_skip}", flush=True)

if not WRITE:
    print("DRY-RUN: yazma yapilmadi.", flush=True)
else:
    ok, fail = 0, []
    done = set()
    try:
        with open(f"scratch/m2_supp_{TARGET}.log", encoding="utf-8") as f:
            for line in f:
                done.add(int(line.strip().split(" -> ")[0]))
    except FileNotFoundError:
        pass
    print(f"onceki turdan yazilmis: {len(done)} (atlanacak)", flush=True)
    payloads = [(sid, v) for sid, v in payloads if sid not in done]
    slog = open(f"scratch/m2_supp_{TARGET}.log", "a", encoding="utf-8")
    for n, (sid, vals) in enumerate(payloads, 1):
        try:
            nid = m19.execute_kw(DB, i19, pwd, "product.supplierinfo", "create", [vals])
            if isinstance(nid, list):
                nid = nid[0]
            slog.write(f"{sid} -> {nid}\n")
            ok += 1
        except Exception as e:
            fail.append((sid, str(e)[:200]))
        if n % 400 == 0:
            print(f"  supp ilerleme: {n}/{len(payloads)} ok={ok} fail={len(fail)}", flush=True)
    slog.close()
    print(f"SUPP YAZMA: ok={ok} fail={len(fail)}", flush=True)
    for t, e in fail[:15]:
        print(f"  FAIL {t}: {e}", flush=True)
    # listeler + satirlar (tekrar calismada mevcut liste tekrar acilmaz)
    exist_pl = {p["name"]: p["id"] for p in m19.execute_kw(
        DB, i19, pwd, "product.pricelist", "search_read", [[]],
        {"fields": ["name"], "limit": 20, "context": {"active_test": False}})}
    plmap = {}
    for pid15, vals in pl_payloads:
        if vals["name"] in exist_pl:
            plmap[pid15] = exist_pl[vals["name"]]
            continue
        try:
            nid = m19.execute_kw(DB, i19, pwd, "product.pricelist", "create", [vals])
            if isinstance(nid, list):
                nid = nid[0]
            plmap[pid15] = nid
        except Exception as e:
            fail.append((f"PL{pid15}", str(e)[:200]))
    iok = 0
    done_items = set()
    try:
        with open(f"scratch/m2_pl_{TARGET}.log", encoding="utf-8") as f:
            for line in f:
                done_items.add(int(line.strip().split(" -> ")[0]))
    except FileNotFoundError:
        pass
    item_payloads = [(iid, p15id, v) for iid, p15id, v in item_payloads if iid not in done_items]
    print(f"onceki turdan yazilmis item: {len(done_items)} (atlanacak)", flush=True)
    plogf = open(f"scratch/m2_pl_{TARGET}.log", "a", encoding="utf-8")
    for iid, pid15, vals in item_payloads:
        if pid15 not in plmap:
            fail.append((iid, "liste acilmadi"))
            continue
        vals["pricelist_id"] = plmap[pid15]
        try:
            nid = m19.execute_kw(DB, i19, pwd, "product.pricelist.item", "create", [vals])
            if isinstance(nid, list):
                nid = nid[0]
            plogf.write(f"{iid} -> {nid}\n")
            iok += 1
        except Exception as e:
            fail.append((iid, str(e)[:200]))
    plogf.close()
    print(f"PL YAZMA: liste={len(plmap)} item ok={iok} fail={len(fail)}", flush=True)
    for t, e in fail[:15]:
        print(f"  FAIL {t}: {e}", flush=True)
