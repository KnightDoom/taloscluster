# Stage 4C Beszel

The hub runs behind the internal Gateway at `https://beszel.${SECRET_DOMAIN}`. Replace `${SECRET_DOMAIN}` locally with your cluster domain. Proxmox and OMV run native agents so the metrics describe the machines that own the disks.

## Verify storage and start the hub

Flux mounts the 1 GiB Longhorn volume `beszel` in the hub as `/beszel_data`. The static PV uses a Retain policy. When rebuilding, restore or create the named volume before applying the manifests and confirm it has the data you intend to use.

```sh
mise exec -- kubectl -n longhorn-system get volumes.longhorn.io beszel
mise exec -- kubectl -n observability get pvc beszel-data
mise exec -- kubectl -n observability rollout status deployment/beszel
```

Open the internal HTTPS URL. On a fresh hub, create the first administrator and sign in. For a restored hub, reuse the existing account. Keep access restricted to trusted networks. [Beszel hub installation](https://beszel.dev/guide/hub-installation)

## Enroll Proxmox and OMV hosts

1. In Beszel, choose **Add System**. Create one entry per physical host. Use the host's short name so notifications identify the machine. Enter its LAN address or hostname and leave the port at 45876 in the form. Copy the generated public key and per-system token privately.
2. On each Proxmox or OMV host, confirm it can resolve and reach the hub's HTTPS URL. Install `curl`, `smartmontools`, and the pinned Beszel agent as follows. Set `hub_url` to the real internal HTTPS URL. Paste that host's public key and token at the prompts. The token is stored in a protected host file. The installer checks the downloaded agent binary against the release checksums.

   ```bash
   sudo apt-get install curl smartmontools
   (
     set -euo pipefail
     installer=$(mktemp)
     trap 'rm -f -- "$installer"' EXIT
     version=0.21.2
     hub_url='https://beszel.example.com'
     read -r -p 'Hub public key: ' agent_key
     curl -fsSL "https://raw.githubusercontent.com/henrygd/beszel/v$version/supplemental/scripts/install-agent.sh" \
       -o "$installer"
     sudo sh "$installer" -v "$version" --auto-update=false \
       -k "$agent_key" -p 127.0.0.1:45876 -url "$hub_url"
     sudo install -d -m 0750 -o root -g beszel /etc/beszel-agent
     read -rs -p 'System token: ' agent_token
     printf '\n'
     test -n "$agent_token"
     printf '%s' "$agent_token" | sudo sh -c '
       umask 027
       cat > /etc/beszel-agent/token
       chgrp beszel /etc/beszel-agent/token
       chmod 0640 /etc/beszel-agent/token
     '
   )
   ```

3. Use `sudo systemctl edit beszel-agent` to add this drop-in. The hub uses agent-initiated WebSockets, so the agents need outbound HTTPS to Beszel and no incoming listener.

   ```ini
   [Service]
   Environment=DISABLE_SSH=true
   Environment=TOKEN_FILE=/etc/beszel-agent/token
   Environment=SKIP_SYSTEMD_LOGS=true
   ```

4. For the hosts' physical disks, run `sudo smartctl --scan-open`. In the same systemd drop-in, grant the capabilities needed by the devices present. Use `CAP_SYS_RAWIO` for SATA or SAS, `CAP_SYS_ADMIN` for NVMe, or both for a mixed host. Use the same list in both capability directives.

   ```ini
   AmbientCapabilities=CAP_SYS_RAWIO CAP_SYS_ADMIN
   CapabilityBoundingSet=CAP_SYS_RAWIO CAP_SYS_ADMIN
   ```

   Check access to the specific device nodes if SMART is still missing. Where needed, grant the service user access to those devices and configure the devices Beszel should collect using `SMART_DEVICES`. Verify storage controllers and USB bridges against the actual `smartctl` output. A missing reading means the drive's SMART status is unknown.

5. Restart the agent with `sudo systemctl restart beszel-agent` and check `sudo systemctl status beszel-agent`. On the systems page, confirm the connection and compare CPU, memory, disk capacity, network traffic, temperatures and SMART with each host. Use [Additional Disks](https://beszel.dev/guide/additional-disks) for data mounts that need explicit monitoring. [Agent installation](https://beszel.dev/guide/agent-installation) · [SMART permissions](https://beszel.dev/guide/smart-data)

## Send Beszel alerts through Apprise

Finish the [Gatus Apprise and ntfy setup](../gatus/README.md#set-up-apprise-and-ntfy) for the `service-alerts` saved configuration and topic. Sign in as a Beszel administrator, open **Settings → Notifications**, add this Shoutrrr URL, and save it. Beszel allows only administrators to send to internal destinations.

```text
generic://apprise.observability.svc.cluster.local:8000/notify/service-alerts?disabletls=true&template=json&messagekey=body
```

The Generic sender posts `title` and `body` as JSON over HTTP to the internal Apprise Service. Use Beszel's notification test and confirm the message arrives under `service-alerts`. [Beszel Generic webhook settings](https://beszel.dev/guide/notifications/generic)

Enable alerts from the alert control on each monitored system. An initial set is CPU averaging 90% for 10 minutes, memory averaging 90% for 10 minutes, and disk usage above 85% for 5 minutes. Check which mount each disk rule applies to. Enable a system-status alert only for a host that does not already have a Gatus outage alert. Existing SMART hooks provide disk failure alerts on `disk-alerts`.

For a threshold and recovery test, temporarily use a safe threshold below current usage on one host and then restore the intended threshold. Check for both messages in ntfy. Gatus separately checks the hub's `/api/health` and alerts through Apprise if the hub is down. Stage 5 covers losing the cluster and its notification services together.

## Back up and recover the hub

Include `beszel` in the Longhorn backup checks. Keep the hub data and its registration credentials protected. For an upgrade, back up the volume, update the pinned hub and agent releases, then verify the existing systems reconnect and that a test message reaches ntfy. For recovery, restore the volume and confirm the hub's original systems and alerts appear before enrolling any hosts again. See the [cluster disaster recovery guide](../../docs/disaster-recovery.md).
