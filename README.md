# ⛵ Cluster Template

Welcome to my opinionated and extensible template for deploying a single Kubernetes cluster. The goal of this project is to make it easier for people interested in using Kubernetes to deploy a cluster at home on bare-metal or VMs. This template closely mirrors my personal [home-ops](https://github.com/onedr0p/home-ops) repository. .

At a high level this project makes use of [makejinja](https://github.com/mirkolenz/makejinja) to read in a [configuration file](./config.sample.yaml) which renders out templates that will allow you to install and manage your Kubernetes cluster with.

## ✨ Features

The features included will depend on the type of configuration you want to use. There are currently **2 different types** of **configurations** available with this template.

1. **"Flux cluster"** - a Kubernetes cluster deployed on-top of [Talos Linux](https://github.com/siderolabs/talos) with an opinionated implementation of [Flux](https://github.com/fluxcd/flux2) using [GitHub](https://github.com/) as the Git provider and [sops](https://github.com/getsops/sops) to manage secrets.

    - **Required:** Some knowledge of [Containers](https://opencontainers.org/), [YAML](https://yaml.org/), and [Git](https://git-scm.com/).
    - **Components:** [flux](https://github.com/fluxcd/flux2), [cilium](https://github.com/cilium/cilium), [cert-manager](https://github.com/cert-manager/cert-manager), [spegel](https://github.com/spegel-org/spegel), [reloader](https://github.com/stakater/Reloader), and [openebs](https://github.com/openebs/openebs).

2. **"Flux cluster with Cloudflare"** - An addition to "**Flux cluster**" that provides DNS and SSL with [Cloudflare](https://www.cloudflare.com/). [Cloudflare Tunnel](https://www.cloudflare.com/products/tunnel/) is also included to provide external access to certain applications deployed in your cluster.

    - **Required:** A Cloudflare account with a domain managed in your Cloudflare account.
    - **Components:** [ingress-nginx](https://github.com/kubernetes/ingress-nginx/), [external-dns](https://github.com/kubernetes-sigs/external-dns) and [cloudflared](https://github.com/cloudflare/cloudflared).

**Other features include:**

- Dev env managed w/ [mise](https://mise.jdx.dev/)
- Workflow automation w/ [GitHub Actions](https://github.com/features/actions)
- Dependency automation w/ [Renovate](https://www.mend.io/renovate)
- Flux HelmRelease and Kustomization diffs w/ [flux-local](https://github.com/allenporter/flux-local)

## 💻 Machine Preparation

### System requirements

> [!NOTE]
> 1. The included behaviour of Talos is that all nodes are able to run workloads, **including** the controller nodes. **Worker nodes** are therefore **optional**.
> 2. Do you have 3 or more nodes? It is highly recommended to make 3 of them controller nodes for a highly available control plane.
> 3. Running the cluster on Proxmox VE? My thoughts and recommendations about that are documented [here](https://onedr0p.github.io/home-ops/archive/proxmox-considerations.html).

| Role    | Cores    | Memory        | System Disk               |
|---------|----------|---------------|---------------------------|
| Control | 4 _(6*)_ | 8GB _(24GB*)_ | 120GB _(500GB*)_ SSD/NVMe |
| Worker  | 4 _(6*)_ | 8GB _(24GB*)_ | 120GB _(500GB*)_ SSD/NVMe |
| _\* recommended_ |

1. Head over to the [Talos Linux Image Factory](https://factory.talos.dev) and follow the instructions. Be sure to only choose the **bare-minimum system extensions** as some might require additional configuration and prevent Talos from booting without it. You can always add system extensions after Talos is installed and working.

2. This will eventually lead you to download a Talos Linux iso file (or for SBCs the `.raw.xz`). Make sure to note the schematic ID you will need this later on.

3. Flash the iso or raw file to a USB drive and boot to Talos on your nodes with it.

## 🚀 Getting Started

Use [Fresh server setup](docs/fresh-server.md) for the full procedure. Pick the path for the machine you are replacing or building.

| Situation | Runbook |
| --- | --- |
| Set up a new control machine for the running cluster | [Control machine setup](docs/fresh-server.md#control-machine-for-an-existing-cluster) |
| Bootstrap an empty Talos cluster and Flux | [Fresh Talos installation](docs/fresh-server.md#empty-talos-cluster) |
| Subscribe to alerts and set up control-machine logging | [Notification subscriptions](docs/notifications.md) |
| Check health, backups and upcoming changes | [Routine maintenance](docs/maintenance.md) |
| Move a VM, replace a host, or migrate persistent data | [Migrations](docs/migration.md) |
| Upgrade Talos, Kubernetes, or infrastructure | [Upgrades](docs/upgrades.md) |
| Recover after a failure or data loss | [Disaster recovery](docs/disaster-recovery.md) · [PostgreSQL recovery](docs/postgres-recovery.md) |

Run repository commands from the checkout. On a new control machine, review the mise configuration, then run:

```sh
mise trust
mise install
mise run install
```

For a new independent cluster, `mise exec -- task init` creates private `config.yaml` from the [redacted sample](config.sample.yaml). Fill in the site-specific settings before rendering. For an existing cluster, restore the original `config.yaml`, age identity and admin credentials from protected storage. The operator reviews the rendered output before running bootstrap or recovery commands.

## 📣 Flux w/ Cloudflare post installation

#### 🌐 Public DNS

  📍 _Use the `external` ingress class to make applications public to the internet_

The `external-dns` application created in the `networking` namespace will handle creating public DNS records. By default, `echo-server` and the `flux-webhook` are the only subdomains reachable from the public internet. In order to make additional applications public you must set set the correct ingress class name and ingress annotations like in the HelmRelease for `echo-server`.

#### 🏠 Home DNS

  📍 _Use the `internal` ingress class to make applications private to your network_

`k8s_gateway` will provide DNS resolution to external Kubernetes resources (i.e. points of entry to the cluster) from any device that uses your home DNS server. For this to work, your home DNS server must be configured to forward DNS queries for `${bootstrap_cloudflare.domain}` to `${bootstrap_cloudflare.gateway_vip}` instead of the upstream DNS server(s) it normally uses. This is a form of **split DNS** (aka split-horizon DNS / conditional forwarding).

> [!TIP]
> Below is how to configure a Pi-hole for split DNS. Other platforms should be similar.
> 1. Apply this file on the Pihole server while substituting the variables
> ```sh
> # /etc/dnsmasq.d/99-k8s-gateway-forward.conf
> server=/${bootstrap_cloudflare.domain}/${bootstrap_cloudflare.gateway_vip}
> ```
> 2. Restart dnsmasq on the server.
> 3. Query an internal-only subdomain from your workstation (any `internal` class ingresses): `dig @${home-dns-server-ip} echo-server-internal.${bootstrap_cloudflare.domain}`. It should resolve to `${bootstrap_cloudflare.ingress_vip}`.

If you're having trouble with DNS be sure to check out these two GitHub discussions: [Internal DNS](https://github.com/onedr0p/cluster-template/discussions/719) and [Pod DNS resolution broken](https://github.com/onedr0p/cluster-template/discussions/635).

... Nothing working? That is expected, this is DNS after all!

#### 📜 Certificates

For a new cluster, set `bootstrap_cloudflare.acme.production` to `false` while testing certificate issuance. Once DNS is working, set it to `true`, render and review the change, then verify that the client trusts the production certificate before exposing the application.


#### 🪝 Github Webhook

By default Flux will periodically check your git repository for changes. In order to have Flux reconcile on `git push` you must configure Github to send `push` events to Flux.

> [!NOTE]
> This will only work after you have switched over certificates to the Let's Encrypt Production servers.

1. Obtain the webhook path

    📍 _Hook id and path should look like `/hook/12ebd1e363c641dc3c2e430ecf3cee2b3c7a5ac9e1234506f6f5f3ce1230e123`_

    ```sh
    mise exec -- kubectl -n flux-system get receiver github-receiver -o jsonpath='{.status.webhookPath}'
    ```

2. Piece together the full URL with the webhook path appended

    ```text
    https://flux-webhook.${bootstrap_cloudflare.domain}/hook/12ebd1e363c641dc3c2e430ecf3cee2b3c7a5ac9e1234506f6f5f3ce1230e123
    ```

3. Navigate to the settings of your repository on Github, under "Settings/Webhooks" press the "Add webhook" button. Fill in the webhook URL and your `bootstrap_github_webhook_token` secret in `config.yaml`, Content type: `application/json`, Events: Choose Just the push event, and save.

## 💥 Reset

`mise exec -- task talos:reset` destroys cluster state on the configured nodes. Review the target nodes and a verified recovery point before choosing this operation. Use [Disaster recovery](docs/disaster-recovery.md) to select the appropriate recovery path.

## 🛠️ Talos and Kubernetes Maintenance

Use the [maintenance checklist](docs/maintenance.md) for routine health and backup checks. Use [Migrations](docs/migration.md) for planned replacements and [Disaster recovery](docs/disaster-recovery.md) for state loss.

#### ⚙️ Updating Talos node configuration

📍 _Ensure you have updated `talconfig.yaml` and any patches with your updated configuration._

```sh
# (Re)generate the Talos config
mise exec -- task talos:generate-config
# Example target and mode. Confirm the node before applying.
mise exec -- task talos:apply-node HOSTNAME=talos1 MODE=auto
```

#### ⬆️ Updating Talos and Kubernetes versions

Follow the [upgrade runbook](docs/upgrades.md) for version selection, backups,
sequential node upgrades, Kubernetes previews, verification, and recovery.
Version targets live in `bootstrap/templates/kubernetes/bootstrap/talos/talconfig.yaml.j2`;
the user renders them with `mise exec -- task configure -y`.

```sh
# Upgrade node to a newer Talos version
mise exec -- task talos:upgrade-node HOSTNAME=?
# e.g. mise exec -- task talos:upgrade-node HOSTNAME=talos1
```

```sh
# Upgrade cluster to a newer Kubernetes version
mise exec -- task talos:upgrade-k8s
```

## Notifications

Apprise publishes to ntfy. In-cluster senders use the Apprise Kubernetes service. Hosts outside the cluster post to `https://apprise.${SECRET_DOMAIN}/notify/<key>`. In the ntfy app, set the server to `https://ntfy.${SECRET_DOMAIN}` and subscribe to the topic with an account that has read access.

| Apprise saved configuration | ntfy topic | Notifications |
| --- | --- | --- |
| `kubernetes-alerts` | `kubernetes-alerts` | Kubernetes pod and workload health, failed Jobs, Longhorn and Talos disk capacity, DiskPressure, configured CronJob heartbeats, and Robusta diagnostics |
| `disk-alerts` | `disk-alerts` | Proxmox SMART alerts and OMV notifications, including SMART, after the host hooks are installed |
| `proxmox-alerts` | `proxmox-alerts` | Backup successes and failures, replication failures, package updates, HA fencing, and forwarded system mail after the webhook is configured |
| `service-alerts` | `service-alerts` | Gatus Down and Recovery notifications for external services |
| `media-alerts` | `media-alerts` | Gatus Down and Recovery notifications for media service reachability and Exportarr-backed *arr health checks |

Use an untagged ntfy destination for each saved configuration. Keep the ntfy publishing credentials in Apprise. If you change a topic, update the destination in Apprise and the subscription in ntfy. The [host setup guide](operations/smart-alerts/README.md) covers hook installation, authentication, and testing.

Follow [Notification subscriptions and local history](docs/notifications.md) to authorize a read-only subscriber, subscribe to the topics you use, and run the private control-machine logger. See the [observability plan](operations/monitoring-plan.md) for deployment stages. The [Gatus guide](operations/gatus/README.md) covers Stage 4A probes, Exportarr metrics, and alert topics.

The [Talos disk and Healthchecks guide](operations/healthchecks/README.md) lists the node alert thresholds, the named Longhorn volume, and the one-time setup for Git-managed missed-CronJob checks.

### OMV 7 local mailer for Apprise-only delivery

1. In **System → Notification → Settings**, enable notifications and enter these values. For email delivery as well, keep your existing SMTP and recipients. [OMV mail settings](https://raw.githubusercontent.com/openmediavault/openmediavault/7.x/deb/openmediavault/srv/salt/omv/deploy/postfix/files/main.cf.j2) · [OMV notification hooks](https://docs.openmediavault.org/en/7.x/administration/general/notifications.html#third-party-notifications)

   | Field | Value |
   | --- | --- |
   | SMTP server and port | `localhost` and `25` |
   | Encryption and authentication | None and Off |
   | Sender email | `omv@localhost.localdomain` |
   | Primary email | `openmediavault-notification@localhost.localdomain` |
   | Secondary email | Leave blank |

2. Save and apply the settings, enable the SMART notification category, and [install the OMV hook](operations/smart-alerts/README.md#install-on-omv-7). Click **Test** and check that the ntfy `disk-alerts` title begins with the OMV hostname in brackets, for example `[omv1]`. The hook also forwards mail-based notifications from the other OMV categories you enable. If the hook is already installed, copy the updated script to OMV and rerun `sudo sh ./smart-alerts.sh omv`.

### Proxmox VE notification webhook

1. Create a saved Apprise configuration named `proxmox-alerts`. Grant the ntfy publisher write access and your subscribing account read access to the same-named topic. Add this untagged destination in Apprise with your publisher token. [ntfy topic permissions](https://docs.ntfy.sh/config/#access-control) · [Apprise ntfy URL syntax](https://github.com/caronc/apprise/wiki/Notify_ntfy)

   ```text
   ntfy://PUBLISH_TOKEN@ntfy.observability.svc.cluster.local:8080/proxmox-alerts?auth=token
   ```

2. In **Datacenter → Notifications → Notification Targets**, choose **Add → Webhook**. Set the name to `apprise-proxmox`, enable it, select `POST`, and set the URL to `https://apprise.${SECRET_DOMAIN}/notify/proxmox-alerts`. Add the header `Content-Type` with value `application/json`. Paste this into **Body**. If your endpoint requires credentials, see the [webhook authentication instructions](operations/smart-alerts/README.md#forward-all-proxmox-notification-events). [Proxmox webhook targets](https://github.com/proxmox/pve-docs/blob/master/notifications.adoc#webhook)

   ```handlebars
   {
     "title": "{{escape title}}",
     "body": "{{#if fields.hostname}}Host: {{escape fields.hostname}}\n{{/if}}Severity: {{escape severity}}\n\n{{escape message}}"
   }
   ```

3. Save, select the webhook, and click **Test**. Confirm that ntfy receives it on `proxmox-alerts`. Under **Notification Matchers**, add an enabled matcher named `all-to-apprise` with **Always match** and select `apprise-proxmox` under **Targets to Notify**. In the older matcher UI, leave the rule list empty and **Invert match** off. Set each applicable backup job's **Notification Mode** to **Notification System**. [Proxmox matchers](https://github.com/proxmox/pve-docs/blob/master/notifications.adoc#notification-matchers) · [Backup notification modes](https://github.com/proxmox/pve-docs/blob/master/notifications.adoc#notification-mode)

### Backup Apprise and ntfy

The [backup delivery guide](operations/smart-alerts/README.md#backup-notification-delivery) shows how to run both services on an independent host and verify receipt.

- **Backup ntfy.** Add an untagged destination for the second ntfy server in Apprise's `disk-alerts` configuration for OMV and Proxmox SMART. Add it under `proxmox-alerts` for general Proxmox events. Apprise publishes to both servers while it is reachable.
- **Backup Apprise for the hooks.** On OMV, configure `/etc/openmediavault/apprise-backup.curl`. On Proxmox, configure `/etc/smartmontools/apprise-backup.curl`. Both use the backup Apprise instance's `/notify/disk-alerts` endpoint after a primary failure.
- **Backup Apprise for the Proxmox webhook.** Add `apprise-proxmox-backup` with the backup instance's `/notify/proxmox-alerts` endpoint. Select both webhooks in `all-to-apprise` so each event is sent to both Apprise instances.

**VM state and outages.** The matcher forwards events Proxmox emits. VM starts, stops, unexpected exits, guest hangs, and host outages require independent checks. Stage 5 will check whether Talos VMs such as `talos0` are running, whether the guest or Kubernetes API is responsive, and whether Proxmox is reachable. Its monitor and Apprise-to-ntfy delivery path will run outside the Proxmox/Talos failure domain. [Proxmox notification events](https://github.com/proxmox/pve-docs/blob/master/notifications.adoc#notification-events)

## 🤖 Renovate

[Renovate](https://www.mend.io/renovate) is a tool that automates dependency management. It is designed to scan your repository around the clock and open PRs for out-of-date dependencies it finds. Common dependencies it can discover are Helm charts, container images, GitHub Actions, Ansible roles... even Flux itself! Merging a PR will cause Flux to apply the update to your cluster.

To enable Renovate, click the 'Configure' button over at their [Github app page](https://github.com/apps/renovate) and select your repository. Renovate creates a "Dependency Dashboard" as an issue in your repository, giving an overview of the status of all updates. The dashboard has interactive checkboxes that let you do things like advance scheduling or reattempt update PRs you closed without merging.

The base Renovate configuration in your repository can be viewed at [.github/renovate.json5](./.github/renovate.json5). By default it is scheduled to be active with PRs every weekend, but you can [change the schedule to anything you want](https://docs.renovatebot.com/presets-schedule), or remove it if you want Renovate to open PRs right away.

## 🐛 Debugging

Start with reconciliation status, pod placement and namespace events. The commands below use the observability namespace as an example.

```sh
mise exec -- flux get sources git -A
mise exec -- flux get sources oci -A
mise exec -- flux get kustomizations -A
mise exec -- flux get helmreleases -A
mise exec -- kubectl -n observability get pods -o wide
mise exec -- kubectl -n observability describe deployment healthchecks
mise exec -- kubectl -n observability logs deploy/healthchecks -c cronjob-pinger --tail=100
mise exec -- kubectl -n observability get events --sort-by=.metadata.creationTimestamp
```

See the [maintenance checklist](docs/maintenance.md) for service, storage, and notification checks.

## 👉 Help

- Make a post in this repository's Github [Discussions](https://github.com/onedr0p/cluster-template/discussions).
- Start a thread in the `#support` or `#cluster-template` channels in the [Home Operations](https://discord.gg/home-operations) Discord server.

## ❔ What's next

The cluster is your oyster (or something like that). Below are some optional considerations you might want to review.

### Ship it

To browse or get ideas on applications people are running, community member [@whazor](https://github.com/whazor) created [Kubesearch](https://kubesearch.dev) as a creative way to search Flux HelmReleases across Github and Gitlab.

### DNS

Instead of using [k8s_gateway](https://github.com/ori-edge/k8s_gateway) to provide DNS for your applications you might want to check out [external-dns](https://github.com/kubernetes-sigs/external-dns), it has wide support for many different providers such as [Pi-hole](https://github.com/kubernetes-sigs/external-dns/blob/master/docs/tutorials/pihole.md), [UniFi](https://github.com/kashalls/external-dns-unifi-webhook), [Adguard Home](https://github.com/muhlba91/external-dns-provider-adguard), [Bind](https://github.com/kubernetes-sigs/external-dns/blob/master/docs/tutorials/rfc2136.md) and more.

### Storage

The included CSI (openebs in local-hostpath mode) is a great start for storage but soon you might find you need more features like replicated block storage, or to connect to a NFS/SMB/iSCSI server. If you need any of those features be sure to check out the projects like [rook-ceph](https://github.com/rook/rook), [longhorn](https://github.com/longhorn/longhorn), [openebs](https://github.com/openebs/openebs), [democratic-csi](https://github.com/democratic-csi/democratic-csi), [csi-driver-nfs](https://github.com/kubernetes-csi/csi-driver-nfs),
and [synology-csi](https://github.com/SynologyOpenSource/synology-csi).

## 🙌 Related Projects

If this repo is too hot to handle or too cold to hold check out these following projects.

- [ajaykumar4/cluster-template](https://github.com/ajaykumar4/cluster-template) - _A template for deploying a Talos Kubernetes cluster including Argo for GitOps_
- [khuedoan/homelab](https://github.com/khuedoan/homelab) - _Fully automated homelab from empty disk to running services with a single command._
- [ricsanfre/pi-cluster](https://github.com/ricsanfre/pi-cluster) - _Pi Kubernetes Cluster. Homelab kubernetes cluster automated with Ansible and FluxCD_
- [techno-tim/k3s-ansible](https://github.com/techno-tim/k3s-ansible) - _The easiest way to bootstrap a self-hosted High Availability Kubernetes cluster. A fully automated HA k3s etcd install with kube-vip, MetalLB, and more. Build. Destroy. Repeat._

## ⭐ Stargazers

<div align="center">

[![Star History Chart](https://api.star-history.com/svg?repos=onedr0p/cluster-template&type=Date)](https://star-history.com/#onedr0p/cluster-template&Date)

</div>

## 🤝 Thanks

Big shout out to all the contributors, sponsors and everyone else who has helped on this project.
