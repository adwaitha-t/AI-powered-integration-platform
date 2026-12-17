"""Roles and permission checks.

The prototype uses three demo users picked with the X-Demo-User header (the user switcher
in the sidebar). In production this would come from SSO (SAML/OIDC) and the customer's
role mapping, but the checks below stay the same.
"""
from fastapi import Header, HTTPException

USERS = {
    "alex": {"id": "alex", "name": "Alex Chen", "title": "Integration builder", "role": "builder"},
    "sam": {"id": "sam", "name": "Sam Rao", "title": "Security admin", "role": "approver"},
    "admin": {"id": "admin", "name": "Jordan Lee", "title": "Workspace admin", "role": "admin"},
}

ROLE_PERMISSIONS = {
    # Builders create and test, but never hold production credentials or approve.
    "builder": {
        "integration:view", "integration:create", "integration:edit",
        "test:run", "fix:approve", "deploy:sandbox", "approval:request",
        "secret:write:sandbox",
    },
    # Approvers review, hold production credentials and approve, but don't write code.
    "approver": {
        "integration:view", "approval:decide", "secret:write:production", "deploy:rollback",
    },
    "admin": {
        "integration:view", "integration:create", "integration:edit", "test:run",
        "fix:approve", "deploy:sandbox", "approval:request", "approval:decide",
        "secret:write:sandbox", "secret:write:production", "deploy:rollback",
    },
}


def current_user(x_demo_user: str = Header(default="alex")) -> dict:
    user = USERS.get(x_demo_user)
    if not user:
        raise HTTPException(401, "Unknown user")
    return user


def can(user: dict, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS[user["role"]]


def require(user: dict, permission: str) -> None:
    if not can(user, permission):
        raise HTTPException(403, f"{user['name']} ({user['title']}) is not allowed to do this: {permission}")
