# Notification subscriptions and local history

Alerts go through Apprise to ntfy at `https://ntfy.${SECRET_DOMAIN}`. Topic names match the saved Apprise configurations. Use your cluster domain for `${SECRET_DOMAIN}` in the examples.

| Topic | Sources |
| --- | --- |
| `kubernetes-alerts` | Kubernetes, Longhorn, Talos disk alerts, Robusta and configured Healthchecks checks. |
| `disk-alerts` | Proxmox SMART notifications and OMV mail-based notifications delivered to its sink. |
| `proxmox-alerts` | General Proxmox notification events that match its webhook rule. |
| `service-alerts` | Gatus service availability and recovery. |
| `media-alerts` | Gatus media and VPN health, plus the configured media app events. |

See the [README notification setup](../README.md#notifications) for senders and payloads, the [host-alert guide](../operations/smart-alerts/README.md) for primary and backup delivery, and the [monitoring plan](../operations/monitoring-plan.md) for staged services.

## Subscribe on a phone or other client

1. In the ntfy client, add `https://ntfy.${SECRET_DOMAIN}` as a server. Use credentials for an account with read permission on the topics you want. Enter the server URL in the client before selecting each topic. [ntfy mobile clients](https://docs.ntfy.sh/subscribe/phone/)
2. Subscribe to the topics listed above. Enable OS notifications for ntfy and verify that a clearly labeled test from Apprise appears on the correct topic. If using the independent Stage 5 path, also subscribe on its backup ntfy URL and test that route.
3. A subscriber uses read-only permission. Apprise uses its publishing credential. Keep the credentials separate. A 403 on the subscription endpoint means the server refused topic access. Check the server URL and the account's topic ACL. [ntfy access control](https://docs.ntfy.sh/config/#access-control)

### Provision a control-machine subscriber

Reuse an existing dedicated read-only account or create one. The example uses `observability-reader`. Run these commands from an administration checkout against the intended cluster. Store the issued token privately.

```sh
mise exec -- kubectl -n observability exec -it deploy/ntfy -- ntfy user add observability-reader
for topic in kubernetes-alerts disk-alerts proxmox-alerts service-alerts media-alerts; do
  mise exec -- kubectl -n observability exec deploy/ntfy -- \
    ntfy access observability-reader "$topic" read-only
done
mise exec -- kubectl -n observability exec deploy/ntfy -- \
  ntfy token add --label=control-machine observability-reader
```

## Run the local history subscriber

For an existing installation, grant read access to the new topics, refresh the local copy of `subscribe.py` from the repository, and restart `talos-ntfy-log.service`. The existing credential and history stay in the local log directory.

Use a Linux control machine with an active systemd user manager and the checkout's private `age.key`. These commands use the [repository subscriber](../scripts/ntfy-log.py) to set up a per-topic history folder in a regular Git checkout.

```sh
repo_dir=$(pwd -P)
log_dir="$repo_dir/.ntfy-notifications"
exclude_file=$(git rev-parse --git-path info/exclude)
if ! git check-ignore -q .ntfy-notifications/; then
  printf '\n/.ntfy-notifications/\n' >> "$exclude_file"
fi
install -d -m 0700 "$log_dir"
git check-ignore .ntfy-notifications/
install -m 0600 scripts/ntfy-log.py "$log_dir/subscribe.py"
mise exec -- python "$log_dir/subscribe.py" --set-token
```

Paste the read-only token at the hidden prompt. This writes `credentials.sops.json` encrypted to the local age identity. The service reads its decrypted value into memory. When replacing an existing service and credential, preserve its `*.jsonl` files if you want to keep their history.

Create the user service once from that same shell. To move an existing installation, recreate the unit with the destination checkout path.

```sh
sops_dir=$(dirname "$(mise exec -- which sops)")
unit_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
install -d "$unit_dir"
cat > "$unit_dir/talos-ntfy-log.service" <<EOF_UNIT
[Unit]
Description=Local ntfy history for Talos observability

[Service]
Type=simple
WorkingDirectory=$log_dir
ExecStart=/usr/bin/python3 -Bu "$log_dir/subscribe.py"
Environment="PATH=$sops_dir:/usr/bin:/bin"
Restart=on-failure
RestartSec=10s
UMask=0077
NoNewPrivileges=yes

[Install]
WantedBy=default.target
EOF_UNIT
systemctl --user daemon-reload
systemctl --user enable --now talos-ntfy-log.service
loginctl enable-linger "$(id -un)"
```

Lingering keeps the user service running without an active login, including after reboot. Use an authorized local administrator if enabling it requires one. [systemd login manager](https://www.freedesktop.org/software/systemd/man/latest/loginctl.html)

The subscriber keeps the most recent **200 received notifications per topic** in `.ntfy-notifications/<topic>.jsonl`. It uses ntfy's publish timestamps in UTC, reconnects after interruptions and replays messages the server still caches. An empty file can mean there were no recent messages on that topic. [ntfy subscription API](https://docs.ntfy.sh/subscribe/api/)

```sh
systemctl --user status talos-ntfy-log.service
journalctl --user -u talos-ntfy-log.service -n 30
jq -r '[.timestamp, .title] | @tsv' .ntfy-notifications/kubernetes-alerts.jsonl | tail -20
```

Send a clearly labeled test through the appropriate Apprise saved configuration. This example tests the cluster route. If the endpoint requires authentication, use the protected curl configuration described in the [host-alert guide](../operations/smart-alerts/README.md).

```sh
curl --fail --silent --show-error \
  --data-urlencode 'title=Observability setup test' \
  --data-urlencode 'body=Verify receipt on the Kubernetes alerts topic.' \
  "https://apprise.${SECRET_DOMAIN}/notify/kubernetes-alerts"
```

Confirm the same title and timestamp in a subscriber's client and the expected local JSONL. Use OMV **Test** or the Proxmox webhook **Test** to prove the sender path as well. To rotate the control-machine token, rerun `subscribe.py --set-token` as above, restart the user service, and verify subscription before revoking the old token.

## Send attachments

Any app that can reach Apprise can upload an attachment of up to 5 MB or provide a public HTTP(S) URL. Use a direct upload for files on private or cluster-only addresses. [Apprise attachment settings](https://appriseit.com/api/security/#web-address-attachments)

Set `bootstrap_apprise_attachment_allow_url` in private `config.yaml` and render the manifests when you change the setting. It defaults to `'*'` for public URLs. Use a space-separated string of URL patterns to narrow the sources, or `''` to accept uploads only.

For example, run this from a pod that can reach Apprise. Replace the file path and saved configuration key to match the sending app.

```sh
curl -fsS \
  -F 'title=Attachment test' \
  -F 'body=Verify that the image reaches ntfy.' \
  -F 'attach1=@/path/to/image.png' \
  http://apprise.observability.svc.cluster.local:8000/notify/media-alerts
```
