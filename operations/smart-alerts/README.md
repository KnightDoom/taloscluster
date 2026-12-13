# Send OMV and Proxmox alerts to Apprise

Copy [smart-alerts.sh](smart-alerts.sh) to each host and run the commands from the directory where you saved it. The script installs a copy of itself as the host's notification hook. It requires `curl` and the host's existing notification service. On later runs it updates the hook and preserves your existing Apprise configuration. In a root shell, omit `sudo` and use your editor in place of `sudoedit`.

## Set up Apprise once

Open `https://apprise.knightd.win` and create or reuse the saved configuration named `disk-alerts`. Give it an untagged ntfy destination and subscribe to that topic in ntfy. Keep the ntfy publishing credential in Apprise. The installer prefills the URL below in each host's local curl config. Use a different HTTPS URL if your Apprise instance or saved configuration has a different name. [Apprise saved configurations](https://github.com/caronc/apprise-api#persistent-stateful-storage-solution)

```text
url = "https://apprise.knightd.win/notify/disk-alerts"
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

   OMV uses `localhost` to clear the outbound relay setting. The primary address routes directly to OMV's local notification sink. To keep email delivery as well, retain your current SMTP and recipient settings. Enable **SMART** in the notification categories and enable SMART monitoring for the disks you want to cover. The hook forwards the original subject and body of every notification OMV passes to its sink, including those from other enabled categories. [OMV mail settings](https://raw.githubusercontent.com/openmediavault/openmediavault/7.x/deb/openmediavault/srv/salt/omv/deploy/postfix/files/main.cf.j2) · [Local transport](https://github.com/openmediavault/openmediavault/blob/7.x/deb/openmediavault/srv/salt/omv/deploy/postfix/50transport.sls) · [OMV notification hooks](https://docs.openmediavault.org/en/7.x/administration/general/notifications.html#third-party-notifications)

2. Install the hook and review its configuration. The installer places `50apprise` in `/usr/share/openmediavault/notification/sink.d/`. A new config is owned by `root:openmediavault-notify` with mode `0640`.

   ```sh
   sudo sh ./smart-alerts.sh omv
   sudoedit /etc/openmediavault/apprise.curl
   ```

3. Click **Test** in OMV's notification settings and check the `disk-alerts` topic in ntfy. To verify from the shell, check that `run-parts` lists `50apprise`, then send a sample through the local mail path. With the local mailer settings, the transport lookup below should return `omvnotificationfilter:`.

   ```sh
   sudo run-parts --test --lsbsysinit /usr/share/openmediavault/notification/sink.d
   sudo postmap -q openmediavault-notification@localhost.localdomain hash:/etc/postfix/transport
   printf '%s\n' 'Synthetic OMV notification for Apprise.' | mail -s 'OMV Apprise routing test' root
   ```

   If the message is missing, check `sudo journalctl -t omv-apprise -n 30` for HTTP or connection errors. You can verify config access with `sudo -u openmediavault-notify test -r /etc/openmediavault/apprise.curl`. A failure in the push request is logged and OMV's existing email route continues.

### Optional backup Apprise for OMV

Create a saved destination on the backup instance. Create the local file with the same permissions as the primary, then set the backup HTTPS URL and its credentials in the editor. The hook tries the backup when the primary returns a non-2xx response or the request fails.

```sh
sudo touch /etc/openmediavault/apprise-backup.curl
sudo chown root:openmediavault-notify /etc/openmediavault/apprise-backup.curl
sudo chmod 0640 /etc/openmediavault/apprise-backup.curl
sudoedit /etc/openmediavault/apprise-backup.curl
```

## Install the Proxmox SMART hook

1. Check that your monitored physical disks in `/etc/smartd.conf` use Debian's `/usr/share/smartmontools/smartd-runner`. It can be configured on the disk entry or on an inherited `DEFAULT` entry. To enable it, add `-M exec /usr/share/smartmontools/smartd-runner` alongside the existing `-m` recipient. Reload smartmontools with `sudo systemctl reload smartmontools` after an edit. If you already use a custom `-M exec` handler, integrate the hook into that handler so its existing behavior is preserved. [smartd notification directives](https://manpages.debian.org/bookworm/smartmontools/smartd.conf.5.en.html#-M)

   For Apprise-only SMART alerts, use the literal `<nomailer>` recipient. When `smartd` also mails `root`, the Proxmox notification system can forward a second copy as `system-mail`. [Proxmox system mail forwarding](https://github.com/proxmox/pve-docs/blob/master/notifications.adoc#system-mail-forwarding)

   ```text
   -m <nomailer> -M exec /usr/share/smartmontools/smartd-runner
   ```

2. Install the hook and review its configuration. The installer places `50-apprise-smart` in `/etc/smartmontools/run.d/`. A new config is owned by `root:root` with mode `0600`.

   ```sh
   sudo sh ./smart-alerts.sh proxmox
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

   In Apprise, create a saved configuration named `proxmox-alerts` and save an untagged ntfy destination. Replace `PUBLISH_TOKEN` below with the ntfy token for the publishing account. Subscribe to `proxmox-alerts` on `https://ntfy.knightd.win`. [Apprise ntfy URL syntax](https://github.com/caronc/apprise/wiki/Notify_ntfy)

   ```text
   ntfy://PUBLISH_TOKEN@ntfy.observability.svc.cluster.local:8080/proxmox-alerts?auth=token
   ```

2. In Proxmox VE, open **Datacenter → Notifications**. Under **Notification Targets**, choose **Add → Webhook** and fill in these fields. [Proxmox webhook targets](https://github.com/proxmox/pve-docs/blob/master/notifications.adoc#webhook)

   | Field | Value |
   | --- | --- |
   | Endpoint name | `apprise-proxmox` |
   | Enable | On |
   | Method | `POST` |
   | URL | `https://apprise.knightd.win/notify/proxmox-alerts` |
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

## Coverage

| Route | Events |
| --- | --- |
| OMV notification sink → `disk-alerts` | OMV mail-based notifications delivered to the sink, including SMART and other enabled categories |
| Proxmox SMART hook → `disk-alerts` | `smartd` warnings and failures from disks monitored by that host |
| Proxmox webhook → `proxmox-alerts` | Built-in Proxmox notification events, including backup successes and failures, storage replication failures, available package updates when emitted, HA node fencing, and system mail forwarded to the notification system |

**VM state and outages.** VM starts, stops, and unexpected exits such as a `talos0` crash require an expected-running VM check. A guest can also hang while Proxmox still shows it running, which requires a guest or Kubernetes API health check. The Stage 5 plan covers these checks and whole-host outages with a monitor, Apprise, and an ntfy destination outside the Proxmox/Talos failure domain. [Proxmox notification events](https://github.com/proxmox/pve-docs/blob/master/notifications.adoc#notification-events)
