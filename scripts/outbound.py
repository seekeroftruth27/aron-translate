"""Every client Áron calls another computer with is made here: its HTTP sessions, its sockets
and the Claude client (V3-DESIGN.md §13, R10).

A call goes only where it is configured, so none follows a redirect: the key in its headers, or
the service's words in its body, would go along to the new host. A redirect is a failed call
instead (Redirected), naming the host it pointed to. tests/test_outbound.py holds the rest of the
code to making its clients here."""
from urllib.parse import urlsplit

import requests
from websockets.exceptions import InvalidStatus
from websockets.sync.client import ClientConnection, connect


class Redirected(requests.RequestException):
    """A host answered with a redirect. A RequestException is an OSError too, so it is caught
    wherever a failed connection is."""

    def __init__(self, status, location):
        self.status, self.host = status, urlsplit(location or "").netloc or "elsewhere"
        super().__init__(f"HTTP {status}: redirects to {self.host}, not followed")


def session():
    """A requests session (one pool of connections)."""
    s = requests.Session()
    s.hooks["response"].append(_refuse)
    return s


def _refuse(r, *args, **kwargs):
    if r.is_redirect:                    # before requests would follow it, or keep it for later
        r.close()
        raise Redirected(r.status_code, r.headers.get("Location"))


def socket(url, **kw):
    """A WebSocket: websockets' own client, with its keyword arguments."""
    return connect(url, create_connection=_Socket, **kw)


class _Socket(ClientConnection):
    def handshake(self, *args, **kwargs):
        try:
            super().handshake(*args, **kwargs)
        except InvalidStatus as exc:     # what websockets would follow
            if 300 <= exc.response.status_code < 400:
                raise Redirected(exc.response.status_code, exc.response.headers.get("Location")) from None
            raise


def http(**kw):
    """An httpx client (the Anthropic SDK's), with httpx's keyword arguments."""
    import httpx
    return httpx.Client(follow_redirects=False, **kw)


def claude(http_client=None, **kw):
    """The Anthropic client. The SDK's own HTTP client follows redirects, its key with them."""
    import anthropic
    return anthropic.Anthropic(http_client=http_client or http(), **kw)
