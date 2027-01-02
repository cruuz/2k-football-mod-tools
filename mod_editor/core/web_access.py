"""The one way the Studios open an address on GitHub: the update check, the update itself and the SOFTDRINK 2K28 download.

Hotfix 81.2: hotfix 81.1 gave only the SOFTDRINK 2K28 download Mozilla's certificate list. The update check and the
update still asked Python's own list, so on the same computers "Check for Updates" said there was no connection while
the browser opened GitHub, and nobody there was told about a new release. Every request goes through ``open_url`` now.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
import ssl
import sys
import urllib.error
import urllib.request

READ_TIMEOUT = 15.0             # seconds without a byte before a try counts as broken

#: Where Linux and macOS keep their own list. Python finds it by itself only where it was built for that system: a Python
#: from python.org (macOS) or one installed with uv (Steam Deck) can look in the wrong place.
SYSTEM_BUNDLES = (
    "/etc/ssl/cert.pem",                        # macOS, SteamOS and Arch, Alpine
    "/etc/ssl/certs/ca-certificates.crt",       # Debian, Ubuntu, Mint
    "/etc/pki/tls/certs/ca-bundle.crt",         # Fedora, Bazzite, RHEL
    "/etc/ssl/ca-bundle.pem",                   # openSUSE
)


class UnsafeAddress(RuntimeError):
    """An https address that was sent on to one without https."""


class HttpsOnly(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only from https to https, and asks for the same part of the file again."""

    def refuse(self) -> Exception:
        return UnsafeAddress("The address was sent on to an unsafe place. Nothing was downloaded.")

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if req.full_url.startswith("https://") and not newurl.startswith("https://"):
            raise self.refuse()
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and "Range" in req.headers:
            new.headers["Range"] = req.headers["Range"]
        return new


def certifi_bundle() -> str | None:
    """Mozilla's list of certificate authorities as the Studio brings it (the certifi package), or None without it."""
    try:
        import certifi
    except ImportError:
        return None
    path = certifi.where()
    return path if Path(path).is_file() else None


def system_bundle() -> str | None:
    """The system's own list as one file; Windows keeps its list elsewhere, and Python reads that by itself."""
    if sys.platform.startswith("win"):
        return None
    return next((path for path in SYSTEM_BUNDLES if Path(path).is_file()), None)


def secure_context() -> ssl.SSLContext:
    """The system's certificates, its one-file list where there is one, and Mozilla's list on top.

    hf811 S2: Windows fetches a missing root certificate only for its own programs, never for Python, so a computer whose
    list lacks the root that GitHub's certificate goes back to refused every request. Lists are only ever added: a root
    that a program filtering web traffic put in the system's list stays. A Studio updated from beta 81 or older inside the
    app on Linux or macOS has no certifi, so the system's file is named here too.
    """
    context = ssl.create_default_context()
    for bundle in (system_bundle(), certifi_bundle()):
        if bundle is None:
            continue
        try:
            context.load_verify_locations(cafile=bundle)
        except (OSError, ValueError):       # a damaged list never makes it worse than the system's own (ssl.SSLError too)
            pass
    return context


def open_url(url: str, *, user_agent: str, headers: Mapping[str, str] | None = None, timeout: float = READ_TIMEOUT,
             redirects: HttpsOnly | None = None):
    """Open one address. Raises what urllib raises; ``certificate_problem`` tells the one cause people can act on."""
    request = urllib.request.Request(url, headers={"User-Agent": user_agent, **(headers or {})})
    opener = urllib.request.build_opener(redirects or HttpsOnly(), urllib.request.HTTPSHandler(context=secure_context()))
    return opener.open(request, timeout=timeout)


def certificate_problem(exc: BaseException) -> bool:
    """Whether the answer came, but its certificate could not be checked (a clock, a filter program, a missing root)."""
    return isinstance(getattr(exc, "reason", exc), ssl.SSLError)
