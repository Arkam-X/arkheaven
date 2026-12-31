# Spec: Arkheaven - V1

Status: approved 2026-12-24
Date: 2026-12-24
Background: `INITIAL.md` holds the long-term vision. Where the two disagree, this spec wins for V1.

## 1. Objective

Arkheaven lets a small business owner in India create an AI assistant from their website and documents, then put it on their site, without writing code. We host every bot on our own AWS server. Owners connect to it through a widget, a link or an API.

**V1 goal:** an owner goes from signup to a working bot on their own website in under 10 minutes of active effort, without help. Creating a provider API key is timed separately, because it depends on the provider.

### Users

| User | Needs |
|---|---|
| Owner | Set up a bot, check its answers, publish it, receive leads |
| Visitor | Ask in English, Hindi or Hinglish and get a correct answer or a way to reach the business |
| Operator (us) | See failures and usage, and suspend abusive bots |

### User stories

1. As an owner, I paste my website address and get a bot that knows my business.
2. As an owner, I test the bot privately before customers see it.
3. As an owner, I paste one script tag, or share a link or QR code.
4. As a visitor, I ask in my own language and see where the answer came from.
5. As a visitor, I can leave my contact details when the bot cannot help.
6. As an owner, I get an email for each new lead and can read past conversations.
7. As an owner with a developer, I call my bot from my own website or app through a REST API.

### Assumptions to confirm

- One developer working with Claude; no fixed deadline.
- Domain, servers, cloud accounts and email accounts are handled by the project owner, outside this spec (see section 14).
- Every owner gets a short free trial on our key, then must add their own (BYOK).
- One user per workspace in the UI, though the data model supports more.
- The Studio UI is in English. The bot speaks English, Hindi and Hinglish.

## 2. Capability map

| Module id | Responsibility | Depends on |
|---|---|---|
| `identity` | Login, workspaces, tenant isolation | - |
| `credentials` | Encrypted provider keys | `identity` |
| `models` | Provider adapters, model catalogue, usage figures | `credentials` |
| `bots` | Drafts, versions, publishing, templates | `identity` |
| `knowledge` | Import, parsing, chunking, embedding, search | `identity` |
| `runtime` | Agent loop, limits, conversations, metering | `bots`, `models`, `knowledge` |
| `leads` | Contact form, consent, email alerts | `runtime` |
| `channels` | Hosted chat, widget, REST API, visitor sessions, rate limits | `runtime`, `leads` |
| `studio` | Owner-facing web app | all of the above |

Build order: `identity` -> `credentials`, `bots`, `knowledge` -> `models` -> `runtime` -> `leads` -> `channels`. `studio` screens are built alongside the module they expose.

## 3. Tech stack

Use the latest stable versions when the project is scaffolded, and pin them in lockfiles.

| Area | Choice |
|---|---|
| Studio and hosted chat | Next.js, TypeScript, Tailwind, shadcn/ui |
| Widget | Plain TypeScript loader that opens an iframe |
| API | Python, FastAPI, Pydantic, SQLAlchemy, Alembic |
| Database, login, files | Supabase: Postgres with pgvector and pg_trgm, and Auth. An uploaded file is kept in Postgres only until its text has been read. |
| Background jobs | Procrastinate, over a direct or session-mode connection |
| Agent | Our own plain Python loop behind `run_agent()`; replies streamed over SSE. LangGraph is deferred. |
| Embeddings | OpenAI-style embeddings API: `embeddinggemma` in Ollama for development, optionally a paid provider in production |
| Import | httpx, lxml, protego, pypdfium2, python-docx |
| Hosting | Our AWS server, running Docker images with Docker Compose |
| Tests | pytest, Vitest, Playwright |

```
Visitor site --iframe--> Hosted chat (Next.js) --+
Owner's own app ------> REST API (bot API key) --+
Owner -----------------> Studio (Next.js) -------+--> FastAPI --> Model provider
                                                       |  |        (owner's key)
                                                       |  +--> Embeddings API
                                                       v          ^
                                      Supabase Postgres/Storage   |
                                                       ^          |
                                                       +-- Worker-+
```

The embedding model is chosen in settings and is the same for all customers. See `docs/adr/0001-embedding-model.md`.

## 4. Functional requirements

### 4.1 `identity`
- Sign up and log in by email or Google through Supabase Auth.
- First login creates a workspace (tenant) and an owner membership.
- FastAPI verifies the Supabase token and finds the tenant from the membership. It never trusts a tenant ID sent by the client.

### 4.2 `credentials`
- Supported providers: OpenAI, Gemini, OpenRouter.
- A key is tested with the provider before it is saved, then encrypted.
- After saving, only the last four characters are ever shown. Keys can be replaced or deleted.

### 4.3 `models`
- The runtime calls one internal `generate()` interface. One client serves all providers, because they share the same API; it handles their differences.
- The catalogue is a reviewed file listing provider, model ID, context size, price, and streaming and tool support.
- Owners see only models that match a saved key and support tools and streaming.
- An invalid key or exhausted credit shows visitors a polite unavailable message and emails the owner at most once a day. So does a live bot with no key left to use.
- **Free trial:** each workspace gets 10 bot replies in total on our key, using one low-cost model. The count never resets.
- Owners can add their own key at any time. After the trial the bot pauses until they do. Once a key is added, we never switch back to ours.
- A daily cap across all trials protects our bill. If it is reached, trials pause until the next day.

### 4.4 `bots`
- Settings: name, welcome message, tone, instructions, languages, model, knowledge, colour, logo, allowed domains, alert email.
- Templates: cafe, clinic, salon, shop, services. A template only prefills settings. The clinic template tells the bot not to give medical advice.
- Edits change the draft. Publishing creates an immutable version and makes it live.
- Rollback points the bot at an earlier version and sets the draft back to it, so the owner edits what is live. Unpublishing stops replies immediately.
- Knowledge is shared by all versions of a bot: content edits go live once indexed. Rollback restores settings, not old content. The Studio says so.

### 4.5 `knowledge`
- Sources: website import, PDF, DOCX, TXT, Markdown, and typed text or Q&A.
- Website import stays on the same domain, respects robots.txt, reads up to 50 pages, and lets the owner deselect pages before indexing.
- Scanned PDFs and pages that need JavaScript are reported as unreadable, with advice to paste the text.
- Steps: fetch -> parse -> clean -> split by headings -> embed -> index -> ready.
- Unchanged content is skipped. New chunks replace old ones in a single transaction.
- Every source shows its status and a readable error, and can be retried or deleted.
- Search ranks by meaning, plus exact matches for words containing a digit, such as product codes. The two are combined with reciprocal rank fusion, always within one bot's knowledge. A follow-up is also searched together with the question before it. See `docs/adr/0002-search.md`.
- Use exact vector search in V1. Knowledge bases are small, so an approximate index is unnecessary.

### 4.6 `runtime`
For each message:

1. Resolve the bot, visitor session and live version.
2. Check that the bot is active and within its limits.
3. Claim the conversation with an expiring lease. A second message during a run gets HTTP 409.
4. Save the visitor message, search the knowledge base, and build the prompt.
5. Call the model and stream the reply. Run permitted tools and repeat if needed.
6. Save the reply, sources, version and usage, then release the lease.

- V1 has one tool, `search_knowledge`. It cannot change an outside system. The model marks replies that need the contact form, and our code then shows it.
- Limits per run: 4 model calls, 60 seconds, 1,000 output tokens per call.
- Prompt history: the latest 10 messages.
- If the knowledge does not support an answer, the bot says so and offers the contact form.
- The bot replies in the visitor's language and script.
- When the information does not say how to do something, the bot links to the imported page about it. It never links anywhere else.
- No database connection is held open while waiting for the model.

### 4.7 `leads`
- The contact form is a real form in the chat, not details gathered by the model.
- It appears when the bot cannot answer from its knowledge, when the visitor wants to do something such as apply, book or buy, when they ask for a form, a person or a call, when a reply fails, and when a limit or a missing AI key stops a live bot from replying.
- Fields: name, phone or email, message, and an unticked consent box with a plain notice of purpose.
- Submitting saves the lead with its consent text and time, then emails the owner. A failed email is retried and never loses the lead.
- Owners can view, export as CSV and delete leads.

### 4.8 `channels`
- **Hosted chat:** `/c/{public_id}`, with a downloadable QR code.
- **Widget:** one async script tag that opens the hosted chat in an iframe, either as a pop-up launcher or inline in a page.
- **REST API:** `POST /api/v1/chat` with a bot API key. It takes a message and an optional conversation ID, and returns the reply, sources, conversation ID and whether contact is suggested. Streaming is optional.
- **Bot API keys** work for one bot only, are shown once, are stored as hashes and can be revoked. They are for server-to-server calls and must never go in website code; the Studio says so.
- Apps that collect leads through the API must show their own consent notice and send its text. Requests without consent are rejected.
- Allowed domains are enforced in browsers with a per-bot `frame-ancestors` policy. A domain also covers its `www.` form. With no domains listed, no website can show the chat.
- The public ID is not a secret. Visitors get a signed session token that lasts 24 hours and works for one bot and one conversation.
- Every chat states that it is an AI assistant and links to a privacy notice.

### 4.9 `studio`
- Setup flow: template -> website or files -> test -> publish. The provider key can wait until the trial ends.
- Screens: Overview, Knowledge, Behaviour, Test, Install, Conversations, Leads, Settings.
- Plain wording: "How should it talk?", not "system prompt". Model choice sits under Advanced.
- Works on a mobile phone.

### 4.10 Default limits
Limits are entitlements on the workspace, not `if plan == ...` checks in code. Hours and days are clock hours and days in India, and refused messages are not counted.

| Limit | Default |
|---|---|
| Bots per workspace | 1 |
| Imported pages per bot | 50 |
| Files per bot | 10, up to 10 MB and 500,000 characters of text each |
| Typed texts and Q&A per bot | 100, up to 20,000 characters each |
| Messages per visitor session | 20 per hour |
| Messages per IP address, per bot | 60 per hour |
| API requests per bot API key | 60 per minute |
| Messages per bot, all channels, test chat included | 500 per day |
| Free trial replies per workspace | 10 in total |
| Free trial replies, whole platform | 500 per day |

## 5. Data model

Application tables live in an `app` schema that the Supabase Data API does not expose.

| Table | Main fields |
|---|---|
| `tenants` | name, status, entitlements, trial replies left |
| `trial_days` | day, replies (one platform-wide total, not tenant data) |
| `memberships` | tenant_id, user_id, role |
| `provider_credentials` | tenant_id, provider, ciphertext, wrapped_key, last4, status |
| `bots` | tenant_id, public_id, draft_config, live_version_id, status |
| `bot_versions` | tenant_id, bot_id, number, config, published_at |
| `documents` | tenant_id, bot_id, source_type, url, title, content, status, error, embedding_model |
| `document_files` | tenant_id, bot_id, document_id, data |
| `imports` | tenant_id, bot_id, url, status, error, pages found |
| `chunks` | tenant_id, bot_id, document_id, text, heading, embedding, search fields |
| `conversations` | tenant_id, bot_id, channel, active_run_id, lease_until |
| `messages` | tenant_id, conversation_id, position, client_id, role, content, sources |
| `runs` | tenant_id, conversation_id, bot_version_id, status, error, started_at, finished_at |
| `usage_events` | tenant_id, run_id, provider, model, input_tokens, output_tokens, est_cost |
| `api_keys` | tenant_id, bot_id, name, prefix, key_hash, last_used_at, revoked_at |
| `rate_counters` | tenant_id, bot_id, scope, subject_hash, window_start, count |
| `leads` | tenant_id, bot_id, conversation_id, contact fields, consent_text, consent_at |
| `audit_logs` | tenant_id, actor_id, action, target, at |

- Every table except `tenants` has a `tenant_id`; `tenants` is isolated on its own `id`.
- Child tables use composite foreign keys that include `tenant_id`, so rows cannot link across tenants.
- `usage_events` and `audit_logs` are append-only.
- Documents belong directly to one bot. Sharing knowledge between bots would need a new table.
- The job queue has its own `jobs` schema. Jobs carry only IDs, never content.

## 6. API outline

| Area | Endpoints |
|---|---|
| Workspace | `GET /v1/me` |
| Credentials | `GET, POST /v1/credentials`; `DELETE /v1/credentials/{id}` |
| Models | `GET /v1/models` |
| Bots | `GET, POST /v1/bots`; `GET, PATCH, DELETE /v1/bots/{id}` |
| Publishing | `POST /v1/bots/{id}/publish`, `/rollback`, `/unpublish`; `GET /v1/bots/{id}/versions` |
| Knowledge | `GET, POST /v1/bots/{id}/documents`; `POST /v1/bots/{id}/imports`; `GET, PUT, DELETE /v1/documents/{id}`; `POST /v1/documents/{id}/retry` |
| API keys | `GET, POST /v1/bots/{id}/api-keys`; `DELETE /v1/api-keys/{id}` |
| Testing | `POST /v1/bots/{id}/test-messages` (uses the draft) |
| Records | `GET /v1/bots/{id}/conversations`; `DELETE /v1/conversations/{id}`; `GET /v1/bots/{id}/leads`; `DELETE /v1/leads/{id}` |
| Customer REST API | `POST /api/v1/chat`; `POST /api/v1/leads` (bot API key) |
| Public chat | `GET /public/v1/bots/{public_id}`; `POST /public/v1/bots/{public_id}/sessions`; `GET, POST /public/v1/messages`; `POST /public/v1/leads` |

- Chat stream events: `token`, `sources`, `contact_form`, `done`, `error`.
- Errors use one shape: `{"error": {"code": "...", "message": "...", "request_id": "..."}}`.
- Lists use cursor pagination. Message and lead submissions accept an idempotency key.
- `/api/v1` is the supported customer API: documented, with no breaking changes within a version. `/public/v1` serves only our own chat page and may change.

## 7. Security and privacy

| Risk | Control |
|---|---|
| Cross-tenant access | Forced row-level security. The app role cannot bypass it. Each transaction sets the tenant with `SET LOCAL`. Background jobs do the same. |
| Lookups before the tenant is known | Three narrow database functions only: membership by user, bot by public ID, and bot by API key hash |
| Stolen provider keys | Envelope encryption, with the master key held outside the database. Keys never appear in logs, prompts or API responses. |
| SSRF during website import | HTTP(S) only; private, loopback, link-local and metadata addresses blocked; connect to the checked IP; re-check every redirect; size and time limits |
| Prompt injection | Imported text is treated as untrusted. Permissions are enforced in code. V1 tools cannot affect outside systems. |
| Harmful output in chat | Render a safe Markdown subset, with no raw HTML or remote images |
| Malicious files | Check type and size; parse in the worker with time and memory limits |
| Cost and abuse | The limits in 4.10, plus an operator switch to suspend a bot or tenant |
| Leaked bot API key | One-bot scope, hashed storage, revocation, rate limit, last-used time shown to the owner |
| Compromised packages | Lockfiles with hashes, and dependency scanning in CI |

**Privacy**
- Collect only what the chat and contact form need.
- Conversations are deleted after 90 days and leads after 12 months by default. Owners can delete either sooner.
- Deleting a bot removes its documents, chunks, conversations and leads.
- Owners are told that messages go to the model provider they choose, and that some free provider tiers may use that content. Real visitor chats must not run on such a tier.
- If production uses a paid embedding provider, documents and visitor questions are also sent there, and the privacy notice says so.
- Most duties under India's DPDP rules are reported to start around 13 May 2027. Get the notices reviewed by a qualified person before public launch.

## 8. Commands

These become valid once the project is scaffolded.

```
Local services:  npx supabase start
Install:         uv sync --project services/api --locked
                 pnpm install --frozen-lockfile
API:             uv run --project services/api uvicorn arkheaven.main:app --reload --loop asyncio:SelectorEventLoop
Worker:          uv run --project services/api procrastinate --app=arkheaven.jobs.app worker
Web:             pnpm --filter web dev
Migrate:         uv run --directory services/api alembic upgrade head
Test API:        uv run --directory services/api pytest
Test web:        pnpm -r test
End to end:      pnpm --filter web exec playwright test
Lint:            uv run --directory services/api ruff check .
                 pnpm -r lint
Types:           uv run --directory services/api mypy src
                 pnpm -r typecheck
Build:           pnpm -r build
```

## 9. Project structure

```
apps/web/              Studio and hosted chat
apps/widget/           Embed script
services/api/
  src/arkheaven/
    identity/ credentials/ models/ bots/ knowledge/
    runtime/ leads/ channels/
    core/              Settings, database, errors, logging
    jobs.py            Background job queue
  migrations/
  tests/               unit/ integration/ isolation/
evals/                 Questions and expected sources
supabase/              Local Supabase settings
infra/                 Production Compose file
docs/adr/              Decision records
tasks/                 Plan and task list, after approval
```

A module may import another module's public `service.py`, but not its internals.

## 10. Code style

```python
async def publish_bot(session: TenantSession, bot_id: UUID, actor_id: UUID) -> BotVersion:
    """Freeze the current draft as a new version and make it live."""
    bot = await bots.get_for_update(session, bot_id)
    if bot is None:
        raise NotFound("bot")

    config = PublishableConfig.model_validate(bot.draft_config)
    version = await versions.create_next(session, bot, config)
    bot.live_version_id = version.id
    await audit.record(session, actor_id, "bot.published", target=bot.id)
    return version
```

- Python uses type hints throughout, checked by ruff and mypy. TypeScript runs in strict mode.
- Routes validate and delegate; services hold the logic.
- Database functions take a `TenantSession`, so code cannot run a query without a tenant.
- Comments explain why, not what.
- Keep it small and plain. Write the simplest code that meets the task; no layers, base classes or options for needs we do not have yet.
- Prefer functions over classes, and the standard library or an existing dependency over a new one.
- Split a file when it is hard to follow, not to match a pattern.

## 11. Testing strategy

| Level | Covers |
|---|---|
| Unit | Chunking, rank fusion, limits, prompt building, adapters with recorded responses |
| Integration | API and jobs against real Postgres, never SQLite |
| Isolation | Tenant A tries to read, change and link to tenant B's rows on every table and endpoint |
| Security | SSRF addresses and redirects, key leakage in logs, expired and wrong-bot tokens, revoked and wrong-bot API keys |
| End to end | Signup -> import -> test -> publish -> widget -> lead, using a fake model |
| Evals | At least 50 real-style questions across English, Hindi and Hinglish, including unanswerable ones |

- Every new table or endpoint must come with isolation tests.
- CI makes no paid model calls. Evals that use a real model are run by hand.
- Coverage target: 80% for `services/api`. Isolation tests must always pass.

**Embedding model:** any new model must pass the same eval set before use. Changing it means re-indexing everything, so settle the production model before the first real customer.

## 12. Boundaries

**Always**
- Run lint, types and tests before a commit.
- Add tenant isolation to every new table, query and job.
- Validate input at the edges, and update this spec when a decision changes.

**Ask first**
- Schema changes that lose data, new services, or new major dependencies.
- Anything that costs money, or any deployment.
- Changing a limit, a retention period or the scope of V1.

**Never**
- Commit secrets, or log keys or full visitor messages.
- Bypass row-level security in application code.
- Run customer-supplied code.
- Use real customer data in tests or development.
- Weaken or remove a failing test to get a pass.

## 13. Success criteria

- [ ] In 3 of 3 observed trials, a non-technical person publishes a bot in under 10 minutes of active effort, excluding provider key creation.
- [ ] The widget works on a plain HTML page, WordPress and Shopify.
- [ ] The widget loader is under 15 KB gzipped and does not block page load.
- [ ] A correct source is in the top 5 results for at least 85% of answerable eval questions, and at least 75% of the Hinglish ones.
- [ ] The bot declines or offers contact on at least 90% of unanswerable eval questions.
- [ ] Our own processing before the model call takes under 1 second at p95, with 10 chats running at once.
- [ ] A 50-page website is ready within 10 minutes on the development machine.
- [ ] All isolation and SSRF tests pass.
- [ ] Every completed model call has a usage record.
- [ ] Following only the API page, a developer gets a reply from their bot within 10 minutes.
- [ ] 3 real businesses run the bot on their sites for 2 weeks with no cross-tenant or key-exposure incident.

## 14. Handled by the project owner

These are outside this spec and do not block development:

- Domain, HTTPS, AWS account, server size and costs
- Database hosting plan, backups and monitoring services
- Email account for alerts
- Finding pilot businesses, and the public product name

The application reads these as settings (`PUBLIC_BASE_URL`, `DATABASE_URL`, `STORAGE_*`, `SMTP_*`), so any choice works without code changes. Everything runs locally with Docker, using a local mail catcher. The app exposes `/healthz` and writes structured logs.

## 15. Out of scope (deferred)

| Item | Reason |
|---|---|
| WhatsApp | First after launch; needs Meta onboarding |
| Payments, Razorpay and UPI | Prove demand first |
| Self-hosting or downloading a bot | Not offered to anyone; we host every bot |
| LangGraph | Add when we need branching workflows, human approval steps or multiple agents |
| Custom HTTP tools, OpenAPI | Few pilot owners have an API |
| MCP and custom code | High security cost, low need for this customer |
| Anthropic, Groq and custom model URLs | Add on demand |
| Client SDKs | The REST API is enough at first |
| Repositories and live databases | Different customer |
| Reranking | Only if evals show a need |
| Long-term visitor memory | Privacy cost without a clear need |
| Team roles, marketplace, workflow builder | Later stages |

## 16. Open questions

None that block development.
