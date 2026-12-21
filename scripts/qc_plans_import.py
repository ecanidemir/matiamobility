"""QC plan bulk loader: qc_plans/<CODE>/plan.md (+cizim.pdf) -> matiamobility.qc.plan.

Klasor formati (karar 2026-11-07, tasarim plans/ncr_design.md vibrant §17):
  qc_plans/
    <TEMPLATE_CODE>/
      plan.md        # Markdown talimat; '## Kriterler' altindaki maddeler kriter
      cizim.pdf      # opsiyonel teknik resim (ayni adla eklenir)

plan.md ornegi:
  # Panel Kontrol Talimati
  Buyutec ile yuzey kontrolu yapilir.
  ## Kriterler
  - Capak kontrolu | Kenarlar capaksiz olmali
  - Etiket bilgisi

Davranis: aktif planla karsilastirir (talimat + kriter + pdf);
degisiklik varsa eski plan pasif yapilir, yeni revizyon acilir
(max+1). Kaynak plan.md de ek olarak saklanir (export round-trip).

Kullanim: py -3 scripts/qc_plans_import.py [--prod] [--write] [--export] [--only KOD]
Log: scratch/qc_plans_<target>.log (sifre yazilmaz).
"""

import base64
import html
import os
import sys
import xmlrpc.client
from datetime import datetime

WRITE = "--write" in sys.argv
EXPORT = "--export" in sys.argv
TARGET = "staging" if "--prod" not in sys.argv else "prod"
BASE = {
    "staging": "https://test-matia.cloudpepper.site",
    "prod": "https://matia.cloudpepper.site",
}[TARGET]
DB = {"staging": "test-matia", "prod": "matia.cloudpepper.site"}[TARGET]
ONLY = ""
if "--only" in sys.argv:
    ONLY = sys.argv[sys.argv.index("--only") + 1]
ROOT = "qc_plans"

user = os.environ.get("MATIAMOBILITY_ODOO_USERNAME", "")
pwd = os.environ.get("MATIAMOBILITY_ODOO_PASSWORD", "")
m19 = xmlrpc.client.ServerProxy(f"{BASE}/xmlrpc/2/object")
c19 = xmlrpc.client.ServerProxy(f"{BASE}/xmlrpc/2/common")
try:
    i19 = c19.authenticate(DB, user, pwd, {})
except Exception:
    i19 = c19.authenticate(DB, user, pwd)
assert i19, f"19 {TARGET} auth fail"
print(f"hedef: {TARGET} write={WRITE} export={EXPORT}", flush=True)

log = open(f"scratch/qc_plans_{TARGET}.log", "a", encoding="utf-8")
log.write(f"\n=== {datetime.now():%Y-%m-%d %H:%M} export={EXPORT} write={WRITE} only={ONLY or '-'}\n")


def say(msg):
    print(msg, flush=True)
    log.write(msg + "\n")


def md_to_html(text):
    """Tiny markdown subset -> sanitized HTML (no external deps).

    Supports '# '/'## ' headings, '- ' bullets, **bold**, paragraphs.
    """
    out, in_list, para = [], False, []
    def flush_para():
        if para:
            out.append("<p>" + " ".join(para) + "</p>")
            para.clear()
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            flush_para()
            continue
        if line.startswith("## "):
            flush_para()
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h4>{html.escape(line[3:].strip())}</h4>")
        elif line.startswith("# "):
            flush_para()
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h3>{html.escape(line[2:].strip())}</h3>")
        elif line.startswith("- "):
            flush_para()
            if not in_list:
                out.append("<ul>")
                in_list = True
            item = html.escape(line[2:].strip()).replace(
                "**", "")
            out.append(f"<li>{item}</li>")
        else:
            if in_list:
                out.append("</ul>")
                in_list = False
            esc = html.escape(line).replace("**", "")
            para.append(esc)
    flush_para()
    if in_list:
        out.append("</ul>")
    return "\n".join(out).replace("&lt;strong&gt;", "<strong>").replace(
        "&lt;/strong&gt;", "</strong>")


def parse_plan(text):
    """Split plan.md into (html_instruction, [(criterion, guidance)])."""
    crit, instr_lines, in_crit = [], [], False
    for raw in text.splitlines():
        line = raw.strip()
        if line.lower() == "## kriterler":
            in_crit = True
            continue
        if in_crit and line.startswith("- "):
            item = line[2:].strip()
            name, _, guide = item.partition("|")
            crit.append((name.strip(), guide.strip()))
        elif not in_crit:
            instr_lines.append(raw)
    return md_to_html("\n".join(instr_lines)), crit


def read_pdf(path):
    if os.path.isfile(path):
        with open(path, "rb") as f:
            return f.read()
    return None


def plan_attachments(plan_id):
    atts = m19.execute_kw(
        DB, i19, pwd, "ir.attachment", "search_read",
        [[["res_model", "=", "matiamobility.qc.plan"],
          ["res_id", "=", plan_id]]],
        {"fields": ["id", "name", "mimetype"], "limit": 50})
    return {a["name"]: a for a in atts}


def att_data(att_id):
    r = m19.execute_kw(
        DB, i19, pwd, "ir.attachment", "read", [[att_id]],
        {"fields": ["datas"]})
    return base64.b64decode(r[0]["datas"]) if r and r[0]["datas"] else b""


def do_export():
    plans = m19.execute_kw(
        DB, i19, pwd, "matiamobility.qc.plan", "search_read",
        [[["active", "=", True]]],
        {"fields": ["id", "name", "version", "product_tmpl_id"],
         "limit": 2000})
    n = 0
    for p in plans:
        tmpl = m19.execute_kw(
            DB, i19, pwd, "product.template", "read",
            [[p["product_tmpl_id"][0]]], {"fields": ["default_code"]})[0]
        code = tmpl["default_code"] or f"ID{p['product_tmpl_id'][0]}"
        if ONLY and code != ONLY:
            continue
        d = os.path.join(ROOT, code)
        os.makedirs(d, exist_ok=True)
        atts = plan_attachments(p["id"])
        src = os.path.join(d, "plan.md")
        if "plan_source.md" in atts and not (
                WRITE is False and os.path.isfile(src)):
            if WRITE or not os.path.isfile(src):
                with open(src, "wb") as f:
                    f.write(att_data(atts["plan_source.md"]["id"]))
        for name, a in atts.items():
            if name.lower().endswith(".pdf"):
                with open(os.path.join(d, name), "wb") as f:
                    f.write(att_data(a["id"]))
        n += 1
    say(f"export: {n} plan klasore yazildi")


def do_import():
    if not os.path.isdir(ROOT):
        say(f"klasor yok: {ROOT}/ (once --export ile iskelet cikarin)")
        return
    codes = sorted(os.listdir(ROOT))
    created, updated, same, missing = 0, 0, 0, []
    for code in codes:
        if ONLY and code != ONLY:
            continue
        d = os.path.join(ROOT, code)
        md_path = os.path.join(d, "plan.md")
        if not os.path.isdir(d) or not os.path.isfile(md_path):
            continue
        tmpl = m19.execute_kw(
            DB, i19, pwd, "product.template", "search_read",
            [[["default_code", "=", code]]],
            {"fields": ["id", "name"], "limit": 1})
        if not tmpl:
            missing.append(code)
            continue
        tid = tmpl[0]["id"]
        with open(md_path, encoding="utf-8") as f:
            md_text = f.read()
        html_instr, crit = parse_plan(md_text)
        pdf = None
        for fn in sorted(os.listdir(d)):
            if fn.lower().endswith(".pdf"):
                pdf = (fn, read_pdf(os.path.join(d, fn)))
                break
        old = m19.execute_kw(
            DB, i19, pwd, "matiamobility.qc.plan", "search_read",
            [[["product_tmpl_id", "=", tid], ["active", "=", True]]],
            {"fields": ["id", "version", "html_instruction"],
             "limit": 1})
        old_crit, old_pdf = [], None
        old_id, old_ver = None, 0
        if old:
            old_id = old[0]["id"]
            old_ver = old[0]["version"]
            old_lines = m19.execute_kw(
                DB, i19, pwd, "matiamobility.qc.plan.line",
                "search_read",
                [[["plan_id", "=", old_id]]],
                {"fields": ["name", "target_value"], "limit": 200})
            old_crit = [(c["name"] or "", c["target_value"] or "")
                        for c in old_lines]
            atts = plan_attachments(old_id)
            for aname, a in atts.items():
                if aname.lower().endswith(".pdf"):
                    old_pdf = att_data(a["id"])
        same_plan = (
            old_id and old[0]["html_instruction"] == html_instr
            and old_crit == crit
            and (pdf[1] if pdf else None) == old_pdf
        )
        if same_plan:
            same += 1
            continue
        say(f"{'YAZ' if WRITE else 'DRY'} {code}: "
            f"{'revize v%d->v%d' % (old_ver, old_ver + 1) if old_id else 'yeni plan'} "
            f"({len(crit)} kriter, pdf={'var' if pdf else 'yok'})")
        if not WRITE:
            continue
        if old_id:
            m19.execute_kw(DB, i19, pwd, "matiamobility.qc.plan",
                           "write", [[old_id]], {"active": False})
        ver = old_ver + 1
        nid = m19.execute_kw(
            DB, i19, pwd, "matiamobility.qc.plan", "create", [{
                "name": f"{code} Rev {ver}",
                "product_tmpl_id": tid,
                "version": ver,
                "active": True,
                "html_instruction": html_instr,
                "line_ids": [(0, 0, {"name": c, "target_value": g or False})
                             for c, g in crit],
            }])
        m19.execute_kw(DB, i19, pwd, "ir.attachment", "create", [{
            "name": "plan_source.md",
            "res_model": "matiamobility.qc.plan",
            "res_id": nid,
            "type": "binary",
            "datas": base64.b64encode(
                md_text.encode("utf-8")).decode(),
            "mimetype": "text/markdown",
        }])
        if pdf:
            m19.execute_kw(DB, i19, pwd, "ir.attachment", "create", [{
                "name": pdf[0],
                "res_model": "matiamobility.qc.plan",
                "res_id": nid,
                "type": "binary",
                "datas": base64.b64encode(pdf[1]).decode(),
                "mimetype": "application/pdf",
            }])
        if old_id:
            updated += 1
        else:
            created += 1
    say(f"ozet: {created} yeni, {updated} revize, {same} ayni, "
        f"{len(missing)} eslesmeyen: {missing}")


if EXPORT:
    do_export()
else:
    do_import()
log.close()
