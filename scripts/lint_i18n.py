#!/usr/bin/env python3
# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Cift dil (EN kaynak + TR ceviri) kapisi — matiamobility_* modulleri.

Kural (`.agents/rules.md` §1): Kullanicinin ekranda gordugu HER metin kaynak
kodda Ingilizce (`en_US`) yazilir ve modulun `i18n/tr.po` dosyasinda Turkce
karsiligi bulunur. Boylece kullanici dili neyse onu gorur.

Bu script iki sey yapar:

1. **Kaynak dil kapisi**: Python `_("...")`, alan `string=`/`help=`,
   `_description`, `models.Constraint` mesaji, XML view/menu/action/report
   metinleri ve JS `_t("...")` icinde Turkce karakter (cgsuoi) veya bilinen
   Turkce kelime varsa HATA verir (kaynak Ingilizce olmali).
2. **Ceviri kapisi**: Her `msgid` icin `i18n/tr.po`'da bos olmayan `msgstr`
   arar; her `tr.po` kaydinda `#. module: <modul>` ve `#:` occurrence satiri
   olmasini sart kosar (Odoo 19 `translate.py` bunlar olmadan coker).

Kullanim:
    python scripts/lint_i18n.py                # tum matiamobility_* modulleri
    python scripts/lint_i18n.py matiamobility_purchase
    python scripts/lint_i18n.py --strict       # bos msgstr'leri de hata say

Cikis kodlari: 0 temiz, 1 kural ihlali, 2 kullanim hatasi.
"""

import argparse
import ast
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Turkce'ye ozgu harfler. Kaynak metinde gorulmesi kaynak dilin Turkce
# oldugunun kesin kanitidir (Ingilizce'de bu harfler yoktur).
TR_CHARS = "ğĞüÜşŞıİöÖçÇ"

# Turkce harf icermeyen ama Turkce olan kelimeler (ASCII yazilmis eski kod).
TR_WORDS = {
    "acik", "adet", "alan", "arama", "bilesen", "bulunamadi", "depo",
    "doviz", "eksik", "gonder", "guncelle", "guncellendi", "hatali",
    "icin", "islem", "kapat", "kayit", "konum", "kur", "kurlar", "miktar",
    "modulu", "olusturuldu", "operasyon", "ozet", "siparis", "tamamla",
    "tamamlandi", "tasindi", "tedarik", "uretim", "urun", "uygun",
    "vazgec", "yok", "yukselt", "yukseltilecek",
}

# Turkce olabilecek ama Ingilizce kaynakta da gecen kelimeler: yok.

XML_SKIP_TAGS = {"field", "xpath", "record", "odoo", "data", "attribute",
                 "page", "group", "div", "footer", "header", "form", "tree"}

RE_STR_ATTR = re.compile(r'(?<![\w-])(?:string|help|placeholder|title|confirm)="([^"]+)"')
RE_MENUITEM = re.compile(r'<menuitem[^>]*\bname="([^"]+)"')
RE_XML_TEXT = re.compile(r">([^<>{}]+)<")
RE_PY_CALL = re.compile(r'_\(\s*"((?:[^"\\]|\\.)*)"', re.S)
RE_PY_CALL_MULTI = re.compile(
    r'_\(\s*((?:"(?:[^"\\]|\\.)*"\s*)+)\)', re.S
)
RE_PY_FIELD = re.compile(r'\bstring\s*=\s*"((?:[^"\\]|\\.)*)"')
RE_PY_HELP = re.compile(r'\bhelp\s*=\s*"((?:[^"\\]|\\.)*)"', re.S)
RE_PY_DESC = re.compile(r"_description\s*=\s*(\"((?:[^\"\\]|\\.)*)\"|'((?:[^'\\]|\\.)*)')")
RE_JS_TPL = re.compile(r'_t\(\s*"((?:[^"\\]|\\.)*)"', re.S)
RE_JS_TPL_SQ = re.compile(r"_t\(\s*'((?:[^'\\]|\\.)*)'", re.S)
RE_QUOTED = re.compile(r'"((?:[^"\\]|\\.)*)"', re.S)

# `<attribute name="X">deger</attribute>` (view mirasi): X kod tasiyorsa deger
# python-ifadesi/domain/context'tir, kullaniciya gorunmez -> toplanmaz.
# `string/title/help/...` gibi UI degerleri toplanmaya devam eder.
XML_CODE_ATTRS = {
    "required", "readonly", "invisible", "column_invisible", "domain",
    "context", "attrs", "groups", "options", "widget", "nolabel", "colspan",
    "create", "edit", "delete", "duplicate", "import", "editable",
    "multi_edit", "default_order", "js_class", "sample", "mode",
    "optional",
}
RE_ATTR_NAME = re.compile(r'<attribute\s+name="([^"]+)"')


def looks_turkish(text):
    """Metin Turkce mi? (harf veya bilinen kelime)"""
    if not text or not text.strip():
        return False
    for ch in text:
        if ch in TR_CHARS:
            return True
    words = re.findall(r"[A-Za-z]+", text.lower())
    return any(w in TR_WORDS for w in words)


def unescape(value):
    """PO/Python kacis dizilerini sadelestir (msgid eslesmesi icin)."""
    return (value.replace('\\"', '"')
                 .replace("\\n", "\n")
                 .replace("\\t", "\t")
                 .replace("\\\\", "\\"))


def unescape_xml(value):
    """XML metin varliklarini cozer (`&amp;` -> `&`); Odoo msgid'leri cozulmus tutar."""
    return (value.replace("&amp;", "&").replace("&lt;", "<")
                 .replace("&gt;", ">").replace("&quot;", '"')
                 .replace("&#39;", "'"))


def normalize(text):
    """msgid karsilastirmasi icin bosluk/satir sonu normalizasyonu.

    `&amp;` -> `&` eslemesi: XML kaynaktaki `&amp;` ile po'daki ayni yazi
    ayni msgid sayilir. Odoo cekirdek konvansiyonu view-terim msgid'lerini
    `&amp;` formda tutar (or. core `Terms &amp; Conditions`); DB terimi de
    bu formdadir (get_trans_terms cozumlemez). Kaynak-dil ve bos-ceviri
    kapilari normalize ONCESI ham metne bakar, etkilenmez.
    """
    return " ".join(text.split()).replace("&amp;", "&")


RE_PO_QUOTED = re.compile(r'"((?:[^"\\]|\\.)*)"')


def _po_block_value(lines, keyword):
    """Bir .po blogundan `keyword` degerini (cok satirli birlestirilmis) cikarir.

    `msgid ""` + devam satirlari ya da `msgid "tek satir"` bicimlerini
    destekler. Devam satirlari tirnakla baslayan satirlardir.
    """
    parts = []
    started = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith(keyword + " "):
            started = True
            remainder = stripped[len(keyword) + 1:].strip()
            if remainder:
                parts.extend(RE_PO_QUOTED.findall(remainder))
            continue
        if started:
            if stripped.startswith('"'):
                parts.extend(RE_PO_QUOTED.findall(stripped))
                continue
            break
    return "".join(parts)


def read_po(po_path):
    """`i18n/tr.po` dosyasini {msgid: (msgstr, has_module, has_occurrence)} yapar.

    Blok tabanli cozumleme: kayitlar bos satirla ayrilir; cok satirli
    (implicit concat) msgid/msgstr degerleri birlestirilir.
    """
    entries = {}
    text = po_path.read_text(encoding="utf-8")
    for block in re.split(r"\n\s*\n", text):
        lines = [ln for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        if not any(ln.strip().startswith("msgid ") for ln in lines):
            continue
        key = _po_block_value(lines, "msgid")
        if not key:
            continue
        value = _po_block_value(lines, "msgstr")
        has_module = any(ln.strip().startswith("#. module:") for ln in lines)
        has_occ = any(ln.strip().startswith("#:") for ln in lines)
        entries[normalize(unescape(key))] = (
            normalize(unescape(value)), has_module, has_occ)
    return entries


def match_entry(po_entries, key):
    """msgid'yi tr.po'da bul (tam eslesme, sonra on-ek eslesmesi).

    Kaynak koddaki cok satirli implicit concat ile `.po`'daki tek satirlik
    msgid birebir ayni olmayabilir; ilk 60 karakter on-ek olarak eslesir.
    """
    if key in po_entries:
        return key
    probe = key[:60]
    if len(probe) < 15:
        return None
    for existing in po_entries:
        if existing.startswith(probe):
            return existing
    return None


def _string_value(node):
    """AST dugumunden sabit string degeri (implicit concat dahil) cikarir.

    Yalnizca sabit string'ler doner; f-string/degisken -> None.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _string_value(node.left)
        right = _string_value(node.right)
        if left is None or right is None:
            return None
        return left + right
    return None


def _field_strings(node):
    """`fields.X(..., string="...", help="...")` etiketlerini toplar."""
    values = []
    for kw in node.keywords or ():
        if kw.arg in ("string", "help", "placeholder"):
            value = _string_value(kw.value)
            if value:
                values.append(value)
    return values


def _selection_strings(node):
    """`selection=[("key", "Label"), ...]` etiketlerini toplar.

    Hem keyword (`selection=[...]`) hem positional
    (`fields.Selection([...])`) bicimi desteklenir.
    """
    values = []
    candidates = []
    for kw in node.keywords or ():
        if kw.arg in ("selection", "selection_add"):
            candidates.append(kw.value)
    if node.args:
        candidates.append(node.args[0])
    for cand in candidates:
        if not isinstance(cand, (ast.List, ast.Tuple)):
            continue
        for item in cand.elts:
            if isinstance(item, (ast.List, ast.Tuple)) and len(item.elts) >= 2:
                label = _string_value(item.elts[1])
                if label:
                    values.append(label)
    return values


def _is_fields_call(func):
    """`fields.X(...)` cagrisi mi? (alan tanimi)."""
    return (isinstance(func, ast.Attribute)
            and isinstance(func.value, ast.Name)
            and func.value.id == "fields")


def collect_python(module_dir):
    """Python kaynaklarindan (dosya, satir, metin) listesi.

    AST tabanli: `_()`, `env._()`, `_AE()`, `_t()` cagrilari (arguman/keyword
    ne olursa olsun), alan `string=`/`help=`/`placeholder=`, `selection=`
    etiketleri, `_description` ve `models.Constraint` mesaji toplanir.
    """
    found = []
    for path in sorted(module_dir.rglob("*.py")):
        if "__pycache__" in path.parts or path.name == "__manifest__.py":
            continue
        rel = path.relative_to(ROOT).as_posix()
        source = path.read_text(encoding="utf-8")
        try:
            tree = ast.parse(source)
        except SyntaxError as exc:
            found.append((rel, exc.lineno or 0, "SYNTAX ERROR: %s" % exc))
            continue

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = getattr(func, "attr", None) or getattr(func, "id", None)
            if name in ("_", "_t", "_AE"):
                for arg in node.args[:1]:
                    value = _string_value(arg)
                    if value:
                        found.append((rel, getattr(arg, "lineno",
                                                    node.lineno), value))
            else:
                # Alan tanimi: yalnizca `fields.X(...)` cagrilarinda
                # `string=`/`help=`/`placeholder=` ve `selection=` etiketleri.
                if _is_fields_call(func):
                    for value in _field_strings(node):
                        found.append((rel, node.lineno, value))
                    for value in _selection_strings(node):
                        found.append((rel, node.lineno, value))
            if name == "Constraint":
                for arg in node.args[1:]:
                    value = _string_value(arg)
                    if value:
                        found.append((rel, node.lineno, value))

        # `_description = "..."` / `'...'` (sinif attribute) regex ile.
        for match in RE_PY_DESC.finditer(source):
            value = match.group(2) if match.group(2) is not None else match.group(3)
            found.append((rel, source.count("\n", 0, match.start()) + 1,
                          unescape(value)))
    return found


def collect_xml(module_dir):
    """XML kaynaklarindan (dosya, satir, metin) listesi."""
    found = []
    for path in sorted(module_dir.rglob("*.xml")):
        rel = path.relative_to(ROOT).as_posix()
        if "/i18n/" in rel:
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        for idx, raw in enumerate(lines, start=1):
            stripped = raw.strip()
            if stripped.startswith("<!--") or stripped.startswith("#"):
                continue
            for match in RE_STR_ATTR.finditer(raw):
                value = unescape_xml(match.group(1))
                if (re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", value)
                        and ("." in value or "(" in value or "=" in value)):
                    continue  # Owl ifadesi (`<Dialog title="props.title">` prop'u), literal degil
                found.append((rel, idx, value))
            if "<menuitem" in raw:
                for match in RE_MENUITEM.finditer(raw):
                    found.append((rel, idx, unescape_xml(match.group(1))))
            for match in RE_XML_TEXT.finditer(raw):
                text = unescape_xml(match.group(1).strip())
                if not text or text.startswith("<"):
                    continue
                if not re.search(r"[A-Za-z]{2,}", text):
                    continue
                # `<field name="...">deger</field>` satirlari veri kaydinin
                # teknik alanidir (view name, model, code, ...), kullaniciya
                # gorunen metin degil -> atla.
                if "<field" in raw[: match.start()]:
                    continue
                # `<attribute name="required|readonly|...">ifade</attribute>`
                # view-mirasi kodudur (python-ifadesi/domain/context),
                # kullaniciya gorunmez -> atla. `string/title/help`
                # attribute'lari toplanmaya devam eder.
                m_attr = RE_ATTR_NAME.search(raw[: match.start()])
                if m_attr and (
                    m_attr.group(1) in XML_CODE_ATTRS
                    or m_attr.group(1).startswith("decoration")
                ):
                    continue
                if re.fullmatch(r"[a-z][a-z0-9_.]*", text) and (
                    "." in text or "(" in text or "=" in text
                ):
                    continue
                if re.fullmatch(r"[0-9.,]+", text):
                    continue
                found.append((rel, idx, text))
    return found


def collect_js(module_dir):
    """OWL JS kaynaklarindan `_t("...")` metinleri."""
    found = []
    for path in sorted(module_dir.rglob("*.js")):
        rel = path.relative_to(ROOT).as_posix()
        source = path.read_text(encoding="utf-8")
        for regex in (RE_JS_TPL, RE_JS_TPL_SQ):
            for match in regex.finditer(source):
                lineno = source.count("\n", 0, match.start()) + 1
                found.append((rel, lineno, unescape(match.group(1))))
    return found


def lint_module(module_dir, strict):
    """Tek modul icin (hatalar, uyarilar) dondurur."""
    errors, warnings = [], []
    name = module_dir.name

    sources = collect_python(module_dir) + collect_xml(module_dir) + collect_js(module_dir)

    po_path = module_dir / "i18n" / "tr.po"
    po_entries = read_po(po_path) if po_path.exists() else {}
    if not po_path.exists() and sources:
        errors.append("%s: i18n/tr.po YOK (kullanici metni var, TR ceviri yok)." % name)

    # 1) Kaynak dil kapisi: kaynak metin Ingilizce olmali.
    for rel, lineno, text in sources:
        if looks_turkish(text):
            errors.append(
                "%s:%s: kaynak metin TURKCE olmali degil, Ingilizce yaz: %r"
                % (rel, lineno, text)

            )

    # 2) Ceviri kapisi: her msgid icin tr.po'da dolu msgstr.
    seen = set()
    for rel, lineno, text in sources:
        key = normalize(text)
        if not key or key in seen:
            continue
        seen.add(key)
        if not po_entries:
            continue
        entry_key = match_entry(po_entries, key)
        if entry_key is None:
            warnings.append(
                "%s:%s: tr.po'da msgid yok -> %r" % (rel, lineno, key)
            )
            continue
        msgstr, has_module, has_occ = po_entries[entry_key]
        if not has_module or not has_occ:
            errors.append(
                "%s:i18n/tr.po: %r kaydinda `#. module:` / `#:` eksik "
                "(Odoo 19 coker)" % (name, entry_key)
            )
        if not msgstr:
            (errors if strict else warnings).append(
                "%s:i18n/tr.po: %r cevirisi bos" % (name, entry_key)
            )

    # tr.po ici butunluk: her kayitta module + occurrence.
    if po_entries:
        text = po_path.read_text(encoding="utf-8")
        blocks = re.split(r"\n\n+", text)
        for block in blocks:
            lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
            if not any(ln.startswith("msgid ") for ln in lines):
                continue
            if lines[0].startswith("# Translation of Odoo") or any(
                ln.startswith('msgid ""') for ln in lines
            ):
                continue
            if "#. module:" not in block:
                errors.append(
                    "%s:i18n/tr.po: `#. module:` satiri eksik blogu: %r"
                    % (name, block.splitlines()[0][:60])
                )
            if "#:" not in block:
                errors.append(
                    "%s:i18n/tr.po: `#:` occurrence satiri eksik blogu: %r"
                    % (name, block.splitlines()[0][:60])
                )
    return errors, warnings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("modules", nargs="*", help="Modul klasoru adlari")
    parser.add_argument("--strict", action="store_true",
                        help="Bos msgstr'leri de hata say")
    parser.add_argument("--list", action="store_true",
                        help="Modullerde bulunan kaynak metinleri listele (tr.po yazmak icin)")
    args = parser.parse_args(argv)

    if args.list:
        for module_dir in (
            [ROOT / m for m in args.modules] if args.modules
            else sorted(p for p in ROOT.glob("matiamobility_*") if p.is_dir())
        ):
            if not module_dir.is_dir():
                continue
            sources = (collect_python(module_dir) + collect_xml(module_dir)
                       + collect_js(module_dir))
            po_entries = {}
            po_path = module_dir / "i18n" / "tr.po"
            if po_path.exists():
                po_entries = read_po(po_path)
            print("=== %s (%d metin) ===" % (module_dir.name, len(sources)))
            seen = set()
            for rel, lineno, text in sources:
                key = normalize(text)
                if not key or key in seen:
                    continue
                seen.add(key)
                status = "VAR" if match_entry(po_entries, key) else "YOK"
                print("[%s] %s:%s\n     %s" % (status, rel, lineno, key))
        return 0


    if args.modules:
        module_dirs = [ROOT / m for m in args.modules]
    else:
        module_dirs = sorted(p for p in ROOT.glob("matiamobility_*") if p.is_dir())

    all_errors, all_warnings = [], []
    for module_dir in module_dirs:
        if not module_dir.is_dir():
            print("ATLANDI (yok): %s" % module_dir, file=sys.stderr)
            continue
        errors, warnings = lint_module(module_dir, args.strict)
        all_errors.extend(errors)
        all_warnings.extend(warnings)

    for line in all_warnings:
        print("UYARI: %s" % line)
    for line in all_errors:
        print("HATA : %s" % line)

    print(
        "\nSonuc: %d hata, %d uyari (%d modul)"
        % (len(all_errors), len(all_warnings), len(module_dirs))
    )
    return 1 if all_errors else 0


if __name__ == "__main__":
    sys.exit(main())
