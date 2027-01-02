"""Tell the user when a newer build exists.

Modders were running old builds without knowing newer ones had shipped, and the
only way to find out was to go and look. This checks once and says so.

Three rules it does not break:

* The check itself never downloads or installs anything. It reports a version,
  a link, and the list of published files; installing is a separate step the
  user starts on purpose (``self_update``).
* It never blocks the app. Callers run it on a worker; every failure -- offline,
  rate limited, garbage response -- returns "no news" rather than an error the
  user has to dismiss.
* It is disclosed and can be turned off. The check contacts GitHub, which means
  an outbound request the user did not personally type, so the setting is
  visible in the UI and honoured here.
"""

from __future__ import annotations

from dataclasses import dataclass
import http.client
import json
import re
import urllib.error

from . import web_access

# The list endpoint, not /releases/latest. This project ships betas, GitHub
# marks those pre-releases, and /releases/latest excludes pre-releases outright
# -- it answers 404 here even though releases exist. The list returns newest
# first and includes them. Five are enough to find the newest; each one brings
# its whole release text, 740 KB for the last ten on 2027-01-01.
RELEASES_API = (
    "https://api.github.com/repos/cruuz/2k-football-mod-tools/releases?per_page=5"
)
RELEASES_PAGE = "https://github.com/cruuz/2k-football-mod-tools/releases"
#: The public community Discord invite, defined in mod_editor.core.errors and read by both Studios' Help menus.
from .errors import COMMUNITY_DISCORD  # noqa: E402,F401
ISSUES_PAGE = "https://github.com/cruuz/2k-football-mod-tools/issues"

#: The release this build was cut from. Packaging updates it when a release is
#: tagged; the check compares it with the newest published tag, which works
#: across the two products' different version schemes without parsing either.
BUILD_RELEASE_TAG = "beta-81.1"

DEFAULT_TIMEOUT_SECONDS = web_access.READ_TIMEOUT
USER_AGENT = "2k-football-mod-tools-update-check"
#: Only a stop against an endless answer. Up to beta 81.1 it was 1 MB and an
#: answer above it read as "no connection": a few more long release texts, and
#: nobody would have been told about a release any more (hotfix 81.2).
MAX_RESPONSE_BYTES = 32 * 1024 * 1024
_TAG = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
#: Every release this project has ever published is ``beta-<n>``, plus the
#: occasional ``beta-<n>.<m>`` hotfix (beta-62.1 was the first). Reading those
#: numbers lets the check refuse to advertise a *backwards* move.
_BETA = re.compile(r"^beta-(\d{1,6})(?:\.(\d{1,3}))?$")


def _beta_number(tag: str) -> tuple[int, int] | None:
    match = _BETA.match(tag.strip())
    return (int(match.group(1)), int(match.group(2) or 0)) if match else None


def _is_newer(latest: str, current: str) -> bool:
    """Whether ``latest`` is genuinely ahead of the running build.

    Plain inequality was enough while the newest release was always the highest
    beta, and wrong the moment it was not: a re-published older tag, or a build
    running before its own release is public, would both have told the user to
    "update" to something behind them. When both tags are betas the numbers
    decide; anything unrecognised falls back to "different means newer" so an
    unforeseen tag scheme still gets announced rather than silently swallowed.
    """

    from .self_update import canonical_release_tag
    latest, current = canonical_release_tag(latest), canonical_release_tag(current)
    if latest == current:
        return False
    latest_number = _beta_number(latest)
    current_number = _beta_number(current)
    if latest_number is not None and current_number is not None:
        return latest_number > current_number
    return True


@dataclass(frozen=True)
class UpdateStatus:
    """What to show. ``available`` false means show nothing."""

    available: bool
    current_tag: str
    latest_tag: str = ""
    url: str = RELEASES_PAGE
    title: str = ""
    checked: bool = False
    detail: str = ""
    #: The release's published files as ``{"name", "browser_download_url",
    #: "size"}`` rows, only ever from the repository's own release, so the
    #: self-updater can pick the right one without a second request.
    assets: tuple = ()

    @property
    def headline(self) -> str:
        if not self.checked:
            return self.detail or "Could not check for updates."
        if not self.available:
            return f"You are up to date ({self.current_tag})."
        return f"Update available: {self.latest_tag}"

    def release_document(self) -> dict:
        """The subset of the GitHub release the self-updater needs."""
        return {"tag_name": self.latest_tag, "assets": [dict(row) for row in self.assets]}


class CheckFailed(RuntimeError):
    """GitHub's list could not be read; the message says why, in words for the person who asked."""


def _why(exc: BaseException) -> str:
    if web_access.certificate_problem(exc):
        return ("The secure connection to GitHub could not be checked. Look at your computer's clock, "
                "or a program that filters web traffic.")
    code = getattr(exc, "code", None)
    if code in (403, 429):
        return "GitHub is limiting requests from your network right now. Try again in an hour."
    if code is not None:
        return f"GitHub answered with error {code}. Try again in a while."
    return "No connection, or GitHub did not answer."


def _read(url: str, timeout: float) -> list:
    try:
        with web_access.open_url(
            url, user_agent=USER_AGENT, timeout=timeout,
            headers={"Accept": "application/vnd.github+json"},
        ) as response:
            payload = response.read(MAX_RESPONSE_BYTES + 1)
    except (urllib.error.URLError, http.client.HTTPException, web_access.UnsafeAddress,
            OSError, ValueError) as exc:
        raise CheckFailed(_why(exc)) from exc
    if len(payload) > MAX_RESPONSE_BYTES:
        raise CheckFailed("GitHub's answer was too long to read.")
    try:
        document = json.loads(payload.decode("utf-8", "replace"))
    except json.JSONDecodeError as exc:
        raise CheckFailed("GitHub's answer could not be read.") from exc
    if not isinstance(document, list):
        raise CheckFailed("GitHub's answer could not be read.")
    return document


def check(
    current_tag: str = BUILD_RELEASE_TAG,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    enabled: bool = True,
) -> UpdateStatus:
    """Ask GitHub for the newest release. Never raises."""

    if not enabled:
        return UpdateStatus(
            available=False, current_tag=current_tag,
            detail="Update checks are turned off.",
        )

    try:
        releases = _read(RELEASES_API, timeout)
    except CheckFailed as exc:
        return UpdateStatus(
            available=False, current_tag=current_tag, detail=str(exc),
        )

    # Drafts are not published to anyone, so they are skipped; pre-releases are
    # kept, because every beta this project ships is one.
    published = [
        item for item in releases
        if isinstance(item, dict) and not item.get("draft")
    ]
    # GitHub orders this list by creation date, which is only the same as
    # "highest release" until an older tag is re-published. Prefer the highest
    # beta number when the tags say so, and keep GitHub's own order otherwise.
    document = next(iter(published), None)
    numbered = [
        (number, item)
        for item in published
        for number in (_beta_number(str(item.get("tag_name") or "")),)
        if number is not None
    ]
    if numbered:
        document = max(numbered, key=lambda row: row[0])[1]
    if document is None:
        return UpdateStatus(
            available=False, current_tag=current_tag,
            detail="No published releases were found.",
        )

    latest = document.get("tag_name")
    if not isinstance(latest, str) or not _TAG.match(latest):
        return UpdateStatus(
            available=False, current_tag=current_tag,
            detail="GitHub returned an unexpected release.",
        )

    url = document.get("html_url")
    if not isinstance(url, str) or not url.startswith(
        "https://github.com/cruuz/2k-football-mod-tools/"
    ):
        url = RELEASES_PAGE

    title = document.get("name")
    if not isinstance(title, str):
        title = ""

    return UpdateStatus(
        available=_is_newer(latest, current_tag),
        current_tag=current_tag,
        latest_tag=latest,
        url=url,
        title=title.strip()[:200],
        checked=True,
        assets=_assets(document),
    )


#: Only files GitHub itself hosts for this repository are ever handed on.
_ASSET_HOST = "https://github.com/cruuz/2k-football-mod-tools/releases/download/"


def _assets(document: dict) -> tuple:
    rows = []
    for item in document.get("assets") or []:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        url = item.get("browser_download_url")
        size = item.get("size")
        if (isinstance(name, str) and isinstance(url, str) and url.startswith(_ASSET_HOST)
                and isinstance(size, int) and size >= 0):
            rows.append({"name": name, "browser_download_url": url, "size": size})
    return tuple(rows)
