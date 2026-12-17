"""Secrets vault.

Tokens are encrypted at rest (Fernet / AES-128-CBC + HMAC). The API only ever hands out a
reference such as vault://int_ab12/sandbox. The plain value is read in exactly one place:
the sandbox runner, which passes it to the child process through an environment variable.
It never goes to the AI model, the browser, the generated source code or the logs.

Production: replace with AWS Secrets Manager, GCP Secret Manager or HashiCorp Vault.
"""
import json
import os
import threading

from cryptography.fernet import Fernet

from ..config import DATA_DIR, VAULT_KEY

ENVIRONMENTS = ("sandbox", "production")


class Vault:
    def __init__(self):
        self.lock = threading.Lock()
        self.path = DATA_DIR / "vault.json"
        self.fernet = Fernet(self._load_key())
        self.items: dict[str, str] = json.loads(self.path.read_text()) if self.path.exists() else {}

    @staticmethod
    def _load_key() -> bytes:
        if VAULT_KEY:
            return VAULT_KEY.encode()
        key_file = DATA_DIR / "vault.key"
        if not key_file.exists():
            key_file.write_bytes(Fernet.generate_key())
            os.chmod(key_file, 0o600)
        return key_file.read_bytes()

    @staticmethod
    def ref(integration_id: str, environment: str) -> str:
        return f"vault://{integration_id}/{environment}"

    def put(self, integration_id: str, environment: str, value: str) -> str:
        if environment not in ENVIRONMENTS:
            raise ValueError("environment must be sandbox or production")
        ref = self.ref(integration_id, environment)
        with self.lock:
            self.items[ref] = self.fernet.encrypt(value.encode()).decode()
            self.path.write_text(json.dumps(self.items))
            os.chmod(self.path, 0o600)
        return ref

    def has(self, ref: str) -> bool:
        return ref in self.items

    def reveal_for_runtime(self, ref: str) -> str | None:
        """Only the sandbox runner may call this."""
        token = self.items.get(ref)
        return self.fernet.decrypt(token.encode()).decode() if token else None


vault = Vault()
