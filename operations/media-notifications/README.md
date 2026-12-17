# Stage 4B media notifications

Use the Apprise saved configuration `media-alerts` and the matching ntfy topic. Complete the [Gatus notification setup](../gatus/README.md#set-up-apprise-and-ntfy) before enabling senders. The media apps keep their notification settings in their own data stores. Configure each sender in its UI and include its app data in backups.

| Source | Enable first |
| --- | --- |
| Sonarr and Radarr | Manual interaction required and application updated. |
| Prowlarr | Application updated. Gatus already evaluates error-level indexer and download-client health. |
| Tautulli | Plex remote access down and restored, buffer warning, and Plex update available. |
| SABnzbd | Job failed and disk full. |
| qBittorrent and Gluetun | Gatus alerts on sustained WebUI and VPN outages. The completion hook is optional. |

## Sonarr, Radarr, and Prowlarr

In each app, open **Settings → Connect** or **Settings → Notifications**, select **+**, then choose **Apprise**. Fill in the same settings in each app.

| Field | Value |
| --- | --- |
| Name | `Apprise media alerts` |
| Apprise Server URL | `http://apprise.observability.svc.cluster.local:8000` |
| Apprise Configuration Key | `media-alerts` |
| Stateless URLs and Tags | Leave blank |
| Notification Type | Info |
| Include Poster | Optional for Radarr after enabling attachment support below |
| Username and Password | Leave blank when using the cluster's internal Apprise Service |

Enable the triggers listed above. Keep **On Health Issue** and **On Health Restored** off for these connections since Gatus owns those incidents. Use **Test**, confirm a message on ntfy, then save. Successful release grabs and imports can be enabled later if you want that volume. [Sonarr Connect](https://wiki.servarr.com/sonarr/settings#connect) · [Radarr Connect](https://wiki.servarr.com/radarr/settings#connect) · [Prowlarr notifications](https://wiki.servarr.com/prowlarr/settings#notifications)

### Radarr posters

After Flux rolls out Apprise with attachment support, turn on **Include Poster** in the Radarr Apprise connection. Keep the same server URL and `media-alerts` configuration key. Click **Test** and check that ntfy receives the Radarr logo as an attachment. Save the connection and check a movie-specific event to see its poster.

The deployment allows files up to 5 MB from the TMDb poster path and the Radarr test-logo URL. Movie-specific events such as manual interaction required can include a poster when Radarr has one. Application updates have no movie artwork. [Radarr Apprise sender](https://github.com/Radarr/Radarr/blob/develop/src/NzbDrone.Core/Notifications/Apprise/Apprise.cs) · [Apprise attachment settings](https://docs.linuxserver.io/images/docker-apprise-api/#environment-variables-e)

## Tautulli

1. Open **Settings → Notification Agents → Add a new notification agent → Webhook**.
2. Set **Webhook URL** to `http://apprise.observability.svc.cluster.local:8000/notify/media-alerts` and **Webhook Method** to `POST`.
3. On **Triggers**, enable **Plex Remote Access Down**, **Plex Remote Access Back Up**, **Buffer Warning**, and **Plex Update Available**. Keep the internal Plex server down and back-up triggers off there because Gatus already checks the server from the cluster.
4. On **Data**, leave the JSON headers blank and enter the corresponding line below into each trigger's JSON data field. The double braces preserve the JSON object when Tautulli formats the text.

   | Trigger | JSON data |
   | --- | --- |
   | Plex Remote Access Down | `{{"title":"Tautulli · Plex remote access down","body":"Plex failed its external reachability check."}}` |
   | Plex Remote Access Back Up | `{{"title":"Tautulli · Plex remote access restored","body":"Plex passed its external reachability check again."}}` |
   | Buffer Warning | `{{"title":"Tautulli · Plex buffering","body":"A Plex stream crossed the buffer warning threshold. Open Tautulli for details."}}` |
   | Plex Update Available | `{{"title":"Tautulli · Plex update available","body":"An update is available. Check Tautulli for the version and Renovate for container updates."}}` |

5. In Tautulli's notification settings, start with a 120-second remote-access delay, a buffer threshold of 3, and a buffer wait of 900 seconds if you want to limit repeated notices. Keep repeated Plex update notifications disabled.
6. Save. In **Test Notifications**, send test JSON data such as `{"title":"Tautulli test","body":"Stage 4B delivery check"}` and match it in ntfy. [Tautulli webhook guide](https://docs.tautulli.com/notification-agents-guide#webhook)

## SABnzbd

1. Open **Config → Notifications → Apprise** and enable it.
2. Use `apprise://apprise.observability.svc.cluster.local:8000/media-alerts` as the URL. Run **Test Notification** and confirm delivery.
3. Place the URL in the individual **Job failed** and **Disk full** URL fields. Clear the main URL field to disable the fallback for other event types, then save. Leave categories unrestricted initially. [SABnzbd 5.1 notifications](https://sabnzbd.org/wiki/configuration/5.1/notifications#apprise)

## qBittorrent and Gluetun

The `qBittorrent VPN` Gatus check polls Gluetun's HTTP health listener on the internal `qbit-vpn-health` Service once a minute. Three failed probes open an incident, and two passes send recovery. The `qBittorrent` check continues to report WebUI reachability. The VPN health result does not assert that a forwarded port is assigned, that the client uses that port, or that an individual torrent is progressing. [Gluetun health server](https://github.com/qdm12/gluetun-wiki/blob/main/faq/healthcheck.md#health-server)

For optional completion notices, open **Tools → Options → Downloads** and set **Run external program on torrent finished** to:

```text
/media-notifications/notify-complete.sh
```

This sends a generic message on every completion. The command uses no torrent name, path, or other substitutions. Keep it disabled if you already receive the completions you need through the apps. Check with a small authorized test download after saving. [qBittorrent completion hooks](https://github.com/qbittorrent/wiki/blob/master/External-programs-How-to.md)

## Verify after rollout

1. Check that Gatus lists the VPN probe and receives HTTP 200 while Gluetun is healthy. Check that the WebUI remains available.
2. Send one native test from each configured app. For qBittorrent, run the optional hook in the `app` container or exercise a test completion. Check app logs if a sender reports an error.
3. Confirm each expected message arrives on `media-alerts` and in the control-machine ntfy log if configured. For a threshold and recovery test, use the disposable-check procedure in the [Gatus guide](../gatus/README.md#verify-delivery).
