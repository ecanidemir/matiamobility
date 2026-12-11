<!-- ODOO-HUB-MEMORY-RITUAL-START (scripts/setup_new_machine.ps1 yönetir, elle silme) -->

## Memory & Error Logging (MANDATORY, non-skippable)

Magic Context owns durable project memory (shared SQLite across sessions and projects).
The project files remain the deterministic audit trail:

1. **Recall:** on session start and before debugging any error, read the project's `.agents/memory/HOT.md` if present and run `ctx_search` with the task/error fingerprint. Magic Context also auto-searches on new user messages.
2. **Log:** after fixing ANY dev error (code, SSH, MCP, user-pasted traceback), write 1-2 lines max: `fingerprint | root cause -> fix`. Append to `.agents/memory/errors-log.md` and, when the lesson is durable, call `ctx_memory` (action `write`, category PROJECT_RULES / ARCHITECTURE / CONSTRAINTS / CONFIG_VALUES / NAMING).
3. **Promote:** an error recurring 3+ times goes to `HOT.md` (≤30 lines, 30-day expiry).
4. **Never log secrets:** no passwords, API keys, or key material - in any file or memory.

Load the `error-memory` skill whenever an error is fixed or a repeated failure is diagnosed. The historian promotes durable facts automatically; use `ctx_memory` only for rules that must survive immediately.

<!-- ODOO-HUB-MEMORY-RITUAL-END -->
