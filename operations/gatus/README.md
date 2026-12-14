# Stage 4A Gatus

Use your cluster domain for `${SECRET_DOMAIN}` in the URLs below.

Flux deploys Gatus in `observability` at `https://gatus.${SECRET_DOMAIN}` on the internal ingress. Home Assistant is probed through its existing LAN-backed Kubernetes Service. Plex, Tautulli, qBittorrent, SABnzbd, Bazarr, Sonarr, Radarr and Prowlarr use their in-cluster Services. Apprise and ntfy have status entries so you can inspect the delivery path. The independent outage path is Stage 5.

Gatus opens an incident after three failed probes and resolves it after two successful probes. The alert thresholds live in [the Gatus config template](../../bootstrap/templates/kubernetes/apps/observability/gatus/app/config.yaml.j2) and its [generated file](../../kubernetes/apps/observability/gatus/app/config.yaml). Alert titles contain the check name and Down or Recovery. Gatus stores status history in memory for this deployment. A restart resets its history and starts a new evaluation window. The control machine retains the notifications it already received. [Gatus alert rules](https://github.com/TwiN/gatus/blob/v5.38.0/README.md#alerting)

## Set up Apprise and ntfy

1. Give the Apprise publisher write access and the subscribers read access for `service-alerts` and `media-alerts` on ntfy. [ntfy permissions](https://docs.ntfy.sh/config/#access-control)
2. In Apprise, create two saved configurations with the same names. Add an untagged destination to each. Replace `PUBLISH_TOKEN` using the existing publisher credentials inside Apprise. [Apprise ntfy URL format](https://github.com/caronc/apprise/wiki/Notify_ntfy)

   ```text
   ntfy://PUBLISH_TOKEN@ntfy.observability.svc.cluster.local:8080/service-alerts?auth=token
   ntfy://PUBLISH_TOKEN@ntfy.observability.svc.cluster.local:8080/media-alerts?auth=token
   ```

3. Subscribe to both topics on `https://ntfy.${SECRET_DOMAIN}`. To collect them on the control machine, grant the logger's reader read-only access to both and add the names to `TOPICS` in `.ntfy-notifications/subscribe.py`. Run `systemctl --user restart talos-ntfy-log.service` there and confirm it subscribes. [Notification subscriptions and history](../../docs/notifications.md)

## Add or change LAN endpoints

For Proxmox and OMV, use the intended LAN addresses or internal DNS names reachable from the Gatus pod. Copy [the site endpoint example](site-endpoints.example.yaml) outside the generated app directory, replace the example addresses and names, and remove entries that do not apply. Add one Proxmox entry per host. The TCP Proxmox check tests the management port. An HTTPS application check can also validate the response and TLS when Gatus trusts the host certificate. Keep the NFS entry only for the host that actually serves the relevant export.

Apply the site file as the optional `gatus-site-endpoints` ConfigMap. This groups its checks under `service` so alerts use the `service-alerts` Apprise configuration.

```sh
site_config=/path/to/reviewed/site-endpoints.yaml
mise exec -- kubectl -n observability create configmap gatus-site-endpoints \
  --from-file=site-endpoints.yaml="$site_config" --dry-run=client -o yaml |
  mise exec -- kubectl apply --server-side -f -
mise exec -- kubectl -n observability rollout restart deployment/gatus
```

## Enable authenticated *arr health checks

By default Gatus checks the Sonarr, Radarr, and Prowlarr web services. An optional local probe reads their Health APIs. It validates the response, counts actual errors, and keeps API keys in the probe container. When enabled, it owns *arr alert delivery while the web checks remain visible on the status page.

1. Copy each app's API key from its settings. Run this from the repository in Bash. Enter the three keys when prompted.

   ```bash
   (
     set -euo pipefail
     umask 077
     key_dir=$(mktemp -d)
     trap 'rm -rf -- "$key_dir"' EXIT

     for app in SONARR RADARR PROWLARR; do
       read -rs -p "Paste the API key for $app: " key
       printf '\n'
       test -n "$key"
       printf '%s' "$key" > "$key_dir/GATUS_${app}_API_KEY"
     done

     mise exec -- kubectl -n observability create secret generic gatus-api-keys \
       --from-file="$key_dir" --dry-run=client -o yaml |
       mise exec -- kubectl apply --server-side -f -
   )
   ```

2. Enable the authenticated probes and let them take over *arr alert delivery in one update.

   ```sh
   mise exec -- kubectl -n observability create configmap gatus-probe-settings \
     --from-literal=GATUS_ARR_HEALTH_CHECKS=true \
     --from-literal=GATUS_ARR_REACHABILITY_ALERTS=false \
     --dry-run=client -o yaml |
     mise exec -- kubectl apply --server-side -f -
   mise exec -- kubectl -n observability rollout restart deployment/gatus
   mise exec -- kubectl -n observability rollout status deployment/gatus
   ```

3. Check that the three API health entries appear. The probe treats a failed request or invalid response as unavailable. An app-reported error fails the health condition. An empty list or warnings alone passes. Detailed media event notifications from the apps are Stage 4B in the [monitoring plan](../monitoring-plan.md#stage-4--service-and-media-monitoring).

## Verify delivery

Check the Gatus Deployment and the internal status page. Confirm normal response codes for the enabled checks. Add a disposable HTTP endpoint and Gatus check, make that endpoint fail for at least three consecutive probes, and restore its response for two consecutive probes. Keep Gatus running during the failure and recovery so it retains the incident. Match both messages in the intended ntfy topic and the control-machine JSONL file. Remove the disposable check after verification.
