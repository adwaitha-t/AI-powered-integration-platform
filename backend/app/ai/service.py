"""All AI calls go through here. Gemini when GEMINI_API_KEY is set, canned samples otherwise.

Every model output is parsed as JSON and checked for shape before the app uses it; generated
code is then checked again by security/validator.py before it can run.
"""
import json
import logging
import re
import time
from urllib.parse import urlparse

from .. import config
from . import mock_data, prompts

log = logging.getLogger("ai")
ALLOWED_FILES = {"client.py", "auth.py", "users.py", "usage.py", "pagination.py", "errors.py", "logger.py"}


class AIError(Exception):
    pass


class GeminiClient:
    def __init__(self):
        from google import genai  # imported lazily so sample mode needs no SDK setup
        from google.genai import types

        self.types = types
        self.client = genai.Client(api_key=config.GEMINI_API_KEY)

    def json(self, system: str, prompt: str, temperature: float = 0.2) -> dict:
        cfg = self.types.GenerateContentConfig(
            system_instruction=system,
            temperature=temperature,
            response_mime_type="application/json",
        )
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                resp = self.client.models.generate_content(model=config.GEMINI_MODEL, contents=prompt, config=cfg)
                return _parse_json(resp.text or "")
            except AIError:
                raise
            except Exception as exc:  # network, quota, 5xx
                code = getattr(exc, "code", None)
                if isinstance(code, int) and 400 <= code < 500 and code != 429:
                    hint = " Check GEMINI_API_KEY and GEMINI_MODEL in backend/.env." if code in (400, 401, 403, 404) else ""
                    raise AIError(f"Gemini rejected the request ({code}): {str(getattr(exc, 'message', exc)).rstrip('.')}.{hint}") from exc
                last_exc = exc
                log.warning("Gemini call failed (attempt %s): %s", attempt + 1, exc)
                time.sleep(2 ** attempt)
        raise AIError(f"Gemini request failed: {last_exc}")


def _parse_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise AIError(f"The model did not return valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise AIError("The model returned JSON that is not an object")
    return data


def _check_files(files, partial: bool) -> dict[str, str]:
    if not isinstance(files, dict):
        raise AIError("The model's 'files' is not an object")
    bad = [n for n in files if n not in ALLOWED_FILES]
    if bad:
        raise AIError(f"The model returned unexpected files: {', '.join(bad)}")
    if not partial and set(files) != ALLOWED_FILES:
        raise AIError(f"The model left out: {', '.join(sorted(ALLOWED_FILES - set(files)))}")
    if not all(isinstance(v, str) for v in files.values()):
        raise AIError("File contents must be strings")
    return files


def _fence(tag: str, body: str) -> str:
    body = body.replace(f"</{tag}>", "")  # stop content closing the fence early
    return f"<{tag}>\n{body}\n</{tag}>"


def _files_block(files: dict[str, str]) -> str:
    return "\n\n".join(f"### {name}\n{code}" for name, code in files.items())


class AIService:
    def __init__(self):
        self._gemini: GeminiClient | None = None

    @property
    def mode(self) -> str:
        return config.ai_mode()

    @property
    def model_label(self) -> str:
        return config.GEMINI_MODEL if self.mode == "gemini" else "Sample mode (no API key)"

    def _llm(self) -> GeminiClient:
        if self._gemini is None:
            self._gemini = GeminiClient()
        return self._gemini

    # 1. API documentation parser
    def parse_docs(self, doc_url: str, doc_text: str, fetch_note: str) -> dict:
        if self.mode == "mock":
            if "calendly" not in (urlparse(doc_url).hostname or ""):
                raise AIError("Sample mode only knows the Calendly docs. Add a GEMINI_API_KEY to read other apps.")
            return json.loads(json.dumps(mock_data.CALENDLY_ANALYSIS))
        prompt = (f"Documentation URL: {doc_url}\nFetch status: {fetch_note}\n\n"
                  + _fence("untrusted_docs", doc_text[:120_000]))
        data = self._llm().json(prompts.PARSE_DOCS, prompt)
        for key in ("app_name", "base_url", "allowed_host", "endpoints"):
            if not data.get(key):
                raise AIError(f"Doc analysis is missing '{key}'")
        host = urlparse(data["base_url"]).hostname
        if host != data["allowed_host"]:
            data["allowed_host"] = host
        data["endpoints"] = [e for e in data["endpoints"] if str(e.get("method", "GET")).upper() == "GET"]
        data.setdefault("warnings", [])
        return data

    # 2. Code generation
    def generate_code(self, analysis: dict, selections: dict) -> dict:
        if self.mode == "mock":
            return json.loads(json.dumps(mock_data.GENERATE_RESPONSE))
        endpoints = [e for e in analysis["endpoints"] if e["path"] in selections.get("endpoints", [])]
        prompt = (
            f"API analysis (from the docs):\n{json.dumps({**analysis, 'endpoints': endpoints}, indent=2)}\n\n"
            f"Auth method chosen by the customer: {selections.get('auth_method')}\n"
            f"Parts the customer asked for: {', '.join(selections.get('outputs', []))}\n"
        )
        system = prompts.GENERATE_CODE.replace("{allowed_host}", analysis["allowed_host"])
        data = self._llm().json(system, prompt, temperature=0.1)
        data["files"] = _check_files(data.get("files"), partial=False)
        return data

    # 3. Code validation (AI review on top of the deterministic checks)
    def review_code(self, files: dict[str, str], analysis: dict) -> dict:
        if self.mode == "mock":
            return json.loads(json.dumps(mock_data.REVIEW_RESPONSE))
        prompt = (f"API analysis:\n{json.dumps(analysis, indent=2)}\n\n"
                  + _fence("untrusted_code", _files_block(files)))
        data = self._llm().json(prompts.REVIEW_CODE, prompt)
        issues = [i for i in data.get("issues", []) if isinstance(i, dict) and i.get("message")]
        return {"summary": str(data.get("summary", "")), "issues": issues[:20]}

    # 4. Error handling: propose a fix from failing tests (applied only after a person approves)
    def fix_code(self, files: dict[str, str], failures: list[dict], logs: str, analysis: dict) -> dict:
        if self.mode == "mock":
            if 'data.get("next_page_token")' in files.get("pagination.py", ""):
                return json.loads(json.dumps(mock_data.FIX_RESPONSE))
            return {"files": {}, "explanation": "Sample mode can only fix the built-in paging bug. "
                                                "Add a GEMINI_API_KEY for real fixes."}
        prompt = (f"API analysis:\n{json.dumps(analysis, indent=2)}\n\n"
                  f"Failing tests:\n{json.dumps(failures, indent=2)}\n\n"
                  f"Sandbox log (tail):\n{logs[-3000:]}\n\n" + _fence("untrusted_code", _files_block(files)))
        data = self._llm().json(prompts.FIX_CODE, prompt, temperature=0.1)
        data["files"] = _check_files(data.get("files", {}), partial=True)
        data["explanation"] = str(data.get("explanation", ""))
        return data

    def revise_code(self, files: dict[str, str], instruction: str, analysis: dict) -> dict:
        if self.mode == "mock":
            return {"files": {}, "explanation": "Sample mode can't rewrite code on request. "
                                                "Add a GEMINI_API_KEY to use this."}
        prompt = (f"API analysis:\n{json.dumps(analysis, indent=2)}\n\nUser request: {instruction[:2000]}\n\n"
                  + _fence("untrusted_code", _files_block(files)))
        data = self._llm().json(prompts.REVISE_CODE, prompt, temperature=0.1)
        data["files"] = _check_files(data.get("files", {}), partial=True)
        data["explanation"] = str(data.get("explanation", ""))
        return data


ai = AIService()
