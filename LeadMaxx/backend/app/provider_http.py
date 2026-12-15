"""Shared HTTPS behavior for credential-bearing provider requests."""

from urllib.request import HTTPRedirectHandler, Request, build_opener


class RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


opener = build_opener(RejectRedirects())


def provider_request(request: Request, *, timeout: float):
    return opener.open(request, timeout=timeout)
