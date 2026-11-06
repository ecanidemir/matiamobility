"""S2P maliyet: staging varyant standard_price -> prod (sirket bazli).

Desen m2_costs ile ayni: admin'in sirketi degistirilip company-dependent
alan okunur/yazilir. Esleme scratch/s2p_product.log uzerinden
(staging template -> prod template), varyantlar template'e baglanir.

Kullanim:
  py -3 scripts/migrate_from_15/s2p_costs.py            # dry-run (karsilastirir)
  py -3 scripts/migrate_from_15/s2p_costs.py --write    # yazar
"""
import os
import sys
import xmlrpc.client

WRITE = "--write" in sys.argv
S_BASE, S_DB = "https://test-matia.cloudpepper.site", "test-matia"
P_BASE, P_DB = "https://matia.cloudpepper.site", "matia.cloudpepper.site"
user = os.environ.get("MATIAMOBILITY_ODOO_USERNAME", "")
pwd = os.environ.get("MATIAMOBILITY_ODOO_PASSWORD", "")
CTX = {"active_test": False}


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

tmap = {}
with open("scratch/s2p_product.log", encoding="utf-8") as f:
    for line in f:
        a, b = line.strip().split(" -> ")
        tmap[int(a)] = int(b)
print(f"sablon eslesme: {len(tmap)}", flush=True)


def set_company(m, uid, db, co):
    """Admin'in aktif sirketini degistirir (company-dependent okuma/yazma icin)."""
    m.execute_kw(db, uid, pwd, "res.users", "write", [[2], {"company_id": co}])


def variant_prices(m, uid, db, tmpl_ids):
    """{template_id: [(variant_id, price)]} dondurur (aktif sirket baglaminda)."""
    out = {}
    for k in range(0, len(tmpl_ids), 300):
        chunk = tmpl_ids[k:k + 300]
        for v in m.execute_kw(db, uid, pwd, "product.product", "search_read",
                              [[["product_tmpl_id", "in", chunk]]],
                              {"fields": ["product_tmpl_id", "standard_price"],
                               "context": CTX, "limit": 2000}):
            out.setdefault(v["product_tmpl_id"][0], []).append((v["id"], v["standard_price"]))
    return out


s_tmpl = list(tmap.keys())
p_tmpl = list(tmap.values())
diffs, missing = 0, 0
plans = []  # (prod_variant_id, price, co)
for co in (1, 2):
    set_company(sm, si, S_DB, co)
    set_company(pm, pi, P_DB, co)
    sp = variant_prices(sm, si, S_DB, s_tmpl)
    pp = variant_prices(pm, pi, P_DB, p_tmpl)
    n_plan = 0
    for stid, ptid in tmap.items():
        for _, sprice in sp.get(stid, []):
            pvars = pp.get(ptid, [])
            if not pvars:
                missing += 1
                continue
            for pvid, pprice in pvars:
                if abs((pprice or 0) - (sprice or 0)) > 1e-9:
                    diffs += 1
                    plans.append((pvid, sprice, co))
                    n_plan += 1
    print(f"sirket {co}: farkli varyant={n_plan}", flush=True)
print(f"toplam fark={diffs} eslesmeyen-varyant={missing}", flush=True)

if not WRITE:
    print("DRY-RUN: yazma yapilmadi.", flush=True)
else:
    ok, fail = 0, []
    for co in (1, 2):
        set_company(pm, pi, P_DB, co)
        todo = [(v, p) for v, p, c in plans if c == co]
        for n, (pvid, price) in enumerate(todo, 1):
            try:
                pm.execute_kw(P_DB, pi, pwd, "product.product", "write",
                              [[pvid], {"standard_price": price}])
                ok += 1
            except Exception as e:
                fail.append((pvid, str(e)[:150]))
        print(f"sirket {co}: yazilan={ok} fail={len(fail)}", flush=True)
    print(f"YAZMA: ok={ok} fail={len(fail)}", flush=True)
    for t, e in fail[:10]:
        print(f"  FAIL {t}: {e}", flush=True)

set_company(sm, si, S_DB, 1)
set_company(pm, pi, P_DB, 1)
print("sirketler TR'ye geri alindi", flush=True)
