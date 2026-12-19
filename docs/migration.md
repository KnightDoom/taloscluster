# Migrations

Make one change at a time. Record source and destination identities, a tested recovery point, and how to return traffic to the source. Keep the source disks or backups available until the destination passes verification.

## Replace the control machine

1. Prepare the destination using [Control machine for an existing cluster](fresh-server.md#control-machine-for-an-existing-cluster). Restore private inputs and CLI credentials with mode `0600`. Verify the destination can reach the same Talos API, Kubernetes API, Git repository and DNS.
2. Preserve the three `.ntfy-notifications/*.jsonl` files if you want to carry forward notification history. Stop the old logger with `systemctl --user stop talos-ntfy-log.service` for the final copy. Transfer the logs through a trusted channel and copy them into the destination's private, Git-ignored directory.
3. Recreate the user service with the destination checkout path. Re-encrypt the token on the destination or reuse the encrypted credential with its corresponding age identity. If issuing a new reader token, verify the new subscription before revoking the old one. [Set up the subscriber](notifications.md#run-the-local-history-subscriber)
4. Confirm the new service is enabled, subscribes to all three topics, and records a test once. Check Git and cluster access again before retiring the old machine. Keep protected copies of recovery files outside both computers.

## Move a Talos VM to another Proxmox host

1. Record the VM ID, MAC and IP, network bridge and VLAN, firmware, disk order and layout, and any PCI passthrough. Ensure the destination has the required storage, CPU compatibility, and hardware. Verify which disks the backup includes. For `talos0`, schedule API downtime and capture an etcd snapshot separately. [Talos on Proxmox](https://docs.siderolabs.com/talos/v1.13/platform-specific-installations/virtualized-platforms/proxmox) · [Proxmox VM backup and restore](https://github.com/proxmox/pve-docs/blob/master/vzdump.adoc)
2. Check pod placement, disruption budgets, and Longhorn replica health. Move one worker at a time. If moving its storage offline, follow the storage-drain checks below first. Use Proxmox migration only where the destination can support the VM's storage and special devices. For a cold move, stop the source, migrate or restore to the destination, and check its VM hardware settings before starting.
3. Keep only one VM with the original node identity online. Verify the destination boots, keeps the expected addresses, and reaches Kubernetes. Check Longhorn replica health and any GPU-hosted workloads. Compare all node versions and Flux health with the pre-move state.
4. If the destination fails before you accept new writes, stop it and return to the source. If it has already accepted writes, establish a recovery point for those writes before using the old copy. For control-plane state loss, follow [etcd recovery](disaster-recovery.md#restore-a-lost-control-plane-from-etcd).

## Replace a Talos worker

1. Prefer joining a new worker with its own name and address before retiring the old one. Update the private node inventory and required GPU labels, then have the operator render and review the change. Generate node configuration using the existing Talos secrets. Verify the target is the new worker in maintenance mode before applying only its configuration. [Scale up Talos](https://docs.siderolabs.com/talos/v1.13/deploy-and-manage-workloads/scaling-up)
2. Wait for the new worker to become Ready. Check storage mounts, labels, network connectivity, and GPU resources before moving workloads. Confirm enough capacity for Longhorn replicas and pods before proceeding.
3. Cordon the old worker and drain workloads, honoring disruption budgets. Check which pods use local data or `emptyDir` before proceeding. For Longhorn, disable scheduling on the old node and move or evict its replicas using the Longhorn UI. Wait until the affected volumes are healthy on remaining nodes. A single-replica volume needs particular care and a verified backup. [Longhorn node maintenance](https://longhorn.io/docs/1.13.0/maintenance/maintenance/)
4. Verify that no required local data, pods or replicas remain on the old worker. Retire it following [Talos scale-down](https://docs.siderolabs.com/talos/v1.13/deploy-and-manage-workloads/scaling-down). Update the inventory, review the rendered state in Git, and confirm backup jobs still cover the moved volumes.

## Replace Proxmox or OMV hardware

- **Proxmox.** Save the version and package state, backup destinations, bridges, VLANs, firewall, storage layout, and VM config. Install a compatible version on the target system. Recreate networking and storage before importing or restoring VMs. Verify passthrough, firmware and storage mappings on each VM before boot. Restore the notification webhook, matcher, and any host hook secrets from protected copies. Follow the VM sequence above. [Proxmox administration guide](https://github.com/proxmox/pve-docs/blob/master/pve-admin-guide.adoc)
- **OMV.** Back up the OS and data separately. Keep `/etc/openmediavault/config.xml` as a private reference, together with filesystem identifiers, RAID or pool metadata, share permissions, exports, users, and application credentials. On a fresh installation, mount or import the existing filesystems without creating new ones on the data disks. Recreate the shares and test access from both the control machine and the Talos clients. Reinstall the notification hook and confirm the new hostname appears. [OMV configuration backup FAQ](https://docs.openmediavault.org/en/7.x/faq.html#can-i-backup-or-restore-an-existing-openmediavault-configuration) · [OMV filesystems](https://docs.openmediavault.org/en/7.x/administration/storage/filesystems.html)
- **After a NAS move.** If the server address or export path changed, update its references in the private config and relevant templates. Verify Longhorn can list historical backups at the intended target and that Plex or other NFS clients mount the correct data before sending writes to the new server. [Host notification setup](../operations/smart-alerts/README.md)

## Move a persistent application

1. Inventory its Helm values, credentials, database, PVCs, storage class, any static PVs, host or NFS mounts, and DNS. Copy application-native backups along with storage backups. Choose a compatible app and database version on the destination.
2. Quiesce writes at the agreed cutover point, record the backup ID and time, and restore into distinct claims or the isolated destination. Use an app-specific restore when consistency requires it. [Longhorn restore](disaster-recovery.md#recover-a-longhorn-volume-or-a-database) · [PostgreSQL recovery](postgres-recovery.md)
3. Check reads and application data before switching Gateway routes or DNS. Follow with an expected write, authentication, backup completion, and notification verification. Keep the previous writer disabled during verification.
4. Restore traffic to the old instance only when any destination writes have been preserved or deliberately reconciled. Update Git and the backup schedule for the new location.
