import base64
import json
import logging
import ssl
from functools import partial
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener
from uuid import UUID

KUBE = "https://kubernetes.default.svc"
HEALTHCHECKS = "http://healthchecks.observability.svc.cluster.local:8000/api/v3"
CRONJOBS = "/apis/batch/v1/namespaces/kube-system/cronjobs"
PING_SECRET = "/api/v1/namespaces/observability/secrets/healthchecks-cronjob-pings"
SA = Path("/var/run/secrets/kubernetes.io/serviceaccount")
CONFIG = Path("/etc/healthchecks-checks")
API_KEY = Path("/etc/healthchecks-management/api-key")

log = logging.getLogger("healthchecks-provisioner")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request_json(base, headers, opener, path, *, method="GET", payload=None):
    body = None
    if payload is not None:
        content_type = "application/merge-patch+json" if method == "PATCH" else "application/json"
        headers = {**headers, "Content-Type": content_type}
        body = json.dumps(payload).encode()
    request = Request(base + path, method=method, headers=headers, data=body)
    try:
        with opener.open(request, timeout=10) as response:
            return json.load(response)
    except HTTPError as error:
        raise RuntimeError(f"{base} {method} returned HTTP {error.code}") from None
    except (URLError, OSError, ValueError) as error:
        raise RuntimeError(f"{base} {method} failed ({type(error).__name__})") from None


def desired_checks(kube, channel_id):
    for setting in sorted(CONFIG.glob("*.grace-seconds")):
        name = setting.name.removesuffix(".grace-seconds")
        grace = int(setting.read_text().strip())
        if not 60 <= grace <= 31536000:
            raise RuntimeError(f"{name} grace must be between 60 and 31536000 seconds")
        spec = kube(f"{CRONJOBS}/{name}")["spec"]
        if not spec.get("timeZone"):
            raise RuntimeError(f"CronJob {name} needs an explicit timeZone")
        yield {
            "name": name,
            "slug": name,
            "schedule": spec["schedule"],
            "tz": spec["timeZone"],
            "grace": grace,
            "channels": channel_id,
        }


def sync_check(healthchecks, checks, desired):
    name = desired["slug"]
    # A previously created UI check can have a different or missing slug.
    matching = [check for check in checks if check["slug"] == name or check["name"] == name]
    if len(matching) > 1:
        raise RuntimeError(f"Multiple Healthchecks checks match {name}. Resolve the duplicate.")
    if not matching:
        check = healthchecks("/checks/", method="POST", payload={**desired, "unique": ["slug"]})
        log.info("Provisioned check %s", name)
    else:
        check = matching[0]
        changes = {key: value for key, value in desired.items() if check.get(key) != value}
        if changes:
            check_id = UUID(check["uuid"])
            check = healthchecks(f"/checks/{check_id}", method="POST", payload=changes)
            log.info("Updated check %s", name)
    return str(UUID(check["uuid"]))


def sync_ping_secret(kube, checks):
    secret = kube(PING_SECRET)
    saved = secret.get("data", {})
    updates = {}
    for name, check_id in checks.items():
        encoded_id = base64.b64encode(check_id.encode()).decode()
        if saved.get(name) != encoded_id:
            updates[name] = encoded_id
    if updates:
        kube(
            PING_SECRET,
            method="PATCH",
            payload={"metadata": {"resourceVersion": secret["metadata"]["resourceVersion"]},
                     "data": updates},
        )
        log.info("Updated heartbeat Secret for %s", ", ".join(updates))


def provision(api_key):
    tls = ssl.create_default_context(cafile=str(SA / "ca.crt"))
    token = (SA / "token").read_text().strip()
    kube = partial(
        request_json, KUBE, {"Authorization": f"Bearer {token}"},
        build_opener(NoRedirect(), HTTPSHandler(context=tls)),
    )
    healthchecks = partial(
        request_json, HEALTHCHECKS, {"X-Api-Key": api_key}, build_opener(NoRedirect()),
    )
    channels = healthchecks("/channels/")["channels"]
    apprise = [channel for channel in channels if channel["kind"] == "apprise"]
    if len(apprise) != 1:
        raise RuntimeError("The Healthchecks project must have exactly one Apprise integration")

    desired = list(desired_checks(kube, str(UUID(apprise[0]["id"]))))
    if not desired:
        raise RuntimeError("The healthchecks-checks ConfigMap contains no check definitions")
    existing = healthchecks("/checks/")["checks"]
    ping_ids = {check["slug"]: sync_check(healthchecks, existing, check) for check in desired}
    sync_ping_secret(kube, ping_ids)
    log.info("Healthchecks configuration reconciled for %s", ", ".join(ping_ids))


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        api_key = API_KEY.read_text().strip()
    except FileNotFoundError:
        log.info("Set the healthchecks-management-api Secret to enable provisioning")
        return
    if not api_key:
        raise SystemExit("The Healthchecks management API key is empty")
    try:
        provision(api_key)
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    except (KeyError, ValueError, OSError) as error:
        raise SystemExit(f"Healthchecks provisioning failed ({type(error).__name__})") from None


if __name__ == "__main__":
    main()
