#!/bin/sh
set -u

usage() {
    printf 'Usage: %s omv|proxmox\n' "$0"
}

fail() {
    printf '%s\n' "$1" >&2
    exit 1
}

install_hook() {
    set -e

    if [ "${1:-}" = --help ] && [ "$#" -eq 1 ]; then
        usage
        return 0
    fi
    if [ "$#" -ne 1 ]; then
        usage >&2
        return 2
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
            return 2
            ;;
    esac

    [ "$(id -u)" -eq 0 ] || fail "Run this script as root on the target host."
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

    if [ -e "$config" ] || [ -L "$config" ]; then
        printf 'Kept existing configuration at %s.\n' "$config"
    else
        case "${SECRET_DOMAIN:-}" in
            ''|*[!a-zA-Z0-9.-]*) fail "Set SECRET_DOMAIN to your cluster domain for a new configuration." ;;
        esac
        printf 'url = "https://apprise.%s/notify/disk-alerts"\n' "$SECRET_DOMAIN" |
            install -o root -g "$config_group" -m "$config_mode" /dev/stdin "$config"
        printf 'Created %s. Add any Apprise authentication before testing.\n' "$config"
    fi

    install -o root -g root -m 0755 -- "$0" "$hook_dir/$hook"
    printf 'Installed %s. Follow the setup guide to test delivery to ntfy.\n' "$hook_dir/$hook"
}

send_proxmox_notification() {
    status=$(curl --config "$1" --proto '=https' \
        --silent --show-error --fail --connect-timeout 5 --max-time 20 \
        --output /dev/null --write-out '%{http_code}' \
        --data-urlencode "title=$subject" --data-urlencode "body=$message" \
        --data-urlencode "type=$type") || return "$?"

    case "$status" in
        2[0-9][0-9]) return 0 ;;
        *) printf 'Apprise rejected the SMART notification (HTTP %s)\n' "$status" >&2; return 1 ;;
    esac
}

notify_proxmox() {
    set -e

    subject=${SMARTD_SUBJECT:?smartd did not provide an alert subject}
    message=${SMARTD_FULLMESSAGE:?smartd did not provide an alert body}
    case "${SMARTD_FAILTYPE:-}" in
        Health|FailedHealthCheck|SelfTest|FailedSelfTest) type=failure ;;
        *) type=warning ;;
    esac

    backup_config=/etc/smartmontools/apprise-backup.curl
    if send_proxmox_notification /etc/smartmontools/apprise.curl; then
        return 0
    else
        primary_status=$?
    fi

    if [ ! -e "$backup_config" ]; then
        return "$primary_status"
    fi

    printf 'Primary Apprise request failed (exit %s). Trying backup.\n' "$primary_status" >&2
    send_proxmox_notification "$backup_config"
}

send_omv_notification() {
    response=$(curl -q --config "$1" --proto '=https' --silent \
        --connect-timeout 3 --max-time 10 --output /dev/null --write-out '%{http_code}' \
        --data-urlencode "title=$title" --data-urlencode "$body" \
        --data-urlencode 'type=warning' 2>/dev/null)
    curl_status=$?
    if [ "$curl_status" -ne 0 ]; then
        logger -t omv-apprise -- "$2 Apprise request failed (curl exit $curl_status)"
        return 1
    fi

    case "$response" in
        2[0-9][0-9]) return 0 ;;
    esac
    logger -t omv-apprise -- "$2 Apprise request failed (HTTP $response)"
    return 1
}

notify_omv() {
    subject=${OMV_NOTIFICATION_SUBJECT:-OMV notification}
    message_file=${OMV_NOTIFICATION_MESSAGE_FILE:-${1:-}}
    primary_config=/etc/openmediavault/apprise.curl
    backup_config=/etc/openmediavault/apprise-backup.curl

    if [ ! -r "$message_file" ]; then
        logger -t omv-apprise -- "OMV notification message file is unavailable"
        return 0
    fi

    hostname=$(uname -n 2>/dev/null) || hostname=
    short_hostname=${hostname%%.*}
    title="[${short_hostname:-unknown-host}] $subject"

    body="body@$message_file"
    if [ ! -s "$message_file" ]; then
        body="body=$subject"
    fi

    if ! send_omv_notification "$primary_config" Primary && [ -e "$backup_config" ]; then
        send_omv_notification "$backup_config" Backup
    fi

    # A push delivery error must leave OMV's normal mail delivery independent.
    return 0
}

# The installed filename selects the host's notification callback.
case "${0##*/}" in
    50apprise) notify_omv "$@" ;;
    50-apprise-smart) notify_proxmox ;;
    *) install_hook "$@" ;;
esac
