# Implementation Plan: Arkheaven V1

Source spec: `SPEC.md`
Task list: `tasks/todo.md`
Status: approved 2026-12-24

## Overview

Build a hosted platform where a small business owner creates a bot from their website and documents, then connects it through a widget, link or REST API. The plan reaches a working private demo first (checkpoint C), then adds real knowledge sources, publishing and customer channels.

## Architecture decisions

- **Tenant isolation comes first.** Adding it after features exist means revisiting every query.
- **Test search quality early.** Hinglish search is the least certain part, and the embedding model is costly to change later.
- **Plain Python agent loop** behind `run_agent()`. LangGraph can replace it later without changing callers.
- **All channels share one chat service.** Test chat, widget, link and REST API differ only in login and limits.
- **Postgres does the work of several services:** data, vectors, job queue and rate counters.
- **A fake model provider** is built with the real ones, so tests cost nothing.

## Dependency graph

```
Scaffold -> Tenant isolation -> Login
                |
                +-> Credentials -> Model adapters ---+
                +-> Bots and templates --------------+-> Agent loop -> Test chat -> Studio demo
                +-> Embeddings -> Indexing -> Search --+                    |
                                   |                                      v
                                   +-> Files, website import     Publish -> Limits
                                                                          |
                                             Visitor sessions, REST API <-+
                                                     |
                                       Hosted chat -> Widget, Leads -> Launch checks
```

## Phases

| Phase | Tasks | Result |
|---|---|---|
| 1. Foundation | 1-4 | Log in to an isolated workspace |
| 2. Risky parts | 5-8 | Search model chosen; provider keys and models working |
| 3. First answers | 9-14 | Private demo: type in facts, ask questions |
| 4. Real knowledge | 15-18 | Files and website import |
| 5. Go live | 19-27 | Widget, link, REST API and leads |
| 6. Pilot ready | 28-32 | Records, deletion, operations and full checks |

Stop for review at each checkpoint.

## What can run in parallel

- After task 4: tasks 5-6, 7-8 and 9.
- After task 21: hosted chat (22-23) and the REST API (26).
- Never in parallel: database migrations.

## Risks

| Risk | Impact | Response |
|---|---|---|
| Hinglish search is weak | High | Test in task 5. If below target, try rewriting the query into Hindi or English before search. |
| Data leaks between tenants | High | Task 3 first; isolation tests with every new table and endpoint |
| Website import is used to reach internal systems | High | Safe fetcher (task 16) is built and tested before the importer |
| The production embedding model differs from the tested one | Medium | Run the same evals on it, and choose it before the first real customer |
| Provider "OpenAI-compatible" APIs differ | Medium | Contract tests per adapter; only tested models enter the catalogue |
| Many business sites need JavaScript to load | Medium | Detect and explain; measure how common it is in the pilot |
| Owners struggle to create a provider key | Medium | Step-by-step guide in setup; watch this closely in trials |
| Scope grows during the build | Medium | New ideas go to the deferred list in the spec |

## Needed from the project owner

| Item | Needed by |
|---|---|
| A test key for at least one provider | Task 8, manual check only |
| A funded platform key for free trials, with a spending limit set at the provider | Checkpoint E |
| 15-20 real questions customers ask, in Hinglish if possible | Task 5 |
| Supabase project and Google login setup | First deployment; local development uses Docker |
| Choice of production embedding provider, with a key and spending limit | Checkpoint E |
| AWS server, domain and email account | Checkpoint E, for a real website test |
