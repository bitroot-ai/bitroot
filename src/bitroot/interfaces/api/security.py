"""Who may talk to the local API.

The API listens on loopback only, but that alone does not stop other programs on the
machine, or web pages in the user's browser, from sending it requests. Three checks:

* **Bearer token.** Every ``/v1`` request except ``/v1/health`` must carry
  ``Authorization: Bearer <token>``. The token is random, kept in
  ``$BITROOT_HOME/api-token`` (readable only by the user), and compared in constant
  time. A web page cannot read it, and cannot attach it without a CORS preflight that
  this API never approves.
* **Host header.** Only ``localhost``, ``127.0.0.1`` and ``[::1]`` are accepted, which
  defeats DNS-rebinding (a page on ``evil.example`` re-pointing its name at 127.0.0.1).
* **Loopback bind.** ``bitroot serve`` refuses to listen on any other address.
"""

from __future__ import annotations

import hmac
import ipaddress
import os
import secrets
from pathlib import Path

from bitroot.domain.errors import InvalidStateError

TOKEN_FILENAME = "api-token"
ALLOWED_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def token_path(home: Path) -> Path:
    return home / TOKEN_FILENAME


def load_or_create_token(home: Path) -> str:
    """The API token, created (mode 0600) on first use."""
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = token_path(home)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        token = path.read_text(encoding="utf-8").strip()
        if len(token) < 32:
            raise InvalidStateError(
                f"{path} does not hold a valid token; delete it to create a new one"
            ) from None
        return token
    token = secrets.token_urlsafe(32)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(token + "\n")
    return token


def token_matches(expected: str, header: str | None) -> bool:
    if not header:
        return False
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "bearer" or not value:
        return False
    return hmac.compare_digest(value.strip().encode(), expected.encode())


def host_allowed(host_header: str | None) -> bool:
    if not host_header:
        return False
    host = host_header.strip().lower()
    if host.startswith("["):  # [::1]:8000
        host = host[1:].partition("]")[0]
    elif host.count(":") == 1:  # localhost:8000
        host = host.partition(":")[0]
    return host in ALLOWED_HOSTS


def is_loopback(address: str) -> bool:
    if address == "localhost":
        return True
    try:
        return ipaddress.ip_address(address).is_loopback
    except ValueError:
        return False
