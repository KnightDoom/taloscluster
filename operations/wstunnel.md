# WireGuard over WebSocket

Use your cluster domain for `${SECRET_DOMAIN}` in the examples below.

Clients connect to `wss://wgt.${SECRET_DOMAIN}:443`. Cloudflare Tunnel routes the
WebSocket to the private wstunnel Service. The wstunnel pod forwards UDP to the
single WireGuard backend on port 51823. The backend address is stored in the
SOPS-encrypted wstunnel Secret and is visible in the live Cilium policy.

## Configure Cloudflare Access

Set `wstunnel_access.required: false` in your local `config.yaml` to use
WireGuard peer authentication without Cloudflare service tokens. Cloudflare
Tunnel sends the exact `/v1/events` path through the external Gateway to
wstunnel. The policy permits the relay to open only UDP 51823 to the configured
WireGuard host. An existing Cloudflare Access edge policy must also allow
token-free connections.

### Require service tokens

Use the following setup when `required` is `true` or omitted.

1. In Cloudflare Zero Trust, create a self-hosted Access application for
   `wgt.${SECRET_DOMAIN}`. Add a Service Auth policy that accepts the service
   tokens issued to your client devices. Issue separate tokens so each can be
   revoked individually.
2. Add the Cloudflare Access team slug and the application's audience tag to the
   local `config.yaml`. Use the slug from `<team>.cloudflareaccess.com`.

   ```yaml
   wstunnel_access:
     required: true
     team: "<team>"
     audience: "<application-audience-tag>"
   ```

3. Run `mise exec -- task configure -y` and commit the generated cloudflared configuration.
   The exact hostname returns HTTP 404 until both values are configured. Once
   enabled, cloudflared validates the Access JWT before forwarding the upgrade.

## Configure and verify a client

Set `WG_BACKEND_IP` to the private WireGuard address on the client. This example uses the token-free route.

```sh
wstunnel client --tls-verify-certificate \
  --local-to-remote "udp://127.0.0.1:51823:${WG_BACKEND_IP}:51823?timeout_sec=0" \
  "wss://wgt.${SECRET_DOMAIN}:443"
```

When service tokens are required, add `--http-headers-file /path/to/access-headers`. Keep that file private to the account running wstunnel. It contains a `CF-Access-Client-Id: <id>` line and a
`CF-Access-Client-Secret: <secret>` line.

Set the WireGuard peer endpoint to `127.0.0.1:51823`. For a full-tunnel peer,
route wstunnel's outer connection via the client's ordinary network. Test a
WireGuard handshake, traffic after an idle period, and reconnect from the
restricted network. Check that the upgrade rejects missing tokens when Access
is required, and that TCP forwarding, reverse tunnels, and other destinations
are rejected in both modes.


## Identify tunnel traffic

Kubernetes checks the TCP listener during startup, then runs a liveness probe
every 60 seconds. Three consecutive liveness failures restart the container.
wstunnel filters routine TCP accept messages and keeps tunnel events and warnings.

The client carries WireGuard datagrams over WebSocket on TCP 443. The Ingress
also uses TCP to reach the wstunnel Service on port 8080. In token-free mode, a
WebSocket upgrade can reach the relay without a service token and WireGuard peer
keys authenticate VPN traffic. An HTTP `101` shows that the WebSocket was
upgraded. Check the WireGuard peer's last handshake to verify VPN access. The
wstunnel pod's only permitted backend destination is UDP 51823 on the configured
WireGuard host.
