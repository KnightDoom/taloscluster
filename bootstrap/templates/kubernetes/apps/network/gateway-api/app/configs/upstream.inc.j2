# Use HTTP/1.1 and preserve the public host, scheme, and client address chain.
proxy_http_version 1.1;
proxy_set_header Host $host;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Host $host;
proxy_set_header X-Forwarded-Proto $gateway_scheme;
# Forward WebSocket upgrades when requested by the client.
proxy_set_header Upgrade $http_upgrade;
proxy_set_header Connection $gateway_connection;
# Stream request and response bodies through the proxy.
proxy_buffering off;
proxy_request_buffering off;
# Allow up to an hour between upstream reads and leave upload sizing to the app.
proxy_read_timeout 3600s;
client_max_body_size 0;
