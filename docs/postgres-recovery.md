# Restore Crunchy PostgreSQL

Use [same-cluster recovery](#restore-in-the-same-cluster) when the PostgreSQL
backup repository is reachable. Use [disaster recovery](#rebuild-and-restore-after-a-disaster)
when you have to restore the repositories from Longhorn and rebuild Talos and Flux.

## Pick a recovery point

| What you want | Where to look | What to choose |
|---|---|---|
| Hourly pullback | `repo1` on `crunchy-backup` | Enter the time just before the unwanted change. Choose a backup completed before that time. PostgreSQL replays archived WAL from the backup to the target. |
| Daily restore | `repo1` | Choose the differential or full for that date. The full covers the day the weekly job runs. |
| Weekly restore | `repo1` | Choose a full backup. Full backups and their dependent daily backups age out together under the 14-day policy. |
| Monthly restore | `repo2` on `crunchy-backup-monthly` | Choose one of the available monthly fulls. The policy keeps the latest three successful monthly fulls. |

The hourly option uses PostgreSQL's archived change log, or WAL. The catalog
shows the base backups available for a time restore. Continuous WAL on the
recovery timeline determines which exact times are reachable. On a rebuilt
cluster, the Longhorn snapshot time is an upper bound and WAL archiving can
lag behind it. Daily, weekly, and monthly choices recover the selected backup
to its first consistent point.

### Set up your recovery shell

Open a terminal in the repository and keep that shell open through the restore.
Use Bash on a workstation with GNU `date`.

```bash
mise exec -- bash
set -o pipefail
umask 077
RECOVERY_WORK=$(mktemp -d)
```

Check `kubectl config current-context` and `kubectl get nodes` before running
restore commands. On a rebuild, check after `task bootstrap:talos` creates the
new kubeconfig.

### Choose a date from the captured catalogs

After capturing the catalogs in the appropriate section below, run the selector
with `hourly`, `daily`, `weekly`, or `monthly`. The numbered list comes from
pgBackRest and shows backup completion times in UTC. For `hourly`, the script
asks for a timestamp with a UTC offset, then lists up to ten recent bases that
completed before that time. Choose the newest suitable base on the timeline
you want.

```bash
MODE=weekly
bash scripts/select-postgres-restore-point.sh "$RECOVERY_WORK" "$MODE" \
  > "$RECOVERY_WORK/selection.json" && jq . "$RECOVERY_WORK/selection.json"
```

Review the repository, backup label, and target time before continuing. The
selection file is the input to the restore commands below. If the selector
reports an empty list, choose a different mode or recover a different Longhorn
snapshot and capture its catalog again.

## Restore in the same cluster

1. **Capture the catalogs.** Run this from the recovery shell.

   ```bash
   for repo in 1 2; do
     kubectl -n database exec postgres-repo-host-0 -c pgbackrest -- \
       pgbackrest --stanza=db --repo="$repo" --output=json info \
       > "$RECOVERY_WORK/repo$repo.json" || break
   done
   ```

   Use [Choose a date](#choose-a-date-from-the-captured-catalogs). For an hourly
   target, you can also inspect `pgbackrest --stanza=db --repo=1 info` in the
   repo pod for its WAL range. The WAL segment range does not identify which
   wall-clock times are available.

2. **Stop application writes and protect the current state.** Put database
   clients and scheduled writers into maintenance mode. Preserve a way back,
   such as a verified backup of the current data when it is still readable.
   An in-place restore rewinds the entire `database/postgres` cluster and
   discards changes after the recovery point. For a single table or a trial
   restore, use a [separate recovery cluster](https://access.crunchydata.com/documentation/postgres-operator/latest/tutorials/backups-disaster-recovery/disaster-recovery#clone-a-postgres-cluster).

   Record the current Flux suspension state, suspend the application
   Kustomization for the PostgreSQL cluster, and leave the Crunchy operator
   running. Suspending Flux here prevents it from overwriting the temporary
   restore settings.

   ```bash
   flux -n flux-system get kustomization crunchy-postgres-operator-cluster
   flux -n flux-system suspend kustomization crunchy-postgres-operator-cluster
   kubectl -n database get postgrescluster postgres -o json |
     jq '{spec: {backups: {pgbackrest: {restore: .spec.backups.pgbackrest.restore}}}}' \
       > "$RECOVERY_WORK/original-restore.json"
   ```

3. **Start the restore.** The patch uses the exact selection you reviewed.
   Changing the annotation starts the in-place restore.

   ```bash
   jq -e '{spec: {backups: {pgbackrest: {restore: {
     enabled: true, repoName: .repoName, options: .options
   }}}}}' "$RECOVERY_WORK/selection.json" > "$RECOVERY_WORK/restore-patch.json" &&
     kubectl -n database patch postgrescluster postgres --type=merge \
       --patch-file "$RECOVERY_WORK/restore-patch.json" &&
     kubectl -n database annotate postgrescluster postgres --overwrite \
       "postgres-operator.crunchydata.com/pgbackrest-restore=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
   ```

4. **Verify and resume.** Follow [Verify the restore](#verify-the-restore) below.
   Once it succeeds, restore the original restore settings and clear the trigger.

   ```bash
   kubectl -n database patch postgrescluster postgres --type=merge \
     --patch-file "$RECOVERY_WORK/original-restore.json" &&
     kubectl -n database annotate postgrescluster postgres \
       postgres-operator.crunchydata.com/pgbackrest-restore-
   ```

   If you suspended Flux in step 2, resume that Kustomization.

   ```bash
   flux -n flux-system resume kustomization crunchy-postgres-operator-cluster
   ```

   Bring application writers back after their data and connections pass your
   checks.

## Rebuild and restore after a disaster

Start with the [disaster recovery guide](disaster-recovery.md#rebuild-from-git-and-data-backups) and the [Talos and Flux bootstrap instructions](fresh-server.md#empty-talos-cluster).
Recover your private `config.yaml`, SOPS age key, and Git and secret-store access.
Use the PostgreSQL major version in the backup. The production manifest targets
PostgreSQL 18. Restore pre-upgrade PostgreSQL 16 backups into a PostgreSQL 16
cluster.

### 1. Bootstrap with an empty-database start blocked

Create a temporary recovery branch from `main`. In your private `config.yaml`,
set `bootstrap_github_branch` to that branch. In the [Crunchy Flux template](../bootstrap/templates/kubernetes/apps/database/crunchy-postgres/ks.yaml.j2),
set `spec.suspend: true` on `crunchy-postgres-operator-cluster` and
`crunchy-postgres-userinit-controller`. Leave `crunchy-postgres-operator` and
Longhorn enabled. Set `spec.suspend: true` on the Flux Kustomizations for any
application writers and keep external writers disconnected.

Render with `mise exec -- task configure -y`. Verify the generated
`GitRepository` in `kubernetes/flux/config/cluster.yaml` points to the recovery
branch and both Crunchy Kustomizations are suspended. Commit the reviewed
template and generated changes to the recovery branch and push that branch
before running the bootstrap tasks from the same checkout.

```bash
task bootstrap:talos
kubectl config current-context
kubectl get nodes
task bootstrap:flux
flux -n flux-system get kustomizations
kubectl -n longhorn-system get backuptargets.longhorn.io backup-nfs
```

Wait for Longhorn, the Crunchy operator, and External Secrets to be ready.
Verify the two Crunchy application Kustomizations show as suspended and
`kubectl -n database get postgrescluster` has no `postgres` instance before
attaching the backup repositories.

### 2. Restore the pgBackRest volumes from Longhorn

List finalized backups from `backup-nfs`. The snapshot timestamp tells you when
Longhorn copied the repository. The backup ID identifies that exact copy on
the NAS.

```bash
kubectl -n longhorn-system get backups.longhorn.io -l backup-target=backup-nfs -o json |
  jq -r '
    [.items[] | select(.status.state == "Completed" and
        (.status.backupCreatedAt // "") != "") |
      select(.metadata.labels["backup-volume"] == "crunchy-backup" or
             .metadata.labels["backup-volume"] == "crunchy-backup-monthly")]
    | sort_by(.status.snapshotCreatedAt) | reverse | .[]
    | [.metadata.labels["backup-volume"], .status.snapshotCreatedAt,
       .metadata.name, .status.volumeSize] | @tsv
  '
```

In the Longhorn UI, open **Backup**, open the relevant volume, and restore the
specific backup ID you selected. Restore the Longhorn volumes before creating
their Kubernetes bindings. Use the original volume names
`crunchy-backup` and `crunchy-backup-monthly` so the PV manifests match. Use
**ReadWriteMany** and wait for each restore to finish before mounting it.
Check the restored volume sizes against the PVs. They are currently **65 GiB**
for `repo1` and **20 GiB** for `repo2`. For an older, smaller backup, expand the
restored Longhorn volume before binding the current PV and claim. [Longhorn
restore](https://longhorn.io/docs/1.13.0/snapshots-and-backups/backup-and-restore/restore-from-a-backup/) · [Longhorn expansion](https://longhorn.io/docs/1.13.0/nodes-and-volumes/volumes/expansion/)

Restore both volumes when available. If only one survived, you can inspect and
restore from that repository using the steps below. Longhorn copies can contain
multiple PostgreSQL backup dates. Choose the actual PostgreSQL recovery point
after inspecting the restored catalog.

### 3. Bind and inspect the restored volumes

Set `RECOVERED_REPOS` to the repository numbers you restored. The command creates
only the Kubernetes PV and PVC bindings for those restored Longhorn volumes.
It also starts a read-only catalog-inspection pod for each one.

```bash
RECOVERED_REPOS=(1 2)
BACKUP_IMAGE=registry.developers.crunchydata.com/crunchydata/crunchy-pgbackrest:ubi9-2.59.3-2647
CRUNCHY_DIR=kubernetes/apps/database/crunchy-postgres/cluster
(
  set -e
  for repo in "${RECOVERED_REPOS[@]}"; do
    case "$repo" in
      1) volume=crunchy-backup ;;
      2) volume=crunchy-backup-monthly ;;
      *) exit 2 ;;
    esac

    VOLUME=$volume yq 'select(.kind == "PersistentVolume" and
      .metadata.name == strenv(VOLUME))' "$CRUNCHY_DIR/longhorn-pvc.yaml" |
      kubectl create -f -

    REPO=repo$repo yq -o=json -I=0 '.spec.backups.pgbackrest.repos[] |
      select(.name == strenv(REPO)) | .volume.volumeClaimSpec' "$CRUNCHY_DIR/cluster.yaml" |
      jq --arg claim "postgres-repo$repo" '
        {apiVersion:"v1", kind:"PersistentVolumeClaim",
         metadata:{name:$claim, namespace:"database"}, spec:.}
      ' | kubectl create -f -

    kubectl -n database wait --for=jsonpath='{.status.phase}'=Bound \
      "pvc/postgres-repo$repo" --timeout=5m

    kubectl create -f - <<EOF
apiVersion: v1
kind: Pod
metadata:
  name: postgres-recovery-repo$repo
  namespace: database
spec:
  restartPolicy: Never
  automountServiceAccountToken: false
  securityContext:
    runAsUser: 26
    runAsGroup: 26
    fsGroup: 26
  containers:
    - name: pgbackrest
      image: $BACKUP_IMAGE
      command: ["sleep", "infinity"]
      volumeMounts:
        - name: repository
          mountPath: /repo
          readOnly: true
  volumes:
    - name: repository
      persistentVolumeClaim:
        claimName: postgres-repo$repo
        readOnly: true
EOF

    kubectl -n database wait --for=condition=Ready \
      "pod/postgres-recovery-repo$repo" --timeout=5m
    kubectl -n database exec "postgres-recovery-repo$repo" -- \
      pgbackrest --config=/dev/null --stanza=db --repo="$repo" \
        "--repo${repo}-path=/repo" --output=json info \
      > "$RECOVERY_WORK/repo$repo.json"
  done
)
```

Use the pgBackRest image compatible with the backup. The example is the image
used by this repository host when the runbook was written. If a bind or mount
fails, inspect the PV and PVC before continuing. Keep any restored volumes and
claims that are already bound.

Use [Choose a date](#choose-a-date-from-the-captured-catalogs) with the captured
catalogs. If the desired set is absent, inspect a different Longhorn copy.
Keep the first recovered repository available until you have verified a
replacement. Use distinct temporary volume and claim names to inspect another
copy alongside it.

### 4. Create PostgreSQL from the selected backup

Render the suspended Crunchy Kustomization locally using its live Flux
substitutions. The first `PostgresCluster` object must include the selected
`spec.dataSource.postgresCluster`. Leaving `clusterName` unset makes Crunchy
use the restored repository on this new `postgres` cluster.

```bash
CRUNCHY_DIR=kubernetes/apps/database/crunchy-postgres/cluster
flux -n flux-system build kustomization crunchy-postgres-operator-cluster \
  --path "$CRUNCHY_DIR" > "$RECOVERY_WORK/crunchy-rendered.yaml"

yq 'select(.kind == "ExternalSecret" and .metadata.name == "crunchy-pgo-secret")' \
  "$RECOVERY_WORK/crunchy-rendered.yaml" | kubectl apply -f -
kubectl -n database wait --for=condition=Ready externalsecret/crunchy-pgo-secret \
  --timeout=5m

RESTORE_SOURCE=$(jq -ec '{postgresCluster: {repoName, options}}' \
  "$RECOVERY_WORK/selection.json") &&
  RESTORE_SOURCE="$RESTORE_SOURCE" yq '
    select(.kind == "PostgresCluster" and .metadata.name == "postgres") |
    .spec.dataSource = env(RESTORE_SOURCE)
  ' "$RECOVERY_WORK/crunchy-rendered.yaml" > "$RECOVERY_WORK/postgres-restore.yaml"
```

If you recovered only one repository, edit the temporary `postgres-restore.yaml`
before applying it. Keep the recovered entry under `spec.backups.pgbackrest.repos`,
remove the missing repo's settings from `global`, and use the recovered repo name
in `manual.repoName`. Keep the original repo number so its retention and
configuration match the catalog.

Confirm the temporary manifest's namespace, repository volume names, and
`dataSource`. Delete the temporary inspection **pods** and keep the bound
repository claims. Then create the `PostgresCluster`.

```bash
for repo in "${RECOVERED_REPOS[@]}"; do
  kubectl -n database delete "pod/postgres-recovery-repo$repo" --ignore-not-found
done
kubectl create -f "$RECOVERY_WORK/postgres-restore.yaml"
```

Follow [Verify the restore](#verify-the-restore). After verification, remove the
temporary data source from the running object so it does not serve as a future
bootstrap instruction.

```bash
kubectl -n database patch postgrescluster postgres --type=merge \
  -p '{"spec":{"dataSource":null}}'
```

Before returning to `main`, have storage ready for both repositories it declares.
If one repository was lost, prepare a replacement for that repo separately
after the restore. Reconcile original application credentials with the restored
database roles, then verify application logins.

Return Flux to `main` when the cluster is ready for application reconciliation.
Pause the root Kustomization while the source switches branches.

```bash
flux -n flux-system suspend kustomization cluster
kubectl -n flux-system patch gitrepository home-kubernetes --type=merge \
  -p '{"spec":{"ref":{"branch":"main"}}}'
flux -n flux-system reconcile source git home-kubernetes
kubectl -n flux-system get gitrepository home-kubernetes \
  -o jsonpath='{.status.artifact.revision}{"\n"}'
```

After the revision starts with `main@`, resume the root and reconcile.

```bash
flux -n flux-system resume kustomization cluster
task kubernetes:reconcile
```

Restore the private `bootstrap_github_branch` setting for the next bootstrap.
Confirm Crunchy, Longhorn, and the application Kustomizations are healthy
before reconnecting external writers.

## Verify the restore

Watch Jobs for the `postgres` cluster and identify the restore Job created for
this run. Use its logs to confirm pgBackRest selected the intended repo and
backup set, and that PostgreSQL reached the recovery target. Wait for that Job
to complete and for the primary to become ready.

```bash
kubectl -n database get jobs -l postgres-operator.crunchydata.com/cluster=postgres -w
# After the restore Job appears, press Ctrl+C and set its name.
RESTORE_JOB=copy-the-new-restore-job-name
kubectl -n database logs -f "job/$RESTORE_JOB"
kubectl -n database wait --for=condition=Complete "job/$RESTORE_JOB" --timeout=30m
kubectl -n database get postgrescluster postgres
kubectl -n database get pods -l postgres-operator.crunchydata.com/cluster=postgres
```

Confirm `pg_is_in_recovery()` returns `f` on the primary.

```bash
PRIMARY=$(kubectl -n database get pods \
  -l 'postgres-operator.crunchydata.com/cluster=postgres,postgres-operator.crunchydata.com/role=master' \
  -o jsonpath='{.items[0].metadata.name}')
test -n "$PRIMARY" && kubectl -n database exec "$PRIMARY" -c database -- \
  psql -X -w -U postgres -d postgres -At -c 'SELECT pg_is_in_recovery();'
```

Run a read-only application check that distinguishes the chosen point from
later data, such as checking for the row you were recovering. Confirm pgBackRest
archiving and backup schedules are healthy before reopening writes. If the Job
reports missing WAL or an unreached target, leave writers stopped and choose a
recoverable point from a complete repository backup.

References:

- [Crunchy restore properties and in-place recovery](https://access.crunchydata.com/documentation/postgres-operator/latest/tutorials/backups-disaster-recovery/disaster-recovery)
- [pgBackRest restore options](https://pgbackrest.org/command.html#command-restore)
- [Longhorn restore from a backup](https://longhorn.io/docs/1.13.0/snapshots-and-backups/backup-and-restore/restore-from-a-backup/)
