# Set up a fresh server

Use the **control machine** steps for a new Linux administration host, including a replacement for the PC running the local ntfy subscriber. Use the **Talos cluster** steps for empty Talos nodes. For a cluster or storage loss, first choose a recovery path in [Disaster recovery](disaster-recovery.md).

## Control machine for an existing cluster

1. Set up a Linux user with Git, curl, Python 3 and a systemd user session if it will run the ntfy subscriber. Verify DNS and time synchronization. The machine needs access to GitHub, the Talos nodes, the Kubernetes API, and your Apprise and ntfy URLs. Restore administrator SSH or HTTPS Git access through your normal credential store.
2. Clone this repository into a persistent directory, such as `~/control/taloscluster`, and check out the revision you intend to manage. Review [mise.toml](../mise.toml), install mise, then run these commands in the checkout. [mise setup](https://mise.jdx.dev/getting-started.html)

   ```sh
   mise trust
   mise install
   mise run install
   ```

3. Restore these files from protected backups with mode `0600`. The CLI paths are configured in [mise.toml](../mise.toml).

   | File or access | Restore from |
   | --- | --- |
   | `config.yaml` and `age.key` at the checkout root | The private cluster inputs and the original age identity. |
   | `kubeconfig` at the checkout root | An existing admin credential or a new one retrieved from the running control plane. |
   | `kubernetes/bootstrap/talos/clusterconfig/talosconfig` | The existing admin credential or generated config using the cluster's encrypted Talos secrets. |
   | Git, DNS, Proxmox, OMV and secret-store access | The password manager or recovery vault. The Flux deploy key serves Flux, while your operator SSH key serves the checkout. |

   If you have the original age identity and the matching rendered Talos configuration and encrypted `talsecret.sops.yaml`, `mise exec -- task talos:generate-config` regenerates Talos client and node config locally. Inspect the endpoint before using it. Store generated node configuration privately.

   If `kubeconfig` is missing and a valid `talosconfig` can authenticate to the control plane, retrieve it. The address below is this cluster's current `talos0` address. Use your inventory if it has changed.

   ```sh
   umask 077
   mise exec -- talosctl --endpoints 192.168.86.26 --nodes 192.168.86.26 kubeconfig "$PWD/kubeconfig"
   ```

4. Check your context and live access. A control-machine replacement uses the existing cluster identity and endpoints.

   ```sh
   mise exec -- kubectl config current-context
   mise exec -- kubectl get nodes -o wide
   mise exec -- flux get kustomizations -A
   mise exec -- talosctl --endpoints 192.168.86.26 --nodes 192.168.86.26 version
   ```

5. Follow [Notification subscriptions and local history](notifications.md). If moving an existing subscriber, use the [control-machine migration checklist](migration.md#replace-the-control-machine).

## Empty Talos cluster

1. Plan the controller and worker addresses, DNS and gateway, Kubernetes endpoint and TLS SANs, VM disk identities, and storage and backup access. Check the [Talos compatibility matrix](https://docs.siderolabs.com/talos/v1.13/getting-started/support-matrix). Record Image Factory schematic IDs, firmware and extensions for each hardware role. Boot the intended install media into maintenance mode. [Talos on Proxmox](https://docs.siderolabs.com/talos/v1.13/platform-specific-installations/virtualized-platforms/proxmox)
2. Set up the control machine and tools as above. For a rebuild, restore the original private `config.yaml` and `age.key`. For a new, independent installation, initialize `config.yaml` from the [sanitized sample](../config.sample.yaml) and review the example addresses, disks, domains and credentials.

   ```sh
   umask 077
   mise exec -- task init
   ```

   For a new identity, run `mise exec -- task bootstrap:age-keygen` and set `bootstrap_age_pubkey` to the public recipient. Run `mise exec -- age-keygen -y age.key` to display only that recipient. Set the appropriate recipients in [.sops.yaml](../.sops.yaml) and supply the DNS, Git and workload credentials for this installation. Existing encrypted resources require their original recipient's identity or deliberate re-encryption with an authorized key.

   An independent Talos installation also needs its own Talos certificates and secrets. In the independent checkout, move the inherited `kubernetes/bootstrap/talos/talsecret.sops.yaml` to protected backup storage before the first bootstrap. `task bootstrap:talos` creates and encrypts new Talos secrets when that file is absent. For recovery of this cluster, retain the original encrypted bundle and matching key.

3. Fill out the node inventory, addresses, Git repository and branch, DNS settings, chart-specific variables and secret-store access. Verify each install disk from Talos maintenance mode before applying a machine configuration. The bootstrap task writes to the selected disks.

   ```sh
   # Example only. Set this to the intended new node's maintenance address.
   maintenance_ip=192.168.86.26
   mise exec -- talosctl --nodes "$maintenance_ip" get disks --insecure
   ```

4. The operator renders and reviews the intended changes with `mise exec -- task configure -y`. Check rendered Talos configuration, Flux source and branch, DNS, and intended SOPS recipients. Verify that all staged `*.sops.*` manifests are encrypted. Commit and push reviewed source templates and generated manifests. Keep private inputs, generated admin credentials and node configs out of Git.
5. For an intentional fresh cluster, run the repository bootstrap, check node readiness, then start Flux. These tasks use the checkout's private inputs and rendered manifests.

   ```sh
   mise exec -- task bootstrap:talos
   mise exec -- kubectl get nodes -o wide
   mise exec -- flux check --pre
   mise exec -- task bootstrap:flux
   mise exec -- flux get sources git -A
   mise exec -- flux get kustomizations -A
   mise exec -- flux get helmreleases -A
   ```

   If bootstrap stalls, check the node console, Talos service state, and bootstrap logs to see which step ran. If etcd already started, use the live credentials to diagnose the failing step. A reset is a destructive recovery choice and requires a separate decision. [Disaster recovery](disaster-recovery.md)
6. Verify internal and external DNS, certificate issuance and [Gateway and HTTPRoute status](gateway-api.md#verify-the-cutover), and sample application logins. Check all Longhorn nodes, PVC bindings, backup targets and secret stores. Restore persistent application data first when rebuilding from backups, then enable their writers. [PostgreSQL recovery](postgres-recovery.md) · [Migration](migration.md)
7. Configure Apprise and ntfy, install the applicable OMV and Proxmox hooks, enroll the CronJob pilot, and verify notifications. Put independent outage monitoring on a host outside the Talos/Proxmox failure domain when using Stage 5. [Notification setup](notifications.md) · [Host alerts](../operations/smart-alerts/README.md) · [Healthchecks](../operations/healthchecks/README.md) · [Monitoring plan](../operations/monitoring-plan.md)
