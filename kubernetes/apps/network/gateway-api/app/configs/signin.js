// Encode the whole original URL as a single Authentik rd query parameter.
function returnUrl(request) {
    return encodeURIComponent(
        request.variables.gateway_scheme + "://" +
        request.variables.host + request.variables.request_uri
    );
}

export default { returnUrl };
