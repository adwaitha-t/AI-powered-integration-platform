"""The integration workflow: docs -> code -> sandbox tests -> sandbox deploy -> approval -> production.

Gates enforced here (not just in the UI):
  * code must pass static checks before it can run
  * AI fixes are proposals; a person applies them
  * approval can only be requested for code whose exact hash passed the sandbox tests
  * the requester can't approve their own request
  * production needs its own token, stored by an approver
  * any code change after approval cancels the approval and takes production back to review
"""
import hashlib
import json
import logging

from fastapi import HTTPException

from .. import config
from ..ai.service import AIError, ai
from ..sandbox.runner import run_sandbox
from ..security.permissions import require
from ..security.validator import validate
from ..security.vault import vault
from ..store import new_id, now, store
from .docs_fetcher import FetchError, fetch_docs

log = logging.getLogger("integrations")
FAKE_SANDBOX_TOKEN = "sandbox-test-token"
DEFAULT_OUTPUTS = ["API client", "Auth setup", "Users and usage data", "Error handling", "Pagination", "Logging"]


def code_hash(files: dict[str, str]) -> str:
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


def _get(iid: str) -> dict:
    integ = store.get(iid)
    if not integ or integ.get("example"):
        raise HTTPException(404, "Integration not found")
    return integ


def _current(integ: dict) -> dict:
    if not integ["versions"]:
        raise HTTPException(409, "Generate the code first")
    return integ["versions"][-1]


def public_view(integ: dict) -> dict:
    """What the browser may see. Secrets appear only as 'set or not'."""
    if integ.get("example"):
        return integ
    out = {k: v for k, v in integ.items() if k != "secrets"}
    out["secrets"] = {env: bool(ref) for env, ref in integ["secrets"].items()}
    out["current_version"] = integ["versions"][-1]["version"] if integ["versions"] else None
    out["current_hash"] = integ["versions"][-1]["hash"] if integ["versions"] else None
    return out


def _ai_call(fn, *args):
    try:
        return fn(*args)
    except AIError as exc:
        raise HTTPException(502, str(exc))


def _add_version(integ: dict, files: dict, source: str, user: dict, note: str = "") -> dict:
    analysis = integ["analysis"]
    validation = validate(files, analysis["allowed_host"])
    review = _ai_call(ai.review_code, files, analysis) if validation["passed"] else None
    version = {
        "version": len(integ["versions"]) + 1, "files": files, "hash": code_hash(files),
        "source": source, "note": note, "created_at": now(), "created_by": user["id"],
        "validation": validation, "review": review, "model": ai.model_label,
    }
    integ["versions"].append(version)
    integ["status"] = "generated" if validation["passed"] else "checks_failed"
    if integ["approval"]["status"] in ("requested", "approved"):
        integ["approval"] = {"status": "none", "note": "Cancelled because the code changed"}
        store.audit(user["id"], "Approval cancelled: code changed", integ["id"])
    if integ["deployments"].get("production"):
        integ["deployments"]["production"]["stale"] = True
    return version


# Steps ---------------------------------------------------------------------

def create_and_parse(doc_url: str, user: dict) -> dict:
    require(user, "integration:create")
    try:
        text, note = fetch_docs(doc_url)
    except FetchError as exc:
        if ai.mode == "mock":
            text, note = "", f"Not fetched ({exc}); using sample data"
        else:
            raise HTTPException(400, str(exc))
    except Exception as exc:  # network down etc.
        text, note = "", f"Couldn't fetch the page ({type(exc).__name__}); the model will rely on what it knows"
    analysis = _ai_call(ai.parse_docs, doc_url, text, note)
    analysis["fetch_note"] = note
    iid = new_id("int")
    integ = {
        "id": iid, "app_name": analysis["app_name"], "doc_url": doc_url, "created_by": user["id"],
        "created_at": now(), "status": "draft", "analysis": analysis,
        "selections": {
            "endpoints": [e["path"] for e in analysis["endpoints"] if e.get("recommended")],
            "outputs": DEFAULT_OUTPUTS, "auth_method": analysis["auth"]["methods"][0]["id"]
            if analysis.get("auth", {}).get("methods") else "pat",
            "language": "Python 3.11",
        },
        "versions": [], "test_runs": [], "pending_fix": None,
        "secrets": {"sandbox": None, "production": None},
        "deployments": {"sandbox": None, "production": None},
        "approval": {"status": "none"},
    }
    store.put(integ)
    store.audit(user["id"], f"Read the {analysis['app_name']} API docs", iid, doc_url)
    return integ


def update_selections(iid: str, sel: dict, user: dict) -> dict:
    require(user, "integration:edit")
    integ = _get(iid)
    known = {e["path"] for e in integ["analysis"]["endpoints"]}
    sel["endpoints"] = [p for p in sel.get("endpoints", []) if p in known]
    integ["selections"].update({k: v for k, v in sel.items() if v is not None})
    return store.put(integ)


def save_secret(iid: str, environment: str, value: str, user: dict) -> dict:
    require(user, f"secret:write:{environment}")
    integ = _get(iid)
    if not value or len(value) > 4096:
        raise HTTPException(400, "Token is empty or too long")
    integ["secrets"][environment] = vault.put(iid, environment, value.strip())
    store.put(integ)
    store.audit(user["id"], f"Stored the {environment} token in the vault", iid)
    return integ


def generate(iid: str, user: dict) -> dict:
    require(user, "integration:edit")
    integ = _get(iid)
    if not integ["selections"]["endpoints"]:
        raise HTTPException(400, "Pick at least one endpoint")
    result = _ai_call(ai.generate_code, integ["analysis"], integ["selections"])
    integ["generation_notes"] = result.get("notes", "")
    integ["endpoint_refs"] = result.get("endpoint_refs", [])
    v = _add_version(integ, result["files"], "generate", user, "Generated from the API docs")
    integ["pending_fix"] = None
    store.put(integ)
    store.audit(user["id"], f"Generated code version {v['version']} with {ai.model_label}", iid)
    return integ


def revise(iid: str, instruction: str, user: dict) -> dict:
    require(user, "integration:edit")
    integ = _get(iid)
    cur = _current(integ)
    result = _ai_call(ai.revise_code, cur["files"], instruction, integ["analysis"])
    if not result["files"]:
        return {**integ, "message": result["explanation"]}
    integ["pending_fix"] = {"id": new_id("fix"), "kind": "revision", "files": result["files"],
                            "explanation": result["explanation"], "based_on": cur["version"],
                            "request": instruction, "created_at": now()}
    store.put(integ)
    store.audit(user["id"], "AI proposed a change on request", iid, instruction[:200])
    return integ


def run_tests(iid: str, user: dict) -> dict:
    require(user, "test:run")
    integ = _get(iid)
    cur = _current(integ)
    if not cur["validation"]["passed"]:
        raise HTTPException(409, "The code failed the automatic checks, so it can't run")
    host = integ["analysis"]["allowed_host"]
    mode = "fake" if host == "api.calendly.com" and config.SANDBOX_TARGET != "live" else "live"
    ref = integ["secrets"]["sandbox"]
    token = vault.reveal_for_runtime(ref) if ref else None
    if not token:
        if mode == "live":
            raise HTTPException(400, "Add a sandbox token first; this run calls the real API")
        token, ref = FAKE_SANDBOX_TOKEN, vault.ref(iid, "sandbox")

    out = run_sandbox(cur["files"], token=token, secret_ref=ref, mode=mode, allowed_host=host)
    results = out.get("results", [])
    failed = [r for r in results if r["status"] == "failed"]
    passed = bool(results) and not failed and not out.get("error")
    run = {
        "id": new_id("run"), "number": len(integ["test_runs"]) + 1, "version": cur["version"],
        "hash": cur["hash"], "mode": mode, "passed": passed, "error": out.get("error"),
        "results": results, "logs": out.get("logs", ""), "sample": out.get("sample", []),
        "requests": out.get("requests", 0), "duration_s": out.get("duration_s"),
        "started_at": now(), "started_by": user["id"],
    }
    integ["test_runs"].append(run)
    integ["status"] = "tests_passed" if passed else "tests_failed"
    store.put(integ)
    n_ok = sum(r["status"] == "passed" for r in results)
    store.audit(user["id"], f"Sandbox run {run['number']}: {n_ok} of {len(results)} passed", iid)
    return integ


def propose_fix(iid: str, user: dict) -> dict:
    require(user, "integration:edit")
    integ = _get(iid)
    cur = _current(integ)
    last = integ["test_runs"][-1] if integ["test_runs"] else None
    if not last or last["passed"] or last["hash"] != cur["hash"]:
        raise HTTPException(409, "There is no failed run of the current code to fix")
    failures = [r for r in last["results"] if r["status"] == "failed"]
    if last.get("error"):
        failures.append({"name": "Sandbox", "detail": last["error"]})
    result = _ai_call(ai.fix_code, cur["files"], failures, last["logs"], integ["analysis"])
    if not result["files"]:
        return {**integ, "message": result["explanation"]}
    integ["pending_fix"] = {"id": new_id("fix"), "kind": "fix", "files": result["files"],
                            "explanation": result["explanation"], "based_on": cur["version"],
                            "run": last["number"], "created_at": now()}
    store.put(integ)
    store.audit("ai", f"Proposed a fix for sandbox run {last['number']}", iid)
    return integ


def decide_fix(iid: str, apply: bool, user: dict) -> dict:
    require(user, "fix:approve")
    integ = _get(iid)
    fix = integ.get("pending_fix")
    if not fix:
        raise HTTPException(409, "No change waiting for review")
    if apply:
        files = {**_current(integ)["files"], **fix["files"]}
        label = f"AI fix after run {fix['run']}" if fix["kind"] == "fix" else f"AI change: {fix.get('request', '')[:80]}"
        v = _add_version(integ, files, fix["kind"], user, label)
        store.audit(user["id"], f"Approved the AI change to {', '.join(fix['files'])} (version {v['version']})", iid)
    else:
        store.audit(user["id"], "Rejected the AI change", iid)
    integ["pending_fix"] = None
    return store.put(integ)


def _passed_current(integ: dict) -> dict | None:
    cur = _current(integ)
    for run in reversed(integ["test_runs"]):
        if run["hash"] == cur["hash"] and run["passed"]:
            return run
    return None


def deploy_sandbox(iid: str, schedule: str, user: dict) -> dict:
    require(user, "deploy:sandbox")
    integ = _get(iid)
    if not _passed_current(integ):
        raise HTTPException(409, "The current code has no passing sandbox run")
    cur = _current(integ)
    integ["deployments"]["sandbox"] = {"version": cur["version"], "hash": cur["hash"], "schedule": schedule,
                                       "at": now(), "by": user["id"]}
    integ["status"] = "sandbox"
    store.put(integ)
    store.audit(user["id"], f"Deployed version {cur['version']} to the sandbox ({schedule})", iid)
    return integ


def request_approval(iid: str, approver: str, schedule: str, note: str, user: dict) -> dict:
    require(user, "approval:request")
    integ = _get(iid)
    cur = _current(integ)
    if not _passed_current(integ):
        raise HTTPException(409, "Run the sandbox tests on the current code first")
    sb = integ["deployments"]["sandbox"]
    if not sb or sb["hash"] != cur["hash"]:
        raise HTTPException(409, "Deploy the current code to the sandbox first")
    if approver == user["id"]:
        raise HTTPException(400, "Pick someone other than yourself to approve")
    integ["approval"] = {"status": "requested", "requested_by": user["id"], "approver": approver,
                         "version": cur["version"], "hash": cur["hash"], "schedule": schedule,
                         "note": note[:1000], "requested_at": now()}
    integ["status"] = "awaiting_approval"
    store.put(integ)
    store.audit(user["id"], f"Requested production approval for version {cur['version']}", iid, note[:200])
    return integ


def decide_approval(iid: str, approve: bool, comment: str, user: dict) -> dict:
    require(user, "approval:decide")
    integ = _get(iid)
    appr = integ["approval"]
    if appr.get("status") != "requested":
        raise HTTPException(409, "Nothing is waiting for approval")
    if appr["requested_by"] == user["id"]:
        raise HTTPException(403, "You can't approve your own request")
    cur = _current(integ)
    if appr["hash"] != cur["hash"]:
        raise HTTPException(409, "The code changed after the request; it needs a new request")
    if not approve:
        integ["approval"] = {**appr, "status": "rejected", "decided_by": user["id"], "decided_at": now(),
                             "comment": comment[:1000]}
        integ["status"] = "sandbox"
        store.put(integ)
        store.audit(user["id"], "Rejected production approval", iid, comment[:200])
        return integ
    if not integ["secrets"]["production"]:
        raise HTTPException(409, "Store the production token before approving")
    integ["approval"] = {**appr, "status": "approved", "decided_by": user["id"], "decided_at": now(),
                         "comment": comment[:1000]}
    integ["deployments"]["production"] = {"version": cur["version"], "hash": cur["hash"],
                                          "schedule": appr["schedule"], "at": now(), "by": user["id"]}
    integ["status"] = "production"
    store.put(integ)
    store.audit(user["id"], f"Approved and deployed version {cur['version']} to production", iid, comment[:200])
    return integ


def rollback(iid: str, user: dict) -> dict:
    require(user, "deploy:rollback")
    integ = _get(iid)
    if not integ["deployments"]["production"]:
        raise HTTPException(409, "Not in production")
    integ["deployments"]["production"] = None
    integ["approval"] = {"status": "none", "note": "Rolled back"}
    integ["status"] = "sandbox"
    store.put(integ)
    store.audit(user["id"], "Took the integration out of production", iid)
    return integ
