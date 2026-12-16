# Send OMV and Proxmox alerts to Apprise

Copy [smart-alerts.sh](smart-alerts.sh) to each host and run the commands from the directory where you saved it. The script installs a copy of itself as the host's notification hook. It requires `curl` and the host's existing notification service. On later runs it updates the hook and preserves your existing Apprise configuration. In a root shell, omit `sudo` and use your editor in place of `sudoedit`.

## Set up Apprise once

Set `SECRET_DOMAIN` to your cluster domain in your shell before a first installation. Use that domain in place of the placeholder when entering URLs in a browser or configuration file.

Open `https://apprise.${SECRET_DOMAIN}` and create or reuse the saved configuration named `disk-alerts`. Give it an untagged ntfy destination and subscribe to that topic in ntfy. Keep the ntfy publishing credential in Apprise. The installer prefills the URL below in each host's local curl config. Use a different HTTPS URL if your Apprise instance or saved configuration has a different name. [Apprise saved configurations](https://github.com/caronc/apprise-api#persistent-stateful-storage-solution)

```text
url = "https://apprise.${SECRET_DOMAIN}/notify/disk-alerts"
```

Add any authentication the Apprise endpoint requires to the host's curl config. For example, curl accepts `user = "USERNAME:PASSWORD"` for HTTP Basic authentication. Keep real credentials in the protected host file.

## Install on OMV 7

1. Open **System → Notification → Settings** and enable notifications. For Apprise-only delivery, fill in these local mailer settings, then **Save** and **Apply**.

   | OMV field | Value |
   | --- | --- |
   | SMTP server | `localhost` |
   | SMTP port | `25` |
   | Encryption mode | None |
   | Authentication required | Off |
   | Sender email | `omv@localhost.localdomain` |
   | Primary email | `openmediavault-notification@localhost.localdomain` |
   | Secondary email | Leave blank |

   OMV uses `localhost` to clear the outbound relay setting. The primary address routes directly to OMV's local notification sink. To keep email delivery as well, retain your current SMTP and recipient settings. Enable **SMART** in the notification categories and enable SMART monitoring for the disks you want to cover. The hook forwards every notification OMV passes to its sink, including those from other enabled categories. It prefixes the Apprise title with the OMV machine's short hostname and forwards the original message body. [OMV mail settings](https://raw.githubusercontent.com/openmediavault/openmediavault/7.x/deb/openmediavault/srv/salt/omv/deploy/postfix/files/main.cf.j2) · [Local transport](https://github.com/openmediavault/openmediavault/blob/7.x/deb/openmediavault/srv/salt/omv/deploy/postfix/50transport.sls) · [OMV notification hooks](https://docs.openmediavault.org/en/7.x/administration/general/notifications.html#third-party-notifications)

2. Install the hook and review its configuration. The installer places `50apprise` in `/usr/share/openmediavault/notification/sink.d/`. A new config is owned by `root:openmediavault-notify` with mode `0640`.

   ```sh
   sudo env SECRET_DOMAIN="$SECRET_DOMAIN" sh ./smart-alerts.sh omv
   sudoedit /etc/openmediavault/apprise.curl
   ```

   To update an existing OMV installation, copy the updated script to the host and run `sudo sh ./smart-alerts.sh omv` again. The installer keeps the existing curl configuration files.

3. Click **Test** in OMV's notification settings and check the `disk-alerts` topic in ntfy. The title should begin with your OMV hostname in brackets, for example `[omv1] OMV Apprise routing test`. To verify from the shell, check that `run-parts` lists `50apprise`, then send a sample through the local mail path. With the local mailer settings, the transport lookup below should return `omvnotificationfilter:`.

   ```sh
   sudo run-parts --test --lsbsysinit /usr/share/openmediavault/notification/sink.d
   sudo postmap -q openmediavault-notification@localhost.localdomain hash:/etc/postfix/transport
   printf '%s\n' 'Synthetic OMV notification for Apprise.' | mail -s 'OMV Apprise routing test' root
   ```

   If the message is missing, check `sudo journalctl -t omv-apprise -n 30` for HTTP or connection errors. You can verify config access with `sudo -u openmediavault-notify test -r /etc/openmediavault/apprise.curl`. A failure in the push request is logged and OMV's existing email route continues.

For OMV notifications on a second ntfy server, [add that destination to Apprise's `disk-alerts` configuration](#add-a-second-ntfy-destination). The [backup Apprise hook setup](#set-up-hook-failover-on-omv-and-proxmox) also covers outages of the primary Apprise instance.

## Install the Proxmox SMART hook

1. Check that your monitored physical disks in `/etc/smartd.conf` use Debian's `/usr/share/smartmontools/smartd-runner`. It can be configured on the disk entry or on an inherited `DEFAULT` entry. To enable it, add `-M exec /usr/share/smartmontools/smartd-runner` alongside the existing `-m` recipient. Reload smartmontools with `sudo systemctl reload smartmontools` after an edit. If you already use a custom `-M exec` handler, integrate the hook into that handler so its existing behavior is preserved. [smartd notification directives](https://manpages.debian.org/bookworm/smartmontools/smartd.conf.5.en.html#-M)

   For Apprise-only SMART alerts, use the literal `<nomailer>` recipient. When `smartd` also mails `root`, the Proxmox notification system can forward a second copy as `system-mail`. [Proxmox system mail forwarding](https://github.com/proxmox/pve-docs/blob/master/notifications.adoc#system-mail-forwarding)

   ```text
   -m <nomailer> -M exec /usr/share/smartmontools/smartd-runner
   ```

2. Install the hook and review its configuration. The installer places `50-apprise-smart` in `/etc/smartmontools/run.d/`. A new config is owned by `root:root` with mode `0600`.

   ```sh
   sudo env SECRET_DOMAIN="$SECRET_DOMAIN" sh ./smart-alerts.sh proxmox
   sudoedit /etc/smartmontools/apprise.curl
   ```

3. Verify that `run-parts` lists `50-apprise-smart`, then exercise the hook with a synthetic event. Look for a title such as `Proxmox SMART routing test on pve1` in ntfy.

   ```sh
   sudo run-parts --test --lsbsysinit /etc/smartmontools/run.d
   sudo env SMARTD_FAILTYPE=EmailTest SMARTD_SUBJECT="Proxmox SMART routing test on $(hostname -s)" \
     SMARTD_FULLMESSAGE="Synthetic notification from the Proxmox SMART hook." \
     /etc/smartmontools/run.d/50-apprise-smart
   ```

   The synthetic event checks Apprise delivery without changing disk health. If it arrives but SMART events are missing, check the active disk entries and the service log with `sudo journalctl -u smartmontools -n 30`.

## Forward all Proxmox notification events

1. In ntfy, give the Apprise publisher write access and your subscribing account read access to `proxmox-alerts`. From the Taloscluster checkout, replace `publisher-user` and `subscriber-user` with the existing ntfy usernames and run these commands. [ntfy topic permissions](https://docs.ntfy.sh/config/#access-control)

   ```sh
   mise exec -- kubectl -n observability exec deployment/ntfy -- ntfy access publisher-user proxmox-alerts write-only
   mise exec -- kubectl -n observability exec deployment/ntfy -- ntfy access subscriber-user proxmox-alerts read-only
   ```

   In Apprise, create a saved configuration named `proxmox-alerts` and save an untagged ntfy destination. Replace `PUBLISH_TOKEN` below with the ntfy token for the publishing account. Subscribe to `proxmox-alerts` on `https://ntfy.${SECRET_DOMAIN}`. [Apprise ntfy URL syntax](https://github.com/caronc/apprise/wiki/Notify_ntfy)

   ```text
   ntfy://PUBLISH_TOKEN@ntfy.observability.svc.cluster.local:8080/proxmox-alerts?auth=token
   ```

2. In Proxmox VE, open **Datacenter → Notifications**. Under **Notification Targets**, choose **Add → Webhook** and fill in these fields. [Proxmox webhook targets](https://github.com/proxmox/pve-docs/blob/master/notifications.adoc#webhook)

   | Field | Value |
   | --- | --- |
   | Endpoint name | `apprise-proxmox` |
   | Enable | On |
   | Method | `POST` |
   | URL | `https://apprise.${SECRET_DOMAIN}/notify/proxmox-alerts` |
   | Headers | `Content-Type` = `application/json` |
   | Secrets | Leave empty unless the Apprise endpoint requires authentication |

   Paste this into **Body**. It keeps the original title and message and includes the hostname when Proxmox supplies it.

   ```handlebars
   {
     "title": "{{escape title}}",
     "body": "{{#if fields.hostname}}Host: {{escape fields.hostname}}\n{{/if}}Severity: {{escape severity}}\n\n{{escape message}}"
   }
   ```

   If the Apprise endpoint requires HTTP Basic authentication, add a secret named `apprise_basic` with the Base64 encoding of `username:password`. Add a header named `Authorization` with value `Basic {{secrets.apprise_basic}}`. Keep the ntfy publishing token in Apprise.

3. Save the target, select it, and click **Test**. Confirm the message appears on ntfy `proxmox-alerts`.

4. Under **Notification Matchers**, click **Add** and name it `all-to-apprise`. Leave it enabled. In **Match Rules**, select **Always match**. On versions with the older matcher UI, leave the rule list empty and **Invert match** off. Under **Targets to Notify**, select `apprise-proxmox` and save. [Proxmox notification matchers](https://github.com/proxmox/pve-docs/blob/master/notifications.adoc#notification-matchers)

5. Under **Datacenter → Backup**, edit each backup job you want routed through this matcher. In **Notifications**, set **Notification Mode** to **Notification System**. Check the next scheduled backup for a notification on `proxmox-alerts`. [Proxmox backup notification modes](https://github.com/proxmox/pve-docs/blob/master/notifications.adoc#notification-mode)

## Backup notification delivery

| Setup | Delivery behavior |
| --- | --- |
| Second ntfy destination in the primary Apprise | Apprise sends to both ntfy servers. This covers an ntfy outage while the primary Apprise is reachable. |
| Backup Apprise in the OMV and Proxmox SMART hooks | The hook tries the backup after a connection error, timeout, or non-2xx response from the primary. |
| Second webhook target for general Proxmox notifications | Proxmox sends each matching event to both Apprise instances. Each instance can publish to its own ntfy server. |

Run the backup services, their storage, and their HTTPS proxy on a host independent of Proxmox and Talos for cluster outage coverage. Use hostnames reachable from the senders and from your ntfy client. Replace the `example.net` names below with DNS names you control.

### Run a backup ntfy instance

1. On the independent Docker host, save this as `compose.yaml` in its own directory. The named volume persists the subscription access database and the message cache. [ntfy Docker installation](https://docs.ntfy.sh/install/#docker) · [ntfy configuration](https://docs.ntfy.sh/config/#access-control)

   ```yaml
   services:
     ntfy:
       image: docker.io/binwiederhier/ntfy:v2.38
       command: ["serve"]
       restart: unless-stopped
       ports:
         - "127.0.0.1:18080:8080"
       environment:
         NTFY_BASE_URL: https://ntfy-backup.example.net
         NTFY_LISTEN_HTTP: ":8080"
         NTFY_BEHIND_PROXY: "true"
         NTFY_AUTH_DEFAULT_ACCESS: deny-all
         NTFY_AUTH_FILE: /var/cache/ntfy/auth.db
         NTFY_CACHE_FILE: /var/cache/ntfy/cache.db
       volumes:
         - ntfy-data:/var/cache/ntfy
   volumes:
     ntfy-data:
   ```

   Run `docker compose up -d` and point your HTTPS reverse proxy for `ntfy-backup.example.net` to `http://127.0.0.1:18080`. Use the ntfy proxy configuration for streaming subscriptions. Verify `https://ntfy-backup.example.net/v1/health` returns `{"healthy":true}`. [ntfy reverse proxy setup](https://docs.ntfy.sh/config/#behind-a-proxy-tls-etc)

2. Create regular ntfy users for the Apprise publisher and your ntfy client. The first two commands prompt for passwords. Copy the token printed by the last command into Apprise when adding the destination.

   ```sh
   docker compose exec ntfy ntfy user add apprise-publisher
   docker compose exec ntfy ntfy user add alert-reader
   for topic in disk-alerts proxmox-alerts; do
     docker compose exec ntfy ntfy access apprise-publisher "$topic" write-only
     docker compose exec ntfy ntfy access alert-reader "$topic" read-only
   done
   docker compose exec ntfy ntfy token add apprise-publisher
   ```

3. In the ntfy app, add `https://ntfy-backup.example.net` as a separate server. Sign in as `alert-reader` and subscribe to `disk-alerts` and `proxmox-alerts` on that server.

### Add a second ntfy destination

1. In the primary Apprise instance, open `disk-alerts` for OMV and Proxmox SMART alerts. Add this untagged URL alongside the existing destination. Replace `BACKUP_PUBLISH_TOKEN` with the backup ntfy publisher token. [Apprise ntfy URL syntax](https://github.com/caronc/apprise/wiki/Notify_ntfy)

   ```text
   ntfys://BACKUP_PUBLISH_TOKEN@ntfy-backup.example.net/disk-alerts?auth=token
   ```

2. For general Proxmox events, open `proxmox-alerts` and add the same URL with `/proxmox-alerts` as the topic path.
3. Send an OMV **Test** notification and click **Test** on the Proxmox webhook target. Confirm reception on both ntfy servers. The host hooks and Proxmox webhook keep using the primary Apprise URL for this setup.

### Run a backup Apprise instance

1. On the independent Docker host, create a separate directory for Apprise. Save this `compose.yaml` next to an `apprise.env` file. Set the IDs to the service account on that host. [Apprise API container setup](https://docs.linuxserver.io/images/docker-apprise-api/#docker-compose-recommended-click-here-for-more-info) · [Apprise API authentication](https://github.com/caronc/apprise-api#authentication)

   ```yaml
   services:
     apprise:
       image: ghcr.io/linuxserver/apprise-api:2.4.0
       restart: unless-stopped
       ports:
         - "127.0.0.1:18000:8000"
       env_file: ./apprise.env
       environment:
         PUID: "1000"
         PGID: "1000"
         APPRISE_STATEFUL_MODE: simple
         APPRISE_AUTH_REQUIRED: "yes"
         APPRISE_USER: alert-admin
       volumes:
         - apprise-data:/config
   volumes:
     apprise-data:
   ```

   Create `apprise.env` with mode `0600` and set `APPRISE_PASSWORD` there to a generated administrator password. Run `docker compose up -d` and point your HTTPS reverse proxy for `apprise-backup.example.net` to `http://127.0.0.1:18000`.

2. Sign in to the backup Apprise instance and create the saved keys `disk-alerts` and `proxmox-alerts`. Give each key one untagged backup ntfy destination using the URLs above. For Apprise-only redundancy, the backup can publish to the existing ntfy server by using `ntfy.${SECRET_DOMAIN}` in those URLs and a token from that server. Create a separate login for each key with Apprise access mode **user** so the untagged destinations work with the same payload. Store those credentials in the host curl files or Proxmox webhook secrets.

3. Send a test from each key in the backup Apprise UI and confirm it arrives at the matching topic on the configured ntfy server.

### Set up hook failover on OMV and Proxmox

Reinstall the current [smart-alerts.sh](smart-alerts.sh) on each host using the same command as the primary setup. Create the backup config with the permissions below. The primary config remains in use for the first attempt.

**OMV**

```sh
sudo touch /etc/openmediavault/apprise-backup.curl
sudo chown root:openmediavault-notify /etc/openmediavault/apprise-backup.curl
sudo chmod 0640 /etc/openmediavault/apprise-backup.curl
sudoedit /etc/openmediavault/apprise-backup.curl
```

**Proxmox SMART**

```sh
sudo touch /etc/smartmontools/apprise-backup.curl
sudo chown root:root /etc/smartmontools/apprise-backup.curl
sudo chmod 0600 /etc/smartmontools/apprise-backup.curl
sudoedit /etc/smartmontools/apprise-backup.curl
```

In both files, fill in the backup URL and its Apprise login.

```text
url = "https://apprise-backup.example.net/notify/disk-alerts"
user = "DISK_ALERTS_USER:DISK_ALERTS_PASSWORD"
```

Verify the backup path from each host. These commands send one test directly through the backup Apprise instance without changing the live primary route.

```sh
# On OMV
sudo -u openmediavault-notify curl -q --config /etc/openmediavault/apprise-backup.curl \
  --fail --data-urlencode "title=OMV backup route test" --data-urlencode "body=Test from $(hostname -s)"
# On Proxmox
sudo curl -q --config /etc/smartmontools/apprise-backup.curl \
  --fail --data-urlencode "title=Proxmox backup route test" --data-urlencode "body=Test from $(hostname -s)"
```

In a test setup, repeat the host's synthetic notification with the primary URL pointed at a closed local port. Confirm arrival on backup ntfy `disk-alerts`, then restore the primary URL. When combining hook failover with two ntfy destinations on the primary Apprise, a partial delivery can return HTTP `424` and trigger another copy through the backup. [Apprise response codes](https://github.com/caronc/apprise-api#api-response-codes)

### Send general Proxmox notifications to backup Apprise

1. In **Datacenter → Notifications → Notification Targets**, add a second **Webhook** named `apprise-proxmox-backup` and enable it. Set **Method** to `POST`, **URL** to `https://apprise-backup.example.net/notify/proxmox-alerts`, and **Content-Type** to `application/json`. Paste the same **Body** from [the primary webhook](#forward-all-proxmox-notification-events). Set `apprise_basic` to the Base64-encoded backup key's `username:password` and add `Authorization` with value `Basic {{secrets.apprise_basic}}`.
2. Select the backup target, click **Test**, and confirm arrival on the backup ntfy server.
3. Edit `all-to-apprise`. Under **Targets to Notify**, select both `apprise-proxmox` and `apprise-proxmox-backup`. Proxmox sends each matching event to both targets, so expect one delivery per subscribed server when both routes are healthy. [Proxmox notification matchers](https://github.com/proxmox/pve-docs/blob/master/notifications.adoc#notification-matchers)

## Coverage

| Route | Events |
| --- | --- |
| OMV notification sink → `disk-alerts` | OMV mail-based notifications delivered to the sink, including SMART and other enabled categories |
| Proxmox SMART hook → `disk-alerts` | `smartd` warnings and failures from disks monitored by that host |
| Proxmox webhook → `proxmox-alerts` | Built-in Proxmox notification events, including backup successes and failures, storage replication failures, available package updates when emitted, HA node fencing, and system mail forwarded to the notification system |

**VM state and outages.** VM starts, stops, and unexpected exits such as a `talos0` crash require an expected-running VM check. A guest can also hang while Proxmox still shows it running, which requires a guest or Kubernetes API health check. The Stage 5 plan covers these checks and whole-host outages with a monitor, Apprise, and an ntfy destination outside the Proxmox/Talos failure domain. [Proxmox notification events](https://github.com/proxmox/pve-docs/blob/master/notifications.adoc#notification-events)
