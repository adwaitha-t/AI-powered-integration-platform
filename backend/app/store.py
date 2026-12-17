"""A small JSON-file store. Good enough for a prototype; swap for Postgres in production."""
import json
import threading
import time
import uuid
from pathlib import Path

from .config import DATA_DIR

SEED_INTEGRATIONS = [
    {"app_name": "Zoom", "status": "awaiting_approval", "environment": "Sandbox",
     "last_run": "2h ago · 18 of 18 tests passed", "owner": "R. Mehta"},
    {"app_name": "Notion", "status": "tests_failed", "environment": "Sandbox",
     "last_run": "40 min ago · 2 of 16 failed", "owner": "A. Khan"},
    {"app_name": "Slack", "status": "production", "environment": "Production",
     "last_run": "12 min ago · 1,204 users synced", "owner": "IT Ops"},
    {"app_name": "Google Workspace", "status": "production", "environment": "Production",
     "last_run": "1h ago · 1,310 users synced", "owner": "IT Ops"},
]


def now() -> float:
    return time.time()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


class Store:
    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.RLock()
        self.data = {"integrations": {}, "audit": []}
        if path.exists():
            self.data = json.loads(path.read_text())
        if not self.data.get("seeded"):
            for seed in SEED_INTEGRATIONS:
                iid = new_id("int")
                self.data["integrations"][iid] = {"id": iid, "example": True, "created_at": now(), **seed}
            self.data["seeded"] = True
            self.save()

    def save(self) -> None:
        with self.lock:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=2))
            tmp.replace(self.path)

    # Integrations
    def list_integrations(self) -> list[dict]:
        with self.lock:
            return sorted(self.data["integrations"].values(), key=lambda i: -i["created_at"])

    def get(self, iid: str) -> dict | None:
        with self.lock:
            return self.data["integrations"].get(iid)

    def put(self, integration: dict) -> dict:
        with self.lock:
            self.data["integrations"][integration["id"]] = integration
            self.save()
            return integration

    # Audit log: append-only
    def audit(self, actor: str, action: str, integration_id: str | None = None, detail: str = "") -> None:
        with self.lock:
            self.data["audit"].append({
                "id": new_id("evt"), "at": now(), "actor": actor, "action": action,
                "integration_id": integration_id, "detail": detail,
            })
            self.save()

    def audit_events(self, integration_id: str | None = None) -> list[dict]:
        with self.lock:
            events = self.data["audit"]
            if integration_id:
                events = [e for e in events if e["integration_id"] == integration_id]
            return list(reversed(events))


store = Store(DATA_DIR / "store.json")
