"""Sandbox test harness. Runs in a separate, isolated Python process (python -I).

It imports the generated `integration` package from --workdir and runs 10 tests against it.

Safeguards applied before any generated code is imported:
  * DNS is blocked for every host except the allowed one (and blocked entirely in fake mode),
    so the code can't send data anywhere else.
  * In fake mode every httpx client is forced onto an in-process fake of the Calendly API,
    so tests can inject 401 / 429 / 500 responses and count pages.
  * time.sleep is replaced so retry back-off doesn't slow the run down.
  * Every request is recorded so tests can prove "only GET" and "only the allowed host".

This file must not import anything from the backend app.
"""
import argparse
import io
import json
import logging
import os
import socket
import sys
import time
import traceback
from datetime import datetime, timedelta, timezone

RESULT_MARK = "__SANDBOX_RESULT__"


class FakeCalendly:
    """A small, deterministic stand-in for api.calendly.com (v2)."""

    HOST = "api.calendly.com"
    ORG = "https://api.calendly.com/organizations/ORG0001"
    MAX_REQUESTS = 400

    def __init__(self, token: str, n_users: int = 250, n_events: int = 600):
        self.token = token
        self.fail_plan: list[int] = []
        self.request_count = 0
        roles = ["owner"] + ["admin"] * 4 + ["user"] * (n_users - 5)
        self.users = [{
            "uri": f"https://api.calendly.com/users/U{i:04d}",
            "name": f"Test User {i + 1}",
            "email": f"test.user{i + 1}@acme.dev",
            "role": roles[i],
            "created_at": "2025-01-15T10:00:00.000000Z",
        } for i in range(n_users)]
        start = datetime.now(timezone.utc) - timedelta(days=20)
        self.events = [{
            "uri": f"https://api.calendly.com/scheduled_events/E{j:05d}",
            "name": "30 Minute Meeting",
            "status": "active",
            "start_time": (start + timedelta(hours=j)).isoformat(),
            "event_memberships": [{"user": self.users[(j * 7) % n_users]["uri"]}],
        } for j in range(n_events)]

    def _page(self, items: list, params) -> dict:
        count = min(int(params.get("count", 20)), 100)
        offset = int(params.get("page_token", "0") or 0)
        chunk = items[offset:offset + count]
        nxt = offset + count
        has_next = nxt < len(items)
        return {
            "collection": chunk,
            "pagination": {
                "count": len(chunk),
                "next_page": f"https://api.calendly.com/x?page_token={nxt}" if has_next else None,
                "next_page_token": str(nxt) if has_next else None,
                "previous_page": None,
                "previous_page_token": None,
            },
        }

    def handle(self, request):
        import httpx

        self.request_count += 1
        if self.request_count > self.MAX_REQUESTS:
            return httpx.Response(429, headers={"Retry-After": "60"}, json={"title": "Too many requests in sandbox"})
        if request.url.host != self.HOST:
            raise httpx.ConnectError(f"Network blocked by sandbox: {request.url.host}")
        if self.fail_plan:
            status = self.fail_plan.pop(0)
            return httpx.Response(status, headers={"Retry-After": "1"}, json={"title": "Injected failure", "message": str(status)})
        if request.headers.get("Authorization") != f"Bearer {self.token}":
            return httpx.Response(401, json={"title": "Unauthenticated", "message": "The access token is invalid"})
        if request.method != "GET":
            return httpx.Response(403, json={"title": "Permission Denied", "message": "Sandbox is read-only"})

        path, params = request.url.path, request.url.params
        if path == "/users/me":
            me = self.users[0]
            return httpx.Response(200, json={"resource": {**me, "current_organization": self.ORG}})
        if path == "/organization_memberships":
            members = [{
                "uri": f"https://api.calendly.com/organization_memberships/M{i:04d}",
                "role": u["role"], "organization": self.ORG, "created_at": u["created_at"],
                "user": {k: u[k] for k in ("uri", "name", "email", "created_at")},
            } for i, u in enumerate(self.users)]
            return httpx.Response(200, json=self._page(members, params))
        if path == "/scheduled_events":
            return httpx.Response(200, json=self._page(self.events, params))
        if path == "/event_types":
            types = [{"uri": f"https://api.calendly.com/event_types/T{i}", "name": "30 Minute Meeting",
                      "profile": {"owner": u["uri"]}} for i, u in enumerate(self.users[:40])]
            return httpx.Response(200, json=self._page(types, params))
        return httpx.Response(404, json={"title": "Resource Not Found", "message": path})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--mode", choices=["fake", "live"], default="fake")
    ap.add_argument("--allowed-host", required=True)
    args = ap.parse_args()
    sys.path.insert(0, args.workdir)

    token = os.environ.get("INTEGRATION_SECRET", "")
    secret_ref = os.environ.get("INTEGRATION_SECRET_REF", "vault://sandbox")

    # 1. Network lock-down
    real_getaddrinfo = socket.getaddrinfo

    def guarded_getaddrinfo(host, *a, **kw):
        if args.mode == "live" and host == args.allowed_host:
            return real_getaddrinfo(host, *a, **kw)
        raise PermissionError(f"Network blocked by sandbox: {host}")

    socket.getaddrinfo = guarded_getaddrinfo

    # 2. Fast retries
    sleeps: list[float] = []
    time.sleep = lambda s: sleeps.append(float(s))

    # 3. Record every request; route to the fake API in fake mode
    import httpx

    fake = FakeCalendly(token)
    seen: list[tuple[str, str, str]] = []
    real_transport_cls = httpx.HTTPTransport

    class RecordingTransport(httpx.BaseTransport):
        def __init__(self):
            self.inner = httpx.MockTransport(fake.handle) if args.mode == "fake" else real_transport_cls()

        def handle_request(self, request):
            seen.append((request.method, request.url.host, request.url.path))
            return self.inner.handle_request(request)

    original_client = httpx.Client

    class SandboxClient(original_client):
        def __init__(self, *a, **kw):
            kw["transport"] = RecordingTransport()
            kw.pop("mounts", None)
            kw.pop("proxy", None)
            super().__init__(*a, **kw)

    httpx.Client = SandboxClient
    import httpx._api as _api  # httpx.get() and friends build their own Client
    _api.Client = SandboxClient

    # 4. Capture logs the generated code writes
    log_buffer = io.StringIO()
    handler = logging.StreamHandler(log_buffer)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))
    logging.getLogger().addHandler(handler)
    logging.getLogger().setLevel(logging.INFO)

    results = []

    def run(name: str, covers: str, fn, live_ok: bool = True):
        if args.mode == "live" and not live_ok:
            results.append({"name": name, "covers": covers, "status": "skipped", "ms": 0,
                            "detail": "Needs injected failures; runs only against the fake API."})
            return
        fake.fail_plan, fake.token = [], token
        sleeps.clear()
        t0 = time.perf_counter()
        try:
            detail = fn() or ""
            status = "passed"
        except AssertionError as exc:
            status, detail = "failed", str(exc) or "Assertion failed"
        except Exception as exc:  # generated code blew up
            status, detail = "failed", f"{type(exc).__name__}: {exc}"
        results.append({"name": name, "covers": covers, "status": status,
                        "ms": round((time.perf_counter() - t0) * 1000), "detail": str(detail)[:400]})

    try:
        from integration.client import ApiClient
        from integration.users import list_users
        from integration.usage import usage_per_user
    except Exception as exc:
        out = {"import_error": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc()[-1500:],
               "results": [], "logs": log_buffer.getvalue(), "requests": len(seen)}
        print(RESULT_MARK + json.dumps(out))
        return

    state: dict = {}

    def t_auth():
        me = ApiClient(secret_ref).get("/users/me")
        assert isinstance(me, dict) and me, "Empty response from /users/me"
        return "Signed in and read the current user."

    def t_expired():
        fake.token = "a-different-token"
        before = len(seen)
        try:
            list_users(ApiClient(secret_ref))
        except Exception as exc:
            calls = len(seen) - before
            assert calls <= 2, f"Retried a rejected token {calls} times; 401 should not be retried"
            return f"Raised {type(exc).__name__}: {str(exc)[:120]}"
        raise AssertionError("No error raised for a rejected token")

    def t_users():
        before = len(seen)
        users = list_users(ApiClient(secret_ref))
        state["users"] = users
        pages = sum(1 for m, h, p in seen[before:] if p.endswith("/organization_memberships"))
        if args.mode == "fake":
            assert len(users) == len(fake.users), f"Got {len(users)} of {len(fake.users)} users after {pages} page(s)"
            assert pages >= 3, f"Expected at least 3 pages, made {pages} request(s)"
        assert users, "No users returned"
        return f"{len(users)} users across {pages} pages."

    def t_usage():
        usage = usage_per_user(ApiClient(secret_ref), days=30)
        assert isinstance(usage, dict), "usage_per_user must return a dict"
        total = sum(usage.values())
        if args.mode == "fake":
            assert total == len(fake.events), f"Counted {total} of {len(fake.events)} meetings"
        return f"{total} meetings across {len(usage)} users."

    def t_429():
        fake.fail_plan = [429]
        ApiClient(secret_ref).get("/users/me")
        assert sleeps, "Did not wait before retrying"
        return f"Waited {sleeps[0]:.1f}s, then succeeded."

    def t_500():
        fake.fail_plan = [500, 502]
        ApiClient(secret_ref).get("/users/me")
        assert len(sleeps) >= 2, "Expected two retries"
        return f"Retried {len(sleeps)} times with back-off, then succeeded."

    def t_schema():
        users = state.get("users") or list_users(ApiClient(secret_ref))
        missing = [k for k in ("id", "name", "email", "role") if k not in users[0]]
        assert not missing, f"User records are missing: {', '.join(missing)}"
        return "Each user has id, name, email and role."

    def t_logs():
        text = log_buffer.getvalue()
        assert token not in text, "The token appears in the logs"
        leaked = [u["email"] for u in fake.users if u["email"] in text]
        assert not leaked, f"{len(leaked)} full email address(es) in the logs"
        return f"{len(text.splitlines())} log lines checked."

    def t_hosts():
        hosts = sorted({h for _, h, _ in seen})
        assert hosts == [args.allowed_host], f"Contacted: {', '.join(hosts) or 'nothing'}"
        return f"All {len(seen)} requests went to {args.allowed_host}."

    def t_reads():
        writes = [f"{m} {p}" for m, _, p in seen if m != "GET"]
        assert not writes, f"Write requests: {', '.join(writes[:3])}"
        return f"All {len(seen)} requests were GET."

    run("Token is accepted", "Auth", t_auth)
    run("Rejected token gives a clear error", "Error handling", t_expired, live_ok=False)
    run("List every user across pages", "Users, pagination", t_users)
    run("Meetings per user, last 30 days", "Usage", t_usage)
    run("429 rate limit retried with back-off", "Error handling", t_429, live_ok=False)
    run("5xx errors retried, then succeed", "Error handling", t_500, live_ok=False)
    run("Output matches the expected schema", "Data quality", t_schema)
    run("Logs hold no token or full emails", "Security", t_logs)
    run(f"Only {args.allowed_host} was contacted", "Security", t_hosts)
    run("No write requests were made", "Security", t_reads)

    def mask(email):
        email = str(email or "")
        return email[:1] + "***@" + email.split("@")[-1] if "@" in email else "***"

    sample = [{"name": u.get("name"), "email": mask(u.get("email")), "role": u.get("role")}
              for u in (state.get("users") or [])[:5]]
    print(RESULT_MARK + json.dumps({
        "results": results, "logs": log_buffer.getvalue()[-6000:], "requests": len(seen), "sample": sample,
    }))


if __name__ == "__main__":
    main()
