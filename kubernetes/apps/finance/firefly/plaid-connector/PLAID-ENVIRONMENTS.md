# Switching Plaid between Sandbox and Production

`PLAID_ENV` selects one Plaid environment for the dashboard, webhook receiver,
and worker. Use `sandbox` for test institutions and data, or `production` for
real banks and transactions. Each environment has its own API secret and Items.
Link the banks again in the target environment to obtain its access tokens.
[Plaid API environments](https://plaid.com/docs/api/) · [Plaid API keys](https://plaid.com/docs/quickstart/)

## Bootstrap the connector secrets

On a trusted workstation with Docker, run the connector’s interactive initializer
and choose an admin password of at least 12 characters. It writes a Fernet key
and a password hash into a private directory.

```sh
secret_dir=$(mktemp -d "$HOME/plaid-firefly-secrets.XXXXXX")
docker run --rm -it --user "$(id -u):$(id -g)" \
  --mount "type=bind,source=$secret_dir,target=/secrets" \
  --entrypoint python \
  ghcr.io/knightdoom/plaid-fireflydataimporter-connector:sha-e2d454a@sha256:fc2ebddd73c1d1e7fe891647f80f8155cd8ad2925ea205e1d425b7b31c861a09 \
  /app/connector_service.py init --directory /secrets
printf 'Secret files are in %s\n' "$secret_dir"
```

Store each file’s contents as a hidden custom field with the matching name,
`connector_key` or `admin_password_hash`, on the `firefly-plaid-connector`
Bitwarden item. Keep the chosen sign-in password in your password manager.
Preserve the original `connector_key` when reusing an existing SQLite database.
The same Bitwarden item also needs `plaid_client_id` and `plaid_secret` for its
runtime ExternalSecret to sync. [Connector setup guide](https://github.com/KnightDoom/Plaid-FireflyDataImporter-Connector/blob/482dc85/docs/service.md#build-and-bootstrap)

If either bootstrap field is missing, the init container keeps the Pod in `Init`
and checks the mounted files every five seconds for up to ten minutes. Follow
its log while you generate and store the values.

```sh
mise exec -- kubectl -n finance logs -f deployment/firefly-plaid-connector -c check-secrets
```

After saving the Bitwarden item, request a refresh and check that both
ExternalSecrets are ready. The Pod starts automatically once the files arrive.
[External Secrets manual refresh](https://external-secrets.io/latest/api/externalsecret/#manual-refresh)

```sh
mise exec -- kubectl -n finance annotate externalsecret firefly-plaid-runtime firefly-plaid-admin \
  force-sync="$(date +%s)" --overwrite
mise exec -- kubectl -n finance get externalsecret firefly-plaid-runtime firefly-plaid-admin
```

If the wait times out, the init process exits with an error and Kubernetes retries
it while the Pod exists. [Kubernetes init container lifecycle](https://kubernetes.io/docs/concepts/workloads/pods/init-containers/#detailed-behavior)

## Prepare the target environment

- For Production, confirm that the Plaid Dashboard grants Production access to
  **Transactions** for the intended countries and institutions. Complete any
  required OAuth registration or institution approval and configure the Link use
  case for personal finance. New Production Items may incur charges.
  [Plaid launch checklist](https://plaid.com/docs/launch-checklist/) · [Connector Link setup](https://github.com/KnightDoom/Plaid-FireflyDataImporter-Connector/blob/482dc85/docs/service.md#link-and-account-configuration)
- Keep `PLAID_WEBHOOK_URL` pointed at the public HTTPS endpoint
  `https://firefly-plaid-hooks.<cluster-domain>/webhooks/plaid`. New Items receive
  this URL through Link. Use **Set webhook URL** for an existing Item if its URL
  changed. The dashboard at `https://firefly-plaid.<cluster-domain>` stays private.
  Desktop popup OAuth can leave `PLAID_REDIRECT_URI` unset. If a redirect is
  needed, register the exact browser-reachable HTTPS return URL in Plaid and set
  it in both ConfigMaps. [Plaid OAuth guide](https://plaid.com/docs/link/oauth/) · [Connector webhook setup](https://github.com/KnightDoom/Plaid-FireflyDataImporter-Connector/blob/482dc85/docs/service.md#webhooks-and-worker-recovery)

## Change the environment and credentials

1. If the connector is already running, take a dashboard backup and let pending
   syncs finish before the switch. Review any outstanding CSV/JSON exports in
   the Data Importer’s watched directory. Its scheduled import continues to read
   that directory after a Plaid environment change.
2. Set `PLAID_ENV` to `production` or `sandbox` in the [ConfigMap template](../../../../../bootstrap/templates/kubernetes/apps/finance/firefly/plaid-connector/configmap.yaml.j2)
   and the [generated ConfigMap](configmap.yaml). Commit the matching manifests
   and land the change on `main`, which Flux tracks.
3. In Bitwarden, update `plaid_secret` in the `firefly-plaid-connector` item with
   the secret for the target environment. Update `plaid_client_id` if you are
   changing Plaid teams. Preserve `connector_key` so the existing SQLite state
   remains readable and preserve `admin_password_hash` for dashboard sign-in.
   The [ExternalSecrets](externalsecret.yaml) project these fields into the Pod.
   If a recovery import previously saved Plaid credentials in SQLite for the
   target environment, the connector uses those ahead of the Bitwarden values.
   [Connector recovery guide](https://github.com/KnightDoom/Plaid-FireflyDataImporter-Connector/blob/482dc85/docs/service.md#export-backup-restore-and-password-changes)
4. Reconcile Flux and verify `firefly-plaid-runtime` has synced the vault update.
   Check that the Deployment has rolled out after both updates, then sign in and
   confirm the environment in the dashboard before linking or syncing.

   ```sh
   mise exec -- task kubernetes:reconcile
   mise exec -- flux reconcile kustomization firefly-plaid-connector -n flux-system --with-source
   mise exec -- kubectl -n finance get externalsecret firefly-plaid-runtime firefly-plaid-admin
   mise exec -- kubectl -n finance rollout status deployment/firefly-plaid-connector
   ```

## Link and verify

- Use a separate dashboard profile and distinct bank keys for the target
  environment, such as `sandbox-example` and `prod-example`. Bank keys are
  unique across the database and determine the default export subdirectory.
  For Sandbox, keep the profile in dry run when it shares the live Firefly
  instance or watched export directory.
- For Production, link a real account through the private dashboard. Map the
  accounts and currency, select the CSV importer profile if using importer mode,
  and set a start date if Firefly already has older transactions. Run a dry
  sync and review the results before enabling live delivery. Verify a signed
  Plaid webhook queues a job and the first live import reaches the intended
  Firefly account. [Connector profile and Link setup](https://github.com/KnightDoom/Plaid-FireflyDataImporter-Connector/blob/482dc85/docs/service.md#link-and-account-configuration)
- To return to Sandbox, repeat the ConfigMap and credential changes with the
  Sandbox values and resume or relink Sandbox connections. Switching leaves
  existing Production Items, Firefly transactions, and exported files in place.
  If retiring a Production connection, use **Disconnect** while the connector
  is still in Production so it can remove the Item from Plaid.
