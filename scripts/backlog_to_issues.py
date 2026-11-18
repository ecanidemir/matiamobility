#!/usr/bin/env python3
"""Mirror .opencode/backlog/*.md files to GitHub Issues.

Backlog dosyalari YAML frontmatter tasir:

    ---
    id: qc-ncr-split-vendor-gap
    title: Bolmede tedarikci cikmazi (kaynak-kilitli alan)
    kind: implementation
    status: queued
    ---

Kullanim:

    python scripts/backlog_to_issues.py              # dry-run (varsayilan)
    python scripts/backlog_to_issues.py --create     # issue olustur
    python scripts/backlog_to_issues.py --create --include-done

Notlar:
- Yalnizca `status` alani OPEN_STATUSES icinde olan dosyalar acilir.
- Basliklar normalize edilerek karsilastirilir; var olan issue tekrar acilmaz.
- Etiketler repoda yoksa once olusturulmalidir (gh label create ...).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import unicodedata

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
BACKLOG = REPO_ROOT / ".opencode" / "backlog"

OPEN_STATUSES = {"queued", "todo", "in-progress", "to-integrate"}
DONE_STATUSES = {"done"}
FRONTMATTER = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.DOTALL)


def parse_entry(path: pathlib.Path) -> dict | None:
    text = path.read_text(encoding="utf-8")
    match = FRONTMATTER.match(text)
    if not match:
        return None
    meta_raw, body = match.groups()
    meta: dict[str, str] = {}
    for line in meta_raw.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        meta[key.strip()] = value.strip()

    title = meta.get("title") or meta.get("id") or path.stem
    return {
        "path": path,
        "id": meta.get("id", path.stem),
        "title": title,
        "kind": meta.get("kind", "implementation"),
        "status": meta.get("status", "queued"),
        "body": body.strip(),
    }


def normalize(value: str) -> str:
    ascii_value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", ascii_value.lower()).strip()


def labels_for(entry: dict) -> list[str]:
    labels = ["backlog", f"kind:{entry['kind']}", f"status:{entry['status']}"]
    prefix = entry["id"].split("-", 1)[0]
    if prefix:
        labels.append(f"area:{prefix}")
    return labels


def existing_titles() -> set[str]:
    result = subprocess.run(
        ["gh", "issue", "list", "--state", "all", "--limit", "300", "--json", "title"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(f"gh issue list failed: {result.stderr.strip()}", file=sys.stderr)
        return set()
    try:
        return {normalize(item["title"]) for item in json.loads(result.stdout or "[]")}
    except json.JSONDecodeError:
        return set()


def create_issue(entry: dict, dry_run: bool) -> None:
    labels = ",".join(labels_for(entry))
    print(f"[{ 'DRY' if dry_run else 'NEW' }] {entry['status']:>13} | {entry['id']} | {entry['title']}")
    if dry_run:
        print(f"        labels: {labels}")
        return

    body_path = pathlib.Path(tempfile.gettempdir()) / f"backlog-{entry['id']}.md"
    body_path.write_text(f"{entry['body']}\n\n---\nBacklog id: `{entry['id']}`", encoding="utf-8")
    result = subprocess.run(
        [
            "gh",
            "issue",
            "create",
            "--title",
            entry["title"],
            "--body-file",
            str(body_path),
            "--label",
            labels,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        print(f"        FAILED: {result.stderr.strip()}", file=sys.stderr)
    else:
        print(f"        {result.stdout.strip()}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Mirror backlog markdown to GitHub Issues")
    parser.add_argument("--create", action="store_true", help="gercekten issue olustur (varsayilan dry-run)")
    parser.add_argument("--include-done", action="store_true", help="done durumundakileri de ac")
    args = parser.parse_args()

    entries = [entry for path in sorted(BACKLOG.glob("*.md")) if (entry := parse_entry(path))]
    wanted_statuses = OPEN_STATUSES | (DONE_STATUSES if args.include_done else set())
    entries = [entry for entry in entries if entry["status"] in wanted_statuses]

    known = set() if args.create else existing_titles()

    created = 0
    for entry in entries:
        if entry["id"] in known:
            continue
        create_issue(entry, dry_run=not args.create)
        created += 1

    print(f"\ntoplam: {len(entries)} aday, {created} islem")
    return 0


if __name__ == "__main__":
    sys.exit(main())
