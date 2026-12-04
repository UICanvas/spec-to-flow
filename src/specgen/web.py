from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from .generator import FlawedGenerator, TemplateGenerator
from .loop import run
from .spec import extract_operations

MAX_REQUEST_BYTES = 1_000_000
DEFAULT_SPEC = '{"openapi":"3.0.0","paths":{"/pets":{"get":{"operationId":"listPets"}}}}'

PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>spec-to-flow</title>
  <style>
    body { font: 16px system-ui, sans-serif; max-width: 960px; margin: 2rem auto; padding: 0 1rem; color: #172033; }
    textarea, pre { box-sizing: border-box; width: 100%; padding: 1rem; border: 1px solid #bbc5d4; border-radius: 6px; }
    textarea { min-height: 16rem; font: 14px ui-monospace, monospace; }
    pre { min-height: 6rem; overflow: auto; background: #f4f6f9; white-space: pre-wrap; }
    button { margin: 1rem 0; padding: .65rem 1rem; cursor: pointer; }
    label { margin-right: 1rem; }
    #status { font-weight: 600; }
  </style>
</head>
<body>
  <h1>spec-to-flow</h1>
  <p>Paste an OpenAPI JSON document to generate and validate Mule-style flow XML.</p>
  <label for="spec">OpenAPI JSON</label>
  <textarea id="spec" spellcheck="false">__DEFAULT_SPEC__</textarea>
  <p>
    <label><input id="demo" type="checkbox"> Demonstrate repair with intentionally flawed output</label>
  </p>
  <button id="generate" type="button">Generate flows</button>
  <p id="status" role="status"></p>
  <h2>Generated XML</h2>
  <pre id="output"></pre>
  <script>
    const specInput = document.getElementById("spec");
    const button = document.getElementById("generate");
    const status = document.getElementById("status");
    const output = document.getElementById("output");
    button.addEventListener("click", async () => {
      button.disabled = true;
      status.textContent = "Generating…";
      output.textContent = "";
      try {
        const response = await fetch("/api/generate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            spec: JSON.parse(specInput.value),
            demo_flawed: document.getElementById("demo").checked
          })
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || "Generation failed");
        status.textContent = result.valid
          ? `Valid · ${result.operations} operation(s) · ${result.iterations} validation(s)`
          : `Still has issues · ${result.iterations} validation(s)`;
        if (result.issues.length) status.textContent += "\\n" + result.issues.join("\\n");
        output.textContent = result.xml;
      } catch (error) {
        status.textContent = error.message;
      } finally {
        button.disabled = false;
      }
    });
  </script>
</body>
</html>
"""


def _is_local_host(host_header: str) -> bool:
    hostname = urlsplit("//" + host_header).hostname
    return hostname in {"localhost", "127.0.0.1"}


class SpecgenHandler(BaseHTTPRequestHandler):
    def _send_json(self, status: int, data: dict) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if not _is_local_host(self.headers.get("Host", "")):
            self.send_error(403)
            return
        if urlsplit(self.path).path != "/":
            self.send_error(404)
            return
        body = PAGE.replace("__DEFAULT_SPEC__", DEFAULT_SPEC).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        if not _is_local_host(self.headers.get("Host", "")):
            self._send_json(403, {"error": "Only localhost requests are accepted."})
            return
        if urlsplit(self.path).path != "/api/generate":
            self._send_json(404, {"error": "Not found."})
            return
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._send_json(400, {"error": "A valid Content-Length header is required."})
            return
        if length < 0 or length > MAX_REQUEST_BYTES:
            self._send_json(413, {"error": "Request body is too large."})
            return
        try:
            payload = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send_json(400, {"error": "Request body must be valid JSON."})
            return
        if not isinstance(payload, dict) or not isinstance(payload.get("spec"), dict):
            self._send_json(400, {"error": "Request must contain an OpenAPI spec object."})
            return

        try:
            ops = extract_operations(payload["spec"])
            generator = FlawedGenerator() if payload.get("demo_flawed") is True else TemplateGenerator()
            result = run(ops, generator)
        except (AttributeError, TypeError, ValueError) as e:
            self._send_json(400, {"error": f"Invalid OpenAPI spec: {e}"})
            return

        self._send_json(200, {
            "valid": result.ok,
            "operations": len(ops),
            "iterations": result.iterations,
            "issues": [str(issue) for issue in result.issues],
            "xml": result.xml,
        })

    def log_message(self, format: str, *args: object) -> None:
        print(f"{self.address_string()} - {format % args}")


def serve(port: int = 8000) -> None:
    with ThreadingHTTPServer(("127.0.0.1", port), SpecgenHandler) as server:
        print(f"specgen is available at http://127.0.0.1:{server.server_port}")
        server.serve_forever()
