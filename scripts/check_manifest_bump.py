#!/usr/bin/env python3
"""Manifest version bump gate (matiamobility).

Kural (.agents/rules.md 4): `matiamobility_<mod>/` altinda kod/asset degisen
HER commit ayni commit'te `__manifest__.py` `version` artirir (schema/data
degisikliginden bagimsiz; yalniz Python/view/asset ve tests/ degisikligi de
dahil). Aksi halde staging `auto_upgrade ON` iken `-u` calismaz ve degisiklik
sessizce atlanir.

Staged sozlesmesi (yalniz staged): bu script on-controlden kosar; yalniz
index'teki (staged) degisikliklere bakar. Manifest metni worktree'den DEGIL
index'ten (`git show :<mod>/__manifest__.py`) alinir; HEAD manifesti
`git show HEAD:<yol>` ile karsilastirilir. Manifest index'te yoksa modul
FAIL sayilir (worktree fallback'i yoktur: bump yalniz worktree'de ise PASS
verilmez).

Fail-closed: git'in kendisi hata verirse (staged diff alinamazsa, HEAD
manifesti "yok" ile "repo bozuk" ayirt edilemezse, git binary bulunamazsa)
kapi temiz mesajla exit 1 doner; hicbir durumda "bos cikti = temiz"
varsayilmaz. HEAD'de manifest yoklugu yalnizca taninan yokluk kalibi
("does not exist" / "exists on disk, but not in") ile kabul edilir ve yeni
modul sayilir.

Version parse: AST (dict literal) ile, olmazsa regex ile; mukerrer
`version` anahtarinda SON deger gecerlidir. Iki taraftan (HEAD/index)
biri parse edilemezse sonuc FAIL'dir (sessiz PASS yoktur).

Atlama (yalnizca acil durum): SKIP_MANIFEST_BUMP=1 git commit ...

Kullanim:
    python scripts/check_manifest_bump.py [--staged]
"""

from __future__ import annotations

import argparse
import ast
import os
import pathlib
import re
import subprocess
import sys

CODE_SUFFIXES = {".py", ".xml", ".js", ".css", ".scss", ".csv"}
VERSION_RE = re.compile(r"""["']version["']\s*:\s*["']([^"']+)["']""")
MISSING_MARKERS = ("does not exist", "exists on disk, but not in")


class GitError(RuntimeError):
    """Git calistirilamadi veya ciktisi guvenilir sekilde yorumlanamadi."""


def _first_line(text: str) -> str:
    """Hata metninin ilk satiri (git usage dokumu tum metinde kapiyi bogmaz)."""
    lines = (text or "").strip().splitlines()
    return lines[0] if lines else "bilinmeyen git hatasi"


def git_run(*args: str) -> subprocess.CompletedProcess:
    """Git komutunu calistirir; CompletedProcess dondurur.

    Git binary yoksa OSError (FileNotFoundError) firlatir; cagiran
    taraf fail-closed yakalar.
    """
    return subprocess.run(
        ["git", *args], capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )


def git_show(spec: str) -> tuple[str | None, bool]:
    """`git show <spec>` sonucunu (metin, yokluk) olarak dondurur.

    `git show` hem "yol yok" hem "repo bozuk" durumunda sifir disi doner;
    ikisi yalnizca stderr metniyle ayirt edilir. Yokluk taninan kalip ile
    ayirt edilebiliyorsa (None, True), edilemiyorsa GitError firlatilir ki
    kapi fail-closed davransin ve "yok" sanip gecmesin.
    """
    result = git_run("show", spec)
    if result.returncode == 0:
        return result.stdout, False
    err = (result.stderr or "").lower()
    if any(marker in err for marker in MISSING_MARKERS):
        return None, True
    raise GitError("git show %s basarisiz: %s" % (spec, _first_line(result.stderr)))


def staged_files() -> list[str]:
    """Staged (index'teki) dosya yollarini listeler.

    Fail-closed: git hata verirse bos liste DONMEZ, GitError firlatir --
    "staged yok" (rc=0, bos cikti) ile "git calismadi" karisamaz.
    Unstaged (worktree) degisimlere bakilmaz.
    """
    result = git_run("diff", "--cached", "--name-only")
    if result.returncode != 0:
        raise GitError(
            "git diff --cached basarisiz: %s" % _first_line(result.stderr))
    return [ln.strip() for ln in result.stdout.splitlines() if ln.strip()]


def manifest_version(text: str | None) -> str | None:
    """Manifest `version` degerini AST (dict literal) ile, olmazsa regex ile alir.

    Mukerrer `version` anahtarinda SON deger gecerlidir (Python dict ve Odoo
    manifest yuklemesi ayni semantigi kullanir); bu yuzden ilk eslesmede
    donmek yerine degeri tutmaya devam edilir. Regex fallback'te de son
    eslesme alinir. Parse edilemezse None doner (cagiran FAIL sayar).
    """
    if not text:
        return None
    try:
        tree = ast.parse(text)
    except SyntaxError:
        tree = None
    if tree is not None:
        for node in ast.walk(tree):
            if not isinstance(node, ast.Dict):
                continue
            found = None
            seen = False
            for key_node, value_node in zip(node.keys, node.values):
                if (isinstance(key_node, ast.Constant)
                        and key_node.value == "version"
                        and isinstance(value_node, ast.Constant)
                        and isinstance(value_node.value, str)):
                    found = value_node.value
                    seen = True
            if seen:
                return found
        return None
    matches = VERSION_RE.findall(text)
    return matches[-1] if matches else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--staged", action="store_true", default=True,
        help="Staged (index) diff'e bak (varsayilan davranis; bayrak uyumluluk icindir)",
    )
    parser.parse_args(argv)

    if os.environ.get("SKIP_MANIFEST_BUMP") == "1":
        print("check_manifest_bump: SKIP_MANIFEST_BUMP=1 -> kapi atlandi (uyari)", file=sys.stderr)
        return 0

    try:
        modules: dict[str, list[str]] = {}
        for path in staged_files():
            parts = path.split("/")
            if len(parts) < 2 or not parts[0].startswith("matiamobility_"):
                continue
            if pathlib.PurePosixPath(path).suffix.lower() not in CODE_SUFFIXES:
                continue
            modules.setdefault(parts[0], []).append(path)

        offenders: list[tuple[str, str | None, str | None]] = []
        for module in sorted(modules):
            manifest = "%s/__manifest__.py" % module
            head_text, head_missing = git_show("HEAD:%s" % manifest)
            if head_missing:
                continue  # yeni modul: karsilastirilacak HEAD manifesti yok
            staged_text, staged_missing = git_show(":%s" % manifest)
            head_version = manifest_version(head_text)
            staged_version = None if staged_missing else manifest_version(staged_text)
            if staged_missing or head_version is None or staged_version is None \
                    or head_version == staged_version:
                offenders.append((module, head_version, staged_version))
    except (GitError, OSError) as exc:
        # Fail-closed: git calismiyorsa/bozuksa "temiz" varsayilmaz. OSError
        # (orn. git binary yoksa FileNotFoundError) da traceback yerine temiz
        # mesaja donusur; exit 1 korunur.
        print("check_manifest_bump: FAIL (git hatasi, kapi fail-closed): %s" % exc,
              file=sys.stderr)
        return 1

    if offenders:
        for module, head_version, staged_version in offenders:
            print(
                "check_manifest_bump: FAIL %s: kod/asset degisikligi staged ama "
                "manifest version %s -> %s (bump gerekli)"
                % (module, head_version, staged_version),
                file=sys.stderr,
            )
        print("check_manifest_bump: __manifest__.py version alanini artirin "
              "(ornek: 19.0.1.0.12 -> 19.0.1.0.13) ve manifesti de stage edin.",
              file=sys.stderr)
        print("check_manifest_bump: yalnizca acil durumda SKIP_MANIFEST_BUMP=1 kullanin.",
              file=sys.stderr)
        return 1

    print("check_manifest_bump: OK - %d modul kontrol edildi, bump sorunu yok"
          % len(modules))
    return 0


if __name__ == "__main__":
    sys.exit(main())
