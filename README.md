# AI Integration Builder — prototype

Point it at a SaaS app's API docs (Calendly is the worked example) and it:

1. **Reads the docs** with Gemini and finds the base URL, sign-in method, pagination, rate limits and the read-only endpoints for users and usage.
2. **Generates the integration code**: API client, auth setup, users and usage retrieval, error handling with retries, pagination and logging that masks secrets.
3. **Checks the code** automatically (no secrets, one allowed host, read-only, approved libraries only) and has the AI review it.
4. **Tests it in a sandbox**: a locked-down separate process, with network limited to one host, running 10 tests against a fake Calendly API (auth, paging, 429/5xx retries, log leaks, write attempts).
5. **Fixes failures with AI**, but only after a person reviews and approves the diff.
6. **Deploys to the sandbox**, then to **production only after a second person approves**. Production uses a separate token that only approvers can add, and every step is in an audit log.

Stack: **React (Vite)** frontend, **Python FastAPI** backend, **Google Gemini** (`google-genai` SDK).

---

## What you need

- Python 3.11 or newer
- Node.js 18 or newer
- A Gemini API key from https://aistudio.google.com/apikey. This is optional: without one the app runs in **sample mode** with canned Calendly output, so the full demo still works.

## Run it (two terminals)

**Terminal 1: backend**

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # then put your key in GEMINI_API_KEY
uvicorn app.main:app --reload --port 8000
```

**Terminal 2: frontend**

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173**. The sidebar shows "AI: gemini-3.8-flash" when your key is loaded, or "Sample mode" when there is no key.

**Run the backend tests** (from `backend/`, with the venv active):

```bash
python -m pytest -q
```

## Demo script (about 3 minutes)

1. **Dashboard** → *New integration*. The Calendly docs URL is already filled in → **Read docs**.
2. Review what the AI found, leave the recommended endpoints ticked, keep *Personal access token*. The sandbox token is optional for Calendly, because tests use a fake API → **Generate code**.
3. **Code screen**: click through the 7 files. The automatic checks and the AI review are on the right → **Run tests in sandbox**.
4. **Test screen**: in sample mode, run 1 **fails on purpose** (the paging stops after 100 of 250 users). Click **Fix with AI**, read the explanation and the diff, then **Approve change** → **Run tests again** → 10 of 10 pass.
5. **Continue to deploy** → **Deploy to sandbox** → **Request approval** (approver: Sam Rao).
6. In the sidebar, switch *Signed in as* to **Sam Rao · Security admin**. Paste any production token (a fake value is fine) → **Save to vault** → **Approve and deploy to production**.
7. Open the **Audit log** to see every step. Try the guardrails: Alex can't approve, Sam can't approve without the production token, and changing the code cancels the approval.

With a real Gemini key you can paste other API docs (Zoom, Slack, Notion…). Sandbox tests against the fake API are Calendly-only. For other apps set `SANDBOX_TARGET=live` and add a sandbox token; tests then call the real API with network locked to that one host, and the fault-injection tests are skipped.

## Configuration (`backend/.env`)

| Variable | Default | What it does |
|---|---|---|
| `GEMINI_API_KEY` | empty | Your key. Empty means sample mode. |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Any Gemini model ID, for example `gemini-3.1-pro-preview` for harder docs. |
| `SANDBOX_TARGET` | `fake` | `fake` = built-in fake Calendly API; `live` = the real API host only. |
| `SANDBOX_TIMEOUT_SECONDS` | `60` | Hard limit per test run. |
| `VAULT_KEY` | auto | Fernet key that encrypts stored tokens. Created in `backend/.data/vault.key` if empty. |
| `FRONTEND_ORIGIN` | `http://localhost:5173` | Allowed by CORS. |

To reset all data, stop the backend and delete `backend/.data/`.

## Project layout

```
backend/
  app/main.py                 HTTP API (FastAPI)
  app/services/integrations.py  workflow + gates (tests, approvals, rollback)
  app/services/docs_fetcher.py  safe docs fetching (https only, blocks private IPs)
  app/ai/service.py           all Gemini calls: parse docs, generate, review, fix, revise
  app/ai/prompts.py           system prompts (JSON output, prompt-injection guard)
  app/ai/mock_data.py         sample-mode output (Calendly)
  app/security/validator.py   static checks on generated code
  app/security/vault.py       encrypted secrets, reference-only access
  app/security/permissions.py roles: builder / approver / admin
  app/sandbox/runner.py       isolated child process with limits
  app/sandbox/harness.py      network lock, fake Calendly API, 10 tests
  tests/test_flow.py          end-to-end test of the flow and the gates
frontend/src/
  pages/  Dashboard, NewIntegration (docs + auth), Generate, TestRun, Deploy, Audit
  components/  sidebar, stepper, diff viewer, AI-change approval
docs/
  ARCHITECTURE.md   short architecture document
  SECURITY.md       security and safeguards
  AI_MODEL.md       AI model choice and reasoning
  SUBMISSION.md     checklist and links for submitting
```

## Known limits of the prototype

- Demo users are picked from a menu (the `X-Demo-User` header). Production would use SSO.
- Data is kept in a JSON file and the vault in an encrypted local file. Production would use Postgres and a managed secrets manager.
- The sandbox is a hardened local process. Production would run the same harness in a gVisor or Firecracker container with an egress allowlist (see `docs/SECURITY.md`).
- Many docs sites render with JavaScript, so the fetched text can be thin. The model then leans on what it knows and marks its confidence lower; the screen shows that warning.
