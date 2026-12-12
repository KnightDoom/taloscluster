import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.request import Request, urlopen


def diagnostic_body(finding):
    sections = []
    for enrichment in finding.get("enrichments", []):
        for block in enrichment.get("blocks", []):
            rows = block.get("rows", [])
            if rows:
                title = enrichment.get("title") or block.get("table_name") or "Details"
                lines = [" | ".join(map(str, row)) for row in rows]
                sections.append("\n".join([title, *lines]))
    return "\n\n".join(sections)


class Webhook(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/notify":
            self.send_error(404)
            return

        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 32768:
                raise ValueError("Invalid body length")
            finding = json.loads(self.rfile.read(length))
            body = diagnostic_body(finding)
        except (AttributeError, TypeError, ValueError):
            self.send_error(400, "Invalid Robusta finding")
            return

        if not body:
            # Alertmanager already sent the base notification.
            self.send_response(204)
            self.end_headers()
            return

        message = {
            "title": ("Kubernetes diagnostic · " + finding.get("title", ""))[:180],
            "body": body.encode()[:3800].decode(errors="ignore"),
            "type": "info",
        }
        request = Request(
            os.environ["APPRISE_URL"],
            data=json.dumps(message).encode(),
            headers={"Content-Type": "application/json"},
        )

        try:
            with urlopen(request, timeout=10):
                pass
        except OSError:
            self.send_error(502, "Apprise notification failed")
            return

        self.send_response(204)
        self.end_headers()


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 8081), Webhook).serve_forever()
