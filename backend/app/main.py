"""FastAPI app: the HTTP API the React frontend calls."""
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import config
from .ai.service import ai
from .logging_setup import setup_logging
from .security.permissions import ROLE_PERMISSIONS, USERS, current_user
from .services import integrations as svc
from .store import store

setup_logging()
app = FastAPI(title="AI Integration Builder", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[config.FRONTEND_ORIGIN],
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type", "X-Demo-User"],
)


class CreateBody(BaseModel):
    doc_url: str = Field(min_length=8, max_length=2000)


class SelectionsBody(BaseModel):
    endpoints: list[str] | None = None
    outputs: list[str] | None = None
    auth_method: str | None = None
    language: str | None = None


class SecretBody(BaseModel):
    environment: str = Field(pattern="^(sandbox|production)$")
    value: str = Field(min_length=1, max_length=4096)


class InstructionBody(BaseModel):
    instruction: str = Field(min_length=3, max_length=2000)


class DecisionBody(BaseModel):
    apply: bool


class ScheduleBody(BaseModel):
    schedule: str = "Every 6 hours"


class ApprovalRequestBody(BaseModel):
    approver: str
    schedule: str = "Every 6 hours"
    note: str = ""


class ApprovalDecisionBody(BaseModel):
    approve: bool
    comment: str = ""


def view(integ):
    return svc.public_view(integ)


@app.get("/api/health")
def health():
    return {"ok": True, "ai_mode": ai.mode, "model": ai.model_label, "sandbox_target": config.SANDBOX_TARGET}


@app.get("/api/me")
def me(user=Depends(current_user)):
    return {**user, "permissions": sorted(ROLE_PERMISSIONS[user["role"]])}


@app.get("/api/users")
def users():
    return list(USERS.values())


@app.get("/api/integrations")
def list_integrations(user=Depends(current_user)):
    return [view(i) for i in store.list_integrations()]


@app.post("/api/integrations")
def create(body: CreateBody, user=Depends(current_user)):
    return view(svc.create_and_parse(body.doc_url.strip(), user))


@app.get("/api/integrations/{iid}")
def get_one(iid: str, user=Depends(current_user)):
    return view(svc._get(iid))


@app.put("/api/integrations/{iid}/selections")
def selections(iid: str, body: SelectionsBody, user=Depends(current_user)):
    return view(svc.update_selections(iid, body.model_dump(), user))


@app.post("/api/integrations/{iid}/secrets")
def secrets(iid: str, body: SecretBody, user=Depends(current_user)):
    return view(svc.save_secret(iid, body.environment, body.value, user))


@app.post("/api/integrations/{iid}/generate")
def generate(iid: str, user=Depends(current_user)):
    return view(svc.generate(iid, user))


@app.post("/api/integrations/{iid}/revise")
def revise(iid: str, body: InstructionBody, user=Depends(current_user)):
    return view(svc.revise(iid, body.instruction, user))


@app.post("/api/integrations/{iid}/test-runs")
def test_runs(iid: str, user=Depends(current_user)):
    return view(svc.run_tests(iid, user))


@app.post("/api/integrations/{iid}/fix")
def fix(iid: str, user=Depends(current_user)):
    return view(svc.propose_fix(iid, user))


@app.post("/api/integrations/{iid}/fix/decision")
def fix_decision(iid: str, body: DecisionBody, user=Depends(current_user)):
    return view(svc.decide_fix(iid, body.apply, user))


@app.post("/api/integrations/{iid}/deploy/sandbox")
def deploy_sandbox(iid: str, body: ScheduleBody, user=Depends(current_user)):
    return view(svc.deploy_sandbox(iid, body.schedule, user))


@app.post("/api/integrations/{iid}/approval/request")
def approval_request(iid: str, body: ApprovalRequestBody, user=Depends(current_user)):
    return view(svc.request_approval(iid, body.approver, body.schedule, body.note, user))


@app.post("/api/integrations/{iid}/approval/decision")
def approval_decision(iid: str, body: ApprovalDecisionBody, user=Depends(current_user)):
    return view(svc.decide_approval(iid, body.approve, body.comment, user))


@app.post("/api/integrations/{iid}/rollback")
def rollback(iid: str, user=Depends(current_user)):
    return view(svc.rollback(iid, user))


@app.get("/api/audit")
def audit(integration_id: str | None = None, user=Depends(current_user)):
    return store.audit_events(integration_id)[:200]
