# Monitoring plan

| Stage | Scope |
| --- | --- |
| 1 | Kubernetes workload failures and persistent restarts with delivery through Apprise and ntfy. |
| 2 | Longhorn volume and disk capacity alerts, with Robusta troubleshooting context. |
| 3 | Proxmox and OMV SMART notifications. The cluster follow-up in [PR #1195](https://github.com/KnightDoom/taloscluster/pull/1195) adds Talos filesystem alerts and a Healthchecks pilot for missed CronJob runs. |
| 4 | Deploy Gatus for service reachability, including Proxmox, OMV and Home Assistant. Deploy Beszel to collect host metrics and SMART data where the physical disks are visible. |
| 5 | Monitor Proxmox and its Talos VMs, including `talos0`, from outside their failure domain. Deliver outage alerts through an independent Apprise-to-ntfy path. |
| 6 | Deploy Homepage as the cluster's app launcher and monitoring dashboard. |

## Stage 6 · Homepage

Deploy Homepage through Flux with an internal HTTPS ingress at the proposed `homepage.knightd.win`, protected by Authentik. Store the dashboard configuration in Git. Use a read-only Kubernetes service account restricted to discovery and metrics. Store API credentials in Secrets and keep them out of ingress annotations. [Homepage installation](https://gethomepage.dev/installation/) · [Kubernetes discovery](https://gethomepage.dev/configs/kubernetes/)

| Dashboard section | What to show | Data source |
| --- | --- | --- |
| App launcher | One entry for every user-facing ingress. Group by function and check that internal and external links point to the intended hostnames. Add direct bookmarks for Proxmox, OMV and Home Assistant. | Homepage ingress discovery with `gethomepage.dev/` annotations and static bookmarks. |
| CPU and memory | Current utilization for `talos0`, `talos1`, `talos2`, and key pods such as Plex and the *arr apps. Show CPU and memory for the external hosts as well. | Kubernetes Metrics Server for Talos and pod utilization, Beszel for Proxmox and OMV. [Kubernetes widget](https://gethomepage.dev/widgets/info/kubernetes/) |
| Storage capacity | Free space on each Talos `/var` filesystem, Longhorn disk and PVC usage, and OMV filesystem capacity. | Existing Prometheus series for Talos and Longhorn, Beszel for host filesystems. [Prometheus metric widget](https://gethomepage.dev/widgets/services/prometheusmetric/) |
| SMART and temperature | One row per visible physical drive with hostname, drive ID, SMART state, disk temperature and last sample. Show host sensor temperatures separately. | Stage 4 Beszel and host SMART data through a read-only summary consumed by Homepage's Custom API widget. [Beszel SMART monitoring](https://beszel.dev/guide/smart-data) · [Homepage Custom API widget](https://gethomepage.dev/widgets/services/customapi/) |
| Network | Current receive and transmit rates per host for the main network interfaces. | Beszel on Proxmox and OMV. Add the needed node-exporter network metrics for Talos and exclude transient container interfaces from the dashboard. |
| Health and tasks | Up/down status for services and the external hosts, active Kubernetes alerts, and the latest expected backup and maintenance runs, starting with `bitwarden-backup` and `fstrim-var`. Link to the detailed health, alert and task views. | Gatus, Prometheus, Healthchecks and the independent Stage 5 monitor if it exposes a status page. [Gatus widget](https://gethomepage.dev/widgets/services/gatus/) · [Healthchecks widget](https://gethomepage.dev/widgets/services/healthchecks/) |
| *arr activity | Sonarr and Radarr queues and missing items, Prowlarr failed queries and grabs, and recent health, recovery or manual-intervention notifications. | Native Homepage widgets and notifications from the apps' Connect settings. [Sonarr](https://gethomepage.dev/widgets/services/sonarr/) · [Radarr](https://gethomepage.dev/widgets/services/radarr/) · [Prowlarr](https://gethomepage.dev/widgets/services/prowlarr/) |
| Plex monitoring | Server reachability, library totals, active streams, Direct Play and transcoding, streaming bandwidth and the Plex pod's CPU and memory. Link to Plex and Tautulli for details. | Gatus, the Homepage Plex widget, a Tautulli deployment for playback activity, and Kubernetes Metrics Server. [Plex widget](https://gethomepage.dev/widgets/services/plex/) · [Tautulli widget](https://gethomepage.dev/widgets/services/plex-tautulli/) |
| Plex and *arr updates | Show the currently deployed version and pending container updates. Link each pending update to its Renovate PR or dashboard entry. | Kubernetes workload image metadata and the existing Renovate Dependency Dashboard. [Renovate dashboard](https://docs.renovatebot.com/key-concepts/dashboard/) |

Use **Good** for a fresh SMART pass, **Warning** for a reported warning, **Bad** for a failed health assessment, and **Unknown** when a disk has no fresh result or the host cannot expose SMART. Physical disks backing Talos VMs are checked on the host that can see them. Verify which drives expose SMART and temperature before marking the disk panel complete. The native Homepage Beszel widget requires a Beszel superuser, so use the read-only summary for dashboard values and link to Beszel for details. [Homepage Beszel widget](https://gethomepage.dev/widgets/services/beszel/)

Use a proposed `media-alerts` saved configuration and ntfy topic for selected *arr and Plex events. Prefer native Apprise integration where available and use a webhook adapter where the source cannot send an Apprise-compatible payload. Homepage can show the latest alerts per topic with an ntfy token that has read access. Link to ntfy for notification history. Apprise remains the delivery path, including for Stage 5 outages when Homepage is unreachable. [Homepage ntfy widget](https://gethomepage.dev/widgets/services/ntfy/) · [Servarr Connect triggers](https://wiki.servarr.com/sonarr/settings)

### Rollout checks

1. Verify sign-in and compare the Homepage links with the live ingress inventory. Add missing annotations and remove duplicate links for services with more than one ingress.
2. Compare CPU, memory, network rates, capacity, SMART and temperatures with their source dashboards. Confirm missing or stale SMART data shows **Unknown**.
3. Verify an active Plex stream appears in Homepage with its playback mode, and validate a Plex or *arr update against the Renovate dashboard.
4. Send a test *arr alert through Apprise. Verify it reaches the ntfy subscription and appears in Homepage. Check that the Gatus and Healthchecks widgets show both healthy and failed test checks.
