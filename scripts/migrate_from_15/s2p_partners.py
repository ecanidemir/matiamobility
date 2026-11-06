"""S2P partner: staging res.partner -> prod (19->19). Varsayilan dry-run.

Kopya staging'den dogrudan alinir (kullanici duzenlemeleri korunur).
Iliskiler kod ile eslenir (ulke/il kodu, vergi dairesi kodu, sirket adi).
Klon-orijinaller (ayni ID + ayni ad prod'da varsa: 2 sirket ortagi, admin,
3 arsiv sistem kaydi) ATLANIR, dokunulmaz.

Kullanim:
  py -3 scripts/migrate_from_15/s2p_partners.py            # dry-run
  py -3 scripts/migrate_from_15/s2p_partners.py --write    # yazar, log: scratch/s2p_partner.log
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

F = ["name", "vat", "street", "street2", "city", "zip", "country_id",
     "state_id", "phone", "email", "website", "is_company", "company_type",
     "parent_id", "type", "active", "lang", "comment", "company_id",
     "x_vergi_dairesi_id"]
src = {t["id"]: t for t in sm.execute_kw(
    S_DB, si, pwd, "res.partner", "search_read", [[]],
    {"fields": F, "limit": 3000, "context": CTX})}
print(f"staging partner: {len(src)}", flush=True)

prod = {t["id"]: t["name"] for t in pm.execute_kw(
    P_DB, pi, pwd, "res.partner", "search_read", [[]],
    {"fields": ["name"], "limit": 3000, "context": CTX})}
print(f"prod partner: {len(prod)}", flush=True)

# klon-orijinaller: ayni ID + ayni ad -> atla
skipped_clone = {tid for tid, t in src.items()
                 if tid in prod and prod[tid] == t["name"]}
print(f"klon-orijinal atlanan: {len(skipped_clone)}", flush=True)

# --- prod esleme tablolari ---
def country_map(m, uid, db):
    return {c["code"]: c["id"] for c in m.execute_kw(
        db, uid, pwd, "res.country", "search_read", [[]],
        {"fields": ["code"], "limit": 300})}

p_co = country_map(pm, pi, P_DB)


def state_map(m, uid, db):
    """{(il kodu, ulke kodu): id} eslemesi kurar."""
    co = {c["id"]: c["code"] for c in m.execute_kw(
        db, uid, pwd, "res.country", "search_read", [[]],
        {"fields": ["code"], "limit": 300})}
    out = {}
    for s in m.execute_kw(db, uid, pwd, "res.country.state", "search_read",
                          [[]], {"fields": ["code", "country_id"], "limit": 5000}):
        cid = s["country_id"][0] if isinstance(s["country_id"], list) else s["country_id"]
        out[(s["code"], co.get(cid))] = s["id"]
    return out


p_st = state_map(pm, pi, P_DB)
try:
    p_off = {o["code"]: o["id"] for o in pm.execute_kw(
        P_DB, pi, pwd, "l10n.tr.tax.office", "search_read", [[]],
        {"fields": ["code"], "limit": 2000})}
    print(f"prod vergi dairesi: {len(p_off)} (base kurulu)", flush=True)
except Exception as e:
    p_off = {}
    print(f"prod VERGI DAIRESI YOK (once base kurulmali): {str(e)[:100]}", flush=True)
p_comp = {c["name"]: c["id"] for c in pm.execute_kw(
    P_DB, pi, pwd, "res.company", "search_read", [[]], {"fields": ["name"], "limit": 10})}

# --- staging tarafi kod cozumleri (toplu) ---
s_co_code = country_map(sm, si, S_DB)
s_co_by_id = {c["id"]: c["code"] for c in sm.execute_kw(
    S_DB, si, pwd, "res.country", "search_read", [[]],
    {"fields": ["code"], "limit": 300})}
need_st = {t["state_id"][0] for t in src.values() if t.get("state_id")}
s_st_detail = {}
for k in range(0, len(need_st), 200):
    ids = list(need_st)[k:k + 200]
    for s in sm.execute_kw(S_DB, si, pwd, "res.country.state", "read",
                           [ids], {"fields": ["code", "country_id"]}):
        cid = s["country_id"][0] if isinstance(s["country_id"], list) else s["country_id"]
        s_st_detail[s["id"]] = (s["code"], s_co_by_id.get(cid))
need_off = {t["x_vergi_dairesi_id"][0] for t in src.values() if t.get("x_vergi_dairesi_id")}
s_off_detail = {}
for k in range(0, len(need_off), 200):
    ids = list(need_off)[k:k + 200]
    if not ids:
        break
    for o in sm.execute_kw(S_DB, si, pwd, "l10n.tr.tax.office", "read",
                           [ids], {"fields": ["code"]}):
        s_off_detail[o["id"]] = o["code"]
s_comp_by_id = {c["id"]: c["name"] for c in sm.execute_kw(
    S_DB, si, pwd, "res.company", "search_read", [[]], {"fields": ["name"], "limit": 10})}

order = sorted(src, key=lambda tid: (
    0 if not src[tid].get("parent_id") else 1, tid))
payloads, skip, unmap = [], 0, {"co": set(), "st": set(), "off": set(), "comp": set()}
for tid in order:
    if tid in skipped_clone:
        skip += 1
        continue
    t = src[tid]
    v = {"name": t["name"] or "?", "is_company": bool(t.get("is_company")),
         "company_type": t.get("company_type") or ("company" if t.get("is_company") else "person"),
         "type": t.get("type") or "contact", "active": bool(t.get("active", True))}
    for f in ("vat", "street", "street2", "city", "zip", "phone", "email",
              "website", "lang", "comment"):
        if t.get(f):
            v[f] = t[f]
    if t.get("country_id"):
        cc = s_co_by_id.get(t["country_id"][0]) if isinstance(t["country_id"], list) else None
        if cc and cc in p_co:
            v["country_id"] = p_co[cc]
        else:
            unmap["co"].add(str(t["country_id"]))
            continue
    if t.get("state_id"):
        key = s_st_detail.get(t["state_id"][0])
        if key and key in p_st:
            v["state_id"] = p_st[key]
        else:
            unmap["st"].add(str(key))
            continue
    if t.get("x_vergi_dairesi_id"):
        cd = s_off_detail.get(t["x_vergi_dairesi_id"][0])
        if cd and cd in p_off:
            v["x_vergi_dairesi_id"] = p_off[cd]
        else:
            unmap["off"].add(str(cd))
            continue
    if t.get("company_id"):
        cn = s_comp_by_id.get(t["company_id"][0] if isinstance(t["company_id"], list) else t["company_id"])
        if cn and cn in p_comp:
            v["company_id"] = p_comp[cn]
        else:
            unmap["comp"].add(str(cn))
            continue
    payloads.append((tid, v))

print(f"payload={len(payloads)} atlanan-klon={skip}", flush=True)
for k, vals in unmap.items():
    if vals:
        print(f"  ESLESMEYEN {k}: {sorted(vals)[:10]}", flush=True)
if not any(unmap.values()):
    print("eslesme: TAMAM (eksik yok)", flush=True)

if not WRITE:
    print("DRY-RUN: yazma yapilmadi.", flush=True)
else:
    idmap, ok, fail = {}, 0, []
    log = open("scratch/s2p_partner.log", "w", encoding="utf-8")
    try:
        for n, (stid, vals) in enumerate(payloads, 1):
            t = src[stid]
            vv = dict(vals)
            if t.get("parent_id"):
                par = t["parent_id"][0]
                if par in idmap:
                    vv["parent_id"] = idmap[par]
                elif par in skipped_clone:
                    vv["parent_id"] = par  # klon-orijinal prod'da ayni ID ile var
                # else: ust kayit atlandiysa cocugu koksuz ac (guvenli)
            try:
                nid = pm.execute_kw(P_DB, pi, pwd, "res.partner", "create", [vv])
                if isinstance(nid, list):
                    nid = nid[0]
                idmap[stid] = nid
                log.write(f"{stid} -> {nid}\n")
                ok += 1
            except Exception as e:
                fail.append((stid, str(e)[:200]))
            if n % 100 == 0:
                print(f"  ilerleme: {n}/{len(payloads)} ok={ok} fail={len(fail)}", flush=True)
    finally:
        log.close()
    print(f"YAZMA: ok={ok} fail={len(fail)}", flush=True)
    for t, e in fail[:20]:
        print(f"  FAIL {t}: {e}", flush=True)
