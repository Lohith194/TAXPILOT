"""TAXPILOT API Server — Your Intelligent Co-Pilot for Tax Planning.

Primary framework: Flask (per Architecture doc).
Resilience fallback: If Flask is not yet installed in the local environment,
running `python app.py` automatically serves the exact same API routes and
static assets via Python's built-in HTTP server with zero external dependencies.
"""

from __future__ import annotations

import json
import mimetypes
import os
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from ai.prompts import answer_question
from engine.auth import (
    SESSION_COOKIE,
    SESSION_TTL_SECONDS,
    delete_session,
    get_auth_backend_name,
    get_user_by_token,
    login_user,
    register_user,
)
from engine.calculator import ValidationError, calculate_tax, load_rules
from engine.eligibility import find_opportunities
from engine.explain import build_summary_story
from engine.pdf_report import generate_pdf_report

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"


def _load_dotenv() -> None:
    """Tiny .env loader so GEMINI_API_KEY works without extra dependencies."""
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


_load_dotenv()


# ---- Shared route handlers (framework-agnostic) ----

def handle_calculate(payload: dict[str, Any]) -> tuple[dict[str, Any], int]:
    result = calculate_tax(payload)
    result["story"] = build_summary_story(result)
    result["opportunities"] = find_opportunities(payload, result)
    return result, 200


def handle_opportunities(payload: dict[str, Any]) -> tuple[dict[str, Any], int]:
    result = calculate_tax(payload)
    return find_opportunities(payload, result), 200


def handle_simulate(payload: dict[str, Any]) -> tuple[dict[str, Any], int]:
    baseline_raw = payload.get("baseline")
    scenario_raw = payload.get("scenario") if isinstance(payload.get("scenario"), dict) else payload

    scenario_res = calculate_tax(scenario_raw)
    scenario_res["story"] = build_summary_story(scenario_res)

    delta = None
    if isinstance(baseline_raw, dict):
        base_res = calculate_tax(baseline_raw)
        delta = {
            "new_tax_diff": scenario_res["new_regime"]["total_tax"] - base_res["new_regime"]["total_tax"],
            "old_tax_diff": scenario_res["old_regime"]["total_tax"] - base_res["old_regime"]["total_tax"],
            "best_tax_diff": min(scenario_res["new_regime"]["total_tax"], scenario_res["old_regime"]["total_tax"])
            - min(base_res["new_regime"]["total_tax"], base_res["old_regime"]["total_tax"]),
            "winner_changed": scenario_res["comparison"]["winner"] != base_res["comparison"]["winner"],
            "baseline_winner": base_res["comparison"]["winner"],
            "baseline_best_tax": min(base_res["new_regime"]["total_tax"], base_res["old_regime"]["total_tax"]),
        }

    return {
        "scenario": scenario_res,
        "delta": delta,
    }, 200


def handle_ask(payload: dict[str, Any]) -> tuple[dict[str, Any], int]:
    question = str(payload.get("question") or "").strip()
    raw_history = payload.get("history")
    history = raw_history if isinstance(raw_history, list) else None
    calc_result = None
    profile = payload.get("profile")
    base_profile = profile if isinstance(profile, dict) else None
    if base_profile and base_profile.get("annual_salary") not in (None, ""):
        try:
            calc_result = calculate_tax(base_profile)
            calc_result["opportunities"] = find_opportunities(base_profile, calc_result)
        except ValidationError:
            calc_result = None
    return answer_question(question, calc_result, history=history, base_profile=base_profile), 200


def handle_report_pdf(payload: dict[str, Any]) -> bytes:
    result = calculate_tax(payload)
    opps = find_opportunities(payload, result)
    return generate_pdf_report(result, opps)


# ---- Primary Flask app (used whenever Flask is installed) ----

try:
    from flask import Flask, Response, jsonify, render_template, request

    app = Flask(__name__, template_folder=str(TEMPLATES_DIR), static_folder=str(STATIC_DIR))

    @app.errorhandler(ValidationError)
    def _flask_validation_error(err: ValidationError):
        return jsonify({"error": err.message, "field": err.field, "code": err.code}), 400

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/login")
    def login_page():
        return render_template("login.html")

    @app.get("/api/auth/me")
    def api_auth_me():
        user = get_user_by_token(request.cookies.get(SESSION_COOKIE))
        return jsonify({"user": user})

    @app.post("/api/auth/register")
    def api_auth_register():
        payload = request.get_json(silent=True) or {}
        remember = bool(payload.get("remember", True))
        user, token = register_user(
            str(payload.get("name") or ""),
            str(payload.get("email") or ""),
            str(payload.get("password") or ""),
            remember=remember,
        )
        resp = jsonify({"user": user})
        resp.set_cookie(
            SESSION_COOKIE,
            token,
            max_age=SESSION_TTL_SECONDS if remember else None,
            httponly=True,
            samesite="Lax",
        )
        return resp, 201

    @app.post("/api/auth/login")
    def api_auth_login():
        payload = request.get_json(silent=True) or {}
        remember = bool(payload.get("remember", True))
        user, token = login_user(
            str(payload.get("email") or ""),
            str(payload.get("password") or ""),
            remember=remember,
        )
        resp = jsonify({"user": user})
        resp.set_cookie(
            SESSION_COOKIE,
            token,
            max_age=SESSION_TTL_SECONDS if remember else None,
            httponly=True,
            samesite="Lax",
        )
        return resp, 200

    @app.post("/api/auth/logout")
    def api_auth_logout():
        delete_session(request.cookies.get(SESSION_COOKIE))
        resp = jsonify({"ok": True})
        resp.delete_cookie(SESSION_COOKIE)
        return resp, 200

    @app.get("/api/health")
    def api_health():
        return jsonify({
            "status": "ok",
            "service": "taxpilot",
            "backend": "flask",
            "auth_db": get_auth_backend_name(),
        })

    @app.get("/api/rules/<tax_year>")
    def api_rules(tax_year: str):
        return jsonify(load_rules(tax_year))

    @app.post("/api/calculate")
    def api_calculate():
        data, code = handle_calculate(request.get_json(silent=True) or {})
        return jsonify(data), code

    @app.post("/api/opportunities")
    def api_opportunities():
        data, code = handle_opportunities(request.get_json(silent=True) or {})
        return jsonify(data), code

    @app.post("/api/simulate")
    def api_simulate():
        data, code = handle_simulate(request.get_json(silent=True) or {})
        return jsonify(data), code

    @app.post("/api/ask")
    def api_ask():
        data, code = handle_ask(request.get_json(silent=True) or {})
        return jsonify(data), code

    @app.post("/api/report")
    def api_report():
        pdf_bytes = handle_report_pdf(request.get_json(silent=True) or {})
        return Response(
            pdf_bytes,
            mimetype="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="TAXPILOT-Snapshot.pdf"'},
        )

    HAS_FLASK = True
except ImportError:
    app = None
    HAS_FLASK = False


# ---- Zero-dependency stdlib fallback server ----

class _TaxSaathiFallbackHandler(BaseHTTPRequestHandler):
    server_version = "TAXPILOT/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        return  # Keep terminal output quiet and clean

    def _send_json(self, data: Any, status: int = 200, set_cookie: str | None = None) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        if set_cookie:
            self.send_header("Set-Cookie", set_cookie)
        self.end_headers()
        self.wfile.write(raw)

    def _get_session_token(self) -> str | None:
        raw_cookie = self.headers.get("Cookie", "")
        if not raw_cookie:
            return None
        cookie = SimpleCookie()
        try:
            cookie.load(raw_cookie)
        except Exception:
            return None
        morsel = cookie.get(SESSION_COOKIE)
        return morsel.value if morsel else None

    def _send_file(self, path: Path, content_type: str | None = None) -> None:
        if not path.is_file():
            self._send_json({"error": "Not found"}, 404)
            return
        raw = path.read_bytes()
        ctype = content_type or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype = f"{ctype}; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        if length > 1_000_000:
            raise ValidationError("Request payload is too large.")
        raw = self.rfile.read(length).decode("utf-8")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValidationError("Invalid JSON body.") from exc
        if not isinstance(data, dict):
            raise ValidationError("JSON body must be an object.")
        return data

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path in ("/", "/index.html"):
            self._send_file(TEMPLATES_DIR / "index.html", "text/html")
            return
        if path in ("/login", "/login.html"):
            self._send_file(TEMPLATES_DIR / "login.html", "text/html")
            return
        if path == "/api/auth/me":
            self._send_json({"user": get_user_by_token(self._get_session_token())})
            return
        if path == "/api/health":
            self._send_json({
                "status": "ok",
                "service": "taxpilot",
                "backend": "stdlib",
                "auth_db": get_auth_backend_name(),
            })
            return
        if path.startswith("/api/rules/"):
            year = path.split("/api/rules/", 1)[1].strip("/")
            try:
                self._send_json(load_rules(year))
            except ValidationError as err:
                self._send_json({"error": err.message, "field": err.field, "code": err.code}, 400)
            return
        if path.startswith("/static/"):
            rel = path[len("/static/"):].lstrip("/")
            candidate = (STATIC_DIR / rel).resolve()
            if not str(candidate).startswith(str(STATIC_DIR.resolve())):
                self._send_json({"error": "Forbidden"}, 403)
                return
            self._send_file(candidate)
            return
        self._send_json({"error": "Not found"}, 404)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            payload = self._read_json()
            if path == "/api/calculate":
                data, code = handle_calculate(payload)
                self._send_json(data, code)
            elif path == "/api/opportunities":
                data, code = handle_opportunities(payload)
                self._send_json(data, code)
            elif path == "/api/simulate":
                data, code = handle_simulate(payload)
                self._send_json(data, code)
            elif path == "/api/ask":
                data, code = handle_ask(payload)
                self._send_json(data, code)
            elif path == "/api/report":
                pdf_bytes = handle_report_pdf(payload)
                self.send_response(200)
                self.send_header("Content-Type", "application/pdf")
                self.send_header("Content-Disposition", 'attachment; filename="TAXPILOT-Snapshot.pdf"')
                self.send_header("Content-Length", str(len(pdf_bytes)))
                self.end_headers()
                self.wfile.write(pdf_bytes)
            elif path == "/api/auth/register":
                remember = bool(payload.get("remember", True))
                user, token = register_user(
                    str(payload.get("name") or ""),
                    str(payload.get("email") or ""),
                    str(payload.get("password") or ""),
                    remember=remember,
                )
                age_part = f" Max-Age={SESSION_TTL_SECONDS};" if remember else ""
                cookie = f"{SESSION_COOKIE}={token}; Path=/;{age_part} HttpOnly; SameSite=Lax"
                self._send_json({"user": user}, 201, set_cookie=cookie)
            elif path == "/api/auth/login":
                remember = bool(payload.get("remember", True))
                user, token = login_user(
                    str(payload.get("email") or ""),
                    str(payload.get("password") or ""),
                    remember=remember,
                )
                age_part = f" Max-Age={SESSION_TTL_SECONDS};" if remember else ""
                cookie = f"{SESSION_COOKIE}={token}; Path=/;{age_part} HttpOnly; SameSite=Lax"
                self._send_json({"user": user}, 200, set_cookie=cookie)
            elif path == "/api/auth/logout":
                delete_session(self._get_session_token())
                cookie = f"{SESSION_COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"
                self._send_json({"ok": True}, 200, set_cookie=cookie)
            else:
                self._send_json({"error": "Not found"}, 404)
        except ValidationError as err:
            self._send_json({"error": err.message, "field": err.field, "code": err.code}, 400)
        except Exception as exc:  # pragma: no cover - safety net
            self._send_json({"error": f"Server error: {exc}"}, 500)


def run_server(host: str = "0.0.0.0", port: int = 5000) -> None:
    if HAS_FLASK and app is not None:
        print(f"TAXPILOT (Flask) running at http://localhost:{port}")
        app.run(host=host, port=port, debug=False)
    else:
        print(f"TAXPILOT running at http://localhost:{port} (built-in server mode)")
        server = ThreadingHTTPServer((host, port), _TaxSaathiFallbackHandler)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    run_server(port=port)
