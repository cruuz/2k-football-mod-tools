"""The published SOFTDRINK 2K28 packs: which release, which files, how large, and how to get one safely.

This is the only place that names the release.  To move the Studio to another SOFTDRINK 2K28 release, change
``RELEASE``, the file names and the sizes in ``EDITIONS`` and ``SOURCES``; the pages, links and messages follow.

How a file is fetched:

* Only from the project's own release page, over https, and only after a person pressed the button.
* The file's SHA-256 comes from the release (its ``.sha256`` file or the digest GitHub lists; when both exist they must
  agree).  Without one nothing is downloaded, and a file that does not match is not used.
* A download is written to ``<name>.2k5studio.part`` (a browser's own ``<name>.part`` is left alone).  When the connection
  breaks it goes on by itself a few times; after a cancel or an error the part stays, and the next try continues where it
  stopped.
* Free space is checked before the first byte.  A file that is already there is never overwritten or removed.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
import errno
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import sys
import threading
import urllib.error
import urllib.request

from . import platform_compat
from .image_use import publish_new

REPOSITORY = "cruuz/softdrink-2k28"
#: The release this Studio installs. A repair of it (v0.10.1, v0.10.2) is taken by itself; another release is not.
RELEASE = "v0.10"
RELEASE_PAGE = f"https://github.com/{REPOSITORY}/releases/tag/{RELEASE}"
ALL_RELEASES_PAGE = f"https://github.com/{REPOSITORY}/releases"
RELEASES_API = f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=30"
DOWNLOAD_BASE = f"https://github.com/{REPOSITORY}/releases/download/"

FULL, LITE, SOURCES = "full", "lite", "sources"


@dataclass(frozen=True)
class Edition:
    key: str
    label: str
    memory: int                 # the console memory the disc is made for
    file_name: str              # the file on the release page
    download_bytes: int         # about; shown until the release has been read, which gives the exact size
    disc_bytes: int             # about; the finished disc
    description: str


EDITIONS = {
    FULL: Edition(FULL, "Full", 128, f"SOFTDRINK-2K28-{RELEASE}.2k5patch", 2_000_000_000, 7_800_000_000,
                  "The complete game, for xemu on a computer or Steam Deck."),
    LITE: Edition(LITE, "LITE", 64, f"SOFTDRINK-2K28-{RELEASE}-LITE-64MB.2k5patch", 1_500_000_000, 7_000_000_000,
                  "For machines with 64 MB: xbased at 64 MB, an original Xbox or an Android emulator. Experimental, and "
                  "it leaves out what needs more memory."),
}
#: What Customize starts from: every edit of SOFTDRINK 2K28 as files the Build page can change.
SOURCES_FILE = Edition(SOURCES, "Editable files", 128, f"SOFTDRINK-2K28-{RELEASE}-editable-sources-optional.2k5sources",
                       410_000_000, 0, "SOFTDRINK 2K28 as editable files, for Customize.")
_FILES = {**EDITIONS, SOURCES: SOURCES_FILE}

#: What xemu must be told once: (setting, value, where).
XEMU_SETTINGS = {
    FULL: (("System Memory", "128 MiB", "Machine > Settings > System"),
           ("Flash ROM (BIOS)", "Complex 4627", "Machine > Settings > System"),
           ("Resolution scale", "2x", "View > Int. Resolution Scale, for a sharper picture")),
    LITE: (("System Memory", "64 MiB", "Machine > Settings > System"),
           ("Flash ROM (BIOS)", "the one you use now", "Machine > Settings > System"),
           ("Resolution scale", "2x", "View > Int. Resolution Scale, for a sharper picture")),
}

USER_AGENT = "2k-football-mod-tools-softdrink-pack"
CHUNK = 256 * 1024
READ_TIMEOUT = 15.0             # seconds without a byte before a try counts as broken
RETRIES = 6                     # tries in a row that bring no new byte
RETRY_WAITS = (1, 2, 4, 8, 15, 15)
SPACE_MARGIN = 200_000_000      # room left on the drive after the download
MAX_BYTES = 4 * 1024**3         # a pack is far below this; anything larger is not ours
MAX_TEXT = 4 * 1024 * 1024
ProgressSink = Callable[[str, int, int], None]


class PackError(RuntimeError):
    """A refusal in words for the page."""


class PackCancelled(PackError):
    """The person pressed Cancel."""


@dataclass(frozen=True)
class Asset:
    key: str
    tag: str
    name: str
    url: str
    size: int                   # 0: not known yet
    digest: str = ""            # from GitHub's list
    sidecar: str = ""           # the address of the .sha256 file


@dataclass(frozen=True)
class Release:
    assets: Mapping[str, Asset] = field(default_factory=dict)
    listed: bool = True         # False: GitHub's list could not be read; the names are the expected ones
    sources: tuple[Asset, ...] = ()     # every editable-files download, of the release and its repairs

    def available(self, key: str) -> bool:
        return key in self.assets

    def sources_for(self, bundle: Mapping) -> Asset | None:
        """The editable files a pack belongs to; ``bundle`` is what the pack says about them."""
        for asset in self.sources:
            if asset.name == bundle.get("name") and asset.size in (0, bundle.get("size")):
                return asset
        return None


# ------------------------------------------------------------------ words
def gigabytes(count: int) -> str:
    return f"{count / 1e9:.1f} GB"


def megabytes(count: int) -> str:
    return f"{count / 1e6:,.0f} MB"


def about(key: str) -> str:
    return f"about {gigabytes(_FILES[key].download_bytes)}"


def time_left(seconds: float) -> str:
    if seconds < 60:
        return "less than a minute left"
    minutes = round(seconds / 60)
    if minutes < 90:
        return f"about {minutes} minute{'' if minutes == 1 else 's'} left"
    return f"about {seconds / 3600:.1f} hours left"


# ------------------------------------------------------------------ the network
class _HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if req.full_url.startswith("https://") and not newurl.startswith("https://"):
            raise PackError("The download address was sent on to an unsafe place. Nothing was downloaded.")
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and "Range" in req.headers:
            new.headers["Range"] = req.headers["Range"]
        return new


def _context() -> ssl.SSLContext:
    context = ssl.create_default_context()
    if sys.platform == "darwin" and not context.get_ca_certs() and Path("/etc/ssl/cert.pem").is_file():
        # Python from python.org brings no certificates until its own installer script is run; macOS has them here.
        context.load_verify_locations("/etc/ssl/cert.pem")
    return context


def open_url(url: str, start: int = 0, timeout: float = READ_TIMEOUT):
    headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "identity"}
    if start:
        headers["Range"] = f"bytes={start}-"
    opener = urllib.request.build_opener(_HttpsOnly(), urllib.request.HTTPSHandler(context=_context()))
    return opener.open(urllib.request.Request(url, headers=headers), timeout=timeout)


def _plain(exc: BaseException, name: str) -> str:
    """Why the network said no, in words."""
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code == 404:
            return f"{name} is not on the release page (yet). Look at {RELEASE_PAGE}."
        if exc.code in (403, 429):
            return "GitHub is limiting downloads from your network right now. Try again in a while."
        if exc.code >= 500:
            return f"GitHub has a problem right now (error {exc.code}). Try again in a while."
        return f"GitHub answered with error {exc.code} for {name}."
    reason = getattr(exc, "reason", exc)
    if isinstance(reason, ssl.SSLError):
        return ("The secure connection to GitHub could not be checked. Look at your computer's clock, or a program that "
                f"filters web traffic. You can also open {RELEASE_PAGE} in your browser, download the file there and use it "
                "here with the button that says you already have it.")
    return "No connection to GitHub. Check your internet connection."


def _text(url: str, opener) -> str:
    with opener(url, 0, READ_TIMEOUT) as response:
        data = response.read(MAX_TEXT + 1)
    if len(data) > MAX_TEXT:
        raise PackError("GitHub sent an answer that is far too long.")
    return data.decode("utf-8", "replace")


def _version(tag: str) -> tuple[int, ...] | None:
    """``v0.10`` gives (0,), ``v0.10.2`` gives (2,); every other release gives None."""
    match = re.fullmatch(re.escape(RELEASE) + r"(?:\.(\d{1,3}))?", tag)
    return (int(match.group(1) or 0),) if match else None


def file_key(name: str) -> str | None:
    """Which of our files a file name is: full, lite, sources or None."""
    prefix = f"SOFTDRINK-2K28-{RELEASE}"
    if not name.startswith(prefix):
        return None
    rest = re.sub(r"^\.\d{1,3}(?![0-9A-Za-z])", "", name[len(prefix):]).lower()    # a repair: v0.10.1
    if rest[:1].isdigit():
        return None                             # v0.100 is another release
    lite = "64mb" in rest
    if rest.endswith(".2k5sources"):
        return None if lite else SOURCES
    if rest.endswith(".2k5patch"):
        return LITE if lite else FULL
    return None


def expected_release(base: str = DOWNLOAD_BASE) -> Release:
    """The release as this Studio expects it, used when GitHub's list cannot be read."""
    assets = {}
    for key, item in _FILES.items():
        url = f"{base}{RELEASE}/{item.file_name}"
        assets[key] = Asset(key, RELEASE, item.file_name, url, 0, "", url + ".sha256")
    return Release(assets, listed=False, sources=(assets[SOURCES],))


def find_release(*, api: str = RELEASES_API, base: str = DOWNLOAD_BASE, opener=open_url) -> Release:
    """Read GitHub's list and pick our files: from the newest repair of ``RELEASE`` that has each one."""
    try:
        document = json.loads(_text(api, opener))
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429) or exc.code >= 500:
            return expected_release(base)       # the list is limited per hour; the files themselves are not
        raise PackError(_plain(exc, "The list of releases")) from exc
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise PackError(_plain(exc, "The list of releases")) from exc
    found: dict[str, tuple[tuple[int, ...], Asset]] = {}
    sources = []
    for item in document if isinstance(document, list) else []:
        if not isinstance(item, dict) or item.get("draft") or _version(str(item.get("tag_name"))) is None:
            continue
        tag, version = str(item["tag_name"]), _version(str(item["tag_name"]))
        rows = {str(row.get("name")): row for row in item.get("assets") or () if isinstance(row, dict)}
        for name, row in rows.items():
            key, url, size = file_key(name), row.get("browser_download_url"), row.get("size")
            if key is None or not isinstance(url, str) or not url.startswith(base) or not isinstance(size, int) \
                    or not 0 < size <= MAX_BYTES:
                continue
            digest = re.fullmatch(r"sha256:([0-9a-f]{64})", str(row.get("digest") or ""))
            sidecar = rows.get(name + ".sha256", {}).get("browser_download_url")
            sidecar = sidecar if isinstance(sidecar, str) and sidecar.startswith(base) else ""
            asset = Asset(key, tag, name, url, size, digest.group(1) if digest else "", sidecar)
            if key == SOURCES:
                sources.append(asset)
            if key not in found or found[key][0] < version:
                found[key] = (version, asset)
    return Release({key: asset for key, (_number, asset) in found.items()}, sources=tuple(sources))


def published_sha256(asset: Asset, *, opener=open_url) -> str:
    """The file's SHA-256 from the release. Two sources must agree; none is a refusal."""
    from_file = ""
    if asset.sidecar:
        try:
            text = _text(asset.sidecar, opener)
        except (OSError, ValueError, http.client.HTTPException) as exc:
            if not asset.digest:
                raise PackError(_plain(exc, asset.name)) from exc
            text = ""
        for line in text.splitlines():
            parts = line.split()
            if parts and re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]) and (len(parts) == 1 or parts[-1].lstrip("*") == asset.name):
                from_file = parts[0].lower()
                break
    if from_file and asset.digest and from_file != asset.digest:
        raise PackError(f"The release page gives two different checksums for {asset.name}. Nothing was downloaded. "
                        "Please tell us on the Discord.")
    if not (from_file or asset.digest):
        raise PackError(f"The release page has no checksum for {asset.name} yet, so it can't be checked. Try again later.")
    return from_file or asset.digest


# ------------------------------------------------------------------ files on this computer
def _hash(path: Path, cancelled: threading.Event, progress: ProgressSink, stage: str):
    digest, done, total = hashlib.sha256(), 0, path.stat().st_size
    with open(path, "rb") as stream:
        while block := stream.read(4 * 1024 * 1024):
            if cancelled.is_set():
                raise PackCancelled("Cancelled.")
            digest.update(block)
            done += len(block)
            progress(stage, done, total)
    return digest


def existing_files(key: str, folders: Iterable[Path], size: int = 0) -> list[Path]:
    """Files of this kind already on the computer, the newest first. ``size`` (when known) must match."""
    found: dict[str, tuple[float, Path]] = {}
    for folder in folders:
        try:
            entries = list(Path(folder).iterdir())
        except OSError:
            continue
        for path in entries:
            try:
                if file_key(path.name) != key or not path.is_file():
                    continue
                info = path.stat()
            except OSError:
                continue
            if info.st_size and (not size or info.st_size == size):
                found[str(path)] = (info.st_mtime, path)
    return [path for _time, path in sorted(found.values(), key=lambda row: row[0], reverse=True)]


def same_drive(first: Path, second: Path) -> bool:
    try:
        return os.stat(first).st_dev == os.stat(second).st_dev
    except OSError:
        return False


def free_bytes(folder: Path) -> int | None:
    try:
        return shutil.disk_usage(folder).free
    except OSError:
        return None


def space_problem(folder: Path, needed: int) -> str:
    """"" when ``needed`` bytes fit into ``folder``; otherwise both numbers and what to do."""
    free = free_bytes(folder)
    if free is None:
        return f"The folder {folder} can't be used. Choose another one."
    if free >= needed:
        return ""
    return (f"Not enough free space in {folder}: it needs {gigabytes(needed)}, and {gigabytes(free)} are free. "
            "Free some space or choose a folder on another drive.")


def _unused(folder: Path, name: str) -> Path:
    stem, dot, ending = name.rpartition(".")
    for number in range(2, 100):
        candidate = folder / f"{stem} ({number}){dot}{ending}"
        if not candidate.exists():
            return candidate
    raise PackError(f"There are too many copies of {name} in {folder}. Remove some of them.")


def part_path(folder: Path, name: str) -> Path:
    """Where the unfinished download of ``name`` lies: a name of our own, because Firefox uses ``<name>.part``."""
    return Path(folder) / f"{name}.2k5studio.part"


def _part_state(state: Path) -> dict:
    try:
        value = json.loads(state.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def download(asset: Asset, folder: Path, *, progress: ProgressSink | None = None, cancelled: threading.Event | None = None,
             opener=open_url, waits=RETRY_WAITS) -> Path:
    """Get ``asset`` into ``folder`` and return the checked file; continues an earlier part of the same file."""
    progress, cancelled, folder = progress or (lambda *_a: None), cancelled or threading.Event(), Path(folder)
    wanted = published_sha256(asset, opener=opener)
    target = folder / asset.name
    if target.is_file():
        if (not asset.size or target.stat().st_size == asset.size) and \
                _hash(target, cancelled, progress, "Checking the file you already have").hexdigest() == wanted:
            return target
        target = _unused(folder, asset.name)    # somebody's other file of that name stays as it is
    part = part_path(folder, asset.name)
    state = part.with_name(part.name + ".json")
    try:
        with _only_one(part, asset.name):
            return _fetch(asset, wanted, folder, target, part, state, progress, cancelled, opener, waits)
    except OSError as exc:
        if exc.errno == errno.ENOSPC or getattr(exc, "winerror", None) in (39, 112):
            raise PackError(f"The drive with {folder} is full. The part already downloaded is kept. Free some space, then "
                            "press the button again.") from exc
        if isinstance(exc, PermissionError):
            raise PackError(f"The Studio may not write into {folder}. Choose another folder for the download, or allow the "
                            "Studio in your security program.") from exc
        raise PackError(f"The download could not be saved in {folder}: {exc.strerror or exc}") from exc


@contextmanager
def _only_one(part: Path, name: str):
    """Two open Studios wrote into the same part, and both downloads were damaged at the end.

    The lock lies in the Studio's own folder, not beside the part: a network drive may know no locks."""
    from .nfl2k5_source_cache import default_cache_root
    key = hashlib.sha256(os.fsencode(os.path.normcase(os.path.realpath(part)))).hexdigest()
    locks = default_cache_root() / "publication-locks"
    locks.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(locks / key, "a+b") as lock:      # not "wb": Windows refuses to empty a file whose first byte is locked
        try:
            platform_compat.exclusive_nonblocking_lock(lock.fileno())
        except OSError as exc:                  # Wine names no error for a held lock
            if isinstance(exc, BlockingIOError) or not exc.errno:
                raise PackError(f"Another open Studio is downloading {name} right now. Wait until it has finished, or close it, then "
                                "press the button again.") from None
        yield                                   # closing the file ends the lock


def _fetch(asset, wanted, folder, target, part, state, progress, cancelled, opener, waits) -> Path:
    done, digest, whole = 0, hashlib.sha256(), False
    if part.is_file():
        if _part_state(state).get("sha256") == wanted and (not asset.size or part.stat().st_size <= asset.size):
            digest = _hash(part, cancelled, progress, "Checking the part you already have")
            done = part.stat().st_size
            whole = digest.hexdigest() == wanted        # only its name was missing: nothing is loaded again
        else:
            part.unlink()                       # our own part of another file version
    size = done if whole else asset.size
    problem = "" if whole else space_problem(folder, max(0, size - done) + SPACE_MARGIN)
    if problem:
        raise PackError(problem)
    if _part_state(state).get("sha256") != wanted:      # not written again: a full drive would leave it empty
        state.write_text(json.dumps({"file": asset.name, "sha256": wanted}), encoding="utf-8", newline="\n")
    failures = 0
    with open(part, "ab") as output:
        while not size or done < size:
            before = done
            try:
                with opener(asset.url, done, READ_TIMEOUT) as response:
                    if done and getattr(response, "status", 200) != 206:
                        output.truncate(0)      # the server sends the whole file again
                        done, before, digest = 0, 0, hashlib.sha256()
                    length = response.headers.get("Content-Length")
                    if not size and length and length.isdigit():
                        size = done + int(length)
                        problem = space_problem(folder, size - done + SPACE_MARGIN)
                        if problem:
                            raise PackError(problem)
                    while True:
                        if cancelled.is_set():
                            raise PackCancelled("Cancelled. The part already downloaded is kept.")
                        block = response.read(CHUNK)
                        if not block:
                            break
                        if done + len(block) > (size or MAX_BYTES):
                            raise PackError(f"{asset.name} is larger than the release page says. It was not used.")
                        output.write(block)
                        digest.update(block)
                        done += len(block)
                        progress("Downloading", done, size)
                if not size:
                    break
                if done < size:
                    raise ConnectionError("the connection ended early")
            except urllib.error.HTTPError as exc:
                if exc.code == 416 and done:    # the part is longer than the file: start over
                    output.truncate(0)
                    done, digest = 0, hashlib.sha256()
                elif exc.code < 500 and exc.code != 408:
                    raise PackError(_plain(exc, asset.name)) from exc
                failures += 1
                error: BaseException = exc
            except (http.client.HTTPException, urllib.error.URLError, ConnectionError) as exc:
                failures = 0 if done > before else failures + 1
                error = exc
            except OSError as exc:
                if exc.errno in (errno.ENOSPC, errno.EACCES, errno.EPERM, errno.EIO, getattr(errno, "EDQUOT", errno.ENOSPC)) or \
                        getattr(exc, "winerror", None) in (5, 39, 112):
                    raise
                failures = 0 if done > before else failures + 1
                error = exc
            else:
                continue
            output.flush()
            if failures >= RETRIES:
                raise PackError(_plain(error, asset.name) + (" The part already downloaded is kept. Press the button again "
                                                             "to go on." if done else " Nothing was downloaded.")) from error
            progress("Waiting for the connection", done, size)
            if cancelled.wait(waits[min(failures, len(waits) - 1)]):
                raise PackCancelled("Cancelled. The part already downloaded is kept.")
        output.flush()
        os.fsync(output.fileno())
    progress("Checking the download", done, done or 1)
    if digest.hexdigest() != wanted:
        part.unlink(missing_ok=True)
        state.unlink(missing_ok=True)
        raise PackError(f"{asset.name} arrived damaged: its checksum does not match the release page. It was thrown away. "
                        "Press the button again to load it once more.")
    attempt = 0
    while True:
        try:
            publish_new(part, target)
            break
        except FileExistsError:                 # a browser saved the same file meanwhile: that one stays
            target = _unused(folder, asset.name)
        except PermissionError:                 # a virus scanner reads the 2 GB that were just written
            attempt += 1
            if attempt == 60:
                raise PackError(f"The download is complete, but another program (often a virus scanner) still has {part.name} open. "
                                "Wait a minute, then press the button again. Nothing has to be loaded twice.") from None
            progress("Checking the download", done, done or 1)
            if cancelled.wait(0.5):
                raise PackCancelled("Cancelled. The part already downloaded is kept.") from None
    state.unlink(missing_ok=True)
    return target


def check_file(path: Path, asset: Asset, *, progress: ProgressSink | None = None,
               cancelled: threading.Event | None = None, opener=open_url) -> bool:
    """Whether a file on this computer is exactly the published one."""
    path = Path(path)
    if asset.size and path.stat().st_size != asset.size:
        return False
    wanted = published_sha256(asset, opener=opener)
    return _hash(path, cancelled or threading.Event(), progress or (lambda *_a: None), "Checking the file you already have"
                 ).hexdigest() == wanted


def obtain(key: str, folder: Path, *, folders: Iterable[Path] = (), release: Release | None = None,
           bundle: Mapping | None = None, progress: ProgressSink | None = None, cancelled: threading.Event | None = None,
           find=find_release, opener=open_url, waits=RETRY_WAITS) -> tuple[Path, bool]:
    """The file for ``key`` and whether it was checked against the release page.

    A file already in ``folders`` is used when it is the published one.  Without a connection such a file is used too
    (unchecked: the installer still checks every file inside the pack).  ``bundle`` names the exact editable files a
    pack belongs to.
    """
    progress, cancelled = progress or (lambda *_a: None), cancelled or threading.Event()
    places = [Path(folder), *folders]
    try:
        progress("Asking the release page", 0, 0)
        release = release or find(opener=opener)
        asset = release.sources_for(bundle) if bundle else release.assets.get(key)
        if asset is None:
            raise PackError(f"{_FILES[key].label} is not available yet on the release page: {RELEASE_PAGE}")
        for path in existing_files(key, places, asset.size):
            if check_file(path, asset, progress=progress, cancelled=cancelled, opener=opener):
                return path, True
        return download(asset, Path(folder), progress=progress, cancelled=cancelled, opener=opener, waits=waits), True
    except PackCancelled:
        raise
    except PackError:
        size = bundle.get("size", 0) if bundle else 0
        for path in existing_files(key, places, size) if release is None else ():
            return path, False
        raise
