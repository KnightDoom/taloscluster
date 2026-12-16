# WireGuard over WebSocket

Use your cluster domain for `${SECRET_DOMAIN}` in the examples below.

Clients connect to `wss://wgt.${SECRET_DOMAIN}:443`. Cloudflare Tunnel routes the
WebSocket to the private wstunnel Service. The wstunnel pod forwards UDP to the
single WireGuard backend on port 51823. The backend address is stored in the
SOPS-encrypted wstunnel Secret and is visible in the live Cilium policy.

## Configure Cloudflare Access

To use WireGuard peer keys without a Cloudflare service token, add this to your
local `config.yaml`.

```yaml
wstunnel_access:
  required: false
```

If an Access application already covers `wgt.${SECRET_DOMAIN}`, update the
matching Cloudflare policy to allow connections without a service token. Cloudflare
applies that policy independently of this setting.

To require a token, create a self-hosted Access application for
`wgt.${SECRET_DOMAIN}` with a Service Auth policy. Issue a separate token for each
device so you can revoke it individually. Set the Access team slug from
`<team>.cloudflareaccess.com` and the application's audience tag.

```yaml
wstunnel_access:
  required: true
  team: "<team>"
  audience: "<application-audience-tag>"
```

When `required` is omitted, it defaults to `true`. In that mode, the exact hostname
returns HTTP 404 until both Access settings are present. Once configured,
cloudflared validates the Access JWT before forwarding the upgrade.

Run `mise exec -- task configure -y` and commit the generated cloudflared
configuration to apply changes through Flux.

## Configure and verify a client

Set `WG_BACKEND_IP` to the private WireGuard address on the client. With Access
disabled, start wstunnel as follows.

```sh
wstunnel client --tls-verify-certificate \
  --local-to-remote "udp://127.0.0.1:51823:${WG_BACKEND_IP}:51823?timeout_sec=0" \
  "wss://wgt.${SECRET_DOMAIN}:443"
```

When Access is required, add `--http-headers-file /path/to/access-headers`.
The file contains a `CF-Access-Client-Id: <id>` line and a
`CF-Access-Client-Secret: <secret>` line. Make the file readable only by the
account that runs wstunnel.

Set the WireGuard peer endpoint to `127.0.0.1:51823`. For a full-tunnel peer,
route wstunnel's outer connection via the client's ordinary network. Test a
WireGuard handshake, traffic after an idle period, and reconnect from the
restricted network. Check that the upgrade rejects missing tokens when Access
is required, and that TCP forwarding, reverse tunnels, and other destinations
are rejected in both modes.
