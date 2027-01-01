# Cilium Gateway API

Cilium programs two Gateways in the `network` namespace. The `internal` Gateway
uses `bootstrap_cloudflare.ingress_vip` for LAN applications. The `external`
Gateway uses `bootstrap_cloudflare.tunnel.ingress_vip` for the Cloudflare Tunnel
origin. Both use the existing cert-manager wildcard certificate. Split DNS
resolves HTTPRoutes through `k8s_gateway`. ExternalDNS publishes routes attached
to `external` using the Tunnel CNAME on the Gateway.

## Add an application route

Run `mise exec -- bash appcreator.sh` to scaffold a new app. Choose `internal`
for a private app or `external` for a public app. Helm charts using bjw-s
app-template can also declare `values.route`. Use a standalone `HTTPRoute` for charts with separately managed routes. Point `parentRefs` to the chosen Gateway in
`network` and use the backend Service port. Use an exact path for webhooks when
the application allows it.

Keep `config.yaml` and the age identity in protected local backups. Render
configuration changes with `mise exec -- task configure -y`. Review the
templates and generated manifests before committing.

## Migrate an existing cluster

1. Back up the private cluster inputs and capture the current Git revision. Note
   the two existing load-balancer addresses and verify that the DNS forwarder
   uses the configured split-DNS address.
2. Merge the migration during a maintenance window. The new Gateways reuse the
   existing addresses. Expect a short interruption while Cilium claims the
   addresses previously held by the Ingress controller Services.
3. Flux installs the pinned Gateway API CRDs before applying the app tree and
   enables the controller in Cilium. Fresh bootstrap installs the same CRDs
   before the Cilium Helm release. Verify the CRDs and Cilium before checking the
   Gateways. The existing Flux certificate Kustomization retains ownership of
   the wildcard certificate during the cutover.
4. Verify the routes and applications below. To roll back, revert the migration
   commit and reconcile Flux. Keep the Gateway API CRDs during rollback so the
   controller can clean up its resources. The two addresses must be released
   before the old Ingress Services can claim them again.

## Verify the cutover

```sh
mise exec -- task kubernetes:reconcile
mise exec -- kubectl get gatewayclass
mise exec -- kubectl -n network get gateways
mise exec -- kubectl get httproutes -A
mise exec -- kubectl -n network describe gateway external
```

Confirm that both Gateways report `Programmed=True` and that representative
routes report `Accepted=True` and `ResolvedRefs=True`. Check an internal hostname
through the LAN resolver and an external hostname through public DNS. Verify
the public CNAME reaches Cloudflare Tunnel and that a private route is absent
from public DNS. Verify that the old TLS routes for Proxmox, OMV, Plaid,
and the token-free wstunnel path return HTTP 308 on the Gateway's HTTP listener. Test Authentik sign-in and service-worker files for Tasks, the
LLM sign-in, an authenticated Proxmox session, Plex streaming, large Immich
uploads, and both webhook endpoints. The small backend proxy behind the
Gateways preserves Authentik and the HTTPS connections to the Proxmox endpoints.
Test a WebSocket upgrade and a WireGuard handshake if the wstunnel route is enabled.

For Plex, verify a WebSocket upgrade at `/:/websockets/notifications` and a
stream request. The Gateway terminates client TLS. The proxy uses HTTPS for
standard requests to Plex and uses the local HTTP hop for `/library/streams`,
where it clears the `Range` header for the existing stream workaround.

If an old Ingress remains because its app Kustomization has pruning disabled,
confirm that its HTTPRoute is serving the hostname before removing the old
Ingress by name. Keep storage resources and certificate Secrets in place.
