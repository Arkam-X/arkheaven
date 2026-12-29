# Arkheaven V1 Tasks

Plan: `tasks/plan.md`. Spec: `SPEC.md`.

**Every task also requires:** lint, types and tests pass; new tables and endpoints have isolation tests; the spec is updated if a decision changed.

Paths under `api/` mean `services/api/src/arkheaven/`. Tests and generated files are not listed. Size: S = 1-2 files, M = 3-5 files.

## Phase 1: Foundation

- [x] **1. Scaffold the API and local services** (M, depends on: none)
  - Acceptance: Postgres with pgvector, local Supabase Auth and Storage, and a mail catcher start locally; `/healthz` reports database status; errors use the spec's shape.
  - Verify: `pytest`; open `/healthz`.
  - Files: `services/api/pyproject.toml`, `api/main.py`, `api/core/`, `infra/compose.dev.yml`
- [x] **2. Scaffold the web app and CI** (M, depends on: 1)
  - Acceptance: the web app builds and shows API status; CI runs lint, types, tests and a dependency scan.
  - Verify: `pnpm -r build`; run the CI steps locally.
  - Files: `apps/web/`, `pnpm-workspace.yaml`, `.github/workflows/ci.yml`
- [x] **3. Tenant isolation** (M, depends on: 1)
  - Acceptance: `TenantSession` sets the tenant per transaction; a query without a tenant returns no rows; the app role cannot bypass row-level security, and a tenant setting never leaks between pooled connections.
  - Verify: `pytest tests/isolation`.
  - Files: `api/core/db.py`, first migration, `api/identity/models.py`, isolation test helpers
- [x] **4. Login and workspace** (M, depends on: 2, 3)
  - Acceptance: email login works locally and Google login is configurable; first login creates one workspace even if requests race; expired or forged tokens get 401.
  - Verify: API tests; log in by hand.
  - Files: `api/identity/service.py`, `api/identity/routes.py`, login page, web API client

### Checkpoint A
- [ ] Two users can log in, and neither can reach the other's data.

## Phase 2: Risky parts

- [x] **5. Choose the embedding model** (M, depends on: 1)
  - Acceptance: at least 50 questions with expected sources across English, Hindi, Hinglish and unanswerable; embeddinggemma and e5 compared on accuracy, memory and CPU speed; decision recorded.
  - Verify: the comparison script gives the same accuracy twice.
  - Files: `evals/questions.jsonl`, `evals/corpus/`, `evals/compare.py`, `docs/adr/0001-embedding-model.md`
- [x] **6. Embeddings client** (S, depends on: 5)
  - Acceptance: embeds queries and passages in batches through the API set in settings; works with Ollama; wrong vector sizes and provider failures give clear errors; tests use a fake.
  - Verify: `pytest -k embeddings`; one manual run against Ollama gives the same accuracy as task 5.
  - Files: `api/knowledge/embeddings.py`, `api/core/settings.py`
- [x] **7. Encrypted provider keys** (M, depends on: 4)
  - Acceptance: keys are encrypted with a master key held outside the database; responses show only the last four characters; no key text appears in logs or errors.
  - Verify: tests that search logs, responses and database rows for a known key.
  - Files: `api/credentials/crypto.py`, `service.py`, `routes.py`, migration
- [x] **8. Model adapters and catalogue** (M, depends on: 7)
  - Acceptance: OpenAI, Gemini and OpenRouter share one `generate()` with streaming, tools and token counts; saving a key tests it first; owners see only suitable models.
  - Verify: the same tests for each provider, using imitated replies; one real run of `scripts/try_models.py` for each provider before launch, and at least one to finish this task. On 2026-12-28 Gemini passed, and OpenRouter passed with a free NVIDIA model. Still to do: OpenAI, and the two OpenRouter models we offer.
  - Files: `api/models/client.py`, `catalogue.py`, `routes.py`, `scripts/try_models.py`

### Checkpoint B
- [ ] Search accuracy meets the spec's targets, or the query-rewriting fallback is agreed.
- [ ] A real provider returns a streamed reply.

## Phase 3: First answers

- [x] **9. Bots and templates** (M, depends on: 4)
  - Acceptance: create, edit and delete a draft bot; five templates prefill settings; the one-bot limit comes from entitlements.
  - Verify: `pytest -k bots`.
  - Files: `api/bots/models.py`, `service.py`, `routes.py`, `settings.py`, `templates.py`, `api/identity/limits.py`, migration
- [x] **10. Index typed text** (M, depends on: 6, 9)
  - Acceptance: text and Q&A are chunked by heading and indexed by the worker under the right tenant; unchanged text is skipped; updates swap in one transaction, and failures can be retried.
  - Verify: integration tests that include a worker crash mid-job.
  - Files: `api/jobs.py`, `api/knowledge/chunking.py`, `indexing.py`, `models.py`, `service.py`, `routes.py`, migration
- [x] **11. Hybrid search** (S, depends on: 10)
  - Acceptance: vector and keyword results are fused; results only come from the bot's own knowledge; eval targets are met through the real search code.
  - Verify: unit tests; run the evals.
  - Files: `api/knowledge/search.py`, `evals/run.py`, `docs/adr/0002-search.md`, migration
- [x] **12. Agent loop** (M, depends on: 8, 11)
  - Acceptance: `run_agent()` searches, calls the model, runs only permitted tools and streams events; it stops at the call, time and token limits; unsupported questions lead to the contact form.
  - Verify: unit tests with a fake model, including one that keeps calling tools; one run of `evals/answers.py` with a real model, which must offer the form for 90% of unanswerable questions.
  - Files: `api/runtime/agent.py`, `prompt.py`, `tools.py`, `events.py`, `evals/answers.py`
- [x] **13. Conversations and test chat** (M, depends on: 12)
  - Acceptance: the draft bot answers over SSE; messages, sources and usage are saved (the version is added in task 19); a second message during a run gets 409, and a crashed run's lease expires.
  - Verify: integration tests for concurrency, disconnects and provider errors.
  - Files: `api/runtime/service.py`, `models.py`, `routes.py`, migration
- [x] **14. Studio setup and test screen** (M, depends on: 13)
  - Acceptance: an owner picks a template, types facts and chats using their own key (the free trial comes with its limits in task 20); sources are shown; it works on a phone-sized screen.
  - Verify: Playwright with the fake provider; try it by hand.
  - Files: setup page, behaviour form, knowledge text form, chat component

### Checkpoint C: first demo
- [ ] An owner types in facts and gets correct, sourced answers in English, Hindi and Hinglish.

## Phase 4: Real knowledge

- [ ] **15. File uploads** (M, depends on: 10)
  - Acceptance: PDF, DOCX, TXT and Markdown are indexed; wrong types, oversized files and scanned PDFs give clear errors; parsing has time and memory limits.
  - Verify: tests with good, broken, encrypted and oversized files.
  - Files: `api/knowledge/parsers.py`, `uploads.py`, `storage.py`
- [ ] **16. Safe web fetcher** (S, depends on: 1)
  - Acceptance: internal and metadata addresses are blocked for IPv4 and IPv6; redirects are re-checked and the connection uses the checked IP; size and time are capped.
  - Verify: security tests, including DNS that changes between check and use.
  - Files: `api/core/safe_fetch.py`
- [ ] **17. Website import** (M, depends on: 10, 16)
  - Acceptance: finds up to 50 same-domain pages and respects robots.txt; the owner chooses pages before indexing; JavaScript-only pages are flagged.
  - Verify: tests against a local sample site; import one real site you have permission to use.
  - Files: `api/knowledge/crawler.py`, `extract.py`, `imports.py`, migration
- [ ] **18. Knowledge screen** (M, depends on: 14, 15, 17)
  - Acceptance: owners import, upload, review, edit, retry and delete sources; status updates without a refresh; deleted content stops appearing in answers at once.
  - Verify: Playwright.
  - Files: knowledge page, import dialog, upload component, source list

### Checkpoint D
- [ ] A real 50-page website is imported within 10 minutes and answers correctly.

## Phase 5: Go live

- [ ] **19. Publish, roll back, unpublish** (M, depends on: 13)
  - Acceptance: publishing creates an unchangeable version; rollback restores settings; unpublishing stops new replies at once.
  - Verify: `pytest -k publish`; edit a draft and confirm the live bot is unchanged.
  - Files: `api/bots/versions.py`, `routes.py`, publish bar, migration
- [ ] **20. Limits and suspension** (M, depends on: 19)
  - Acceptance: visitor, IP, API key and daily bot limits hold under parallel requests; owners without a key can chat on the free trial, which stops at 30 replies and at the platform's daily cap; a suspended bot or tenant cannot reply; IP addresses are stored only as keyed hashes.
  - Verify: parallel integration tests.
  - Files: `api/channels/limits.py`, `api/core/entitlements.py`, migration
- [ ] **21. Visitor sessions and public chat** (M, depends on: 20)
  - Acceptance: signed tokens expire and work for one bot; visitors read only their own conversation; retried messages are not processed twice.
  - Verify: tests with expired, altered and wrong-bot tokens.
  - Files: `api/channels/sessions.py`, `public_routes.py`, `api/runtime/service.py`
- [ ] **22. Hosted chat page** (M, depends on: 21)
  - Acceptance: `/c/{public_id}` streams replies with the bot's branding and AI notice; Markdown is safe; it is usable by keyboard and on a phone.
  - Verify: Playwright, including an attempted script injection.
  - Files: chat page, message list, safe Markdown component, theme helper
- [ ] **23. Website widget** (M, depends on: 22)
  - Acceptance: one script tag gives a pop-up or inline chat; under 15 KB gzipped and non-blocking; sites not on the allowed list cannot embed it.
  - Verify: Playwright on allowed and blocked test sites; try WordPress and Shopify.
  - Files: `apps/widget/src/index.ts`, build config, `frame-ancestors` middleware, sample page
- [ ] **24. Contact form and leads** (M, depends on: 22)
  - Acceptance: the form appears when the bot cannot help; consent is required and its text and time are saved; double submits create one lead.
  - Verify: `pytest -k leads`; Playwright.
  - Files: `api/leads/models.py`, `service.py`, `routes.py`, form component, migration
- [ ] **25. Email alerts** (S, depends on: 24)
  - Acceptance: a new lead emails the owner, with retries; key problems email at most once a day; an email failure never loses a lead.
  - Verify: integration tests with the local mail catcher.
  - Files: `api/core/email.py`, `api/jobs/alerts.py`
- [ ] **26. REST API** (M, depends on: 20, 24)
  - Acceptance: a key works for its own bot only, is shown once and can be revoked; `/api/v1/chat` works with and without streaming; `/api/v1/leads` rejects requests without consent.
  - Verify: tests with revoked, wrong-bot and rate-limited keys; call it with `curl`.
  - Files: `api/channels/api_keys.py`, `customer_routes.py`, migration
- [ ] **27. Install screen and API page** (M, depends on: 23, 26)
  - Acceptance: owners copy the script tag, link and QR code, and manage domains and API keys; guides cover plain HTML, WordPress and Shopify; the API page has working `curl`, Python and JavaScript server examples.
  - Verify: follow each guide exactly as written.
  - Files: install page, key manager, QR component, API docs page

### Checkpoint E: live test
- [ ] The widget, link and REST API all answer from the same published bot on our server.

## Phase 6: Pilot ready

- [ ] **28. Conversations and leads screens** (M, depends on: 24)
  - Acceptance: owners browse and delete conversations and leads; leads export to CSV safely for spreadsheets; usage totals match saved records.
  - Verify: Playwright; a CSV formula-injection test.
  - Files: conversations page, leads page, overview page, records routes
- [ ] **29. Retention and deletion** (M, depends on: 28)
  - Acceptance: old conversations and leads are removed on schedule; deleting a bot removes its files and data; privacy and AI notices are in place.
  - Verify: integration tests with a changed clock that check database and storage.
  - Files: `api/jobs/retention.py`, `api/bots/deletion.py`, privacy page
- [ ] **30. Operator tools** (S, depends on: 20)
  - Acceptance: commands suspend and restore a bot or tenant, with an audit record; logs carry request IDs and no message text; failed runs and queue delay can be listed.
  - Verify: `pytest -k operator`; inspect the logs of a full chat.
  - Files: `api/core/cli.py`, `api/core/logging.py`
- [ ] **31. Production images** (M, depends on: 27)
  - Acceptance: web, API and worker start from one Compose file as non-root users; the app refuses to start with missing or default secrets; setup and upgrade steps are written down.
  - Verify: a clean start from the images on a different port.
  - Files: Dockerfiles, `infra/compose.prod.yml`, `docs/deploy.md`
- [ ] **32. Full pilot check** (M, depends on: 25, 29, 30, 31)
  - Acceptance: the full signup-to-lead test passes; p95 processing before the model call is under 1 second with 10 chats; every automated success criterion in the spec is checked and recorded.
  - Verify: Playwright, load test, isolation, security and eval suites.
  - Files: end-to-end test, load test, `docs/pilot-report.md`

### Checkpoint F: pilot
- [ ] 3 non-technical people publish a bot in under 10 minutes each.
- [ ] Spec success criteria reviewed before inviting real businesses.
