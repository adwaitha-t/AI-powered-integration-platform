# Submission checklist

Fill in the links marked **TODO** before submitting.

| # | Item | Where it is |
|---|---|---|
| 1 | **Figma link** | https://www.figma.com/design/Fp2toAXPDoWRyj7tj1buPE: five screens plus a Components frame (Button, Pill, Step, Sidebar). Set sharing to "Anyone with the link can view" before submitting. |
| 2 | **Working prototype link** | **TODO**: the repo link (GitHub) or a deployed URL. Code: this folder (`backend/` + `frontend/`), run with the README |
| 3 | **Short architecture document** | [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) |
| 4 | **Security and safeguards** | [`docs/SECURITY.md`](SECURITY.md) |
| 5 | **AI model selection and reasoning** | [`docs/AI_MODEL.md`](AI_MODEL.md) |

## How the brief is covered

| Brief asks for | Where it is in the prototype |
|---|---|
| Point to the Calendly API doc | Screen 2 has the Calendly docs URL filled in; **Read docs** |
| API client | Generated `client.py` |
| Auth setup | Screen 2 auth choice + vault; generated `auth.py` |
| Retrieve users and usage data | Generated `users.py`, `usage.py`; data sample on screen 4 |
| Error handling | Generated `errors.py`; 401/429/5xx tests; **Fix with AI** |
| Pagination | Generated `pagination.py`; the "every user across pages" test |
| Logging | Generated `logger.py` with masking; the "no token or emails in logs" test |
| Figma of how it looks | Five screens: Dashboard, API docs input, AI code generation, Testing and validation, Deployment |
| Safeguards; sandbox before prod? | `docs/SECURITY.md`; enforced gates on screen 5 |
| Prototype + which AI model | This app; `docs/AI_MODEL.md` |

## Sharing the prototype

Option A (simplest): push this folder to a GitHub repo and share the link; reviewers follow the README.

Option B (hosted demo):
- Backend: deploy `backend/` to Render, Railway or Fly.io with the start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, and set `GEMINI_API_KEY` and `FRONTEND_ORIGIN` there.
- Frontend: deploy `frontend/` to Vercel or Netlify. Point `/api` at the backend: add a rewrite in the host's settings, or change the `fetch` base in `frontend/src/api.js`.
- Keep the Gemini key only in the backend's environment settings, never in the frontend.

A short screen recording of the demo script in the README is a good backup if reviewers can't run it.
