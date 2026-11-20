"""Bulk product PDF importer: local KOD.pdf files -> product.document.

Scope: attach datasheet/manual PDFs to product templates by matching the
file stem (without ``.pdf``) to ``default_code`` (Internal Reference).
New file name on the document follows the <default_code>.pdf convention.

Matching: exact case-sensitive first; case-insensitive fallback only when
exactly one template matches; empty stem, duplicate and missing matches
are skipped and reported (no write).

Skip-if-identical: when the template already holds a PDF with the same
byte size and SHA1 checksum, no new document is created.

Kullanim: py -3 scripts/import_product_pdfs.py --folder <dir> [--prod] [--write]
Log: scratch/import_product_pdfs_<target>.log (resume: STEM -> doc id)
"""

import argparse
import base64
import collections
import hashlib
import os
import sys
import xmlrpc.client

WRITE = "--write" in sys.argv
TARGET = "staging" if "--prod" not in sys.argv else "prod"
BASE = {"staging": "https://test-matia.cloudpepper.site",
        "prod": "https://matia.cloudpepper.site"}[TARGET]
DB = {"staging": "test-matia", "prod": "matia.cloudpepper.site"}[TARGET]

user = os.environ.get("MATIAMOBILITY_ODOO_USERNAME", "")
pwd = os.environ.get("MATIAMOBILITY_ODOO_PASSWORD", "")


def parse_args():
    """Command-line folder argument (flags are read from sys.argv)."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", required=True,
                        help="Local folder holding KOD.pdf files.")
    return parser.parse_args()


args = parse_args()
folder = args.folder
if not os.path.isdir(folder):
    print(f"klasor yok: {folder}", flush=True)
    sys.exit(2)

files = sorted(f for f in os.listdir(folder)
               if f.lower().endswith(".pdf")
               and os.path.isfile(os.path.join(folder, f)))
print(f"klasor: {folder} pdf-dosya={len(files)}", flush=True)

m19 = xmlrpc.client.ServerProxy(f"{BASE}/xmlrpc/2/object")
c19 = xmlrpc.client.ServerProxy(f"{BASE}/xmlrpc/2/common")
try:
    i19 = c19.authenticate(DB, user, pwd, {})
except Exception:
    i19 = c19.authenticate(DB, user, pwd)
assert i19, f"19 {TARGET} auth fail"
print(f"hedef: {TARGET}", flush=True)


def read_raw(path):
    """File bytes, or None when unreadable."""
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError:
        return None


# ---------- collect + validate ----------
items, skip = [], collections.Counter()
by_stem = collections.defaultdict(list)
for fname in files:
    stem = fname[:-4]
    by_stem[stem].append(fname)
for stem, names in sorted(by_stem.items()):
    if len(names) > 1:
        skip["dosya-tekrar"] += len(names)
        continue
    fname = names[0]
    if not stem:
        skip["bos-ad"] += 1
        continue
    raw = read_raw(os.path.join(folder, fname))
    if raw is None:
        skip["okunamadi"] += 1
        continue
    if not raw:
        skip["bos-dosya"] += 1
        continue
    if not raw.startswith(b"%PDF"):
        skip["pdf-degil"] += 1
        continue
    items.append({
        "stem": stem,
        "raw": raw,
        "sha1": hashlib.sha1(raw).hexdigest(),
        "size": len(raw),
    })
print(f"gecerli={len(items)} atlanan={dict(skip)}", flush=True)

# ---------- stem -> template (exact, then single case-insensitive) ----------
stems = sorted({it["stem"] for it in items})
code19 = {}
for k in range(0, len(stems), 200):
    for r in m19.execute_kw(DB, i19, pwd, "product.template", "search_read",
                            [[["default_code", "in", stems[k:k + 200]]]],
                            {"fields": ["default_code"], "limit": 500,
                             "context": {"active_test": False}}):
        code19.setdefault(r.get("default_code") or "", r["id"])
missing = [s for s in stems if s not in code19]
for stem in missing:
    cands = [r for r in m19.execute_kw(
        DB, i19, pwd, "product.template", "search_read",
        [[["default_code", "=ilike", stem]]],
        {"fields": ["default_code"], "limit": 10,
         "context": {"active_test": False}})
        if (r.get("default_code") or "").lower() == stem.lower()]
    if len(cands) == 1:
        code19[stem] = cands[0]["id"]
    elif not cands:
        skip["urun-yok"] += 1
    else:
        skip["urun-tekrar"] += 1
print(f"19: kod-cozum={len(code19)}/{len(stems)}", flush=True)

matched = [it for it in items if it["stem"] in code19]
for it in matched:
    it["template_id"] = code19[it["stem"]]
# document name follows the template's own code (convention <code>.pdf)
tids = sorted({it["template_id"] for it in matched})
real_code = {}
for k in range(0, len(tids), 500):
    for r in m19.execute_kw(DB, i19, pwd, "product.template", "search_read",
                            [[["id", "in", tids[k:k + 500]]]],
                            {"fields": ["default_code"], "limit": 600,
                             "context": {"active_test": False}}):
        real_code[r["id"]] = r.get("default_code") or ""
for it in matched:
    it["code"] = real_code.get(it["template_id"], it["stem"])

# ---------- identical blob skip (checksum + file_size) ----------
have = collections.defaultdict(list)
for k in range(0, len(tids), 500):
    for r in m19.execute_kw(
            DB, i19, pwd, "product.document", "search_read",
            [[["res_model", "=", "product.template"],
              ["res_id", "in", tids[k:k + 500]],
              ["type", "=", "binary"],
              ["mimetype", "=", "application/pdf"]]],
            {"fields": ["res_id", "checksum", "file_size"], "limit": 1000,
             "context": {"active_test": False}}):
        have[r["res_id"]].append((r.get("checksum"), r.get("file_size")))
payloads = []
for it in matched:
    if any(c == it["sha1"] and s == it["size"]
           for c, s in have.get(it["template_id"], [])):
        skip["ayni-blob"] += 1
        continue
    vals = {"name": f"{it['code']}.pdf",
            "res_model": "product.template",
            "res_id": it["template_id"],
            "type": "binary",
            "datas": base64.b64encode(it["raw"]).decode("ascii")}
    payloads.append((it["stem"], vals))
print(f"payload={len(payloads)} atlanan={dict(skip)}", flush=True)

if not WRITE:
    print("DRY-RUN: yazma yapilmadi.", flush=True)
    for stem, vals in payloads[:10]:
        print(f"  yazilacak: {stem} -> sablon {vals['res_id']} "
              f"({vals['name']})", flush=True)
    sys.exit(0)

done = set()
log_path = f"scratch/import_product_pdfs_{TARGET}.log"
try:
    with open(log_path, encoding="utf-8") as f:
        for line in f:
            done.add(line.strip().split(" -> ")[0])
except FileNotFoundError:
    pass
todo = [(k, v) for k, v in payloads if k not in done]
print(f"resume: {len(done)} yazilmis, {len(todo)} kaldi", flush=True)
log = open(log_path, "a", encoding="utf-8")
ok, fail = 0, []
for n, (key, vals) in enumerate(todo, 1):
    try:
        nid = m19.execute_kw(DB, i19, pwd, "product.document",
                             "create", [vals])
        if isinstance(nid, list):
            nid = nid[0]
        log.write(f"{key} -> {nid}\n")
        log.flush()
        ok += 1
    except Exception as e:
        fail.append((key, str(e)[:150]))
    if n % 100 == 0:
        print(f"  ilerleme: {n}/{len(todo)} ok={ok} fail={len(fail)}",
              flush=True)
log.close()
print(f"YAZMA: ok={ok} fail={len(fail)}", flush=True)
for t, e in fail[:10]:
    print(f"  FAIL {t}: {e}", flush=True)
