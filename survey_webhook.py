"""
survey_webhook.py — Webhook para recibir encuestas de cliente automáticamente
Sin que el cliente tenga que enviar el archivo manualmente
Endpoint HTTP que acepta: form POST, JSON, o email via webhook
Corre en el mismo servidor del agente
"""
import os
import re
import json
import time
import email
import logging
import hashlib
import urllib.parse
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler

logger = logging.getLogger(__name__)

SURVEYS_DIR = Path(__file__).parent / "outputs" / "surveys"
WEBHOOK_PORT = int(os.getenv("WEBHOOK_PORT", "8090"))
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "")  # For verification


class SurveyWebhookHandler(BaseHTTPRequestHandler):
    """Handles incoming survey submissions via HTTP webhook."""

    def do_POST(self):
        path = self.path.split("?")[0]

        if path == "/webhook/survey":
            self._handle_survey()
        elif path == "/webhook/survey/form":
            self._handle_form_survey()
        elif path == "/webhook/health":
            self._respond(200, {"status": "ok"})
        else:
            self._respond(404, {"error": "Not found"})

    def do_GET(self):
        if self.path.startswith("/webhook/health"):
            self._respond(200, {"status": "ok", "port": WEBHOOK_PORT})
        elif self.path.startswith("/survey"):
            # Serve simple HTML form for client to fill
            self._serve_survey_form()
        else:
            self._respond(404, {"error": "Not found"})

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length", 0))
        return self.rfile.read(length) if length > 0 else b""

    def _respond(self, code: int, data: dict):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _verify_signature(self, body: bytes, signature: str) -> bool:
        """Verify webhook signature if secret is configured."""
        if not WEBHOOK_SECRET:
            return True
        expected = hashlib.sha256(
            f"{WEBHOOK_SECRET}{body.decode()}".encode()
        ).hexdigest()
        return signature == expected

    def _handle_survey(self):
        """Handle JSON survey submission."""
        body = self._read_body()
        signature = self.headers.get("X-Webhook-Signature", "")

        if not self._verify_signature(body, signature):
            self._respond(401, {"error": "Invalid signature"})
            return

        try:
            data = json.loads(body)
            project_name = data.get("project", "unknown")
            survey_content = data.get("survey_content", "")
            client_name = data.get("client_name", "Cliente")

            if not survey_content:
                self._respond(400, {"error": "survey_content required"})
                return

            # Save survey
            result = self._save_survey(project_name, client_name, survey_content)
            self._respond(200, {"message": "Survey received", **result})

            # Auto-trigger improvement
            self._trigger_improvement(project_name, result["survey_path"])

        except json.JSONDecodeError:
            self._respond(400, {"error": "Invalid JSON"})

    def _handle_form_survey(self):
        """Handle HTML form survey submission."""
        body = self._read_body()
        try:
            params = dict(urllib.parse.parse_qsl(body.decode("utf-8")))
        except Exception:
            self._respond(400, {"error": "Invalid form data"})
            return

        project_name = params.get("project", "unknown")
        client_name = params.get("client_name", "Cliente")

        # Build survey content from form fields
        lines = [f"# Encuesta completada por {client_name}", f"Proyecto: {project_name}", "---\n"]
        for key, value in params.items():
            if key not in ("project", "client_name"):
                lines.append(f"## {key.replace('_', ' ').title()}")
                lines.append(value)
                lines.append("")

        survey_content = "\n".join(lines)
        result = self._save_survey(project_name, client_name, survey_content)
        self._trigger_improvement(project_name, result["survey_path"])

        # Redirect to thank-you page
        self.send_response(302)
        self.send_header("Location", "/survey/thanks")
        self.end_headers()

    def _save_survey(self, project_name: str, client_name: str,
                     content: str) -> dict:
        """Save received survey to disk."""
        SURVEYS_DIR.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r'[^\w]', '_', project_name.lower())[:30]
        ts = int(time.time())
        filename = f"{slug}_survey_{ts}.md"
        path = SURVEYS_DIR / filename

        header = (
            f"# Encuesta del Cliente — {project_name}\n"
            f"**Recibido:** {time.strftime('%Y-%m-%d %H:%M')}\n"
            f"**Cliente:** {client_name}\n"
            f"**Via:** Webhook\n\n---\n\n"
        )
        path.write_text(header + content, encoding="utf-8")

        logger.info(f"Survey saved: {path}")
        print(f"\n  📋 ENCUESTA RECIBIDA: {client_name} → {path.name}")

        return {"survey_path": str(path), "filename": filename}

    def _trigger_improvement(self, project_name: str, survey_path: str):
        """Trigger project improvement in background."""
        import threading

        def run():
            try:
                from project_improver import ProjectImprover
                from platform_manager import PlatformManager
                pm = PlatformManager()
                pi = ProjectImprover(pm)
                result = pi.run(project_name, survey_path)
                logger.info(f"Auto-improvement: {result}")
                print(f"  ✅ Proyecto mejorado automáticamente: {result.get('new_audit_score', '?')}/100")
            except Exception as e:
                logger.warning(f"Auto-improvement failed: {e}")

        thread = threading.Thread(target=run, daemon=True)
        thread.start()

    def _serve_survey_form(self):
        """Serve a simple HTML form for clients."""
        project = urllib.parse.parse_qs(
            urllib.parse.urlparse(self.path).query
        ).get("project", ["mi-proyecto"])[0]

        html = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Encuesta de Retroalimentación</title>
<style>
body{{font-family:system-ui;max-width:700px;margin:40px auto;padding:0 20px;background:#f8f9fa}}
h1{{color:#333}}label{{display:block;margin:16px 0 6px;font-weight:600}}
textarea,input,select{{width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:14px}}
textarea{{height:100px;resize:vertical}}
button{{background:#6366f1;color:#fff;padding:12px 28px;border:none;border-radius:8px;
  font-size:16px;cursor:pointer;margin-top:20px}}
button:hover{{background:#4f46e5}}.section{{background:#fff;padding:20px;border-radius:12px;margin-bottom:16px;box-shadow:0 1px 3px rgba(0,0,0,.1)}}
</style>
</head>
<body>
<h1>📋 Encuesta de Retroalimentación</h1>
<p>Tu opinión nos ayuda a mejorar el proyecto. Toma 3 minutos.</p>
<form method="POST" action="/webhook/survey/form">
<input type="hidden" name="project" value="{project}">

<div class="section">
<h3>1. Información general</h3>
<label>Tu nombre</label>
<input type="text" name="client_name" placeholder="Juan García" required>
<label>¿Cómo calificarías el proyecto en general?</label>
<select name="rating">
<option value="5 - Excelente">⭐⭐⭐⭐⭐ Excelente</option>
<option value="4 - Muy bueno" selected>⭐⭐⭐⭐ Muy bueno</option>
<option value="3 - Bueno">⭐⭐⭐ Bueno</option>
<option value="2 - Regular">⭐⭐ Regular</option>
<option value="1 - Malo">⭐ Malo</option>
</select>
</div>

<div class="section">
<h3>2. Funcionalidades</h3>
<label>¿Qué funcionalidad usas más?</label>
<textarea name="most_used"></textarea>
<label>¿Qué funcionalidad te falta o quisieras mejorar?</label>
<textarea name="missing_features"></textarea>
<label>¿Hay algo que no funciona correctamente?</label>
<textarea name="bugs"></textarea>
</div>

<div class="section">
<h3>3. Experiencia de uso</h3>
<label>¿Es fácil de usar? ¿Qué confunde?</label>
<textarea name="usability"></textarea>
<label>¿Lo has recomendado o lo recomendarías a alguien?</label>
<textarea name="recommendation"></textarea>
</div>

<div class="section">
<h3>4. Próximos pasos</h3>
<label>¿Qué 3 mejoras priorizarías?</label>
<textarea name="priorities"></textarea>
<label>¿Algo más que quieras agregar?</label>
<textarea name="additional"></textarea>
</div>

<button type="submit">📤 Enviar retroalimentación</button>
</form>
</body>
</html>"""

        body = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass  # Suppress default access logs


def generate_survey_link(project_name: str, base_url: str = None) -> str:
    """Generate a survey link to send to the client."""
    if not base_url:
        # Try to detect public URL
        import socket
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            lan_ip = s.getsockname()[0]
            s.close()
        except Exception:
            lan_ip = "localhost"
        base_url = f"http://{lan_ip}:{WEBHOOK_PORT}"

    slug = urllib.parse.quote(project_name)
    return f"{base_url}/survey?project={slug}"


def run_webhook_server():
    """Start the webhook server."""
    server = HTTPServer(("0.0.0.0", WEBHOOK_PORT), SurveyWebhookHandler)
    logger.info(f"Survey webhook running on port {WEBHOOK_PORT}")
    print(f"\n  📡 Survey Webhook activo: http://localhost:{WEBHOOK_PORT}")
    print(f"  🔗 Link para cliente: http://localhost:{WEBHOOK_PORT}/survey?project=mi-proyecto")
    print(f"  ⏸️  Ctrl+C para detener\n")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Survey Webhook Server")
    parser.add_argument("--link", type=str, help="Generate survey link for project")
    parser.add_argument("--port", type=int, default=WEBHOOK_PORT)
    args = parser.parse_args()

    if args.link:
        print(generate_survey_link(args.link))
    else:
        WEBHOOK_PORT = args.port
        run_webhook_server()
