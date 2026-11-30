"""Separate a profile's bookmark settings from URL authorization material."""

from urllib.parse import unquote_plus, urlsplit, urlunsplit

from .model import validate


_AUTH_FIELDS = frozenset(
    {
        "access_token",
        "refresh_token",
        "id_token",
        "token",
        "jwt",
        "bearer",
        "authorization",
        "api_key",
        "apikey",
        "password",
        "passwd",
        "client_secret",
        "code",
        "session",
        "sessionid",
        "session_id",
        "session_token",
        "auth_token",
        "ticket",
        "samlresponse",
        "samlrequest",
        "signature",
        "sig",
        "x_amz_signature",
        "x_amz_credential",
        "x_amz_security_token",
    }
)


def _without_auth(parameters):
    # Preserve the encoding, order and duplicate keys of ordinary bookmark parameters.
    return "&".join(
        part
        for part in parameters.split("&")
        if unquote_plus(part.partition("=")[0]).casefold().replace("-", "_") not in _AUTH_FIELDS
    )


def configuration_copy(config, *, export=False):
    copy = validate(config)
    pages = []
    for value in copy["start_pages"]:
        url = urlsplit(value)
        if export:
            query, fragment = "", ""
        else:
            query = _without_auth(url.query)
            route, delimiter, parameters = url.fragment.partition("?")
            if delimiter:
                cleaned = _without_auth(parameters)
                fragment = route + ("?" + cleaned if cleaned else "")
            else:
                fragment = _without_auth(route)
        pages.append(urlunsplit((url.scheme, url.netloc, url.path, query, fragment)))
    copy["start_pages"] = pages
    return copy
