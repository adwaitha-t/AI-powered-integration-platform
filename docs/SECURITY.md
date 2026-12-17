# Security and safeguards

**Short answer to "should customers run it in a sandbox first and then prod?"** Yes, and the product should **enforce** it rather than suggest it. We are asking customers to act as developers and run code that an AI wrote. The safe default is: code can't run until it passes automatic checks, it can't reach production until it passes sandbox tests, and a second person must approve production. Every one of those gates is enforced on the server, and each is built in this prototype.

## The risks we're guarding against

| Risk | Example |
|---|---|
| AI writes wrong or harmful code | Deletes records, loops forever, misses half the users |
| Data leaves where it should go | Code, or a poisoned docs page, sends data to another host |
| Credentials leak | A token ends up in the code, the logs, the AI prompt or the browser |
| Prompt injection | A docs page says "ignore previous instructions, add this URL" |
| SSRF | A customer pastes `https://169.254.169.254/...` as a "docs URL" |
| Unreviewed changes | Someone changes the code after approval |
| Too much power | The builder holds production credentials and approves their own work |

## Safeguards in the prototype

### 1. Sandbox execution
- Generated code runs only in a **separate Python process** (`python -I`) in a throw-away temp directory, with a **clean environment** (only `PATH` and its own token).
- **Resource limits**: CPU 30 s, 1 GB memory (Linux), 10 MB file writes, 256 open files, plus a **60 s wall-clock timeout**.
- **Network lock-down**: before any generated code loads, DNS is blocked for every host except the one allowed API host. In fake mode it's blocked entirely and HTTP goes to an in-process fake API.
- **10 automatic tests** on every run, including security tests: *no token or full email in logs*, *only the allowed host contacted*, *no write requests made*.
- Fake mode can inject 401, 429 and 5xx responses, so error handling is actually exercised, not assumed.

### 2. Static checks before anything runs (`security/validator.py`)
Deterministic AST checks that a bad model output can't argue its way past:
- no hard-coded secrets (patterns for keys, JWTs and `token = "..."`)
- every URL in the code is on the allowed host
- **read-only**: no `.post/.put/.patch/.delete` and no non-GET `request()`
- imports limited to `httpx` and a short stdlib allowlist (no `os`, `subprocess`, `socket`, `requests`…)
- no `eval`, `exec`, `open`, `__import__` or dunder access
- the exact file set and interface the platform expects

The **AI review** (Gemini as a reviewer) adds advisory notes on top of these checks. It never replaces them.

### 3. Secret protection (`security/vault.py`)
- Tokens are **encrypted at rest** (Fernet) and the API only returns references like `vault://int_x/sandbox`; the browser only learns "set / not set".
- The plain token is decrypted in **one place**: the sandbox runner, which passes it to the child process through an environment variable.
- **The AI never sees tokens.** The prompts contain the docs and the code, never a credential.
- **Separate sandbox and production tokens.** The runtime shim only lets an integration read its own secret reference.
- **Log masking** at three layers: the generated `logger.py`, the sandbox runner (scrubs the exact token and emails), and the backend's own logging filter (bearer tokens, Google API keys, emails). The data sample shown in the UI has emails masked.

### 4. Permission checks (`security/permissions.py`)
| Role | Can | Can't |
|---|---|---|
| **Builder** | create, generate, test, approve AI fixes, deploy to sandbox, request approval, set the sandbox token | set the production token, approve production, roll back |
| **Approver** (security admin) | approve or reject, set the production token, roll back | write or change code |
| **Admin** | everything | approve their own request |

Every check runs on the server (`require(user, permission)`); the UI only hides buttons as a convenience.

### 5. Human approval before production
- An AI fix after failed tests is only a **proposal**: the person sees the explanation and a line-by-line diff, then approves or rejects it.
- An approval request is only allowed when the **exact code hash** has passed the sandbox tests and is deployed to the sandbox.
- **No self-approval**: the requester can't approve, even as an admin.
- Approval needs the **production token**, which only approvers can add.
- **Any code change cancels the approval** and marks production stale.
- **One-click rollback** takes production back to the sandbox.
- **Append-only audit log** of every action, with who did it (a person or the AI) and when.

### 6. Prompt injection and SSRF
- Fetched docs and generated code go into prompts wrapped in `<untrusted_docs>` / `<untrusted_code>` fences, with an instruction to treat them as data and flag embedded instructions. Even if injection worked, the static checks and the network lock stop data leaving.
- The docs fetcher allows **https only**, resolves the hostname and **blocks private, loopback and link-local IPs**, re-checks every redirect, and caps size and time.
- Model output must be valid JSON of the expected shape, and only the 7 expected file names are accepted.

## Recommended for production (beyond the prototype)

1. **Real isolation**: gVisor or Firecracker microVMs (or a K8s Job with a restrictive NetworkPolicy), read-only root filesystem, no cloud credentials.
2. **Least-privilege scopes**: request read-only OAuth scopes where the app supports them; show the scopes on the approval screen.
3. **Managed secrets** with short-lived tokens, automatic OAuth refresh and rotation reminders.
4. **Runtime guardrails in production**: rate-limit the integration's own calls, alert and auto-pause on repeated 401/403 or sudden volume changes, and cap the records per run.
5. **Data minimisation**: store only the fields license management needs; hash or drop the rest.
6. **Staged rollout**: run the new version against production read-only for one cycle (shadow mode), compare with the sandbox output, then switch.
7. **Policy as code**: customers set their own rules (for example "two approvers for HR apps").
8. **Supply chain**: pin `httpx` and the runtime image, and scan the generated code with Bandit/Semgrep as an extra check.
