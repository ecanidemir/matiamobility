# -*- coding: utf-8 -*-
"""M5: 15 manual price overrides -> 19 (matia.procurement.price.override
-> matiamobility.planning.price.override).

Stored values transfer verbatim (both sides store per-stock USD;
15 converted per-PO-UoM input at save, 19 stores per-stock input
as-is). Location-only rows (0.0 + tr/us) transfer too: they drive
buy-location scoping. Mapping is by default_code (variant ids differ
across DBs). Make/kit products keep their rows (both engines ignore
corrected for make/kit in math, same as 15).

Usage (dry-run default, zero writes):
  python scripts/migrate_from_15/m5_price_overrides.py            # staging dry-run
  python scripts/migrate_from_15/m5_price_overrides.py --write    # staging write
  python scripts/migrate_from_15/m5_price_overrides.py --prod --write   # prod write
"""
import os
import sys
import xmlrpc.client


def env(k):
    """Read a required env var (passwords never printed).

    @param k: env var name.
    @return: value.
    """
    v = os.environ.get(k, "")
    if not v:
        print("ENV-EKSIK %s" % k, flush=True)
        sys.exit(2)
    return v


def conn(base, db, user, pwd):
    """XML-RPC object proxy + uid.

    @return: (obj, uid).
    """
    common = xmlrpc.client.ServerProxy(
        base + "/xmlrpc/2/common", allow_none=False)
    uid = common.authenticate(db, user, pwd, {})
    obj = xmlrpc.client.ServerProxy(
        base + "/xmlrpc/2/object", allow_none=False)
    return obj, uid


def main():
    """Run the override migration (dry-run unless --write)."""
    args = sys.argv[1:]
    write = "--write" in args
    prod = "--prod" in args
    if prod:
        base19 = env("MATIAMOBILITY_ODOO_URL").rstrip("/")
        db19 = env("MATIAMOBILITY_ODOO_DB")
        tag19 = "PROD"
    else:
        base19 = "https://test-matia.cloudpepper.site"
        db19 = "test-matia"
        tag19 = "STAGING"
    u19 = env("MATIAMOBILITY_ODOO_USERNAME")
    p19 = env("MATIAMOBILITY_ODOO_PASSWORD")
    u15 = env("MATIA_ODOO_URL").rstrip("/")
    d15 = env("MATIA_ODOO_DB")
    w15 = env("MATIA_ODOO_USERNAME")
    q15 = env("MATIA_ODOO_PASSWORD")

    print("M5 overrides 15 -> 19 %s (write=%s)" % (tag19, write),
          flush=True)
    o15, u15id = conn(u15, d15, w15, q15)
    o19, u19id = conn(base19, db19, u19, p19)

    rows15 = o15.execute_kw(
        d15, u15id, q15, "matia.procurement.price.override",
        "search_read", [[], ["product_id", "corrected_price_usd",
                             "location"], 0, 5000], {})
    print("15 rows: %d" % len(rows15), flush=True)

    codes = {}
    for r in rows15:
        pp = r.get("product_id")
        if not pp:
            continue
        pid15 = pp[0]
        pr = o15.execute_kw(
            d15, u15id, q15, "product.product", "read",
            [[pid15], ["default_code"]], {})
        code = (pr[0].get("default_code") or "").strip() if pr else ""
        if not code:
            print("  SKIP no-code 15pid=%s" % pid15, flush=True)
            continue
        loc = (r.get("location") or "").strip().lower() or False
        if loc not in (False, "tr", "us"):
            print("  SKIP bad-loc %s %s" % (code, loc), flush=True)
            continue
        try:
            price = float(r.get("corrected_price_usd") or 0.0)
        except (TypeError, ValueError):
            price = 0.0
        if code in codes:
            print("  DUPE 15 code %s (keep last)" % code, flush=True)
        codes[code] = (price, loc)
    print("mappable codes: %d" % len(codes), flush=True)

    have = {}
    missing = []
    for code in sorted(codes):
        found = o19.execute_kw(
            db19, u19id, p19, "product.product", "search_read",
            [[["default_code", "=", code]], ["id"], 0, 5], {})
        if found:
            if len(found) > 1:
                print("  MULTI-VARIANT %s (%d), using id %s" % (
                    code, len(found), found[0]["id"]), flush=True)
            have[code] = found[0]["id"]
        else:
            missing.append(code)
    print("matched=%d missing=%d" % (len(have), len(missing)), flush=True)
    for code in missing:
        print("  MISSING-19 %s" % code, flush=True)

    existing = {}
    for rec in o19.execute_kw(
            db19, u19id, p19, "matiamobility.planning.price.override",
            "search_read", [[], ["product_id", "corrected_price_usd",
                                 "location"], 0, 5000], {}):
        pp = rec.get("product_id")
        if pp:
            existing[pp[0]] = rec
    print("19 existing overrides: %d" % len(existing), flush=True)

    created, updated, skipped = 0, 0, []
    for code in sorted(have):
        pid = have[code]
        price, loc = codes[code]
        vals = {"corrected_price_usd": price, "location": loc or False}
        rec = existing.get(pid)
        if rec and float(rec.get("corrected_price_usd") or 0.0) == price \
                and (rec.get("location") or False) == (loc or False):
            continue
        if not write:
            continue
        try:
            if rec:
                o19.execute_kw(
                    db19, u19id, p19,
                    "matiamobility.planning.price.override", "write",
                    [[rec["id"]], vals], {})
                updated += 1
            else:
                vals["product_id"] = pid
                o19.execute_kw(
                    db19, u19id, p19,
                    "matiamobility.planning.price.override", "create",
                    [vals], {})
                created += 1
        except Exception as exc:
            skipped.append((code, str(exc)[:120]))
    print("created=%d updated=%d skipped=%d (write=%s)" % (
        created, updated, len(skipped), write), flush=True)
    for code, err in skipped:
        print("  FAIL %s: %s" % (code, err), flush=True)


if __name__ == "__main__":
    main()
