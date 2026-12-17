# AI model selection and reasoning

## Choice

**Google Gemini**, through the official `google-genai` Python SDK. The default model is **`gemini-3.8-flash`**, Google's current generally available model per the Gemini API docs (December 2026). It can be changed in one place: `GEMINI_MODEL` in `backend/.env`. A Pro model such as `gemini-3.1-pro-preview` can be used for unusually large or messy API docs.

Check current model IDs at https://ai.google.dev/gemini-api/docs/models before submitting. Model names change often.

## Where the model is used

| Task | Input | Output (JSON) | What checks it afterwards |
|---|---|---|---|
| **1. API documentation parser** | Fetched docs text (fenced as untrusted) | Base URL, allowed host, auth methods, pagination, rate limits, read-only endpoints for users and usage, warnings, confidence | Shape check; non-GET endpoints dropped; allowed host forced to match the base URL; a person picks the endpoints |
| **2. Code generation** | The analysis + the customer's choices | Exactly 7 files with a fixed interface | Static validator (secrets, host, read-only, imports, contract) |
| **3. Code validation** | The code + the analysis | Reviewer summary and issues by severity | Advisory only; the deterministic checks and tests decide |
| **4. Error handling** | Failing tests + sandbox log + code | Only the changed files + a plain-English explanation | A person approves the diff, then static checks and a full sandbox re-run |
| *(extra)* Revise on request | The customer's instruction + code | Changed files + explanation | Same as 4 |

## Why Gemini

1. **Long context.** API docs are large: an OpenAPI spec can be hundreds of KB. Gemini's large context window lets us send whole docs pages instead of building a retrieval pipeline for a first version.
2. **Native JSON output.** `response_mime_type="application/json"` gives parseable output for every task, which the app checks before using. That matters more here than prose quality.
3. **Strong at code.** The task is small, well-specified, idiomatic Python with a known library (`httpx`), which current Gemini models handle well, especially with a strict interface and low temperature (0.1–0.2).
4. **Cost and speed.** A Flash-class model keeps each step fast (the customer waits on parse and generate) and cheap. Generating an integration takes about 5 model calls (parse, generate, review, maybe fix, review), so cost per integration stays small.
5. **Easy to start.** A free API key from Google AI Studio means anyone can run the prototype in minutes. Without a key, the app falls back to sample mode.
6. **Enterprise path.** The same models are on Vertex AI, with data residency, VPC Service Controls and no training on customer data, which security reviews will ask about.

## Why not just one model call

The model is good at reading docs and writing code, but it is not trusted to decide what's safe. So the design splits the work:

- **The model proposes** (analysis, code, fixes).
- **Deterministic code decides** (static checks, sandbox tests, the network lock, permission checks).
- **People approve** (endpoint choice, AI fixes, production).

This means a weaker or cheaper model mostly costs extra fix iterations, not security.

## Model-agnostic by design

Every call goes through `backend/app/ai/service.py` (`GeminiClient.json(system, prompt)`). Switching to OpenAI GPT or Anthropic Claude means writing one small client class with the same `json()` method; the prompts, checks, sandbox and UI stay the same. In production we'd run an **evaluation set** of 20–30 real API docs (Calendly, Zoom, Slack, Okta, HubSpot…) and pick the model, or a mix (Flash for parsing and review, Pro for generation), by measuring:

- first-run sandbox pass rate
- static-check failures per generation
- fix iterations needed to reach 10 of 10
- latency and cost per integration

## Settings used

| Setting | Value | Why |
|---|---|---|
| Temperature | 0.1 for code, 0.2 for analysis and review | Repeatable output; less invention |
| Output | JSON only | Machine-checkable |
| Retries | 3, with back-off, on network and 5xx errors; none on 4xx | Transient failures recover; a bad key fails fast with a clear message |
| Input limit | Docs cut at 120,000 characters | Keeps cost and latency bounded |
