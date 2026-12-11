#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 2 ]]; then
    printf 'Usage: bash %s CATALOG_DIRECTORY hourly|daily|weekly|monthly\n' "$0" >&2
    exit 2
fi

mode=$2
case "$mode" in
    hourly|daily|weekly) repo=repo1 ;;
    monthly) repo=repo2 ;;
    *)
        printf 'Choose hourly, daily, weekly, or monthly.\n' >&2
        exit 2
        ;;
esac

catalog=$1/$repo.json
if [[ ! -s "$catalog" ]]; then
    printf 'Capture the pgBackRest catalog for %s first (%s).\n' "$repo" "$catalog" >&2
    exit 1
fi

target_epoch=0
target=
if [[ "$mode" == hourly ]]; then
    read -r -p 'Recovery time with UTC offset (YYYY-MM-DD HH:MM:SS -05:00): ' input
    if [[ ! "$input" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}\ [0-9]{2}:[0-9]{2}:[0-9]{2}\ [+-][0-9]{2}:[0-9]{2}$ ]] ||
        ! target_epoch=$(date --date="$input" +%s) ||
        (( target_epoch > $(date +%s) )); then
        printf 'Enter a valid past timestamp with an explicit UTC offset.\n' >&2
        exit 2
    fi
    target=$(date -u --date="@$target_epoch" '+%Y-%m-%d %H:%M:%S+00')
fi

choices=$(jq -r --arg mode "$mode" --argjson target "$target_epoch" '
    [ .[] | select(.name == "db") | .backup[]?
      | select(.error == false and (.timestamp.stop | type == "number"))
      | select(if $mode == "hourly" then .timestamp.stop < $target
               elif $mode == "daily" then .type == "diff" or .type == "full"
               else .type == "full" end) ]
    | sort_by(.timestamp.stop) | reverse
    | if $mode == "hourly" then .[:10] else . end
    | .[]
    | [.label, .type, (.timestamp.stop | todateiso8601)] | @tsv
' "$catalog")
if [[ -z "$choices" ]]; then
    printf 'The %s catalog has no completed backup for this choice.\n' "$repo" >&2
    exit 1
fi

mapfile -t entries <<< "$choices"
if [[ "$mode" == hourly ]]; then
    printf 'Choose from the newest base backups before %s. Recovery requires continuous archived WAL to that time.\n' "$target" >&2
else
    printf 'Choose a completed %s backup. Listed times are UTC.\n' "$repo" >&2
fi

PS3='Backup number: '
select choice in "${entries[@]}"; do
    if [[ -z "$choice" ]]; then
        printf 'Choose a number from the list.\n' >&2
        continue
    fi
    IFS=$'\t' read -r backup type stopped_at <<< "$choice"
    if [[ ! "$backup" =~ ^[0-9]{8}-[0-9]{6}F(_[0-9]{8}-[0-9]{6}[DI])?$ ]]; then
        printf 'Unexpected pgBackRest backup label.\n' >&2
        exit 1
    fi
    jq -nc --arg repo "$repo" --arg backup "$backup" --arg type "$type" \
        --arg stoppedAt "$stopped_at" --arg target "$target" '
        {
          repoName: $repo,
          backup: $backup,
          backupType: $type,
          backupStoppedAt: $stoppedAt,
          targetTime: (if $target == "" then null else $target end),
          options: (["--set=" + $backup] +
                    (if $target == "" then ["--type=immediate"]
                     else ["--type=time", ("--target=\"" + $target + "\"")] end))
        }
    '
    exit 0
done

printf 'No backup selected.\n' >&2
exit 1
