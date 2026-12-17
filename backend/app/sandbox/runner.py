"""Runs generated code in an isolated child process.

Isolation in this prototype:
  * separate process started with `python -I` (ignores PYTHON* env vars, user site, cwd on path)
  * throw-away temp directory, deleted after the run
  * clean environment: only PATH, the token and its reference
  * CPU, memory, file-size and open-file limits (POSIX)
  * wall-clock timeout (SANDBOX_TIMEOUT_SECONDS)
  * network locked to one host (see harness.py)
  * static checks must pass before this runs at all

Production: run the same harness in a gVisor/Firecracker container or a Kubernetes job
with a NetworkPolicy egress allowlist, read-only root filesystem and no service account.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from ..config import SANDBOX_TIMEOUT_SECONDS
from ..logging_setup import redact
from .harness import RESULT_MARK

HARNESS = Path(__file__).with_name("harness.py")

VAULT_SHIM = '''"""Supplied by the platform. Reads the token the sandbox injected at run time."""
import os


def read_secret(secret_ref: str) -> str:
    if secret_ref != os.environ.get("INTEGRATION_SECRET_REF"):
        raise PermissionError("This integration may only read its own secret")
    return os.environ.get("INTEGRATION_SECRET", "")
'''


def _limits():  # runs in the child before exec
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (30, 30))
        resource.setrlimit(resource.RLIMIT_FSIZE, (10 * 1024 * 1024, 10 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_NOFILE, (256, 256))
        try:
            resource.setrlimit(resource.RLIMIT_AS, (1024 * 1024 * 1024, 1024 * 1024 * 1024))
        except (ValueError, OSError):
            pass  # not supported on macOS
    except Exception:
        pass


def run_sandbox(files: dict[str, str], *, token: str, secret_ref: str, mode: str, allowed_host: str) -> dict:
    workdir = Path(tempfile.mkdtemp(prefix="sandbox_"))
    started = time.time()
    try:
        pkg = workdir / "integration"
        pkg.mkdir()
        (pkg / "__init__.py").write_text("")
        (pkg / "vault.py").write_text(VAULT_SHIM)
        for name, code in files.items():
            if "/" in name or "\\" in name or not name.endswith(".py") or name == "vault.py":
                raise ValueError(f"Refusing file name {name!r}")
            (pkg / name).write_text(code)

        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "INTEGRATION_SECRET": token,
            "INTEGRATION_SECRET_REF": secret_ref,
        }
        cmd = [sys.executable, "-I", str(HARNESS), "--workdir", str(workdir),
               "--mode", mode, "--allowed-host", allowed_host]
        try:
            proc = subprocess.run(
                cmd, cwd=workdir, env=env, capture_output=True, text=True,
                timeout=SANDBOX_TIMEOUT_SECONDS,
                preexec_fn=_limits if os.name == "posix" else None,
            )
        except subprocess.TimeoutExpired:
            return {"error": f"Stopped after the {SANDBOX_TIMEOUT_SECONDS}s time limit", "results": [],
                    "logs": "", "duration_s": SANDBOX_TIMEOUT_SECONDS}

        line = next((ln for ln in reversed(proc.stdout.splitlines()) if ln.startswith(RESULT_MARK)), None)
        if line is None:
            err = (proc.stderr or proc.stdout or "No output")[-1500:]
            return {"error": "Sandbox crashed: " + redact(err.replace(token, "***") if token else err),
                    "results": [], "logs": "", "duration_s": round(time.time() - started, 1)}

        out = json.loads(line[len(RESULT_MARK):])
        # Defence in depth: scrub the token and emails from anything we send back.
        logs = out.get("logs", "")
        if token:
            logs = logs.replace(token, "***")
        out["logs"] = redact(logs)
        if out.get("import_error"):
            out["error"] = "The code failed to load: " + out["import_error"]
        out["duration_s"] = round(time.time() - started, 1)
        return out
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
