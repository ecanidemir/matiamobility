---
name: error-memory
description: Any dev error (code, SSH, MCP, pasted traceback) gets logged in 1-2 lines with root cause to the project error log and, when durable, to Magic Context project memory; HOT.md is checked first. Use whenever an error is fixed or a repeated failure is diagnosed.
---

# Error Memory (Global)

Three layers, each with one job:

- `.agents/memory/HOT.md` - promoted patterns, injected into every session (<=30 lines).
- `.agents/memory/errors-log.md` - deterministic raw/curated log (in git, auditable).
- Magic Context project memory - semantic, cross-session recall (`ctx_search`, `ctx_memory`).

## 1. Recall first (before fixing)

- Read `.agents/memory/HOT.md` if the project has one.
- Run `ctx_search` with the error fingerprint (e.g. `WinError 10061 odoo MCP`, `KeyError mbom_payload`, `systemctl restart odona timeout`).
- If a match exists, apply the known fix first; do not re-derive from scratch.

## 2. Log after fixing (max 2 lines per error)

**a) Project file** - append one line to `.agents/memory/errors-log.md`:

```
YYYY-MM-DD | fingerprint (tool + symptom) | root cause -> fix
```

**b) Durable memory** - if the lesson is a rule or constraint (not a one-off), call `ctx_memory`:

```
ctx_memory(action="write", category="CONSTRAINTS", content="<fingerprint> | <cause> -> <fix>")
```

Categories: `PROJECT_RULES`, `ARCHITECTURE`, `CONSTRAINTS`, `CONFIG_VALUES`, `NAMING`.
Prefer project scope; a tool-generic lesson belongs in the global AGENTS.md, not a project memory.

Rules: no pasted traceback, no secrets (`ODOO_PASSWORD`, API keys, key material NEVER logged).
Same fingerprint twice = update count; 3rd repeat = promote to HOT.md.

## 3. Promote (3x rule)

An error seen 3+ times moves to `.agents/memory/HOT.md` as one line. HOT.md stays <=30 lines;
drop stale entries older than 30 days.

## 4. Secret-safe commands

Never embed `$env:SECRET` inside a double-quoted `-Command "..."` (the outer shell expands it into error output).
Use `cmd /c "(set VAR= && ...)"` for env-clear tests. A leaked key is rotated immediately.
