# Disaster recovery

Recover the smallest failed component first. Record the outage time, last known good state, target recovery time, and the Git revision and backups used. Isolate recovered copies from the live network and stop affected writers before exposing restored state to them.

| Incident | Recovery path |
| --- | --- |
| Control machine lost | [Replace the control machine](migration.md#replace-the-control-machine). Use the running cluster's credentials and existing state. |
| One Talos worker lost | [Replace the worker](migration.md#replace-a-talos-worker). Recover or rebuild its local storage separately if required. |
| Proxmox host or Talos VM lost | [Recover the host or VM](#recover-a-proxmox-host-or-talos-vm). Use etcd recovery if the control plane's state was lost. |
| Kubernetes API or etcd state lost | [Restore the control plane from etcd](#restore-a-lost-control-plane-from-etcd). Check persistent storage separately. |
| Longhorn volume or PostgreSQL data lost | [Recover storage or PostgreSQL](#recover-a-longhorn-volume-or-a-database). |
| Whole cluster lost or no usable etcd snapshot | [Rebuild from Git and data backups](#rebuild-from-git-and-data-backups). |
| OMV or the backup NAS lost | [Recover the NAS](#recover-the-nas). Retrieve a protected second copy if the original target is unavailable. |

## Prepare before an incident

Keep recoverable copies on storage reachable when the primary Proxmox node, Talos cluster, or OMV server is down. Record the actual backup locations, access details, schedule and last verified restore in the private recovery inventory.

| Data | What to keep |
| --- | --- |
| Cluster identity | Git revision, private `config.yaml`, original `age.key`, encrypted `talsecret.sops.yaml`, protected Talos and Kubernetes client credentials, and the node, DNS, storage, image and firmware inventory. |
| Access | Git and Flux deploy key or reissue procedure, secret-store and DNS access, Proxmox and OMV administration access, and the credentials needed to reach and decrypt backups. |
| Kubernetes state | A recent Talos etcd snapshot. Treat it as sensitive because it contains Kubernetes Secrets. An etcd snapshot captures API state. Persistent files and databases require their own backups. |
| Persistent data | Longhorn backups on `backup-nfs` and an independent copy as appropriate, PostgreSQL pgBackRest repositories and archived WAL, VM backups, and application-specific backup sets. Record which local or passed-through disks and NFS shares require their own backup. |
| Notification state | Apprise saved configs and publishers, ntfy users and topic permissions, the OMV and Proxmox hook curl configs and webhook settings, and Healthchecks data and heartbeat IDs when configured. Keep protected backups of these. The control PC's short JSONL history is optional diagnostic data. |

### Capture an etcd snapshot

Run this against the healthy `talos0` from the repository. Set `backup_dir` to a directory on your mounted encrypted, off-cluster backup storage and confirm the destination before running.

```sh
umask 077
backup_dir=/path/to/mounted/encrypted/backup
stamp=$(date -u +%Y%m%dT%H%M%SZ)
snapshot="$backup_dir/etcd-$stamp.snapshot"
test -d "$backup_dir" && \
  mise exec -- talosctl --endpoints 192.168.86.26 --nodes 192.168.86.26 etcd snapshot "$snapshot" && \
  sha256sum "$snapshot" > "$snapshot.sha256"
```

Record the Talos and Kubernetes versions and the Git revision with the snapshot. Verify the checksum from the recovery machine before relying on it. A test restore in an isolated environment verifies that the backup, credentials, and recovery steps work together. [Talos disaster recovery](https://docs.siderolabs.com/talos/v1.13/build-and-extend-talos/cluster-operations-and-maintenance/disaster-recovery)

## Recover a Proxmox host or Talos VM

1. Restore a reachable Proxmox host first, with the bridges, VLANs and storage defined. Verify backup archives, VM disks and any additional host disks or physical storage the VM uses. [Proxmox backup and restore](https://github.com/proxmox/pve-docs/blob/master/vzdump.adoc)
2. Restore the Talos VM from its verified backup to the selected storage, initially offline or on an isolated network. Review the VM config, boot disk, MAC, IP, EFI/TPM state and passthrough mappings. Keep the original VM powered off before bringing a replacement with the same identity online.
3. Bring up `talos0` and check the API. If its etcd data is lost or unusable, use the snapshot procedure below. Restore or rejoin each worker and check Longhorn PVCs before reopening applications. Verify Proxmox webhook and SMART delivery. [VM migration checklist](migration.md#move-a-talos-vm-to-another-proxmox-host)

## Restore a lost control plane from etcd

This restores the Kubernetes API to the snapshot's point in time. Use the original cluster identity and compatible Talos and Kubernetes versions. Avoid backdating the control plane without first deciding how to protect state that changed after the snapshot.

1. Confirm the correct control plane and snapshot, preserve any readable current data, and stop the old control plane if replacing it. Prepare the replacement for the original address or explicitly update endpoint, DNS and TLS configuration. Restore the private bootstrap files from the recovery inventory and regenerate the machine configuration with `mise exec -- task talos:generate-config`.
2. Boot the replacement Talos control plane and apply **only** its reviewed machine configuration in maintenance mode. If recovering the existing control plane, use the version-specific Talos disaster recovery instructions to remove the failed etcd data. That procedure can wipe `EPHEMERAL`; inventory and back up Longhorn replicas and other required files on `/var` before any wipe. [Talos disaster recovery](https://docs.siderolabs.com/talos/v1.13/build-and-extend-talos/cluster-operations-and-maintenance/disaster-recovery)
3. Verify the snapshot checksum and that etcd is ready for bootstrap in state `Preparing`. Recover once on the intended control plane. On the example below the original address is still in use. For a custom address, check Talos endpoints and node identity before proceeding.

   ```sh
   mise exec -- talosctl --endpoints 192.168.86.26 --nodes 192.168.86.26 service etcd
   mise exec -- talosctl --endpoints 192.168.86.26 --nodes 192.168.86.26 \
     bootstrap --recover-from=/path/to/verified/etcd.snapshot
   ```

   Use this recovery bootstrap in place of `task bootstrap:talos`, which starts etcd for an ordinary fresh install. Keep the snapshot until application recovery is verified.
4. Verify Talos and Kubernetes API health. Rejoin or verify the workers and confirm that the restored objects and the real backing volumes match. Inspect Flux and its Git source before allowing reconciliation and application writes. Reapply reviewed Git changes as needed after the snapshot time. Restore missing volumes and app data through the procedures below.

## Recover a Longhorn volume or a database

1. Pause application writers and the affected Flux application Kustomization as appropriate. Record which resources you suspended. Identify the original PVC and PV, storage class, volume handle, size, access mode and snapshot or backup time. Preserve the current volume where possible.
2. Verify `backup-nfs` is available and select a **Completed** backup for the volume. Confirm its actual creation and snapshot time in Longhorn. Restore it as a separate volume for inspection when the original volume still exists. [Longhorn restore from backup](https://longhorn.io/docs/1.13.0/snapshots-and-backups/backup-and-restore/restore-from-a-backup/)
3. Check the restored volume against its intended PV/PVC binding and verify the filesystem and app data before switching the application. Preserve the original binding through validation. Use the app's restore process when its data requires consistency across volumes.
4. For Crunchy PostgreSQL use [PostgreSQL recovery](postgres-recovery.md) to choose a pgBackRest backup and WAL recovery point. The Longhorn snapshot of the repository and the selected PostgreSQL recovery time are different checkpoints. Verify application reads and writes before resuming reconciliation and scheduled writers.

## Rebuild from Git and data backups

1. Restore NAS or backup-store access, the original private repository inputs and the keys needed for cluster and app secrets. Choose a reviewed Git revision with compatible Talos and app versions.
2. Use a temporary recovery branch from the chosen revision. Suspend the affected application Kustomizations on that branch to keep writers and empty database initialization paused. Render and push the reviewed recovery branch before bootstrap. Follow the [fresh Talos build](fresh-server.md#empty-talos-cluster) for empty nodes.
3. Bring up prerequisites and confirm their ordering. Start networking and DNS, Flux and SOPS, External Secrets and its vault access, Longhorn and its backup target, then app operators. Reconnect existing storage or restore the desired volumes. For Crunchy, [restore its repositories and database](postgres-recovery.md#rebuild-and-restore-after-a-disaster) before creating dependent apps.
4. Restore alerting state from protected backups where available. Reapply alerting configuration, restore or reissue ntfy credentials and the Healthchecks Management API key. Restore the named `healthchecks` volume before starting the app, then let the provisioner regenerate the heartbeat Secret if needed. Validate alerts before assuming monitoring is restored. [Notification subscriptions](notifications.md) · [Healthchecks pilot](../operations/healthchecks/README.md)

## Recover the NAS

1. Identify which OS and data disks survived. Recover data from a verified copy if the original pools were lost. Keep any remaining working copy read-only during initial inspection.
2. Restore the OMV system or reinstall a compatible release. Use the saved configuration as a private reference for importing existing filesystems, shares, ACLs and NFS exports. Mount existing data rather than creating a filesystem on its disks. [OMV replacement checklist](migration.md#replace-proxmox-or-omv-hardware)
3. Verify remote access from the control machine and the Talos nodes, and confirm that Longhorn can list historical backup IDs. Verify representative files, permissions and application access before enabling writes. Reinstall the OMV notification hook and test hostname-labeled alerts.

## Verify before cutover

For clusters using Cilium Gateway API, verify the Gateways, route status, and public and split DNS before redirecting clients. [Gateway API checks](gateway-api.md#verify-the-cutover)

- Verify node and API health, the expected Git source and revision, Flux readiness and previously suspended resources.
- Check Longhorn volume health, PVC bindings, free space, backup target and at least one newly completed backup after recovery.
- Test a read and an approved write for restored applications. Validate application version, database contents and recoverable time, DNS, TLS and login.
- Verify Apprise → ntfy and local subscriber logging. Check recovery notifications and independently validate the Stage 5 delivery route if it is configured.
- Resume traffic, writers and scheduled jobs in dependency order. Keep the source backups and incident record until recovery is accepted.
