# Stage 4A Gatus

Use your cluster domain for `${SECRET_DOMAIN}` in the URLs below.

Flux deploys Gatus in `observability` at `https://gatus.${SECRET_DOMAIN}` through the internal Gateway. Home Assistant is probed through its existing LAN-backed Kubernetes Service. Plex, Tautulli, qBittorrent, SABnzbd, Bazarr, Sonarr, Radarr and Prowlarr use their in-cluster Services. Apprise, ntfy, and Prometheus have status entries so you can inspect the monitoring and delivery path. The independent outage path is Stage 5.

Gatus opens an incident after three failed probes and resolves it after two successful probes. The alert thresholds live in [the Gatus config template](../../bootstrap/templates/kubernetes/apps/observability/gatus/app/config.yaml.j2) and its [generated file](../../kubernetes/apps/observability/gatus/app/config.yaml). Alert titles contain the check name and Down or Recovery. Gatus stores status history in memory for this deployment. A restart resets its history and starts a new evaluation window. The control machine retains the notifications it already received. [Gatus alert rules](https://github.com/TwiN/gatus/blob/v5.38.0/README.md#alerting)

## Set up Apprise and ntfy

1. Give the Apprise publisher write access and the subscribers read access for `service-alerts` and `media-alerts` on ntfy. [ntfy permissions](https://docs.ntfy.sh/config/#access-control)
2. In Apprise, create two saved configurations with the same names. Add an untagged destination to each. Replace `PUBLISH_TOKEN` using the existing publisher credentials inside Apprise. [Apprise ntfy URL format](https://github.com/caronc/apprise/wiki/Notify_ntfy)

   ```text
   ntfy://PUBLISH_TOKEN@ntfy.observability.svc.cluster.local:8080/service-alerts?auth=token
   ntfy://PUBLISH_TOKEN@ntfy.observability.svc.cluster.local:8080/media-alerts?auth=token
   ```

3. Subscribe to both topics on `https://ntfy.${SECRET_DOMAIN}`. To collect them on the control machine, grant the logger's reader read-only access to both and refresh `.ntfy-notifications/subscribe.py` using the repository subscriber. Run `systemctl --user restart talos-ntfy-log.service` there and confirm it subscribes. [Notification subscriptions and history](../../docs/notifications.md)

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

## Verify Exportarr-backed media health

Prometheus scrapes Exportarr in the Sonarr, Radarr, Prowlarr, Bazarr, and SABnzbd pods using the [media PodMonitor](../../kubernetes/apps/media/exportarr/app/podmonitor.yaml). Gatus queries the existing internal Prometheus Service once a minute for Sonarr, Radarr, and Prowlarr. Exportarr uses the existing credentials from External Secrets. Gatus needs no media API keys.

- Each of the three API health checks requires a successful scrape, a healthy system status, and a health metric. A healthy app or an app with only warnings passes. An error, a failed scrape, or missing health data counts as a failure.
- The Radarr query excludes `RemovedMovieCheck`, which covers titles removed from TMDb. Other error sources still count toward the alert threshold.
- Sonarr, Radarr, and Prowlarr web probes appear on the status page. Their API health checks send alerts to `media-alerts`. Bazarr and SABnzbd continue to alert on web reachability.
- A Prometheus outage can trigger all three API health alerts. Check the Prometheus status entry first if they fail together.

Check that the three API health entries appear after rollout. If an entry stays Down, open the Prometheus expression browser from the control machine.

```sh
mise exec -- kubectl -n observability port-forward svc/kube-prometheus-stack-prometheus 9090:9090
```

Open `http://localhost:9090` and run `up{namespace="media",endpoint="exportarr"}`. Each of the five jobs should return `1`. For an app health alert, inspect its `<app>_system_status` and `<app>_system_health_issues` series. An error included in the query keeps the Gatus check failed until the app clears it. The app's System Health page has the details. [Exportarr health metrics](https://github.com/onedr0p/exportarr/blob/v2.3.0/internal/arr/collector/health.go)

## Verify delivery

Check the Gatus Deployment and the internal status page. Confirm normal response codes for the enabled checks. Add a disposable HTTP endpoint and Gatus check, make that endpoint fail for at least three consecutive probes, and restore its response for two consecutive probes. Keep Gatus running during the failure and recovery so it retains the incident. Match both messages in the intended ntfy topic and the control-machine JSONL file. Remove the disposable check after verification.
