#!/bin/sh
set -eu

exec curl --fail --silent --show-error --output /dev/null \
  --connect-timeout 3 --max-time 10 \
  --header 'Content-Type: application/json' \
  --data '{"title":"qBittorrent download complete","body":"A torrent completed. Open qBittorrent for details."}' \
  http://apprise.observability.svc.cluster.local:8000/notify/media-alerts
