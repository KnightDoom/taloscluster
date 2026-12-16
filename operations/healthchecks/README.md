# Talos disk alerts and Healthchecks pilot

Alerts in this guide go through Apprise to the ntfy topic `kubernetes-alerts`. The existing Kubernetes Job failure alerts continue to report Jobs that fail. Healthchecks also detects when an expected run never completes successfully.

## Talos disk alerts

| Alert | Default |
| --- | --- |
| `TalosNodeFilesystemSpaceLow` | Less than 25% available on `/var` for 15 minutes |
| `TalosNodeFilesystemSpaceCritical` | Less than 15% available on `/var` for 5 minutes |
| `TalosNodeDiskPressure` | Kubernetes reports `DiskPressure=True` for 5 minutes |
| `TalosNodeFilesystemMetricsMissing` | A Talos node has no valid `/var` capacity sample for 10 minutes |

The first two alerts measure the Talos EPHEMERAL filesystem mounted at `/var`. Prometheus scrapes node-exporter on each node. The DiskPressure alert uses the node condition from kube-state-metrics. [Talos system partitions](https://docs.siderolabs.com/talos/v1.13/configure-your-talos-cluster/storage-and-disk-management/disk-management/system)

To change a threshold or duration, update [the ConfigMap template](../../bootstrap/templates/kubernetes/apps/observability/kube-prometheus-stack/app/talos-disk-alert-thresholds.yaml.j2) and its [generated manifest](../../kubernetes/apps/observability/kube-prometheus-stack/app/talos-disk-alert-thresholds.yaml) in Git. Kustomize copies the values into the rules when Flux builds the manifests.

After rollout, run `node:talos_var_free_ratio` in Prometheus and confirm that each Talos node appears.

## Storage

The Healthchecks deployment mounts the static `healthchecks-data` claim, backed by the existing Longhorn volume named `healthchecks`. Create or restore that named 1 GiB ReadWriteOnce volume before deploying to an empty cluster. The deployment initializes its local database when the volume is empty. The previous dynamically provisioned claim is named `healthchecks`. Its backing PV has a Retain reclaim policy. Use the steps below to recreate the project on the named volume.

## Enable the Healthchecks pilot

1. Once the `healthchecks` HelmRelease is ready, create a local administrator if needed. Supply an email and password, then sign in at `https://healthchecks.${SECRET_DOMAIN}` from the internal network.

   ```sh
   mise exec -- kubectl -n observability exec -it deploy/healthchecks -c app -- ./manage.py createsuperuser
   ```

2. Open the project that will hold the pilot checks. Under **Integrations**, add one Apprise integration with this URL. The provisioner assigns the project's single Apprise integration to each pilot check. [Apprise API URL format](https://github.com/caronc/apprise/wiki/Notify_apprise_api)

   ```text
   apprise://apprise.observability.svc.cluster.local:8000/kubernetes-alerts
   ```

3. In **Project Settings**, create a **read-write** Healthchecks Management API key for that project. Use this Bash command to store it in the provisioning Secret. The prompt hides the key and the pipeline passes it directly to Kubernetes. [Healthchecks API authentication](https://healthchecks.io/docs/api/#authentication)

   ```bash
   (
     set -euo pipefail
     read -rs -p "Paste the Healthchecks read-write API key: " api_key
     printf '\n'
     test -n "$api_key"
     printf '%s' "$api_key" |
       mise exec -- kubectl -n observability create secret generic healthchecks-management-api \
         --from-file=api-key=/dev/stdin --dry-run=client -o yaml |
       mise exec -- kubectl apply --server-side -f -
   )
   ```

4. Allow up to 15 minutes for the `healthchecks-provisioner` CronJob. It reads the schedule and time zone from each CronJob and the grace period from the ConfigMap. It creates the checks or adopts matching existing checks in that project, then writes their UUIDs to the heartbeat Secret. The watcher picks up the projected Secret automatically.

   ```sh
   mise exec -- kubectl -n observability get cronjob healthchecks-provisioner
   mise exec -- kubectl -n observability get jobs --sort-by=.metadata.creationTimestamp
   mise exec -- kubectl -n observability get secret healthchecks-cronjob-pings \
     -o go-template='{{range $key, $value := .data}}{{println $key}}{{end}}'
   ```

   The Secret should list `bitwarden-backup` and `fstrim-var`. If provisioning fails, check the latest provisioner Job's logs for the error. Confirm that the key is read-write and that it belongs to the project containing the Apprise integration.

5. Check that each monitor shows a ping after its next successful scheduled run. Healthchecks starts evaluating a new check after its first ping. The watcher accepts successful scheduled Jobs from the preceding 12 hours. [Healthchecks ping API](https://healthchecks.io/docs/http_api/)

To verify the alert route immediately, create a temporary check in the same project with a one-minute interval and grace period. Assign the Apprise integration to that check. Send its first ping, wait for a Down notification on `kubernetes-alerts`, then send another ping and verify recovery. Delete the temporary check afterward.

## Change the pilot settings in Git

Change grace periods in the [healthchecks-checks ConfigMap template](../../bootstrap/templates/kubernetes/apps/observability/healthchecks/app/checks.yaml.j2) and its [generated manifest](../../kubernetes/apps/observability/healthchecks/app/checks.yaml). Change schedules and time zones in the corresponding CronJob templates and generated manifests. The provisioner applies changes on its next run and keeps the existing check UUIDs and history.

| Check | Current CronJob schedule | Time zone | Grace |
| --- | --- | --- | --- |
| `bitwarden-backup` | `0 0 * * *` | UTC | 30 minutes |
| `fstrim-var` | `0 4 * * 0` | UTC | 30 minutes |

The watcher polls Kubernetes every 30 seconds. It uses the scheduled Job's Kubernetes timestamp and ignores manual reruns. A failed Job or a schedule that never creates a Job leaves Healthchecks waiting for success. The pilot depends on the cluster, Healthchecks, Longhorn and Apprise. Independent alerts for a full cluster outage are Stage 5.
