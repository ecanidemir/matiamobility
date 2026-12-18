#!/usr/bin/env python3
"""Manifest version bump gate (matiamobility).

Kural (.agents/rules.md 4): `matiamobility_<mod>/` altinda kod/asset degisen
HER commit ayni commit'te `__manifest__.py` `version` artirir (schema/data
degisikliginden bagimsiz; yalniz Python/view/asset degisikligi de dahil).
Aksi halde staging `auto_upgrade ON` iken `-u` calismaz ve degisiklik
sessizce atlanir.

Bu script modul altinda `.py/.xml/.js/.css/.scss/.csv` staged degisimi
varken manifest version'un ayni kaldigini gorurse sifir disi doner.

Atlama (yalnizca acil durum): SKIP_MANIFEST_BUMP=1 git commit ...
"""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys

CODE_SUFFIXES = (".py", ".xml", ".js", ".css", ".scss", ".csv")
VERSION_RE = re.compile(r"""["']version["']\s*:\s*["']([^"']+)["']""")


def git(*args: str) -> str:
    result = subprocess.run(["git", *args], capture_output=True, text=True)
    if result.returncode != 0:
        return ""
    return result.stdout


def changed_files() -> list[str]:
    staged = git("diff", "--name-only", "--cached").strip()
    if staged:
        return [line for line in staged.splitlines() if line.strip()]
    unstaged = git("diff", "--name-only", "HEAD").strip()
    return [line for line in unstaged.splitlines() if line.strip()]


def manifest_version(text: str) -> str | None:
    match = VERSION_RE.search(text)
    return match.group(1) if match else None


def head_file(path: str) -> str:
    return git("show", f"HEAD:{path}")


def main() -> int:
    if os.environ.get("SKIP_MANIFEST_BUMP") == "1":
        print("check_manifest_bump: SKIP_MANIFEST_BUMP=1 -> kapi atlandi")
        return 0

    offenders: list[tuple[str, str]] = []

    for path in changed_files():
        parts = path.split("/")
        if len(parts) < 2 or not parts[0].startswith("matiamobility_"):
            continue
        module = parts[0]
        relative = "/".join(parts[1:])
        if not relative.lower().endswith(CODE_SUFFIXES):
            continue

        manifest = f"{module}/__manifest__.py"
        head_manifest = head_file(manifest)
        if not head_manifest:
            continue  # yeni modul: karsilastirilacak HEAD yok

        try:
            with open(manifest, encoding="utf-8") as handle:
                current_text = handle.read()
        except OSError:
            continue

        head_version = manifest_version(head_manifest)
        current_version = manifest_version(current_text)
        if head_version and current_version and head_version == current_version:
            offenders.append((module, current_version))

    if not offenders:
        return 0

    seen: set[str] = set()
    for module, version in offenders:
        if module in seen:
            continue
        seen.add(module)
        print(
            f"check_manifest_bump: {module} -> kod/asset degisti "
            f"ama manifest version hala {version}",
            file=sys.stderr,
        )

    print(
        "check_manifest_bump: modul altinda kod/asset degisikligi var, "
        "__manifest__.py version artirin (ornek: 19.0.1.0.12 -> 19.0.1.0.13).",
        file=sys.stderr,
    )
    print(
        "check_manifest_bump: yalnizca acil durumda SKIP_MANIFEST_BUMP=1 kullanin.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
