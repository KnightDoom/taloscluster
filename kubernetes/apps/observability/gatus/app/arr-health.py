import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

CHECKS = {
    "/sonarr": ("http://sonarr.media.svc.cluster.local/api/v3/health", "GATUS_SONARR_API_KEY"),
    "/radarr": ("http://radarr.media.svc.cluster.local/api/v3/health", "GATUS_RADARR_API_KEY"),
    "/prowlarr": ("http://prowlarr.media.svc.cluster.local/api/v1/health", "GATUS_PROWLARR_API_KEY"),
}
MAX_BODY = 256 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = build_opener(NoRedirect())


def count_errors(url, api_key):
    request = Request(url, headers={"X-Api-Key": api_key, "Accept": "application/json"})
    with OPENER.open(request, timeout=3) as response:
        body = response.read(MAX_BODY + 1)
    if len(body) > MAX_BODY:
        raise ValueError("Health response exceeds the size limit")

    entries = json.loads(body)
    if not isinstance(entries, list) or any(
        not isinstance(entry, dict) or not isinstance(entry.get("type"), str)
        for entry in entries
    ):
        raise ValueError("Expected a list of Health items with a type")
    return sum(entry["type"].lower() == "error" for entry in entries)


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        check = CHECKS.get(self.path)
        if check is None:
            self.reply(404, {"reason": "Unknown check"})
            return

        url, key_name = check
        api_key = os.environ.get(key_name, "").strip()
        if not api_key:
            self.reply(503, {"reason": "Missing API key"})
            return

        try:
            errors = count_errors(url, api_key)
        except HTTPError as error:
            self.reply(502, {"reason": f"Upstream HTTP {error.code}"})
        except (URLError, OSError):
            self.reply(502, {"reason": "Upstream unavailable"})
        except ValueError:
            self.reply(502, {"reason": "Invalid upstream health response"})
        else:
            self.reply(200, {"errors": errors})

    def reply(self, status, message):
        body = json.dumps(message).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 8081), HealthHandler) as server:
        server.serve_forever()
