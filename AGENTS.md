# AGENTS.md

## Repository Purpose

This repository manages a Talos Linux Kubernetes cluster with Flux. It is designed so the cluster can be re-rendered, scrapped, and bootstrapped again from templated source files.

## Core Workflow

- Use the mise-managed virtual environment configured in `mise.toml` (`.venv`) for repository commands. Run commands through `mise exec -- <command>` so the configured tools and environment are available; use this environment for Python scripts and dependency installation.
- Treat `config.yaml` as the primary cluster input.
- Treat `bootstrap/templates/kubernetes/**` and `bootstrap/overrides/**` as the source templates.
- Treat `kubernetes/**` as generated output from the templates.
- For Kubernetes app changes, edit the matching file under `bootstrap/templates/kubernetes/apps/**` first. If updates are made to `kubernetes/apps/**`, ensure they are matched similarly in the corresponding template files in `bootstrap/templates/kubernetes/apps/**` (which will have a `.j2` suffix and be in jinja syntax).
- While `task configure -y` after template edits is normal, this is a USER only action, do not run automatically unless specifically requested by user. This renders templates with `makejinja`, encrypts `*.sops.*` files when needed, and validates manifests with kubeconform.
- Generated files in `kubernetes/apps/**`, `kubernetes/flux/**`, and `kubernetes/bootstrap/**` may be overwritten by `task configure -y`.

## Fresh setup and operations

- Use [the fresh-server runbook](docs/fresh-server.md) to distinguish a replacement control machine from an empty Talos installation. Use the recovery runbook when rebuilding lost state.
- Keep `config.sample.yaml` in sync with the structure of private `config.yaml`. Populate the sample with non-secret example values and blank credentials. Keep the private input and original age identity in protected backups. Use `mise exec -- task init` only to initialize an absent config.
- Keep [notification setup](docs/notifications.md) aligned with the Apprise → ntfy route and live topic names. The control-machine subscriber script lives in `scripts/ntfy-log.py`. Keep `.ntfy-notifications/`, its JSONL history, and its SOPS-encrypted token local and Git-ignored.
- Keep the [maintenance](docs/maintenance.md), [migration](docs/migration.md), [upgrades](docs/upgrades.md), [disaster recovery](docs/disaster-recovery.md), and [PostgreSQL recovery](docs/postgres-recovery.md) runbooks aligned with the actual workflow. Document prerequisite order, protected backups, recovery checkpoints, and verification for operational changes.
- Before publishing setup or recovery commands, compare their paths and flags with the repository Taskfiles and the appropriate upstream version. Verify credentials and backup availability without printing their contents.

## Rendering Flow

- `Taskfile.yaml` task `configure` runs `bootstrap:template`, `bootstrap:secrets`, and `kubernetes:kubeconform`.
- `bootstrap:template` runs `makejinja` using `makejinja.toml`.
- `makejinja.toml` reads data from `config.yaml`, uses inputs from `bootstrap/overrides` and `bootstrap/templates`, writes output to the repository root, strips the `.j2` suffix, and uses custom delimiters.
- `bootstrap/scripts/plugin.py` registers helper filters/functions and calls `bootstrap/scripts/validation.py` before rendering.
- `.mjfilter.py` files conditionally include or exclude template directories based on `config.yaml` values.

## Template Syntax

- Jinja block delimiters are `#% ... %#`.
- Jinja variable delimiters are `#{ ... }#`.
- Jinja comment delimiters are `#| ... #|`.
- Keep rendered YAML valid after conditions are evaluated.
- Prefer existing helper functions and filters from `bootstrap/scripts/plugin.py` over ad hoc logic.

## Kubernetes App Layout

Use the existing Flux app structure when adding or changing apps:

```text
bootstrap/templates/kubernetes/apps/<namespace>/
  kustomization.yaml.j2
  namespace.yaml.j2
  <app>/
    ks.yaml.j2
    app/
      kustomization.yaml.j2
      helmrelease.yaml.j2
      httproute.yaml.j2         # when exposing an HTTP service
      secret.sops.yaml.j2        # when needed
      externalsecret.yaml.j2     # when needed
      kustomizeconfig.yaml.j2    # when needed
```

The generated equivalent lands under:

```text
kubernetes/apps/<namespace>/<app>/...
```

The namespace-level `kustomization.yaml.j2` should include `namespace.yaml` and each app `ks.yaml`. Each app `ks.yaml.j2` defines a Flux `Kustomization` in the `flux-system` namespace and points `spec.path` at `./kubernetes/apps/<namespace>/<app>/app`.

## Longhorn storage

- Before adding or changing a Longhorn-backed volume, get the volume name from the user or ask them to authorize Longhorn to auto-provision it. Use the name they specify as the CSI volume handle.
- For a named existing volume, follow the repository's static PV/PVC pattern with a Retain reclaim policy. Confirm the intended handling of existing data before changing a bound claim.

## YAML Style

- Use YAML anchors for repeated app names where the repo already does this, for example `name: &app radarr` and `app.kubernetes.io/name: *app`.
- Keep Flux intervals and timeouts consistent with nearby apps unless there is a reason to change them.
- Follow existing HelmRelease structure: `interval`, `chart`, `install.remediation`, `upgrade`, then `values` or `valuesFrom`.

## Secrets

- Never write real secret material into non-SOPS files.
- Template secret manifests as `secret.sops.yaml.j2` when they must be generated.
- Do not print or copy secret values from `config.yaml`, `age.key`, or generated SOPS files into chat or documentation.

## Validation

- If only validating generated manifests, run `task kubernetes:kubeconform`.
- For live-cluster reconciliation, use `task kubernetes:reconcile` after committing and pushing changes.
- Do not hand-edit generated files as the only fix unless the user explicitly asks for a temporary generated-output patch.

## Operational Notes

- The current cluster config is a three-node Talos cluster on `192.168.86.0/24` with one controller and two workers.
- Node labels in `config.yaml` are used for hardware-specific scheduling, including Intel GPU generations.
- Talos and Flux bootstrap tasks live under `.taskfiles/bootstrap`, `.taskfiles/talos`, and `.taskfiles/kubernetes`.
- Preserve the repo's ability to rebuild the cluster from templates and `config.yaml`; avoid changes that only work in the already-rendered output.
