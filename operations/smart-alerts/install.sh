#!/bin/sh
set -eu

usage() {
    printf 'Usage: %s omv|proxmox\n' "$0"
}

fail() {
    printf '%s\n' "$1" >&2
    exit 1
}

if [ "${1:-}" = --help ] && [ "$#" -eq 1 ]; then
    usage
    exit 0
fi
if [ "$#" -ne 1 ]; then
    usage >&2
    exit 2
fi

case "$1" in
    omv)
        hook=50apprise
        hook_dir=/usr/share/openmediavault/notification/sink.d
        config=/etc/openmediavault/apprise.curl
        config_group=openmediavault-notify
        config_mode=0640
        ;;
    proxmox)
        hook=50-apprise-smart
        hook_dir=/etc/smartmontools/run.d
        config=/etc/smartmontools/apprise.curl
        config_group=root
        config_mode=0600
        ;;
    *)
        usage >&2
        exit 2
        ;;
esac

[ "$(id -u)" -eq 0 ] || fail "Run the installer as root on the target host."
command -v curl >/dev/null 2>&1 || fail "Install curl on the target host first."
[ -d "$hook_dir" ] || fail "Notification hook directory is missing at $hook_dir."
case "$1" in
    omv)
        id openmediavault-notify >/dev/null 2>&1 ||
            fail "OMV's openmediavault-notify account is missing."
        ;;
    proxmox)
        [ -x /usr/share/smartmontools/smartd-runner ] ||
            fail "Debian's smartd-runner is missing. Install or repair smartmontools first."
        ;;
esac

source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
[ -f "$source_dir/$hook" ] || fail "Keep install.sh and $hook in the same folder."

if [ -e "$config" ] || [ -L "$config" ]; then
    printf 'Kept existing configuration at %s.\n' "$config"
else
    printf '%s\n' 'url = "https://apprise.knightd.win/notify/disk-alerts"' |
        install -o root -g "$config_group" -m "$config_mode" /dev/stdin "$config"
    printf 'Created %s. Add any Apprise authentication before testing.\n' "$config"
fi

install -o root -g root -m 0755 "$source_dir/$hook" "$hook_dir/$hook"
printf 'Installed %s. Follow README.md to test delivery to ntfy.\n' "$hook_dir/$hook"
