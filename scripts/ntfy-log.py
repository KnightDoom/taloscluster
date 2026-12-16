#!/usr/bin/env python3
"""Keep a bounded local history of the observability topics on ntfy."""
import argparse
import getpass
import json
import logging
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Thread
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

REPO_ROOT = Path(__file__).resolve().parent.parent
DIRECTORY = REPO_ROOT / ".ntfy-notifications"
CREDENTIAL = DIRECTORY / "credentials.sops.json"
IDENTITY = REPO_ROOT / "age.key"
CLUSTER_SECRETS = REPO_ROOT / "kubernetes/flux/vars/cluster-secrets.sops.yaml"
TOPICS = (
    "kubernetes-alerts",
    "disk-alerts",
    "proxmox-alerts",
    "service-alerts",
    "media-alerts",
)
LIMIT = 200

log = logging.getLogger("talos-ntfy-log")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def write_atomic(path, text):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as staged:
        temporary = Path(staged.name)
        try:
            staged.write(text)
            staged.flush()
            os.fsync(staged.fileno())
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def set_token():
    token = getpass.getpass("Read-only ntfy token: ").strip()
    if not token:
        raise SystemExit("No token supplied.")
    recipient = subprocess.run(
        ["age-keygen", "-y", str(IDENTITY)], check=True, capture_output=True, text=True
    ).stdout.strip()
    encrypted = subprocess.run(
        ["sops", "--encrypt", "--age", recipient, "--input-type", "json",
         "--output-type", "json", "/dev/stdin"],
        cwd="/tmp", input=json.dumps({"token": token}), capture_output=True, text=True,
    )
    if encrypted.returncode:
        raise SystemExit("SOPS could not encrypt the credential.")
    write_atomic(CREDENTIAL, encrypted.stdout)
    print("Encrypted ntfy credential saved.")


def load_token():
    decrypted = subprocess.run(
        ["sops", "--decrypt", "--output-type", "json", str(CREDENTIAL)],
        env={**os.environ, "SOPS_AGE_KEY_FILE": str(IDENTITY)},
        capture_output=True, text=True,
    )
    if decrypted.returncode:
        raise SystemExit("SOPS could not decrypt the ntfy credential.")
    return json.loads(decrypted.stdout)["token"]


def load_server():
    decrypted = subprocess.run(
        ["sops", "--decrypt", "--extract", '["stringData"]["SECRET_DOMAIN"]', str(CLUSTER_SECRETS)],
        env={**os.environ, "SOPS_AGE_KEY_FILE": str(IDENTITY)},
        capture_output=True, text=True,
    )
    domain = decrypted.stdout.strip()
    if decrypted.returncode or not domain:
        raise SystemExit("SOPS could not read SECRET_DOMAIN from the cluster Secret.")
    return f"https://ntfy.{domain}"


def record(event, topic, history):
    if event.get("event") != "message" or event.get("topic") != topic:
        return history
    message_id = event["id"]
    stamp = event["time"]
    if any(item["id"] == message_id for item in history):
        return history
    row = {
        "timestamp": datetime.fromtimestamp(stamp, timezone.utc).isoformat(),
        "id": message_id,
        "time": stamp,
        "topic": topic,
        "title": event.get("title", topic),
        "message": event.get("message", ""),
        "priority": event.get("priority", 3),
        "tags": event.get("tags", []),
    }
    return sorted([*history, row], key=lambda item: item["time"])[-LIMIT:]


def subscribe(topic, token, server):
    path = DIRECTORY / f"{topic}.jsonl"
    path.touch(mode=0o600, exist_ok=True)
    with path.open(encoding="utf-8") as saved:
        history = [json.loads(line) for line in saved][-LIMIT:]
    opener = build_opener(NoRedirect)
    while True:
        # Small overlap covers alerts that share the timestamp at a reconnect.
        since = history[-1]["time"] - 1 if history else "all"
        request = Request(
            f"{server}/{topic}/json?{urlencode({'since': since})}",
            headers={"Authorization": f"Bearer {token}"},
        )
        try:
            with opener.open(request, timeout=120) as response:
                log.info("Subscribed to %s", topic)
                if response.headers.get("X-Messages-Truncated") == "1":
                    log.warning("%s: ntfy truncated the available message history", topic)
                for line in response:
                    if not line.strip():
                        continue
                    updated = record(json.loads(line), topic, history)
                    if updated != history:
                        write_atomic(
                            path,
                            "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in updated),
                        )
                        history = updated
                log.info("%s subscription closed, reconnecting", topic)
        except HTTPError as error:
            log.warning("%s subscription returned HTTP %s", topic, error.code)
        except (URLError, OSError, ValueError, KeyError) as error:
            log.warning("%s subscription interrupted (%s)", topic, type(error).__name__)
        time.sleep(10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--set-token", action="store_true", help="encrypt and save an ntfy token")
    args = parser.parse_args()
    os.umask(0o077)
    if args.set_token:
        set_token()
        return

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    token = load_token()
    server = load_server()
    subscribers = [Thread(target=subscribe, args=(topic, token, server)) for topic in TOPICS]
    for subscriber in subscribers:
        subscriber.start()
    for subscriber in subscribers:
        subscriber.join()


if __name__ == "__main__":
    main()
