# Arkheaven

Hosted AI assistants for small businesses. See `SPEC.md` for scope and `tasks/todo.md` for progress.

## Run it locally

Needs Docker, uv, Node 24 and [Ollama](https://ollama.com).

```powershell
npx supabase start
ollama pull embeddinggemma
corepack pnpm install

cd services/api
copy .env.example .env   # then fill in CREDENTIALS_MASTER_KEY, as explained in the file
uv run alembic upgrade head
uv run uvicorn arkheaven.main:app --reload --loop asyncio:SelectorEventLoop
```

In a second terminal, start the worker. It prepares owners' text for search and sends them emails:

```powershell
cd services/api
uv run procrastinate --app=arkheaven.jobs.app worker
```

In a third terminal, from the project root:

```powershell
copy apps/web/.env.example apps/web/.env.local
corepack pnpm --filter web dev
```

Put the publishable key from `npx supabase status` in `apps/web/.env.local`.

Open http://localhost:3000 and log in with any email address. Local emails are not really sent:
they arrive in the test mailbox at http://localhost:54324.

To try the widget, allow `127.0.0.1` on the bot's Install page, publish, and start a sample website:

```powershell
corepack pnpm --filter widget sample
```

Then open http://127.0.0.1:5500/?bot=PUBLIC_ID, with the ID from the Install page. Add `&inline` to
see the chat inside the page.

## Run the tests

```powershell
cd services/api
uv run pytest
```

Tests use a separate database, `arkheaven_test`, which is recreated on every run.

The browser tests need Chrome, Supabase and Ollama. They start their own API, worker and web app
with a fake AI provider, and create test accounts in your local database:

```powershell
corepack pnpm --filter web exec playwright test
```

## See tenant isolation for yourself

Open the database as the restricted app user:

```powershell
docker exec -it supabase_db_arkheaven psql "postgresql://arkheaven_app:local-only@127.0.0.1/postgres"
```

Paste this. It adds two businesses and undoes everything at the end:

```sql
begin;
select set_config('app.tenant_id', '11111111-1111-1111-1111-111111111111', true);
insert into app.tenants (id, name) values ('11111111-1111-1111-1111-111111111111', 'Cafe');

select set_config('app.tenant_id', '22222222-2222-2222-2222-222222222222', true);
insert into app.tenants (id, name) values ('22222222-2222-2222-2222-222222222222', 'Salon');

select name from app.tenants;  -- only Salon
select set_config('app.tenant_id', '', true);
select name from app.tenants;  -- nothing
rollback;
```

Type `\q` to leave.
