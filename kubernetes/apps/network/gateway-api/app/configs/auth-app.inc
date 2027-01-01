# Ask the Authentik outpost to authorize the request. A 401 starts browser sign-in.
auth_request /_gateway_auth;
error_page 401 = @gateway_signin;
# Capture the session cookie and identity fields returned by Authentik.
auth_request_set $auth_cookie $upstream_http_set_cookie;
auth_request_set $auth_username $upstream_http_x_authentik_username;
auth_request_set $auth_groups $upstream_http_x_authentik_groups;
auth_request_set $auth_entitlements $upstream_http_x_authentik_entitlements;
auth_request_set $auth_email $upstream_http_x_authentik_email;
auth_request_set $auth_name $upstream_http_x_authentik_name;
auth_request_set $auth_uid $upstream_http_x_authentik_uid;
# Send Authentik's cookie back to the browser, including on error responses.
add_header Set-Cookie $auth_cookie always;
include /etc/nginx/conf.d/upstream.inc;
# Forward identity headers populated by the auth subrequest.
proxy_set_header X-authentik-username $auth_username;
proxy_set_header X-authentik-groups $auth_groups;
proxy_set_header X-authentik-entitlements $auth_entitlements;
proxy_set_header X-authentik-email $auth_email;
proxy_set_header X-authentik-name $auth_name;
proxy_set_header X-authentik-uid $auth_uid;
# Forward the authorized request to the app selected by the virtual host.
proxy_pass http://$app;
