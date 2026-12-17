"""Canned AI output for "sample mode" (no GEMINI_API_KEY).

It is the Calendly example from the brief. Version 1 of the generated code has a realistic
paging bug on purpose, so the demo shows the full loop: tests fail -> AI proposes a fix ->
a person approves it -> tests pass.
"""

CALENDLY_DOCS = "https://developer.calendly.com/api-docs/4b402d5ab3edd-calendly-developer"

CALENDLY_ANALYSIS = {
    "app_name": "Calendly",
    "base_url": "https://api.calendly.com",
    "allowed_host": "api.calendly.com",
    "api_version": "v2",
    "auth": {
        "methods": [
            {"id": "pat", "name": "Personal access token",
             "notes": "Quickest. A Calendly admin creates it under Integrations > API and webhooks."},
            {"id": "oauth2", "name": "OAuth 2.0",
             "notes": "An admin signs in to Calendly and grants access. Better for many customers."},
        ],
        "header_format": "Authorization: Bearer <token>",
    },
    "pagination": {
        "style": "cursor", "params": ["count", "page_token"], "page_size_max": 100,
        "notes": "List responses include pagination.next_page_token. Send it back as page_token until it is null.",
    },
    "rate_limits": {"notes": "Returns HTTP 429 when limited. Back off and retry."},
    "endpoints": [
        {"method": "GET", "path": "/users/me", "category": "users", "recommended": True,
         "purpose": "Current user and their organization. Needed by every other call.",
         "docs_ref": "Users > Get current user"},
        {"method": "GET", "path": "/organization_memberships", "category": "users", "recommended": True,
         "purpose": "Every user in the organization, with role and join date.",
         "docs_ref": "Organizations > List organization memberships"},
        {"method": "GET", "path": "/scheduled_events", "category": "usage", "recommended": True,
         "purpose": "Meetings booked per user. Used as the usage signal.",
         "docs_ref": "Scheduled events > List events"},
        {"method": "GET", "path": "/event_types", "category": "usage", "recommended": True,
         "purpose": "Booking pages each user has set up.",
         "docs_ref": "Event types > List user's event types"},
        {"method": "GET", "path": "/activity_log_entries", "category": "other", "recommended": False,
         "purpose": "Admin activity log. Enterprise plan only.",
         "docs_ref": "Activity log > List activity log entries"},
    ],
    "warnings": [],
    "confidence": "high",
}

CLIENT_PY = r'''import httpx

from .auth import get_token
from .errors import raise_for_status, with_retries
from .logger import log

BASE_URL = "https://api.calendly.com"


class ApiClient:
    """Read-only client for the Calendly API v2."""

    def __init__(self, secret_ref: str, timeout: float = 20.0):
        self._http = httpx.Client(
            base_url=BASE_URL,
            timeout=timeout,
            headers={"Authorization": f"Bearer {get_token(secret_ref)}"},
        )

    @with_retries(max_attempts=4)
    def get(self, path: str, params: dict | None = None) -> dict:
        log.info("GET %s", path)
        resp = self._http.get(path, params=params)
        raise_for_status(resp)
        log.info("GET %s -> %s", path, resp.status_code)
        return resp.json()

    def me(self) -> dict:
        return self.get("/users/me")["resource"]
'''

AUTH_PY = r'''from .vault import read_secret


def get_token(secret_ref: str) -> str:
    """Fetch the token from the vault at run time.

    The token is never written in the code, the logs or the AI prompt.
    secret_ref looks like vault://<integration>/<environment>.
    """
    token = read_secret(secret_ref)
    if not token:
        raise RuntimeError(f"No token stored at {secret_ref}")
    return token
'''

USERS_PY = r'''from .pagination import paginate


def list_users(client) -> list[dict]:
    """Every user in the Calendly organization."""
    org = client.me()["current_organization"]
    users = []
    for member in paginate(client, "/organization_memberships", {"organization": org}):
        user = member["user"]
        users.append({
            "id": user["uri"],
            "name": user["name"],
            "email": user["email"],
            "role": member["role"],
            "joined_at": member.get("created_at"),
        })
    return users
'''

USAGE_PY = r'''from collections import Counter
from datetime import datetime, timedelta, timezone

from .pagination import paginate


def usage_per_user(client, days: int = 30) -> dict[str, int]:
    """Count meetings hosted per user over the last N days."""
    org = client.me()["current_organization"]
    since = datetime.now(timezone.utc) - timedelta(days=days)
    counts: Counter = Counter()
    params = {"organization": org, "min_start_time": since.isoformat(), "status": "active"}
    for event in paginate(client, "/scheduled_events", params):
        for host in event.get("event_memberships", []):
            counts[host["user"]] += 1
    return dict(counts)
'''

PAGINATION_PY_V1_BUG = r'''def paginate(client, path: str, params: dict, page_size: int = 100):
    """Follow Calendly's cursor until there are no more pages."""
    params = {**params, "count": page_size}
    while True:
        data = client.get(path, params)
        yield from data["collection"]
        token = data.get("next_page_token")
        if not token:
            break
        params["page_token"] = token
'''

PAGINATION_PY_FIXED = r'''def paginate(client, path: str, params: dict, page_size: int = 100):
    """Follow Calendly's cursor until there are no more pages."""
    params = {**params, "count": page_size}
    while True:
        data = client.get(path, params)
        yield from data["collection"]
        token = (data.get("pagination") or {}).get("next_page_token")
        if not token:
            break
        params["page_token"] = token
'''

ERRORS_PY = r'''import functools
import random
import time

import httpx

from .logger import log


class ApiError(Exception):
    """Base error for this integration."""


class AuthError(ApiError):
    """Token missing, invalid or expired. Never retried."""


class RateLimited(ApiError):
    def __init__(self, retry_after: float):
        super().__init__(f"Rate limited; retry after {retry_after}s")
        self.retry_after = retry_after


class ServerError(ApiError):
    """5xx from the API. Retried."""


def raise_for_status(resp: httpx.Response) -> None:
    code = resp.status_code
    if code in (401, 403):
        raise AuthError(f"Calendly rejected the token (HTTP {code}). Reconnect the integration.")
    if code == 429:
        raise RateLimited(float(resp.headers.get("Retry-After", "1")))
    if code >= 500:
        raise ServerError(f"Calendly server error (HTTP {code})")
    if code >= 400:
        raise ApiError(f"Request failed (HTTP {code}): {resp.text[:200]}")


def with_retries(max_attempts: int = 4):
    """Retry rate limits, server errors and network errors with exponential back-off."""
    def wrap(fn):
        @functools.wraps(fn)
        def inner(*args, **kwargs):
            for attempt in range(1, max_attempts + 1):
                try:
                    return fn(*args, **kwargs)
                except (RateLimited, ServerError, httpx.TransportError) as exc:
                    if attempt == max_attempts:
                        raise
                    wait = exc.retry_after if isinstance(exc, RateLimited) else 2 ** attempt + random.random()
                    log.warning("Attempt %s failed (%s); retrying in %.1fs", attempt, exc, wait)
                    time.sleep(wait)
        return inner
    return wrap
'''

LOGGER_PY = r'''import logging
import re

_BEARER = re.compile(r"Bearer\s+[A-Za-z0-9._~+/=-]+")
_EMAIL = re.compile(r"([A-Za-z0-9])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")


def redact(text: str) -> str:
    """Mask bearer tokens and email addresses."""
    text = _BEARER.sub("Bearer ***", text)
    return _EMAIL.sub(r"\1***@\2", text)


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = ()
        return True


log = logging.getLogger("integration")
log.setLevel(logging.INFO)
log.addFilter(RedactFilter())
'''

FILES_V1 = {
    "client.py": CLIENT_PY,
    "auth.py": AUTH_PY,
    "users.py": USERS_PY,
    "usage.py": USAGE_PY,
    "pagination.py": PAGINATION_PY_V1_BUG,
    "errors.py": ERRORS_PY,
    "logger.py": LOGGER_PY,
}

GENERATE_RESPONSE = {
    "files": FILES_V1,
    "notes": "Read-only client for Calendly v2 using a bearer token from the vault. Users come from "
             "organization memberships; usage is meetings hosted per user from scheduled events.",
    "endpoint_refs": [
        {"path": "/users/me", "docs_ref": "Users > Get current user"},
        {"path": "/organization_memberships", "docs_ref": "Organizations > List organization memberships"},
        {"path": "/scheduled_events", "docs_ref": "Scheduled events > List events"},
    ],
}

REVIEW_RESPONSE = {
    "summary": "No blocking issues. Retries, auth errors and log masking look right.",
    "issues": [
        {"severity": "low", "file": "usage.py",
         "message": "Only active meetings are counted; cancelled ones are left out. Confirm that matches how you measure usage."},
    ],
}

FIX_RESPONSE = {
    "files": {"pagination.py": PAGINATION_PY_FIXED},
    "explanation": "Paging stopped after the first page. The code looked for next_page_token at the top "
                   "of the response, but Calendly puts it inside the pagination object. The fix reads "
                   "pagination.next_page_token and sends it back as page_token until it is empty.",
}
