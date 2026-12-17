"""Static checks on AI-generated code, run before any of it is executed.

These are deterministic, so a bad model output can't talk its way past them.
"""
import ast
import re

REQUIRED_FILES = ["client.py", "auth.py", "users.py", "usage.py", "pagination.py", "errors.py", "logger.py"]
MAX_FILE_BYTES = 40_000

ALLOWED_IMPORTS = {
    "__future__", "httpx", "logging", "re", "time", "random", "functools", "collections",
    "datetime", "typing", "json", "dataclasses", "math", "itertools", "enum", "urllib.parse",
}
BANNED_CALLS = {"eval", "exec", "compile", "__import__", "open", "breakpoint", "input", "globals", "vars"}
WRITE_METHODS = {"post", "put", "patch", "delete"}

SECRET_PATTERNS = [
    re.compile(r"""["'][A-Za-z0-9_\-]{32,}["']"""),                               # long random-looking literal
    re.compile(r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),                   # JWT
    re.compile(r"""(?i)(api[_-]?key|token|secret|password)\s*=\s*["'][^"'\s]{8,}["']"""),
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
]
URL_PATTERN = re.compile(r"https?://([^/\"'\s:]+)")

CONTRACT = {
    "client.py": ("class", "ApiClient"),
    "auth.py": ("function", "get_token"),
    "users.py": ("function", "list_users"),
    "usage.py": ("function", "usage_per_user"),
    "pagination.py": ("function", None),
}


def _check(cid: str, label: str, problems: list[str]) -> dict:
    return {"id": cid, "label": label, "passed": not problems, "details": problems[:8]}


def validate(files: dict[str, str], allowed_host: str) -> dict:
    trees: dict[str, ast.AST] = {}
    syntax, structure, imports, calls, writes, hosts, secrets, contract = ([] for _ in range(8))

    missing = [f for f in REQUIRED_FILES if f not in files]
    extra = [f for f in files if f not in REQUIRED_FILES]
    structure += [f"Missing file {f}" for f in missing] + [f"Unexpected file {f}" for f in extra]
    structure += [f"{n} is too large" for n, src in files.items() if len(src.encode()) > MAX_FILE_BYTES]

    for name, src in files.items():
        try:
            trees[name] = ast.parse(src, filename=name)
        except SyntaxError as exc:
            syntax.append(f"{name} line {exc.lineno}: {exc.msg}")

        for pattern in SECRET_PATTERNS:
            if pattern.search(src):
                secrets.append(f"{name}: looks like a hard-coded secret")
                break
        for host in URL_PATTERN.findall(src):
            if host != allowed_host:
                hosts.append(f"{name}: calls {host}, only {allowed_host} is allowed")

    for name, tree in trees.items():
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name not in ALLOWED_IMPORTS:
                        imports.append(f"{name}: import {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0 and node.module not in ALLOWED_IMPORTS:
                    imports.append(f"{name}: from {node.module} import ...")
            elif isinstance(node, ast.Call):
                fn = node.func
                if isinstance(fn, ast.Name) and fn.id in BANNED_CALLS:
                    calls.append(f"{name} line {node.lineno}: {fn.id}() is not allowed")
                if isinstance(fn, ast.Attribute):
                    if fn.attr in WRITE_METHODS:
                        writes.append(f"{name} line {node.lineno}: .{fn.attr}() would change data")
                    if fn.attr in {"request", "stream"} and node.args:
                        first = node.args[0]
                        if isinstance(first, ast.Constant) and str(first.value).upper() != "GET":
                            writes.append(f"{name} line {node.lineno}: {first.value} request")
            elif isinstance(node, ast.Attribute) and node.attr.startswith("__") and node.attr not in {"__init__", "__name__"}:
                calls.append(f"{name} line {node.lineno}: dunder access {node.attr}")

    for fname, (kind, symbol) in CONTRACT.items():
        tree = trees.get(fname)
        if tree is None:
            continue
        defs = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
        if symbol is None:
            if not any(isinstance(n, ast.FunctionDef) for n in defs):
                contract.append(f"{fname}: needs at least one function")
        elif not any(n.name == symbol for n in defs):
            contract.append(f"{fname}: missing {kind} {symbol}")
    if "auth.py" in files and "read_secret" not in files["auth.py"]:
        contract.append("auth.py: must read the token with read_secret() from the vault")

    checks = [
        _check("syntax", "Code parses as Python", syntax),
        _check("structure", "Has the 7 expected files", structure),
        _check("secrets", "No secrets written in the code", secrets),
        _check("hosts", f"Only calls {allowed_host}", hosts),
        _check("read_only", "Only GET requests, nothing that writes", writes),
        _check("imports", "Uses only approved libraries", imports),
        _check("dangerous_calls", "No eval, exec, file or shell access", calls),
        _check("contract", "Matches the platform interface", contract),
    ]
    return {"passed": all(c["passed"] for c in checks), "checks": checks}
