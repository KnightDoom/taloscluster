# Routine maintenance

Run cluster commands in the control-machine checkout through `mise exec --`. Check the intended context before acting. Record the changes, backup IDs, and verification results in the maintenance notes.

## Daily and after changes

| Area | What to check |
| --- | --- |
| Kubernetes and Talos | All three nodes Ready, no persistent restarts or Pending pods, no unexpected DiskPressure, and a current `/var` capacity sample for each node. The single control plane is `talos0`. |
| Flux | Sources, Kustomizations, and HelmReleases Ready at the expected revision. Inspect failed reconciliations and unexpected suspensions before retrying. |
| Longhorn | PVC capacity, disk free space, scheduling, degraded or faulted volumes, and backup-target health. Look for an actual **Completed** backup for each critical volume or group. A Ready target and a configured job alone do not show that a backup succeeded. |
| Proxmox and OMV | SMART errors and temperatures, pools and filesystems, failed backup jobs, pending reboot notices, and the ability to reach the NAS exports. Check hostnames in alerts. |
| DNS and certificates | Resolve internal services from the LAN and public names from outside it. Check certificate readiness and expiry, DNS credentials, and Cloudflare tunnel health where applicable. |
| Notifications | Apprise and ntfy ready, subscriptions authorized, and recent source alerts visible in the correct topic. Use the local JSONL copy to compare timestamps. Review missing heartbeats in Healthchecks for configured jobs. |

```sh
mise exec -- kubectl config current-context
mise exec -- kubectl get nodes -o wide
mise exec -- kubectl get pods -A
mise exec -- kubectl get events -A --field-selector type=Warning --sort-by=.lastTimestamp
mise exec -- flux get sources git -A
mise exec -- flux get kustomizations -A
mise exec -- flux get helmreleases -A
mise exec -- kubectl -n longhorn-system get volumes.longhorn.io
mise exec -- kubectl -n longhorn-system get backuptargets.longhorn.io
mise exec -- kubectl get clustersecretstores
mise exec -- kubectl get certificates -A
```

Check `node:talos_var_free_ratio` in Prometheus and the node's Kubernetes `DiskPressure` condition separately. The ConfigMap-backed Longhorn and Talos alert thresholds are maintained in Git. Check the source and generated maps when tuning them. [Disk alert settings](../operations/healthchecks/README.md#talos-disk-alerts) · [Longhorn thresholds](../kubernetes/apps/observability/kube-prometheus-stack/app/longhorn-alert-thresholds.yaml)

Review the [Gateway API checks](gateway-api.md#verify-the-cutover) after changes to routing, certificates, or DNS.

## Weekly and before maintenance

- Check the most recent successful recurring jobs, backup size, retention, and recoverability on `backup-nfs`. Include pgBackRest's catalog and WAL archive coverage when PostgreSQL needs point-in-time recovery. Review the Longhorn backup, trim, and snapshot cleanup schedules against storage capacity and other maintenance windows. [PostgreSQL recovery](postgres-recovery.md)
- Capture an etcd snapshot before changes to the control plane. Keep a protected off-cluster copy and test access to the age identity, app data backups, and the NAS from the recovery machine. [Recovery inventory and snapshot procedure](disaster-recovery.md#prepare-before-an-incident)
- Check Proxmox VM backup coverage, including the Talos node disks and any EFI or TPM state needed on restore. Track physical or passed-through disks separately. Verify the OMV system backup and a separate copy of irreplaceable NAS data.
- Check the Healthchecks checks for `bitwarden-backup` and `fstrim-var` once enrolled. Confirm their success timestamps follow the declared schedules. [Healthchecks pilot](../operations/healthchecks/README.md)
- Send an agreed test notification through Apprise when changing a sender, publisher token, subscriber ACL or fallback endpoint. Verify the intended ntfy topic and control-machine log. Test an independent route from outside the cluster failure domain after configuring it. [Notification verification](notifications.md)

## Periodically

- Review Renovate updates and patch the control machine, guests and hosts on their supported release tracks. Follow [Upgrades](upgrades.md) and plan a maintenance window for the single control-plane reboot.
- Check long-lived credentials before expiry. Track owners for Git deploy keys, SOPS age identities, Bitwarden, Cloudflare, Apprise publishers and ntfy subscribers. Rotate with a verified replacement path before removing the old credential.
- Practice a restore to isolated targets. Record the newest restorable point for each important application, time to recover, dependencies that failed, and any missing secrets. [Disaster recovery validation](disaster-recovery.md#verify-before-cutover)
- Check that the control-machine subscriber remains enabled and connected. Its local files retain 200 notifications per topic. Back them up separately if you need a longer audit window. [Control-machine history](notifications.md#run-the-local-history-subscriber)

## When checks fail

Start with the exact node, namespace, volume, or topic. Compare Kubernetes events, Flux conditions, storage health, and the notification timestamp. Diagnose a reconciler error before forcing another sync. A missed Healthchecks run, missing alert metrics, and a whole-cluster outage need separate checks. Use [Disaster recovery](disaster-recovery.md) for state loss and [Migration](migration.md) for planned replacements.
