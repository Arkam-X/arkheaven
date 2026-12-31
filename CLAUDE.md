# Arkheaven

Hosted AI bots for small businesses. Read `SPEC.md` for scope and `tasks/todo.md` for the current task.

- Write simple, readable code, the way a working engineer would. No speculative layers, options or helpers.
- Do one task at a time. Build only what the task and spec ask for.
- Every tenant-owned table has `tenant_id`, row-level security and an isolation test.
- Never log or commit secrets or visitor messages.
- Run lint, types and tests before calling a task done, and report failures honestly.
- Bots are always hosted by us. No code download or export.
- When you fix an important bug, add it to `INCIDENT.md` in the same commit.
