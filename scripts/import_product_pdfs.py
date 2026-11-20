"""Bulk product PDF importer: local KOD.pdf files -> product.document.

Scope: attach datasheet/manual PDFs to product templates by matching the
file stem (without ``.pdf``) to ``default_code`` (Internal Reference).
New file name on the document follows the <default_code>.pdf convention.

Matching: exact case-sensitive first; case-insensitive fallback only when
exactly one template matches; empty stem, duplicate and missing matches
are skipped and reported (no write).

Skip-if-identical: when the template already holds a PDF with the same
byte size and SHA1 checksum, no new document is created. The comparison
runs against the active document only, so a skip means the file is
already current.

Changed content on re-import creates a new version: the new document is
created with the same name and the previous active row is archived by the
server (``product.document`` override), so the old version stays readable
in the PDF history. The resume log stores ``STEM -> doc-id sha1`` lines;
a stem is skipped only when the current file checksum was already
imported, so edited files are re-imported as new versions.

Files over MAX_PDF_MB are skipped (asiri-buyuk) without reading them
into memory. Non-.pdf files are counted (uzanti-disi), never read.
The cap applies to the importer only; form uploads are uncapped
by design.

NOTE (TOCTOU, documented-only): the size pre-check and the file read are
two separate steps; a file growing in between is read fully anyway. The
ceiling is a memory guard for datasheet/manual PDFs, not a security
boundary, so no locking is added.

CIFT TIK MODU (exe, bayraksiz): sorular sorulur -> klasor (varsayilan
exe'nin klasoru), hedef (varsayilan staging), MOD = DIREKT YAZMA.
Onizleme icin --dry-run, prod icin --prod gerekir.

Kullanim: [python scripts/]import_product_pdfs[.exe] [--folder <dir>]
  [--prod] [--write] [--dry-run] [--url <https://...>] [--db <veritabani>]
  [--user <kullanici>]
Etkilesimli akis (konsolda calisinca sirayla sorulur): (1) Staging mi
Prod mu? [S/p], (2) klasor yolu (bos = varsayilan; surukle-birakta
tirnaklar temizlenir, yanlis yol yeniden sorulur), (3) kullanici adi,
(4) sifre (gizli sorulur, hicbir yere yazilmaz). Etkilesimsiz ortamda
soru SORULMAZ: eksik deger = temiz hata + cikis.
Log: scratch/import_product_pdfs_<target>.log (resume: STEM -> doc-id sha1)
Yetki: import kullanicisi Ayarlar yoneticisi (base.group_system) olmali;
sistem yonetici-olmayan yuklemeyi reddeder (hata fail sayilir).
Baglanti sirasi: --url/--db/--user > MATIAMOBILITY_ODOO_* env > hedef
preseti (staging varsayilan; --prod prod presetini secer). Sifre yalniz
envden alinir ya da etkilesimli calismada gizli sorulur (komut satirina
--password YOK, ekrana ve loga YOK).

Tasima (yazma kosularinda): Odoo'da karsiligi olan her dosya (yeni olusturulan
veya ayni-blob ile zaten mevcut oldugu dogrulanan) kaynak klasorun
``uploaded/`` alt klasorune tasinir (yoksa acilir). Atlanan/hatali
dosyalar yerinde kalir, yani kalanlar = ice aktarilmayanlar; resume ile
atlananlar da yerinde kalir (hukum loga dayanir, bu kosuya degil).
Dry-run'da tasima YOKTUR. Tasima basarisizligi (kilitli dosya, ...) importu
bozmaz, ``tasima-hatasi`` uyarisi olarak raporlanir; ``uploaded/`` icindeki
cakismalar sayisal son-ek alir, uzerine yazma olmaz.
"""

import argparse
import base64
import collections
import getpass
import hashlib
import os
import pathlib
import sys
import xmlrpc.client

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Reasonable ceiling for a datasheet/manual PDF; anything bigger is
# skipped before reading (memory guard, see asiri-buyuk).
MAX_PDF_MB = 10
MAX_PDF_BYTES = MAX_PDF_MB * 1024 * 1024


def parse_args(argv=None):
    """Command-line arguments (folder, target, connection overrides)."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", default="",
                        help="Local folder holding KOD.pdf files "
                        "(default: exe directory, cwd for script).")
    parser.add_argument("--prod", action="store_true",
                        help="Write to prod (default: staging).")
    parser.add_argument("--write", action="store_true",
                        help="Write documents (default unless --dry-run; "
                        "kept for compatibility).")
    parser.add_argument("--dry-run", action="store_true",
                        help="Preview only, do not write (wins over "
                        "--write).")
    parser.add_argument("--url", default="",
                        help="Odoo base URL (default: env "
                        "MATIAMOBILITY_ODOO_URL or target preset).")
    parser.add_argument("--db", default="",
                        help="Odoo database (default: env "
                        "MATIAMOBILITY_ODOO_DB or target preset).")
    parser.add_argument("--user", default="",
                        help="Odoo username (default: env "
                        "MATIAMOBILITY_ODOO_USERNAME, else asked).")
    return parser.parse_args(argv)


def read_raw(path):
    """File bytes, or None when unreadable."""
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError:
        return None


def default_folder():
    """Folder holding the PDFs when --folder is absent.

    Frozen exe: the exe's own directory (double-click mode). Plain
    script: the current working directory.

    @return: directory path string.
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.getcwd()


def ask(prompt, default=""):
    """Ask once on the console, offering a default value.

    Never raises on missing input: EOF/closed stdin yields None so the
    caller can fail closed instead of hanging or crashing.

    @param prompt: question text (without default hint).
    @param default: offered value on empty answer.
    @return: answer, default on empty, or None when input is unavailable.
    """
    suffix = f" [{default}]" if default else ""
    try:
        value = input(f"{prompt}{suffix}: ").strip()
    except (EOFError, OSError):
        return None
    return value or default or None


def move_to_uploaded(folder, fname):
    """Move an imported file into the folder's ``uploaded/`` subfolder.

    Collisions get a numeric suffix (``STEM-1.pdf``...), never an
    overwrite. Any filesystem failure is swallowed: the caller reports
    it as a ``tasima-hatasi`` warning while the DB write stands.

    @param folder: source folder holding the PDFs.
    @param fname: file name inside the folder.
    @return: True when the file was moved.
    """
    try:
        dest_dir = os.path.join(folder, "uploaded")
        os.makedirs(dest_dir, exist_ok=True)
        base, ext = os.path.splitext(fname)
        dest = os.path.join(dest_dir, fname)
        n = 0
        while os.path.exists(dest):
            n += 1
            dest = os.path.join(dest_dir, f"{base}-{n}{ext}")
        os.rename(os.path.join(folder, fname), dest)
        return True
    except OSError:
        return False


def main():
    """Read local PDFs, match stems to templates, dry-run or import."""
    args = parse_args()
    write = not args.dry_run
    target = "prod" if args.prod else "staging"
    presets = {"staging": ("https://test-matia.cloudpepper.site",
                            "test-matia"),
               "prod": ("https://matia.cloudpepper.site",
                        "matia.cloudpepper.site")}
    tty = sys.stdin.isatty()

    if not args.prod and not (args.url and args.db) and tty:
        while True:
            ans = ask("Staging mi Prod mu?", "S")
            if ans is None:
                print("baglanti eksik: hedef secilmedi.", flush=True)
                return 2
            if ans.strip().lower() in ("s", "p"):
                if ans.strip().lower() == "p":
                    target = "prod"
                break
            print("S ya da P girin.", flush=True)

    folder = args.folder
    if not folder:
        if not tty:
            print("klasor eksik: etkilesimsiz ortamda --folder verin.",
                  flush=True)
            return 2
        default = default_folder()
        while True:
            ans = ask("Klasor", default)
            if ans is None:
                print("klasor eksik: klasor girilmedi.", flush=True)
                return 2
            cand = ans.strip().strip('"').strip("'").strip() or default
            if os.path.isdir(cand):
                folder = cand
                break
            print(f"klasor yok: {cand}", flush=True)
    if not os.path.isdir(folder):
        print(f"klasor yok: {folder}", flush=True)
        return 2

    if args.prod:
        base = args.url or presets["prod"][0]
        db = args.db or presets["prod"][1]
    else:
        base = (args.url or os.environ.get("MATIAMOBILITY_ODOO_URL", "")
                or presets["staging"][0])
        db = (args.db or os.environ.get("MATIAMOBILITY_ODOO_DB", "")
              or presets["staging"][1])
    user = (args.user
            or os.environ.get("MATIAMOBILITY_ODOO_USERNAME", ""))
    if not user and tty:
        user = ask("Odoo kullanici")
    pwd = os.environ.get("MATIAMOBILITY_ODOO_PASSWORD", "")
    if not pwd and tty:
        try:
            pwd = getpass.getpass("Odoo sifre: ")
        except (EOFError, OSError):
            pwd = ""
    if not user or not pwd:
        print("baglanti eksik: user/password bulunamadi.", flush=True)
        print("Etkilesimli calistirin ya da --user verin / "
              "MATIAMOBILITY_ODOO_* env ayarlayin.", flush=True)
        return 2

    all_files = sorted(f for f in os.listdir(folder)
                       if os.path.isfile(os.path.join(folder, f)))
    skip = collections.Counter()
    skip["uzanti-disi"] += sum(1 for f in all_files
                               if not f.lower().endswith(".pdf"))
    files = [f for f in all_files if f.lower().endswith(".pdf")]
    print(f"klasor: {folder} pdf-dosya={len(files)}", flush=True)

    m19 = xmlrpc.client.ServerProxy(f"{base}/xmlrpc/2/object")
    c19 = xmlrpc.client.ServerProxy(f"{base}/xmlrpc/2/common")
    try:
        i19 = c19.authenticate(db, user, pwd, {})
    except Exception:
        i19 = c19.authenticate(db, user, pwd)
    if not i19:
        print(f"19 {target} auth fail", flush=True)
        return 1
    print(f"hedef: {target}", flush=True)

    # ---------- collect + validate ----------
    items = []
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
        path = os.path.join(folder, fname)
        try:
            # TOCTOU note (documented-only): a file growing between this
            # check and the read below is still read fully; the ceiling
            # is a memory guard, not a security boundary.
            if os.path.getsize(path) > MAX_PDF_BYTES:
                skip["asiri-buyuk"] += 1
                continue
        except OSError:
            skip["okunamadi"] += 1
            continue
        raw = read_raw(path)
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
            "fname": fname,
            "raw": raw,
            "sha1": hashlib.sha1(raw).hexdigest(),
            "size": len(raw),
        })
    print(f"gecerli={len(items)} atlanan={dict(skip)}", flush=True)

    # ---------- stem -> template (exact, then single case-insensitive) --
    stems = sorted({it["stem"] for it in items})
    exact_ids = collections.defaultdict(set)
    for k in range(0, len(stems), 200):
        for r in m19.execute_kw(db, i19, pwd, "product.template",
                                "search_read",
                                [[["default_code", "in", stems[k:k + 200]]]],
                                {"fields": ["default_code"], "limit": 500,
                                 "context": {"active_test": False}}):
            code = r.get("default_code") or ""
            if not code:
                continue
            exact_ids[code].add(r["id"])
    code19 = {}
    dup_codes = set()
    for code, ids in exact_ids.items():
        if len(ids) == 1:
            code19[code] = next(iter(ids))
        else:
            dup_codes.add(code)
    missing = [s for s in stems if s not in code19]
    for stem in missing:
        if stem in dup_codes:
            skip["urun-tekrar"] += 1
            continue
        cands = [r for r in m19.execute_kw(
            db, i19, pwd, "product.template", "search_read",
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
        for r in m19.execute_kw(db, i19, pwd, "product.template",
                                "search_read",
                                [[["id", "in", tids[k:k + 500]]]],
                                {"fields": ["default_code"], "limit": 600,
                                 "context": {"active_test": False}}):
            real_code[r["id"]] = r.get("default_code") or ""
    for it in matched:
        it["code"] = real_code.get(it["template_id"], it["stem"])

    # ---------- identical blob skip (checksum + file_size) ----------
    have = collections.defaultdict(list)
    have_names = collections.defaultdict(set)
    for k in range(0, len(tids), 500):
        for r in m19.execute_kw(
                db, i19, pwd, "product.document", "search_read",
                [[["res_model", "=", "product.template"],
                  ["res_id", "in", tids[k:k + 500]],
                  ["type", "=", "binary"],
                  ["mimetype", "=", "application/pdf"]]],
                {"fields": ["res_id", "name", "checksum", "file_size",
                           "active"], "limit": 1000,
                 "context": {"active_test": False}}):
            if not r.get("active", True):
                continue
            have[r["res_id"]].append((r.get("checksum"), r.get("file_size")))
            if r.get("name"):
                have_names[r["res_id"]].add(r["name"])
    payloads = []
    new_version = 0
    tasinan = 0
    tasima_hatasi = 0
    for it in matched:
        if any(c == it["sha1"] and s == it["size"]
               for c, s in have.get(it["template_id"], [])):
            skip["ayni-blob"] += 1
            if write:
                if move_to_uploaded(folder, it["fname"]):
                    tasinan += 1
                else:
                    tasima_hatasi += 1
                    print(f"  tasima-hatasi: {it['fname']}", flush=True)
            continue
        vals = {"name": f"{it['code']}.pdf",
                "res_model": "product.template",
                "res_id": it["template_id"],
                "type": "binary",
                "datas": base64.b64encode(it["raw"]).decode("ascii")}
        if vals["name"] in have_names.get(it["template_id"], set()):
            new_version += 1
        payloads.append((it["stem"], vals, it["sha1"], it["fname"]))
    print(f"payload={len(payloads)} yeni-surum={new_version} "
          f"atlanan={dict(skip)}", flush=True)

    if not write:
        print("DRY-RUN: yazma yapilmadi.", flush=True)
        print("DRY-RUN: tasima yok, uploaded/ degismedi.", flush=True)
        for stem, vals, _sha, _fname in payloads[:10]:
            print(f"  yazilacak: {stem} -> sablon {vals['res_id']} "
                  f"({vals['name']})", flush=True)
        return 0

    done_legacy = set()
    done_shas = collections.defaultdict(set)
    log_path = ROOT / "scratch" / f"import_product_pdfs_{target}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(log_path, encoding="utf-8") as f:
            for line in f:
                parts = line.strip().split()
                if len(parts) >= 3 and parts[1] == "->":
                    if len(parts) >= 4:
                        done_shas[parts[0]].add(parts[3])
                    else:
                        done_legacy.add(parts[0])
    except FileNotFoundError:
        pass
    todo = [(k, v, s, f) for k, v, s, f in payloads
            if k not in done_legacy and s not in done_shas.get(k, set())]
    print(f"resume: {len(done_legacy) + len(done_shas)} yazilmis, "
          f"{len(todo)} kaldi", flush=True)
    print(f"HEDEF: {target} | url: {base} | klasor: {folder} | "
          f"yazilacak: {len(todo)}", flush=True)
    log = open(log_path, "a", encoding="utf-8")
    ok, fail = 0, []
    for n, (key, vals, sha, fname) in enumerate(todo, 1):
        try:
            nid = m19.execute_kw(db, i19, pwd, "product.document",
                                 "create", [vals])
            if isinstance(nid, list):
                nid = nid[0]
            log.write(f"{key} -> {nid} {sha}\n")
            log.flush()
            ok += 1
            if move_to_uploaded(folder, fname):
                tasinan += 1
            else:
                tasima_hatasi += 1
                print(f"  tasima-hatasi: {fname}", flush=True)
        except Exception as e:
            fail.append((key, str(e)[:150]))
        if n % 100 == 0:
            print(f"  ilerleme: {n}/{len(todo)} ok={ok} fail={len(fail)}",
                  flush=True)
    log.close()
    print(f"YAZMA: ok={ok} fail={len(fail)} tasinan={tasinan} "
          f"tasima-hatasi={tasima_hatasi}", flush=True)
    for t, e in fail[:10]:
        print(f"  FAIL {t}: {e}", flush=True)
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
