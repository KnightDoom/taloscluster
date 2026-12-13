# Send OMV and Proxmox alerts to Apprise

Copy [smart-alerts.sh](smart-alerts.sh) to each host and run the commands from the directory where you saved it. The script installs a copy of itself as the host's notification hook. It requires `curl` and the host's existing notification service. On later runs it updates the hook and preserves your existing Apprise configuration. In a root shell, omit `sudo` and use your editor in place of `sudoedit`.

## Set up Apprise once

Open `https://apprise.knightd.win` and create or reuse the saved configuration named `disk-alerts`. Give it an untagged ntfy destination and subscribe to that topic in ntfy. Keep the ntfy publishing credential in Apprise. The installer prefills the URL below in each host's local curl config. Use a different HTTPS URL if your Apprise instance or saved configuration has a different name. [Apprise saved configurations](https://github.com/caronc/apprise-api#persistent-stateful-storage-solution)

```text
url = "https://apprise.knightd.win/notify/disk-alerts"
```

Add any authentication the Apprise endpoint requires to the host's curl config. For example, curl accepts `user = "USERNAME:PASSWORD"` for HTTP Basic authentication. Keep real credentials in the protected host file.

## Install on OMV 7

1. In OMV, enable **System → Notification** and its **SMART** category, then enable SMART monitoring for the physical disks you want to cover. The hook uses local Postfix and forwards the original subject and body of every notification OMV passes to its sink, including messages from other categories. [OMV 7 notification hooks](https://docs.openmediavault.org/en/7.x/administration/general/notifications.html#third-party-notifications)

2. Install the hook and review its configuration. The installer places `50apprise` in `/usr/share/openmediavault/notification/sink.d/`. A new config is owned by `root:openmediavault-notify` with mode `0640`.

   ```sh
   sudo sh ./smart-alerts.sh omv
   sudoedit /etc/openmediavault/apprise.curl
   ```

3. Verify that `run-parts` lists `50apprise`, then send a sample through OMV's local mail path. Check for **OMV Apprise routing test** in ntfy.

   ```sh
   sudo run-parts --test --lsbsysinit /usr/share/openmediavault/notification/sink.d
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

## Install on Proxmox

1. Check that your monitored physical disks in `/etc/smartd.conf` use Debian's `/usr/share/smartmontools/smartd-runner`. It can be configured on the disk entry or on an inherited `DEFAULT` entry. To enable it, add `-M exec /usr/share/smartmontools/smartd-runner` alongside the existing `-m` recipient. Reload smartmontools with `sudo systemctl reload smartmontools` after an edit. If you already use a custom `-M exec` handler, integrate the hook into that handler so its existing behavior is preserved. [smartd notification directives](https://manpages.debian.org/bookworm/smartmontools/smartd.conf.5.en.html#-M)

2. Install the hook and review its configuration. The installer places `50-apprise-smart` in `/etc/smartmontools/run.d/`. A new config is owned by `root:root` with mode `0600`.

   ```sh
   sudo sh ./smart-alerts.sh proxmox
   sudoedit /etc/smartmontools/apprise.curl
   ```

3. Verify that `run-parts` lists `50-apprise-smart`, then exercise the hook with a synthetic event. Check for **Proxmox SMART routing test** in ntfy.

   ```sh
   sudo run-parts --test --lsbsysinit /etc/smartmontools/run.d
   sudo env SMARTD_FAILTYPE=EmailTest SMARTD_SUBJECT="Proxmox SMART routing test" \
     SMARTD_FULLMESSAGE="Synthetic notification from the Proxmox SMART hook." \
     /etc/smartmontools/run.d/50-apprise-smart
   ```

   The synthetic event checks Apprise delivery without changing disk health. If it arrives but SMART events are missing, check the active disk entries and the service log with `sudo journalctl -u smartmontools -n 30`.
