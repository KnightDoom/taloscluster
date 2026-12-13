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

## Enable the Healthchecks pilot

1. Once the `healthchecks` HelmRelease is ready, create a local administrator. Supply an email address and a password when prompted. Visit `https://healthchecks.knightd.win` from the internal network and log in with that email and password.

   ```sh
   mise exec -- kubectl -n observability exec -it deploy/healthchecks -c app -- ./manage.py createsuperuser
   ```

2. Create both checks in the same project. Choose **Cron** scheduling and use these values.

   | Check name | Cron expression | Time zone | Grace time |
   | --- | --- | --- | --- |
   | `bitwarden-backup` | `0 0 * * *` | UTC | 30 minutes |
   | `fstrim-var` | `0 4 * * 0` | UTC | 30 minutes |

3. Open **Integrations → Add Integration → Apprise** and enter this URL. Assign the integration to both checks. Remove or unassign any default email integration for these checks so they deliver through Apprise. [Apprise API URL format](https://github.com/caronc/apprise/wiki/Notify_apprise_api)

   ```text
   apprise://apprise.observability.svc.cluster.local:8000/kubernetes-alerts
   ```

4. Copy the UUID after `/ping/` from each check's ping URL. Use the following Bash commands to create the Secret without storing the UUIDs in Git or passing them as command arguments.

   ```bash
   (
     set -euo pipefail
     umask 077
     ping_dir=$(mktemp -d)
     trap 'rm -rf -- "$ping_dir"' EXIT

     for check in bitwarden-backup fstrim-var; do
       read -rs -p "Paste the Healthchecks ping UUID for $check: " ping_id
       printf '\n'
       printf '%s' "$ping_id" > "$ping_dir/$check"
     done

     mise exec -- kubectl -n observability create secret generic healthchecks-cronjob-pings \
       --from-file="bitwarden-backup=$ping_dir/bitwarden-backup" \
       --from-file="fstrim-var=$ping_dir/fstrim-var" \
       --dry-run=client -o yaml |
       mise exec -- kubectl apply -f -
   )
   ```

5. Confirm that each check shows a ping after its next successful scheduled Job. Healthchecks starts monitoring a new check after its first ping. The watcher uses successful scheduled Jobs from the preceding 12 hours, so an older run cannot stand in for this pilot's next expected run. [Healthchecks ping API](https://healthchecks.io/docs/http_api/)

To verify the alert route, create a temporary check in the same project with a one-minute schedule and grace time. Send its first ping, wait for a Down notification in ntfy, then send another ping and verify recovery. Delete the temporary check afterward.

The watcher polls Kubernetes every 30 seconds. It uses the scheduled Job's Kubernetes timestamp and ignores manual reruns. A failed Job or a schedule that never creates a Job leaves Healthchecks waiting for success. The pilot depends on the cluster, Healthchecks, Longhorn and Apprise. Independent alerts for a full cluster outage are Stage 5.
