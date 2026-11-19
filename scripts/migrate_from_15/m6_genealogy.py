"""M6 genealogy: 15 done-MO consumption + receipts -> 19 archive lines.

Kapsam: 15'te bitmis lot ureten done MO'larin tuketim satirlari
(~25.5k) + uretim-disi lotlarin en son girisi (~1.9k). Hedef model
`matiamobility.lot.genealogy` (stok etkisi yok, salt arsiv).

Kullanim: py -3 scripts/migrate_from_15/m6_genealogy.py [--prod] [--write]
Log: scratch/m6_genealogy_<target>.log  (resume: 15ml:<id> / 15rc:<id>)
"""

import io
import os
import sys
import zipfile
import xmlrpc.client

WRITE = "--write" in sys.argv
TARGET = "staging" if "--prod" not in sys.argv else "prod"
BASE = {"staging": "https://test-matia.cloudpepper.site",
        "prod": "https://matia.cloudpepper.site"}[TARGET]
DB = {"staging": "test-matia", "prod": "matia.cloudpepper.site"}[TARGET]
NN = chr(92) + "N"

u15 = os.environ.get("MATIA_ODOO_URL", "").rstrip("/")
user = os.environ.get("MATIAMOBILITY_ODOO_USERNAME", "")
pwd = os.environ.get("MATIAMOBILITY_ODOO_PASSWORD", "")
# 15 canli kapali (soguk arsiv); tek kaynak yerel dump.zip. 15 XML-RPC yok.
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


def isnull(val):
    """COPY NULL belirteci mi?"""
    return val in (NN, "")


# ---------- 15 dump: header-driven tek pas ----------
print("15 dump okunuyor...", flush=True)
var2t, var_code15 = {}, {}
lot_prod, lot_names, lot_co15, co15 = {}, {}, {}, {}
mo_done = {}  # mo15 -> {name, lot, date, co}
cons_lines = []  # (ml15, mo15, prod15, qty, uom15, lot15, date)
rec_lines = []  # (ml15, lot15, prod15, qty, uom15, date, pick15)
pick_map, uom_name, loc_usage = {}, {}, {}
mode, cols = None, []
with zipfile.ZipFile("matia15_backup/matia.odoobulut.com.zip") as zf:
    with zf.open("dump.sql") as raw:
        for bline in io.TextIOWrapper(raw, encoding="utf-8", errors="replace"):
            line = bline.rstrip("\n")
            if line.startswith("COPY public."):
                tbl = line[len("COPY public."):line.index(" (")]
                wanted = {
                    "product_product": "pp",
                    "stock_production_lot": "lot",
                    "mrp_production": "mo",
                    "stock_move_line": "ml",
                    "stock_picking": "pick",
                    "uom_uom": "uom",
                    "stock_location": "loc",
                    "res_company": "co",
                }
                if tbl in wanted:
                    mode = wanted[tbl]
                    cols = [c.strip().strip('"')
                            for c in line[line.index("(") + 1:line.rindex(")")].split(",")]
                else:
                    mode, cols = None, []
                continue
            if line == "\\.":
                mode, cols = None, []
                continue
            if not mode:
                continue
            p = line.split("\t")
            if mode == "pp":
                var2t[int(p[cols.index("id")])] = int(
                    p[cols.index("product_tmpl_id")])
                var_code15[int(p[cols.index("id")])] = p[cols.index(
                    "default_code")]
            elif mode == "lot":
                lot_prod[int(p[cols.index("id")])] = int(
                    p[cols.index("product_id")])
                lot_names[int(p[cols.index("id")])] = p[cols.index("name")]
                lot_co15[int(p[cols.index("id")])] = int(
                    p[cols.index("company_id")])
            elif mode == "mo":
                if p[cols.index("state")] != "done":
                    continue
                lot = p[cols.index("lot_producing_id")]
                mo_done[int(p[cols.index("id")])] = {
                    "name": p[cols.index("name")],
                    "lot": None if isnull(lot) else int(lot),
                    "date": (p[cols.index("date_finished")] or "")[:10] or None,
                }
            elif mode == "ml":
                if p[cols.index("state")] != "done":
                    continue
                prod = p[cols.index("production_id")]
                lot = p[cols.index("lot_id")]
                rec = {
                    "id": int(p[cols.index("id")]),
                    "mo": None if isnull(prod) else int(prod),
                    "prod": int(p[cols.index("product_id")]),
                    "qty": float(p[cols.index("qty_done")] or 0.0),
                    "uom": int(p[cols.index("product_uom_id")]),
                    "lot": None if isnull(lot) else int(lot),
                    "date": (p[cols.index("date")] or "")[:10] or None,
                    "pick": p[cols.index("picking_id")],
                    "ref": p[cols.index("reference")],
                }
                if rec["mo"] in mo_done:
                    cons_lines.append(rec)
                elif rec["lot"] is not None and rec["mo"] is None:
                    rec["pick"] = None if isnull(rec["pick"]) else int(rec["pick"])
                    rec_lines.append(rec)
            elif mode == "pick":
                pid = int(p[cols.index("id")])
                part = p[cols.index("partner_id")]
                pick_map[pid] = {
                    "name": p[cols.index("name")],
                    "partner": None if isnull(part) else int(part),
                }
            elif mode == "uom":
                uom_name[int(p[cols.index("id")])] = p[cols.index("name")]
            elif mode == "loc":
                loc_usage[int(p[cols.index("id")])] = p[cols.index("usage")]
            elif mode == "co":
                co15[int(p[cols.index("id")])] = p[cols.index("name")]

print(f"15: varyant={len(var2t)} lot={len(lot_prod)} done-MO={len(mo_done)} "
      f"tuketim={len(cons_lines)} giris={len(rec_lines)}", flush=True)

# bitmis lotu olan done MO'lar (tuketim bagi kurulabilen)
mo_with_lot = {m: d for m, d in mo_done.items() if d["lot"] is not None}
print(f"15: bitmis-lotlu done-MO={len(mo_with_lot)}", flush=True)

ONLY15 = set()
for _a in sys.argv:
    if _a.startswith("--only15"):
        ONLY15 = {int(x) for x in _a.split("=", 1)[1].split(",") if x}
if ONLY15:
    print(f"pilot: yalniz 15 lotlar {sorted(ONLY15)}", flush=True)


def triple_lotmap(need15):
    """15 lot -> 19 lot: (ad, urun-kodu, sirket-adi) birebir eslesme.

    m2_lot_*.log ID haritalari bayat olabilir (eski DB halinden kalma);
    ad-urun-sirket uclusu her iki tarafta da tektir (staging olcumu:
    3946/3951 birebir, 0 cakisma).
    """
    co19 = {c["id"]: c["name"] for c in m19.execute_kw(
        DB, i19, pwd, "res.company", "search_read", [[]],
        {"fields": ["name"]})}
    want = {}
    for lid in need15:
        var = lot_prod.get(lid)
        want[lid] = (lot_names.get(lid, "?"),
                     var_code15.get(var, "") if var else "",
                     co15.get(lot_co15.get(lid), "?"))
    names = sorted({n for n, _c, _o in want.values()})
    found = {}
    for k in range(0, len(names), 200):
        for r in m19.execute_kw(
                DB, i19, pwd, "stock.lot", "search_read",
                [[["name", "in", names[k:k + 200]]]],
                {"fields": ["name", "product_id", "company_id"], "limit": 1000,
                 "context": {"active_test": False}}):
            pv = r["product_id"][0] if r.get("product_id") else None
            co = r["company_id"][1] if r.get("company_id") else "?"
            found.setdefault(r["name"], []).append((r["id"], pv, co))
    pvars = sorted({pv for lst in found.values() for _i, pv, _c in lst if pv})
    pvcode, pvco = {}, {}
    for k in range(0, len(pvars), 300):
        for v in m19.execute_kw(DB, i19, pwd, "product.product", "read",
                                [pvars[k:k + 300], ["default_code"]],
                                {"context": {"active_test": False}}):
            pvcode[v["id"]] = v.get("default_code") or ""
    out, amb = {}, 0
    for lid, (nm, code, conm) in want.items():
        cands = [pid for pid, pv, co in found.get(nm, [])
                 if pvcode.get(pv, "") == code and co == conm]
        if len(cands) == 1:
            out[lid] = cands[0]
        elif len(cands) > 1:
            amb += 1
    print(f"lot eslesme: {len(out)}/{len(want)} cakisma={amb}", flush=True)
    return out


# ---------- 19 haritalar ----------
tlog = load_map("scratch/m2_import_staging.log")
plog = load_map("scratch/m4_import_staging.log")


if TARGET == "prod":
    from_map = load_map("scratch/s2p_product.log")
    from_p = load_map("scratch/s2p_partner.log")
    tlog = {a: from_map[b] for a, b in tlog.items() if b in from_map}
    plog = {a: from_p[b] for a, b in plog.items() if b in from_p}

_needed = set()
for _d in mo_with_lot.values():
    if _d["lot"] is not None:
        _needed.add(_d["lot"])
for _r in cons_lines:
    if _r["lot"] is not None:
        _needed.add(_r["lot"])
for _r in rec_lines:
    if _r["lot"] is not None:
        _needed.add(_r["lot"])
if ONLY15:
    _keep = set(ONLY15)
    _keep |= {_r["lot"] for _r in cons_lines
              if _r["mo"] in mo_with_lot
              and mo_with_lot[_r["mo"]]["lot"] in _keep
              and _r["lot"] is not None}
    _needed &= _keep | set(ONLY15)
lotmap = triple_lotmap(_needed)
print(f"19: lot-harita={len(lotmap)} urun-harita={len(tlog)} "
      f"ortak-harita={len(plog)}", flush=True)

# varyant cozumu: KOD-bazli (tlog sablon haritasi bayat cikti).
# 15 default_code -> 19 product.product (tuketim kodlarinda birebir).
need_codes = sorted({var_code15[v] for v in var2t if var_code15.get(v)})
code19 = {}
for k in range(0, len(need_codes), 200):
    for r in m19.execute_kw(DB, i19, pwd, "product.product", "search_read",
                            [[["default_code", "in", need_codes[k:k + 200]]]],
                            {"fields": ["default_code"], "limit": 500,
                             "context": {"active_test": False}}):
        code19.setdefault(r.get("default_code") or "", r["id"])
print(f"19: kod-cozum={len(code19)}/{len(need_codes)}", flush=True)
uom19 = {u["name"]: u["id"] for u in m19.execute_kw(
    DB, i19, pwd, "uom.uom", "search_read", [[]],
    {"fields": ["name"], "limit": 100})}

# bitmis lotlarin 19 sirketi (kural kapsami)
need_lots = sorted({lotmap[d["lot"]] for d in mo_with_lot.values()
                    if d["lot"] in lotmap})
lot_co19 = {}
for k in range(0, len(need_lots), 300):
    for r in m19.execute_kw(DB, i19, pwd, "stock.lot", "search_read",
                            [[["id", "in", need_lots[k:k + 300]]]],
                            {"fields": ["company_id"], "limit": 400,
                             "context": {"active_test": False}}):
        co = r.get("company_id")
        lot_co19[r["id"]] = co[0] if co else False
print(f"19: uom={len(uom19)} "
      f"bitmis-lot sirketi={len(lot_co19)}", flush=True)

# ---------- payload ----------
import collections
payloads, skip = [], collections.Counter()
mo_name = {m: d["name"] for m, d in mo_with_lot.items()}
for r in cons_lines:
    if r["mo"] not in mo_with_lot:
        skip["mo-lotsuz"] += 1
        continue
    fin15 = mo_with_lot[r["mo"]]["lot"]
    if ONLY15 and fin15 not in ONLY15:
        skip["pilot-disi"] += 1
        continue
    if fin15 is None or fin15 not in lotmap:
        skip["bitmis-lot-yok"] += 1
        continue
    fin19 = lotmap[fin15]
    if fin19 not in lot_co19:
        skip["bitmis-lot-19yok"] += 1
        continue
    # mamulun kendi uretim satiri degil, tuketim satiri (bitmis lot eslesirse atla)
    if r["lot"] == fin15:
        skip["mamul-satiri"] += 1
        continue
    if r["qty"] == 0.0 and r["lot"] is None:
        skip["sifir-lotsuz"] += 1
        continue
    t19 = code19.get(var_code15.get(r["prod"], ""))
    if not t19:
        skip["urun-yok"] += 1
        continue
    vals = {"finished_lot_id": fin19, "kind": "manufactured",
            "component_product_id": t19,
            "quantity": r["qty"],
            "source_ref_15": f"15:{mo_name[r['mo']]}",
            "company_id": lot_co19[fin19]}
    if r["lot"] is not None:
        if r["lot"] not in lotmap:
            skip["bilesen-lot-yok"] += 1
            continue
        vals["component_lot_id"] = lotmap[r["lot"]]
    uname = uom_name.get(r["uom"])
    if uname and uname in uom19:
        vals["product_uom_id"] = uom19[uname]
    else:
        skip["uom-eslesmedi"] += 1
    date = mo_with_lot[r["mo"]]["date"] or r["date"]
    if date:
        vals["source_date_15"] = date
    payloads.append((f"ml:{r['id']}", vals))

# giris: lot basina en son uretim-disi giris
by_lot = {}
for r in rec_lines:
    if r["lot"] not in lotmap:
        skip["giris-lot-yok"] += 1
        continue
    prev = by_lot.get(r["lot"])
    if prev is None or (r["date"] or "") >= (prev["date"] or ""):
        by_lot[r["lot"]] = r
for lot15, r in by_lot.items():
    if ONLY15 and lot15 not in ONLY15:
        skip["pilot-disi"] += 1
        continue
    if lot15 not in lotmap:
        skip["giris-lot-yok"] += 1
        continue
    vals = {"finished_lot_id": lotmap[lot15], "kind": "receipt",
            "quantity": r["qty"],
            "company_id": False,  # asagida bitmis lot sirketiyle dolar
            "source_ref_15": f"15:{r['ref'] or '?'}",
            "source_date_15": r["date"]}
    if r["pick"] in pick_map:
        vals["source_ref_15"] = f"15:{pick_map[r['pick']]['name']}"
        # yalniz giris (IN) teslimatinda tedarikci bagla; cikis/iade
        # (OUT/INT) mustere/transferdir, "Supplier" etiketi yanlis olur
        if "/IN/" in pick_map[r["pick"]]["name"]:
            part15 = pick_map[r["pick"]]["partner"]
            if part15 in plog:
                vals["partner_id"] = plog[part15]
            else:
                skip["tedarikci-harita-yok"] += 1
        else:
            skip["musteri-satir"] += 1
    uname = uom_name.get(r["uom"])
    if uname and uname in uom19:
        vals["product_uom_id"] = uom19[uname]
    payloads.append((f"rc:{r['id']}", vals))

# giris satirlarinda sirket: bitmis lotun 19 sirketi
need_rc = sorted({v["finished_lot_id"] for k, v in payloads
                   if k.startswith("rc:")})
rc_co = {}
for k in range(0, len(need_rc), 500):
    for r in m19.execute_kw(DB, i19, pwd, "stock.lot", "search_read",
                            [[["id", "in", need_rc[k:k + 500]]]],
                            {"fields": ["company_id"], "limit": 600,
                             "context": {"active_test": False}}):
        co = r.get("company_id")
        rc_co[r["id"]] = co[0] if co else False
fixed, drop = 0, 0
kept = []
for k, v in payloads:
    if k.startswith("rc:"):
        co = rc_co.get(v["finished_lot_id"])
        if not co:
            drop += 1
            continue
        v["company_id"] = co
        fixed += 1
    kept.append((k, v))
payloads = kept
print(f"payload={len(payloads)} atlanan={dict(skip)} giris-sirket-drop={drop}",
      flush=True)

# ---------- FK dogrulama (harita taze degilse: silinmis ortak/lot) ----------
# plog/lotmap yazildiktan sonra 19'da silinen kayitlar olabilir; varligi
# batch okumayla dogrula, eksigi null'a cek (satir degerini korur).
ref_lots, ref_parts = set(), set()
for _k, _v in payloads:
    ref_lots.add(_v["finished_lot_id"])
    if _v.get("component_lot_id"):
        ref_lots.add(_v["component_lot_id"])
    if _v.get("partner_id"):
        ref_parts.add(_v["partner_id"])
have_lots, have_parts = set(), set()
for _ids, _model, _out in ((ref_lots, "stock.lot", have_lots),
                           (ref_parts, "res.partner", have_parts)):
    _ids = sorted(_ids)
    for k in range(0, len(_ids), 500):
        for _r in m19.execute_kw(DB, i19, pwd, _model, "search_read",
                                 [[["id", "in", _ids[k:k + 500]]]],
                                 {"fields": ["id"], "limit": 600,
                                  "context": {"active_test": False}}):
            _out.add(_r["id"])
vfy = collections.Counter()
for _k, _v in payloads:
    if _v["finished_lot_id"] not in have_lots:
        _v["_drop"] = True
        vfy["bitmis-lot-19yok"] += 1
        continue
    if _v.get("component_lot_id") and _v["component_lot_id"] not in have_lots:
        _v["component_lot_id"] = None
        vfy["bilesen-lot-19yok"] += 1
    if _v.get("partner_id") and _v["partner_id"] not in have_parts:
        del _v["partner_id"]
        vfy["tedarikci-19yok"] += 1
payloads = [(_k, _v) for _k, _v in payloads if not _v.pop("_drop", False)]
print(f"FK-dogrulama: lot={len(have_lots)}/{len(ref_lots)} "
      f"ortak={len(have_parts)}/{len(ref_parts)} duzeltme={dict(vfy)}",
      flush=True)

if not WRITE:
    print("DRY-RUN: yazma yapilmadi.", flush=True)
else:
    done = set()
    try:
        with open(f"scratch/m6_genealogy_{TARGET}.log", encoding="utf-8") as f:
            for line in f:
                done.add(line.strip().split(" -> ")[0])
    except FileNotFoundError:
        pass
    todo = [(k, v) for k, v in payloads if k not in done]
    print(f"resume: {len(done)} yazilmis, {len(todo)} kaldi", flush=True)
    log = open(f"scratch/m6_genealogy_{TARGET}.log", "a", encoding="utf-8")
    if not ONLY15:
        # uzlasma: kill/restart tampon kaybi yuzunden DB'de olup logda
        # olmayan satirlar olabilir. Tek isparcasi sira garanti eder:
        # islenmis ama loglanmamis satirlar todo'nun BASINDADIR.
        have = m19.execute_kw(DB, i19, pwd, "matiamobility.lot.genealogy",
                              "search_count", [[]])
        gap = have - len(done)
        if gap > 0:
            print(f"uzlasma: DB'de {have}, logda {len(done)} -> "
                  f"ilk {gap} todo satiri yazilmis sayiliyor", flush=True)
            for k, _v in todo[:gap]:
                log.write(f"{k} -> RECOVERED\n")
                done.add(k)
            log.flush()
            todo = todo[gap:]
            print(f"uzlasma sonrasi: {len(todo)} kaldi", flush=True)
        elif gap < 0:
            print(f"UYARI: DB'de {have} satir, logda {len(done)} kayit; "
                  f"{-gap} satir eksik (silinmis olabilir), resume atlar!",
                  flush=True)
    ok, fail = 0, []
    for n, (key, vals) in enumerate(todo, 1):
        try:
            nid = m19.execute_kw(DB, i19, pwd, "matiamobility.lot.genealogy",
                                 "create", [vals])
            if isinstance(nid, list):
                nid = nid[0]
            log.write(f"{key} -> {nid}\n")
            log.flush()
            ok += 1
        except Exception as e:
            fail.append((key, str(e)[:150]))
        if n % 500 == 0:
            print(f"  ilerleme: {n}/{len(todo)} ok={ok} fail={len(fail)}",
                  flush=True)
    log.close()
    print(f"YAZMA: ok={ok} fail={len(fail)}", flush=True)
    for t, e in fail[:10]:
        print(f"  FAIL {t}: {e}", flush=True)
