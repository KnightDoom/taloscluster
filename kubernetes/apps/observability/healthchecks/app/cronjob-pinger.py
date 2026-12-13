import json
import logging
import ssl
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import UUID

JOBS_URL = (
    "https://kubernetes.default.svc/apis/batch/v1/namespaces/kube-system/jobs"
    "?labelSelector=healthchecks-pilot%3Dtrue"
)
PILOTS = ("bitwarden-backup", "fstrim-var")
MAX_AGE = timedelta(hours=12)
POLL_SECONDS = 30
TIMEOUT_SECONDS = 5
PING_IDS = Path("/etc/healthchecks-ping")
STATE = Path("/data/cronjob-heartbeats")
API = Path("/var/run/kube-api")

log = logging.getLogger("cronjob-pinger")


def latest_successes(jobs, now):
    latest = {}
    for job in jobs:
        metadata = job["metadata"]
        annotations = metadata.get("annotations", {})
        scheduled = annotations.get("batch.kubernetes.io/cronjob-scheduled-timestamp")
        if not scheduled or annotations.get("cronjob.kubernetes.io/instantiate") == "manual":
            continue

        owner = next(
            (ref["name"] for ref in metadata.get("ownerReferences", [])
             if ref.get("controller") and ref["kind"] == "CronJob"),
            None,
        )
        if owner not in PILOTS or not any(
            condition["type"] == "Complete" and condition["status"] == "True"
            for condition in job.get("status", {}).get("conditions", [])
        ):
            continue

        try:
            scheduled_at = datetime.fromisoformat(scheduled)
        except ValueError:
            continue
        if scheduled_at.tzinfo is not None and now - MAX_AGE <= scheduled_at <= now:
            latest[owner] = max(scheduled_at, latest.get(owner, scheduled_at))
    return latest


def ping_success(name, scheduled):
    state_file = STATE / name
    if state_file.exists() and scheduled <= datetime.fromisoformat(state_file.read_text()):
        return

    try:
        check_id = UUID((PING_IDS / name).read_text().strip())
    except FileNotFoundError:
        return
    except ValueError:
        log.warning("Invalid Healthchecks check UUID for %s", name)
        return

    request = Request(f"http://127.0.0.1:8000/ping/{check_id}", method="POST", data=b"")
    with urlopen(request, timeout=TIMEOUT_SECONDS):
        pass
    checkpoint = state_file.with_suffix(".tmp")
    checkpoint.write_text(scheduled.isoformat())
    checkpoint.replace(state_file)
    log.info("Sent success for %s scheduled at %s", name, scheduled.isoformat())


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    STATE.mkdir(exist_ok=True)
    tls = ssl.create_default_context(cafile=str(API / "ca.crt"))
    while True:
        try:
            token = (API / "token").read_text().strip()
            request = Request(JOBS_URL, headers={"Authorization": f"Bearer {token}"})
            with urlopen(request, context=tls, timeout=TIMEOUT_SECONDS) as response:
                jobs = json.load(response)["items"]
        except HTTPError as error:
            log.warning("Kubernetes Job list returned HTTP %s", error.code)
        except (URLError, OSError, ValueError) as error:
            log.warning("Kubernetes Job list unavailable (%s)", type(error).__name__)
        else:
            for name, scheduled in latest_successes(jobs, datetime.now(timezone.utc)).items():
                try:
                    ping_success(name, scheduled)
                except HTTPError as error:
                    log.warning("Healthchecks returned HTTP %s for %s", error.code, name)
                except (URLError, OSError, ValueError) as error:
                    log.warning("Could not record %s success (%s)", name, type(error).__name__)
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
