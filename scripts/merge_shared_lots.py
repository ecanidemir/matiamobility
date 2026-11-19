"""Paylasilan lot birlestirme: ayni (ad, urun) cift kayitlari tekler.

Kural (kullanici onayli): ayni ad+urunde TR+US cift kayit varsa kazanan
secilir (once paylasimli (sirketsiz) kayit, sonra referansi cok olan,
esitlikte TR), kaybedenin tum referanslari kazanana tasinir. Silme ve
sirketsizlestirme ayri psql adimidir (bu scriptte --write bile silmez).

Kullanim: py -3 scripts/merge_shared_lots.py [--prod] [--write]
Rapor: dry-run'da grup karari + tasma sayilari.
"""

import os
import sys
import xmlrpc.client
from collections import defaultdict

WRITE = "--write" in sys.argv
TARGET = "staging" if "--prod" not in sys.argv else "prod"
BASE = {"staging": "https://test-matia.cloudpepper.site",
        "prod": "https://matia.cloudpepper.site"}[TARGET]
DB = {"staging": "test-matia", "prod": "matia.cloudpepper.site"}[TARGET]
user = os.environ.get("MATIAMOBILITY_ODOO_USERNAME", "")
pwd = os.environ.get("MATIAMOBILITY_ODOO_PASSWORD", "")
m19 = xmlrpc.client.ServerProxy(f"{BASE}/xmlrpc/2/object")
c19 = xmlrpc.client.ServerProxy(f"{BASE}/xmlrpc/2/common")
try:
    i19 = c19.authenticate(DB, user, pwd, {})
except Exception:
    i19 = c19.authenticate(DB, user, pwd)
assert i19, f"19 {TARGET} auth fail"
print(f"hedef: {TARGET} (silme YOK, sadece tasima)", flush=True)

# kalici FK'lar (wizard/transient + hesaplanmis M2M haric)
M2O = [
    "stock.move.line.lot_id",
    "stock.quant.lot_id",
    "stock.picking.lot_id",
    "stock.scrap.lot_id",
    "mrp.unbuild.lot_id",
    "product.value.lot_id",
    "matiamobility.lot.genealogy.finished_lot_id",
    "matiamobility.lot.genealogy.component_lot_id",
    "matiamobility.ncr.line.lot_id",
    "matiamobility.qc.check.lot_id",
    "matiamobility.ncr.rework.lot_id",
    "matiamobility.ncr.rework.repaired_lot_id",
    "matiamobility.ncr.rework.line.lot_id",
    "matiamobility.ncr.rework.line.removed_lot_id",
    "matiamobility.ncr.audit.line.lot_id",
]


def search_ids(model, domain, limit=0):
    """Domain'e uyan id listesi (parcali)."""
    out, off = [], 0
    while True:
        batch = m19.execute_kw(DB, i19, pwd, model, "search",
                               [domain], {"offset": off, "limit": 500,
                                          "context": {"active_test": False}})
        if not batch:
            break
        out.extend(batch)
        off += len(batch)
        if limit and len(out) >= limit:
            break
    return out


# 1) cift gruplar
lots, off = [], 0
while True:
    batch = m19.execute_kw(DB, i19, pwd, "stock.lot", "search_read", [[]],
                           {"fields": ["name", "product_id", "company_id"],
                            "limit": 1000, "offset": off,
                            "context": {"active_test": False}})
    if not batch:
        break
    lots.extend(batch)
    off += len(batch)
groups = defaultdict(list)
for r in lots:
    prod = r["product_id"][0] if r.get("product_id") else None
    co = r["company_id"][0] if r.get("company_id") else None
    groups[(r["name"], prod)].append((r["id"], co))
dups = {k: v for k, v in groups.items() if len(v) > 1}
print(f"cift grup: {len(dups)}", flush=True)
all_lot_ids = sorted({lid for v in dups.values() for lid, _c in v})

# 2) referans sayimi: read_group ile KESIN sayim (limit tuzagina dusmez)
refcount = defaultdict(int)
rg = {}
for path in M2O:
    model, field = path.rsplit(".", 1)
    try:
        groups = m19.execute_kw(
            DB, i19, pwd, model, "read_group",
            [[(field, "in", all_lot_ids)], [field, "__count"], [field]],
            {"limit": 5000, "lazy": False,
             "context": {"active_test": False}})
        for g in groups:
            key = g[field][0] if isinstance(g[field], (list, tuple)) else g[field]
            cnt = g.get("__count", 0) or 0
            rg.setdefault(path, {})[key] = cnt
            refcount[key] = refcount.get(key, 0) + cnt
    except Exception as e:
        print(f"  atla {path}: {str(e)[:100]}", flush=True)


def pick_winner(members):
    """(kazanan, kaybedenler). Paylasimli > cok referansli > TR > kucuk id."""
    best = None
    for lid, co in members:
        cand = (co is None, refcount.get(lid, 0), -(co or 99), -lid)
        if best is None or cand > best[0]:
            best = (cand, lid)
    win = best[1]
    return win, [lid for lid, _c in members if lid != win]


pairs = {}
for key, members in sorted(dups.items()):
    win, losers = pick_winner(members)
    for loser in losers:
        pairs[loser] = win
print(f"birlesecek: {len(pairs)} kaybeden -> {len(set(pairs.values()))} kazanan",
      flush=True)
expected = {p: sum(rg.get(p, {}).get(lid, 0) for lid in pairs) for p in M2O}
print(f"beklenen tasima toplami: {sum(expected.values())} satir", flush=True)

# ornek: 261103
for (nm, _p), members in sorted(dups.items()):
    if nm == "261103":
        win, losers = pick_winner(members)
        print(f"261103 uyeler={members} refler="
              f"{[(lid, refcount.get(lid, 0)) for lid, _c in members]} "
              f"kazanan={win} kaybeden={losers}", flush=True)

# 3) tasima (her FK'da kaybeden->kazanan toplu write; offset ile tuket)
moved, failed = 0, []
loser_list = sorted(pairs)
for path in M2O:
    model, field = path.rsplit(".", 1)
    rows = []
    try:
        for k in range(0, len(loser_list), 150):
            off = 0
            while True:
                batch = m19.execute_kw(
                    DB, i19, pwd, model, "search_read",
                    [[(field, "in", loser_list[k:k + 150])]],
                    {"fields": [field], "limit": 1000, "offset": off,
                     "context": {"active_test": False}})
                if not batch:
                    break
                rows.extend(batch)
                off += len(batch)
    except Exception as e:
        print(f"  atla {path}: {str(e)[:100]}", flush=True)
        continue
    by_loser, skipped = defaultdict(list), 0
    for r in rows:
        v = r[field]
        key = v[0] if isinstance(v, (list, tuple)) else v
        # bazi alanlar hesaplanmis/iliski alanidir: domain eslesir ama okunan
        # deger baska lote bakar (orn. picking). Onlari atla; kaybeden
        # bosalmazsa silme kilidi grubu durdurur (guvenli).
        if key not in pairs:
            skipped += 1
            continue
        by_loser[key].append(r["id"])
    for loser, rids in by_loser.items():
        win = pairs[loser]
        if not WRITE:
            moved += len(rids)
            continue
        for k in range(0, len(rids), 200):
            try:
                m19.execute_kw(DB, i19, pwd, model, "write",
                               [rids[k:k + 200], {field: win}])
                moved += len(rids[k:k + 200])
            except Exception as e:
                failed.append((path, loser, str(e)[:120]))
    if by_loser or skipped:
        got = sum(len(v) for v in by_loser.values())
        exp = expected.get(path)
        flag = "" if exp is None or got == exp else \
            f" UYUMSUZLUK (beklenen {exp})!"
        print(f"  {path}: {got} satir "
              f"{len(by_loser)} kaybedenden"
              + (f" (atlanmis-iliski: {skipped})" if skipped else "")
              + flag, flush=True)
print(f"TASIMA: {moved} satir (dry-run)" if not WRITE else
      f"TASIMA: ok={moved} fail={len(failed)}", flush=True)
for f_ in failed[:10]:
    print(f"  FAIL {f_}", flush=True)
