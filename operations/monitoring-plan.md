# Monitoring plan

| Stage | Scope |
| --- | --- |
| 1 | Kubernetes workload failures and persistent restarts with delivery through Apprise and ntfy. |
| 2 | Longhorn volume and disk capacity alerts, with Robusta troubleshooting context. |
| 3 | Proxmox and OMV SMART notifications. The cluster follow-up in [PR #1195](https://github.com/KnightDoom/taloscluster/pull/1195) adds Talos filesystem alerts and a Healthchecks pilot for missed CronJob runs. |
| 4 | [Service and media monitoring](#stage-4--service-and-media-monitoring) with Gatus, notifications from the existing media apps, and Beszel host metrics and SMART visibility. |
| 5 | Monitor Proxmox and its Talos VMs, including `talos0`, from outside their failure domain. Deliver outage alerts through an independent Apprise-to-ntfy path. |
| 6 | Deploy Homepage as the cluster's app launcher and monitoring dashboard. |

## Stage 4 · Service and media monitoring

### 4A · Deploy Gatus with Flux

See the [Gatus setup guide](gatus/README.md) for the manifests and alert verification.

Deploy Gatus in `observability` with a private HTTPS route at the proposed `gatus.${SECRET_DOMAIN}`. Store endpoints and alert thresholds in Git. Reuse the media health metrics that Prometheus already scrapes from Exportarr. Use the existing in-cluster service DNS for media apps and verify that the Gatus pod can reach the LAN addresses for external services. Gatus can publish incidents and recoveries to Apprise with a custom HTTP provider. It can also accept explicit health results from a sender that implements its external-endpoint API. [Self-hosted Gatus](https://github.com/TwiN/gatus#configuration) · [Custom alerts](https://github.com/TwiN/gatus#configuring-custom-alerts) · [External endpoints](https://github.com/TwiN/gatus#external-endpoints)

| Targets | Check |
| --- | --- |
| Proxmox | Probe the management endpoint of each intended host on the LAN. Use an application response where practical and verify TLS for HTTPS checks. |
| OMV | Check the administration endpoint. Add a separate TCP NFS check for the NAS serving the Longhorn backup export where NFS access is in scope. |
| Home Assistant | Check a stable response from the Home Assistant backend. Use the LAN service endpoint so a login proxy cannot pass a check while the backend is down. |
| Sonarr, Radarr, Prowlarr | Query Exportarr system health and status metrics through Prometheus. Alert on persistent errors or missing or failed telemetry. Show each web probe on the status page. |
| Bazarr, Plex, Tautulli, qBittorrent and SABnzbd | Check application reachability over the existing internal services. Use an authenticated read-only request where the web page alone cannot confirm application health. |
| Apprise, ntfy, and Prometheus | Show health of the notification and metrics services on the status page. Stage 5 validates alert delivery when the in-cluster path fails. |

Start with one probe per minute for LAN services and Exportarr-backed API health, and every 30 seconds for media web services. Open an incident after **three consecutive failures** and send recovery after **two consecutive passes**. Use one incident and one recovery per transition and leave repeated reminders off initially. Review any overlapping Uptime Kuma checks before enabling delivery. [Gatus alert thresholds](https://gatus.io/docs/alerting-getting-started)

### 4B · Wire notifications from the existing media apps

[Media notification setup](media-notifications/README.md) lists the shipped triggers, the VPN check, and the Apprise verification steps.

Tautulli, qBittorrent with Gluetun, SABnzbd, Plex and the core *arr apps are already deployed. Use Gatus for persistent service and health conditions. Use the apps' event hooks for discrete events that need their job, queue or playback context. Assign one sender to a condition when a probe and an app event overlap. When a paired *arr health issue and recovery needs to drive Gatus status and the condition cannot be polled, map that webhook pair to authenticated status updates for a named Gatus external endpoint. Keep unrelated import and update events in the notification stream.

| Source | Enable first | Optional after verification |
| --- | --- | --- |
| Sonarr and Radarr | Actionable health issues when they are outside Gatus coverage, manual import intervention, and recovery where supported. Use the app's Apprise connection where available or map its webhook to Apprise. [Sonarr Connect](https://wiki.servarr.com/sonarr/settings#connect) · [Radarr Connect](https://wiki.servarr.com/radarr/settings#connect) | Successful imports only for selected categories. |
| Prowlarr | Sustained indexer or download-client health problems with the affected component. Choose one owner for each signal across Gatus and the Prowlarr Connect health and recovery triggers. [Prowlarr notifications](https://wiki.servarr.com/prowlarr/settings#notifications) | A digest of repeated failures if individual events are noisy. |
| Tautulli | Plex remote-access down and recovery, repeated buffering, and Plex update availability. Configure Tautulli's Webhook agent to send a JSON title and body to Apprise. Gatus owns the internal Plex reachability check. [Tautulli notification agents](https://github.com/Tautulli/Tautulli/wiki/Notification-Agents-Guide) | Concurrent streams or unexpected transcoding after we establish normal usage. Track container upgrades through Renovate. |
| qBittorrent and Gluetun | Confirm sustained VPN or port-forward failure using the Gluetun status available in this deployment. Check qBittorrent for errors through its authenticated Web API. Handle the login session in a small monitor if the probe requires it. [qBittorrent Web API](https://github.com/qbittorrent/qBittorrent/wiki/WebUI-API-%28qBittorrent-5.0%29) | A long stall for a previously progressing download, and completion events limited to chosen categories. [Completion hooks](https://github.com/qbittorrent/wiki/blob/master/External-programs-How-to.md) |
| SABnzbd | Failed jobs and disk-space pauses. Use its built-in Apprise sender when supported by the running image, or its notification script to send the same events to Apprise. [SABnzbd notifications](https://sabnzbd.org/wiki/configuration/5.1/notifications) | Quota alerts or a queue-finished notification for selected jobs. |

Use the proposed `service-alerts` Apprise configuration and ntfy topic for external service reachability and host resources. Use `media-alerts` for Gatus media incidents and recoveries, actionable media app events, and selected Plex updates. Give the notification reader read access to the new topics and add both to the [control-machine collector](../docs/notifications.md). Include the source app or hostname, event or check, state, and a short diagnostic. Keep private paths, credentials, and playback details out of alert text unless needed. When a sender cannot produce Apprise's payload, use its supported webhook or script and verify the mapping before enabling that alert. [Apprise notification API](https://github.com/caronc/apprise-api#persistent-stateful-storage-solution)

### 4C · Deploy Beszel for host metrics

[Beszel setup](beszel/README.md) covers the hub, Proxmox and OMV agents, SMART access, thresholds, and Apprise delivery.

Deploy the Beszel hub in the cluster and its agents on the Proxmox and OMV machines that can see the physical disks. Collect CPU, memory, receive and transmit rates, filesystem capacity, temperatures and SMART. Compare the metrics against the actual host and disk inventory, and show unknown values for disks whose controllers cannot expose SMART. Use Beszel's generic webhook for selected sustained resource alerts and send them to Apprise. Keep the existing SMART hooks as the primary source of SMART failure notifications on `disk-alerts`. Confirm the Longhorn volume name or get authorization for dynamic provisioning before adding persistent storage for the hub or Gatus. [Beszel SMART data](https://beszel.dev/guide/smart-data) · [Beszel generic webhook](https://beszel.dev/guide/notifications/generic)

### Rollout checks

1. Open the Gatus PR first with the external service and media health checks. Validate connectivity and authentication from the cluster. Use a disposable check to confirm the failure threshold, recovery threshold and ntfy delivery without interrupting a production service.
2. Enable app senders individually. Exercise an *arr health or manual-intervention test, a Tautulli webhook test, and an authorized download-client test. Verify that alerts arrive once on the expected topic and appear in the control-machine log.
3. Add the Beszel hub and host agents after confirming storage. Verify per-host and per-drive telemetry, and exercise one threshold and its recovery without affecting a real disk.
4. Record the monitored endpoints, assigned alert sources and test results. Confirm out-of-cluster monitors and delivery separately in Stage 5.

## Stage 6 · Homepage

Deploy Homepage through Flux with an internal HTTPS route at the proposed `homepage.${SECRET_DOMAIN}`, protected by Authentik. Store the dashboard configuration in Git. Use a read-only Kubernetes service account restricted to discovery and metrics. Store API credentials in Secrets and keep them out of ingress annotations. [Homepage installation](https://gethomepage.dev/installation/) · [Kubernetes discovery](https://gethomepage.dev/configs/kubernetes/)

| Dashboard section | What to show | Data source |
| --- | --- | --- |
| App launcher | One entry for every user-facing HTTPRoute. Group by function and check that internal and external links point to the intended hostnames. Add direct bookmarks for Proxmox, OMV and Home Assistant. | Homepage HTTPRoute discovery with `gethomepage.dev/` annotations and static bookmarks. |
| CPU and memory | Current utilization for `talos0`, `talos1`, `talos2`, and key pods such as Plex and the *arr apps. Show CPU and memory for the external hosts as well. | Kubernetes Metrics Server for Talos and pod utilization, Beszel for Proxmox and OMV. [Kubernetes widget](https://gethomepage.dev/widgets/info/kubernetes/) |
| Storage capacity | Free space on each Talos `/var` filesystem, Longhorn disk and PVC usage, and OMV filesystem capacity. | Existing Prometheus series for Talos and Longhorn, Beszel for host filesystems. [Prometheus metric widget](https://gethomepage.dev/widgets/services/prometheusmetric/) |
| SMART and temperature | One row per visible physical drive with hostname, drive ID, SMART state, disk temperature and last sample. Show host sensor temperatures separately. | Stage 4 Beszel and host SMART data through a read-only summary consumed by Homepage's Custom API widget. [Beszel SMART monitoring](https://beszel.dev/guide/smart-data) · [Homepage Custom API widget](https://gethomepage.dev/widgets/services/customapi/) |
| Network | Current receive and transmit rates per host for the main network interfaces. | Beszel on Proxmox and OMV. Add the needed node-exporter network metrics for Talos and exclude transient container interfaces from the dashboard. |
| Health and tasks | Up/down status for services and the external hosts, active Kubernetes alerts, and the latest expected backup and maintenance runs, starting with `bitwarden-backup` and `fstrim-var`. Link to the detailed health, alert and task views. | Gatus, Prometheus, Healthchecks and the independent Stage 5 monitor if it exposes a status page. [Gatus widget](https://gethomepage.dev/widgets/services/gatus/) · [Healthchecks widget](https://gethomepage.dev/widgets/services/healthchecks/) |
| *arr activity | Sonarr and Radarr queues and missing items, Prowlarr failed queries and grabs, and recent health, recovery or manual-intervention notifications. | Native Homepage widgets and notifications from the apps' Connect settings. [Sonarr](https://gethomepage.dev/widgets/services/sonarr/) · [Radarr](https://gethomepage.dev/widgets/services/radarr/) · [Prowlarr](https://gethomepage.dev/widgets/services/prowlarr/) |
| Plex monitoring | Server reachability, library totals, active streams, Direct Play and transcoding, streaming bandwidth and the Plex pod's CPU and memory. Link to Plex and Tautulli for details. | Gatus, the Homepage Plex widget, the existing Tautulli deployment for playback activity, and Kubernetes Metrics Server. [Plex widget](https://gethomepage.dev/widgets/services/plex/) · [Tautulli widget](https://gethomepage.dev/widgets/services/plex-tautulli/) |
| Plex and *arr updates | Show the currently deployed version and pending container updates. Link each pending update to its Renovate PR or dashboard entry. | Kubernetes workload image metadata and the existing Renovate Dependency Dashboard. [Renovate dashboard](https://docs.renovatebot.com/key-concepts/dashboard/) |

Use **Good** for a fresh SMART pass, **Warning** for a reported warning, **Bad** for a failed health assessment, and **Unknown** when a disk has no fresh result or the host cannot expose SMART. Physical disks backing Talos VMs are checked on the host that can see them. Verify which drives expose SMART and temperature before marking the disk panel complete. The native Homepage Beszel widget requires a Beszel superuser, so use the read-only summary for dashboard values and link to Beszel for details. [Homepage Beszel widget](https://gethomepage.dev/widgets/services/beszel/)

Use the Stage 4 `media-alerts` saved configuration and ntfy topic for selected *arr and Plex events. Prefer native Apprise integration where available and use a webhook adapter where the source cannot send an Apprise-compatible payload. Homepage can show the latest alerts per topic with an ntfy token that has read access. Link to ntfy for notification history. Apprise remains the delivery path, including for Stage 5 outages when Homepage is unreachable. [Homepage ntfy widget](https://gethomepage.dev/widgets/services/ntfy/) · [Servarr Connect triggers](https://wiki.servarr.com/sonarr/settings)

### Rollout checks

1. Verify sign-in and compare the Homepage links with the live HTTPRoute inventory. Add missing annotations and remove duplicate links for services with more than one route.
2. Compare CPU, memory, network rates, capacity, SMART and temperatures with their source dashboards. Confirm missing or stale SMART data shows **Unknown**.
3. Verify an active Plex stream appears in Homepage with its playback mode, and validate a Plex or *arr update against the Renovate dashboard.
4. Send a test *arr alert through Apprise. Verify it reaches the ntfy subscription and appears in Homepage. Check that the Gatus and Healthchecks widgets show both healthy and failed test checks.
