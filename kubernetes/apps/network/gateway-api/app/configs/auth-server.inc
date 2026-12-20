location = /_gateway_auth {
    internal;
    set $outpost ak-outpost-auth-knightd.authentik.svc.cluster.local:9000;
    proxy_pass http://$outpost/outpost.goauthentik.io/auth/nginx;
    proxy_pass_request_body off;
    proxy_set_header Content-Length "";
    proxy_set_header Host $host;
    proxy_set_header X-Original-URL $gateway_scheme://$host$request_uri;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Host $host;
    proxy_set_header X-Forwarded-Proto $gateway_scheme;
}

location @gateway_signin {
    add_header Set-Cookie $auth_cookie always;
    return 302 https://sso2.${SECRET_DOMAIN}/outpost.goauthentik.io/start?rd=$return_url;
}
