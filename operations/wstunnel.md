# WireGuard over WebSocket

Use your cluster domain for `${SECRET_DOMAIN}` in the examples below.

Clients connect to `wss://wgt.${SECRET_DOMAIN}:443`. Cloudflare Tunnel routes the
WebSocket to the private wstunnel Service. The wstunnel pod forwards UDP to the
single WireGuard backend on port 51823. The backend address is stored in the
SOPS-encrypted wstunnel Secret and is visible in the live Cilium policy.

## Enable public access

1. In Cloudflare Zero Trust, create a self-hosted Access application for
   `wgt.${SECRET_DOMAIN}`. Add a Service Auth policy that accepts the service
   tokens issued to your client devices. Issue separate tokens so each can be
   revoked individually.
2. Add the Cloudflare Access team slug and the application's audience tag to the
   local `config.yaml`. Use the slug from `<team>.cloudflareaccess.com`.

   ```yaml
   wstunnel_access:
     team: "<team>"
     audience: "<application-audience-tag>"
   ```

3. Run `mise exec -- task configure -y` and commit the generated cloudflared configuration.
   The exact hostname returns HTTP 404 until both values are configured. Once
   enabled, cloudflared validates the Access JWT before forwarding the upgrade.

## Configure and verify a client

Store the two Access token headers in a local file readable only by the account
running wstunnel. Set `WG_BACKEND_IP` to the private WireGuard address on the
client before starting wstunnel.

```sh
wstunnel client --tls-verify-certificate \
  --http-headers-file /path/to/access-headers \
  --local-to-remote "udp://127.0.0.1:51823:${WG_BACKEND_IP}:51823?timeout_sec=0" \
  "wss://wgt.${SECRET_DOMAIN}:443"
```

The headers file contains a `CF-Access-Client-Id: <id>` line and a
`CF-Access-Client-Secret: <secret>` line.

Set the WireGuard peer endpoint to `127.0.0.1:51823`. For a full-tunnel peer,
route wstunnel's outer connection via the client's ordinary network. Test a
WireGuard handshake, traffic after an idle period, and reconnect from the
restricted network. Check that the upgrade fails without an Access token and
that requests for TCP, reverse tunnels, and other destinations are rejected.
