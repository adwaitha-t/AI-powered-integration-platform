# Architecture — AI Integration Builder

## The problem

Every SaaS app has its own API, sign-in model, rate limits and data shapes, so each new integration needs engineering time. The builder lets a customer paste an app's API docs and get working, tested, read-only integration code for **users and usage data**. It never reaches production without a person approving it.

## Flow

```mermaid
flowchart LR
  A[Paste API docs URL] --> B[Safe fetch<br/>https only, no private IPs]
  B --> C[Gemini: parse docs<br/>endpoints, auth, paging, limits]
  C --> D[Customer picks endpoints<br/>+ auth method, token to vault]
  D --> E[Gemini: generate 7 files]
  E --> F[Static checks<br/>+ Gemini review]
  F -->|pass| G[Sandbox run<br/>10 tests]
  G -->|fail| H[Gemini: propose fix]
  H --> I{Person approves diff?}
  I -->|yes| F
  G -->|pass| J[Deploy to sandbox]
  J --> K[Request approval]
  K --> L{Second person approves<br/>+ adds prod token}
  L -->|yes| M[Production]
  M -->|any code change| K
```

## Components

| Layer | What it does | Where |
|---|---|---|
| **React UI** (Vite) | Five screens: dashboard, API docs and auth, code review, test results, deployment. Plus the audit log and a demo user switcher. | `frontend/src/` |
| **FastAPI** | REST API. Every request carries a user; permission checks run on the server. | `backend/app/main.py` |
| **Workflow service** | Holds the state machine and its gates: no run without passing checks; no approval request without a passing run of the *exact* code hash; no self-approval; no production without a production token; a code change cancels the approval. | `services/integrations.py` |
| **Docs fetcher** | Fetches customer-supplied URLs with SSRF protection: https only, public IPs only, redirects re-checked at every hop, 3 MB and 15 s limits. HTML is turned into plain text. | `services/docs_fetcher.py` |
| **AI service** | One place for every model call: *parse docs*, *generate code*, *review code*, *fix after failed tests*, *revise on request*. JSON-only output, checked for shape; untrusted content is fenced off; sample mode when there's no key. | `ai/service.py`, `ai/prompts.py` |
| **Validator** | Deterministic static checks with Python's AST: syntax, required files and interface, no secrets, one allowed host, GET only, approved imports only, no eval/exec/open/dunder tricks. | `security/validator.py` |
| **Sandbox** | Runs the code in a separate `python -I` process in a temp directory, with a clean environment, CPU/memory/file limits and a timeout. A harness locks DNS to one host, routes HTTP to a fake Calendly API, records every request and runs 10 tests. | `sandbox/runner.py`, `sandbox/harness.py` |
| **Vault** | Tokens encrypted at rest (Fernet). The API returns only `vault://<id>/<env>` references. Only the sandbox runner decrypts, into the child process's environment. | `security/vault.py` |
| **Store + audit** | JSON-file store and an append-only audit log of every action by people and the AI. | `store.py` |

## The contract the AI must meet

Generated code is a package with exactly 7 files and a fixed interface. That's what makes it testable and safe to run:

- `client.py` — `ApiClient(secret_ref).get(path, params) -> dict`
- `auth.py` — `get_token(secret_ref)`, using the platform-supplied `vault.read_secret`
- `users.py` — `list_users(client) -> [{id, name, email, role, …}]`
- `usage.py` — `usage_per_user(client, days=30) -> {user_id: count}`
- `pagination.py`, `errors.py`, `logger.py`

Because every integration exposes the same functions, the same test harness and the same downstream sync work for any app.

## Data model (per integration)

`analysis` (what the AI read in the docs) → `selections` (endpoints, outputs, auth method) → `versions[]` (files, hash, validation, review, model) → `test_runs[]` (results, logs, sample, hash) → `pending_fix` (a proposed diff) → `deployments.sandbox / .production` → `approval` (requester, approver, hash, decision). The `secrets` field stores only vault references.

## From prototype to production

| Prototype | Production |
|---|---|
| Local `python -I` process with rlimits | gVisor/Firecracker container or a K8s Job: read-only filesystem, no service account, NetworkPolicy egress allowlist to the one API host |
| Fake Calendly API for tests | A library of recorded fixtures per app, plus the customer's own sandbox tenant |
| JSON-file store | Postgres; the audit log in an append-only table or WORM storage |
| Local Fernet vault | AWS Secrets Manager / GCP Secret Manager / HashiCorp Vault, with short-lived tokens and OAuth refresh |
| Demo user menu | SSO (SAML/OIDC) with the customer's role mapping |
| Runs on request | Scheduler (Celery/Temporal) for syncs, alerts on failure, automatic pause on repeated auth errors |
