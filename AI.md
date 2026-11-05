# AI Instructions - matiamobility Odoo Hub

Welcome! This repository is designed to be fully compatible with all AI models (Gemini, Claude, GPT, OpenCode, and others).

To ensure consistent business logic, database migrations, layout structures, and Git-deployment workflows:
👉 **You MUST read and follow the master guidelines file: [AGENTS.md](file:///C:/work/20-projects/odoo/matiamobility/AGENTS.md)**

## Codebase Organization Summary

- **Odoo Modules (`matiamobility_*`)**: Production modules (Python models, XML views, automation data). `matiamobility_base` first; `matiamobility_archive` is read-only Odoo 15 archive (F4/F5).
- **Migration Scripts (`scripts/migrate_from_15/`)**: Tools that read Odoo 15 and write to Odoo 19 via XML-RPC. Do not put production Odoo modules here.
- **Task Plans (`plans/`)**: Implementation files for features.
- **Guidance & Architecture (`docs/`)**: Deep dive references. `docs/discovery.md` is read every session; append-only.
- **Local Testing Sandbox (`scratch/`)**: Scratchpad (git-ignored).

Please refer to [AGENTS.md](file:///C:/work/20-projects/odoo/matiamobility/AGENTS.md) for full layout rules and operational gotchas.

---

Reference: @AGENTS.md
