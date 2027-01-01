"""Getting the SOFTDRINK 2K28 pack: the release list, the download and everything that can go wrong with it.

Every test talks to a small server on 127.0.0.1; nothing here reaches the internet.
"""
from __future__ import annotations

import errno
import atexit
import functools
import hashlib
import io
import json
import os
import shutil
from collections import namedtuple
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import unittest
from unittest import mock
import zipfile

from mod_editor.core import softdrink_pack as sp

BODY = bytes(range(256)) * 6000          # 1.5 MB, six blocks
SHA = hashlib.sha256(BODY).hexdigest()
FULL_NAME = sp.EDITIONS[sp.FULL].file_name
LITE_NAME = sp.EDITIONS[sp.LITE].file_name
SOURCES_NAME = sp.SOURCES_FILE.file_name
OLD_SOURCES_NAME = f"SOFTDRINK-2K28-{sp.RELEASE}-editable-sources-optional.2k5sources"       # v0.10's, on its page
Usage = namedtuple("Usage", "total used free")
#: The discs the published v0.10 packs make (their manifests' result.sha256, read from the files on GitHub, 12/31).
V010_DISC = "ddd2733ba971f9d1fe37b53f2a339faca521279bd509dc81f8bd0753c4e0157a"
V010_LITE_DISC = "5dd8bdc0465bf40ea817ab877760744f75245afac303b6089a51eaeae9ad0014"
REPAIR_DISC = hashlib.sha256(b"a disc of the repair").hexdigest()
_PACKS = Path(tempfile.mkdtemp(prefix="softdrink-pack-tests-"))
atexit.register(shutil.rmtree, _PACKS, True)


@functools.lru_cache(maxsize=None)
def real_pack(memory: int, redskins: bool, filler: bytes) -> bytes:
    """A tiny real SOFTDRINK pack (format 3, made by the exporter from two small discs): what the installer itself would
    read. ``filler`` makes its disc, so packs of one filler make the same disc whatever their options."""
    from mod_editor.core import modpack_files as files, xdvdfs_compact
    from test_modpack_files import image
    root = _PACKS / hashlib.sha256(repr((memory, redskins, filler)).encode()).hexdigest()[:16]
    root.mkdir()
    base = image(root / "base.iso", {"default.xbe": b"XBEHsynthetic", "art": b"old"})
    raw = image(root / "raw.iso", {"default.xbe": b"XBEHsynthetic", "art": b"new " + filler})
    xdvdfs_compact.compact_copy(raw, root / "built.iso")
    overrides = {"keep_washington_redskins": redskins, **({"console_memory": 64} if memory == 64 else {})}
    files.export(base, root / "built.iso", root / "pack.2k5patch", name="SOFTDRINK 2K28", require_retail=False, source_assets={},
                 recipe=dict(schema="softdrink_sources/v1", preset="softdrink_experimental", overrides=overrides))
    return (root / "pack.2k5patch").read_bytes()


def disc_of(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return json.loads(archive.read("manifest.json"))["result"]["sha256"]


@functools.lru_cache(maxsize=None)
def current() -> dict:
    """The discs the four v0.10.1 packs make, as their records (CURRENT_DISC_NAMES) name them: here the tiny real packs'."""
    return {key: disc_of(pack_for(key)) for key in sp.CURRENT_DISC_NAMES}


def pack_making(disc_sha256: str, filler: bytes = b"", *, redskins: bool = False, memory: int = 128) -> bytes:
    """A small pack file whose manifest says which disc it makes, whether its recipe keeps the Washington Redskins and its
    console memory: all the automatic install reads of it."""
    buffer = io.BytesIO()
    overrides = {"keep_washington_redskins": redskins, **({"console_memory": 64} if memory == 64 else {})}
    document = {"format": 3, "result": {"size": 1, "sha256": disc_sha256},
                "recipe": {"schema": "softdrink_sources/v1", "overrides": overrides}}
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(document))
        archive.writestr("payload.bin", BODY + filler)
    return buffer.getvalue()


def pack_for(key: str, disc_sha256: str | None = None, filler: bytes = b"", *, redskins: bool | None = None) -> bytes:
    """One of the four game packs: a tiny real pack that makes the disc of its record (current()), with its console memory
    and (unless given) its Redskins choice; with ``disc_sha256`` a stand-in whose manifest names that disc."""
    memory = 64 if key in (sp.LITE, sp.LITE_REDSKINS) else 128
    redskins = sp.is_redskins(key) if redskins is None else redskins
    if disc_sha256 is not None:
        return pack_making(disc_sha256, filler, redskins=redskins, memory=memory)
    return real_pack(memory, redskins, key.encode() + filler)


class FakeRelease:
    """A release page on this computer; ``files`` maps "tag/name" to bytes."""

    def __init__(self):
        self.files, self.releases, self.requests = {}, [], []
        self.api_status, self.break_after, self.ignore_range, self.status = 200, [], False, {}
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):
                outer.requests.append((self.path, self.headers.get("Range")))
                if self.path == "/api":
                    body = json.dumps(outer.releases).encode()
                    self.send_response(outer.api_status)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                name = self.path.removeprefix("/dl/")
                body, status = outer.files.get(name), outer.status.get(name, 200)
                if body is None or status != 200:
                    self.send_error(404 if body is None else status)
                    return
                start, ranged = 0, self.headers.get("Range")
                if ranged and not outer.ignore_range:
                    start = int(ranged.removeprefix("bytes=").rstrip("-"))
                    if start >= len(body):
                        self.send_error(416)
                        return
                self.send_response(206 if start else 200)
                self.send_header("Content-Length", str(len(body) - start))
                self.end_headers()
                piece = body[start:]
                if outer.break_after and not name.endswith(".sha256"):
                    piece = piece[:outer.break_after.pop(0)]
                self.wfile.write(piece)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server.server_port}/"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def add(self, tag, name, body=BODY, *, digest=True, sidecar=True, sidecar_sha=None, size=None):
        entry = next((row for row in self.releases if row["tag_name"] == tag), None)
        if entry is None:
            entry = {"tag_name": tag, "draft": False, "assets": []}
            self.releases.append(entry)
        sha = hashlib.sha256(body).hexdigest()
        self.files[f"{tag}/{name}"] = body
        entry["assets"].append({"name": name, "size": len(body) if size is None else size,
                                "browser_download_url": f"{self.base}dl/{tag}/{name}",
                                "digest": f"sha256:{sha}" if digest else None})
        if sidecar:
            text = f"{sidecar_sha or sha}  {name}\n".encode()
            self.files[f"{tag}/{name}.sha256"] = text
            entry["assets"].append({"name": name + ".sha256", "size": len(text), "digest": None,
                                    "browser_download_url": f"{self.base}dl/{tag}/{name}.sha256"})

    def find(self, opener=sp.open_url):
        return sp.find_release(api=self.base + "api", base=self.base + "dl/", opener=opener)

    def downloads(self):
        return [row for row in self.requests if row[0].endswith((".2k5patch", ".2k5sources"))]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class PackCase(unittest.TestCase):
    def setUp(self):
        current_ = mock.patch.object(sp, "current_disc_sums", return_value=dict(current()))     # the v0.10.1 records
        current_.start()
        self.addCleanup(current_.stop)
        self.page = FakeRelease()
        self.addCleanup(self.page.close)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.part = sp.part_path(self.folder, FULL_NAME)

    def get(self, key=sp.FULL, **options):
        options.setdefault("waits", (0,))
        options.setdefault("find", self.page.find)
        return sp.obtain(key, self.folder, **options)


class ReleaseList(PackCase):
    def test_one_place_names_the_release(self):
        for item in (*sp.EDITIONS.values(), sp.SOURCES_FILE):
            self.assertIn(sp.RELEASE, item.file_name)
            self.assertEqual(sp.file_key(item.file_name), item.key)
        self.assertTrue(sp.RELEASE_PAGE.endswith("/" + sp.PACK_RELEASE))
        self.assertTrue(sp.SOURCES_PAGE.endswith("/" + sp.SOURCES_RELEASE))

    def test_file_names(self):
        stem = f"SOFTDRINK-2K28-{sp.RELEASE}"
        for name, key in ((f"{stem} (1).2k5patch", sp.FULL), (f"{stem}.1.2k5patch", sp.FULL), (f"{stem}-64MB (2).2k5patch", sp.LITE),
                          (f"{stem}0.2k5patch", None), (f"{stem}.2k5patch.part", None), (f"{stem}.2k5patch.sha256", None),
                          ("SOFTDRINK-2K28-v0.9.2k5patch", None), ("other.2k5patch", None)):
            with self.subTest(name):
                self.assertEqual(sp.file_key(name), key)

    def test_repairs_are_taken_and_other_releases_are_not(self):
        self.page.add("v0.9", "SOFTDRINK-2K28-v0.9.2k5patch")
        self.page.add("v0.11", "SOFTDRINK-2K28-v0.11.2k5patch")
        self.page.add(sp.RELEASE, FULL_NAME)
        self.page.add(sp.RELEASE, LITE_NAME)
        self.page.add(sp.RELEASE + ".2", f"SOFTDRINK-2K28-{sp.RELEASE}.2.2k5patch")
        self.page.add(sp.RELEASE + ".1", f"SOFTDRINK-2K28-{sp.RELEASE}.1.2k5patch")
        found = self.page.find()
        self.assertEqual(found.assets[sp.FULL].tag, sp.RELEASE + ".2")
        self.assertEqual(found.assets[sp.LITE].tag, sp.RELEASE)

    def test_a_missing_edition_is_not_replaced_by_an_older_one(self):
        self.page.add("v0.9", "SOFTDRINK-2K28-v0.9-64MB.2k5patch")
        self.page.add(sp.RELEASE, FULL_NAME)
        self.assertFalse(self.page.find().available(sp.LITE))
        with self.assertRaisesRegex(sp.PackError, "LITE is not available yet"):
            self.get(sp.LITE)
        self.assertEqual(self.page.downloads(), [])

    def test_drafts_and_strange_addresses_are_ignored(self):
        self.page.add(sp.RELEASE, FULL_NAME)
        self.page.releases[0]["assets"][0]["browser_download_url"] = "https://example.org/x.2k5patch"
        self.assertFalse(self.page.find().available(sp.FULL))
        self.page.releases[0]["draft"] = True
        self.assertEqual(self.page.find().assets, {})

    def test_a_limited_list_falls_back_to_the_known_names(self):
        self.page.add(sp.PACK_RELEASE, FULL_NAME)
        self.page.api_status = 403
        self.assertFalse(self.page.find().listed)
        path, checked = self.get()
        self.assertTrue(checked)
        self.assertEqual(path.read_bytes(), BODY)

    def test_editable_files_are_the_ones_the_pack_names(self):
        self.page.add(sp.RELEASE, SOURCES_NAME)
        self.page.add(sp.RELEASE + ".1", f"SOFTDRINK-2K28-{sp.RELEASE}.1-editable-sources-optional.2k5sources", BODY + b"new")
        path, _checked = self.get(sp.SOURCES, bundle={"name": SOURCES_NAME, "size": len(BODY), "sha256": SHA})
        self.assertEqual(path.name, SOURCES_NAME)


class Fallback(PackCase):
    """hf811 (Studio RC117): when GitHub's list cannot be read, the Studio fell back to fixed names under v0.10, the packs of
    v0.10 itself, and quietly made a v0.10 disc after v0.10.1 was out. The fallback now names the packs of PACK_RELEASE (the
    one constant) and the editable files of SOURCES_RELEASE, exactly what the published list gives."""

    def publish(self):
        """The release page as it is published: the release with both packs and the editable files, the repair with both packs
        and (12/31) both Redskins packs."""
        for tag in dict.fromkeys((sp.RELEASE, sp.SOURCES_RELEASE, sp.PACK_RELEASE)):
            if tag == sp.RELEASE:
                self.page.add(tag, OLD_SOURCES_NAME, BODY + b"old sources")
            if tag == sp.SOURCES_RELEASE:
                self.page.add(tag, SOURCES_NAME, BODY + b"sources")
            self.page.add(tag, f"SOFTDRINK-2K28-{tag}.2k5patch", BODY + tag.encode())
            self.page.add(tag, f"SOFTDRINK-2K28-{tag}-LITE-64MB.2k5patch", BODY + tag.encode() + b"lite")
            if tag == sp.PACK_RELEASE:
                self.page.add(tag, f"SOFTDRINK-2K28-Redskins-{tag}.2k5patch", BODY + tag.encode() + b"redskins")
                self.page.add(tag, f"SOFTDRINK-2K28-Redskins-{tag}-LITE-64MB.2k5patch", BODY + tag.encode() + b"redskins lite")

    def test_one_constant_names_the_packs_the_release_and_the_editable_files(self):
        self.assertEqual(sp.PACK_RELEASE, "v0.10.1")      # hotfix 81.1; the next release changes this line and its test
        self.assertIsNotNone(sp._version(sp.PACK_RELEASE), "PACK_RELEASE must be RELEASE or a repair of it")
        self.assertTrue(sp.PACK_RELEASE == sp.RELEASE or sp.PACK_RELEASE.startswith(sp.RELEASE + "."))
        self.assertEqual(sp.SOURCES_RELEASE, sp.PACK_RELEASE)      # 12/31: the roster update brings its own editable files
        for item in sp.EDITIONS.values():
            self.assertTrue(item.file_name.startswith(f"SOFTDRINK-2K28-{sp.PACK_RELEASE}"), item.file_name)
        self.assertEqual(sp.SOURCES_FILE.file_name, "SOFTDRINK-2K28-Sources-v0.10.1-editable-optional.2k5sources")

    def test_a_limited_or_failing_list_names_the_repair_packs_and_the_release_editable_files(self):
        self.publish()
        for status in (403, 429, 500, 502, 503):
            with self.subTest(status=status):
                self.page.api_status = status
                found = self.page.find()
                self.assertFalse(found.listed)
                self.assertEqual({key: (asset.tag, asset.name) for key, asset in found.assets.items()},
                                 {sp.FULL: (sp.PACK_RELEASE, f"SOFTDRINK-2K28-{sp.PACK_RELEASE}.2k5patch"),
                                  sp.LITE: (sp.PACK_RELEASE, f"SOFTDRINK-2K28-{sp.PACK_RELEASE}-LITE-64MB.2k5patch"),
                                  sp.FULL_REDSKINS: (sp.PACK_RELEASE, f"SOFTDRINK-2K28-Redskins-{sp.PACK_RELEASE}.2k5patch"),
                                  sp.LITE_REDSKINS: (sp.PACK_RELEASE,
                                                     f"SOFTDRINK-2K28-Redskins-{sp.PACK_RELEASE}-LITE-64MB.2k5patch"),
                                  sp.SOURCES: (sp.SOURCES_RELEASE, SOURCES_NAME)})
                self.assertEqual([asset.name for asset in found.sources], [sp.SOURCES_FILE.file_name])
        path, checked = self.get(sp.LITE)
        self.assertTrue(checked)
        self.assertEqual(path.read_bytes(), BODY + sp.PACK_RELEASE.encode() + b"lite")

    def test_the_fallback_names_exactly_what_the_published_list_gives(self):
        self.publish()
        listed = self.page.find()
        self.assertTrue(listed.listed)
        fallback = sp.expected_release(self.page.base + "dl/")
        self.assertEqual(set(fallback.assets), set(listed.assets))
        for key, asset in listed.assets.items():
            with self.subTest(key=key):
                self.assertEqual((fallback.assets[key].tag, fallback.assets[key].name, fallback.assets[key].url),
                                 (asset.tag, asset.name, asset.url))
                self.assertEqual(fallback.assets[key].sidecar, asset.url + ".sha256")
        self.assertIn(fallback.assets[sp.SOURCES].name, [asset.name for asset in listed.sources])
        self.page.api_status = 429
        for key in (sp.FULL, sp.LITE):
            with self.subTest(download=key):
                path, _checked = self.get(key)
                self.assertEqual(path.read_bytes(), self.page.files[f"{listed.assets[key].tag}/{listed.assets[key].name}"])

    def test_no_released_disc_is_newer_than_the_packs_the_fallback_names(self):
        """The next repair cannot forget the constant: its disc records (Check my SOFTDRINK disc) are made before the release."""
        import re
        discs = json.loads((Path(sp.__file__).resolve().parents[2] / "data" / "nfl2k5_released_discs.json").read_text())["discs"]
        named = [m.group(1) for d in discs for m in [re.fullmatch(r"SOFTDRINK 2K28 (v\d+\.\d+(?:\.\d{1,3})?)(?: .*)?", d["name"])] if m]
        self.assertIn(sp.RELEASE, named)
        family = [v for v in named if sp._version(v) is not None]
        self.assertLessEqual(max(sp._version(v) for v in family), sp._version(sp.PACK_RELEASE), family)


class NeverOlder(PackCase):
    """hf811 (Astra review, finding 7): the automatic install never takes a game pack older than PACK_RELEASE by itself, from
    the list or from the files already downloaded; without one it shows the real error of the lookup. A file the person
    chooses by hand and the editable files are not limited."""
    OLD = f"SOFTDRINK-2K28-{sp.RELEASE}.2k5patch"
    OLD_LITE = f"SOFTDRINK-2K28-{sp.RELEASE}-LITE-64MB.2k5patch"

    def setUp(self):
        super().setUp()
        self.assertNotEqual(sp.PACK_RELEASE, sp.RELEASE, "these cases need PACK_RELEASE to be a repair")

    def test_the_floor_by_file_name(self):
        for name, ok in ((self.OLD, False), (self.OLD_LITE, False), (self.OLD.replace(".2k5patch", " (1).2k5patch"), False),
                         (FULL_NAME, True), (LITE_NAME, True), (FULL_NAME.replace(".2k5patch", " (2).2k5patch"), True),
                         (f"SOFTDRINK-2K28-{sp.RELEASE}.9.2k5patch", True)):
            with self.subTest(name):
                self.assertEqual(sp.current_enough(sp.file_key(name), name), ok)
        self.assertTrue(sp.current_enough(sp.SOURCES, SOURCES_NAME))

    def test_the_list_never_gives_an_older_pack(self):
        self.page.add(sp.RELEASE, self.OLD, BODY + b"old")
        self.page.add(sp.RELEASE, self.OLD_LITE, BODY + b"old lite")
        self.page.add(sp.RELEASE, SOURCES_NAME, BODY + b"sources")
        self.page.add(sp.PACK_RELEASE, FULL_NAME)          # the repair, its LITE not (yet) there
        found = self.page.find()
        self.assertEqual((found.assets[sp.FULL].tag, found.assets[sp.FULL].name), (sp.PACK_RELEASE, FULL_NAME))
        self.assertFalse(found.available(sp.LITE))
        self.assertEqual(found.assets[sp.SOURCES].name, SOURCES_NAME)
        with self.assertRaisesRegex(sp.PackError, "LITE is not available yet"):
            self.get(sp.LITE)
        self.assertEqual(self.page.downloads(), [])

    def test_a_failing_lookup_with_only_the_older_pack_downloaded_shows_the_error(self):
        for name in (self.OLD, self.OLD_LITE):
            (self.folder / name).write_bytes(BODY)

        def failing(**_options):
            raise sp.PackError("The list of releases could not be read: the secure connection to GitHub could not be checked.")
        for key in (sp.FULL, sp.LITE):
            with self.subTest(key=key), self.assertRaisesRegex(sp.PackError, "secure connection to GitHub"):
                self.get(key, find=failing)

    def test_a_failing_lookup_takes_the_repair_already_downloaded_never_the_older_one(self):
        repair, older = self.folder / FULL_NAME, self.folder / self.OLD
        repair.write_bytes(pack_for(sp.FULL))      # a real pack: the automatic install reads it as the installer does
        older.write_bytes(pack_making(REPAIR_DISC, b"newer on disk"))
        import os
        os.utime(repair, (1_000_000_000, 1_000_000_000))      # the older pack is the newest file of the folder
        self.assertEqual(sp.existing_files(sp.FULL, [self.folder])[0], older)

        def offline(**_options):
            raise sp.PackError("No connection to GitHub.")
        self.assertEqual(self.get(find=offline), (repair, False))


class RenamedOlder(PackCase):
    """hf811 (Astra delta review, findings 1 and 2): a pack picked by itself is never an older release under a new name (its
    manifest's result is an older released disc), and when the list lacks an edition, obtain() takes the same local file the
    Install page offers."""
    OLD_LITE = f"SOFTDRINK-2K28-{sp.RELEASE}-LITE-64MB.2k5patch"

    @staticmethod
    def offline(**_options):
        raise sp.PackError("The list of releases could not be read: the secure connection to GitHub could not be checked.")

    def test_the_older_released_discs_are_known(self):
        older = sp.older_disc_sums()
        self.assertEqual(older.get(V010_DISC), "SOFTDRINK 2K28 v0.10")
        self.assertEqual(older.get(V010_LITE_DISC), "SOFTDRINK 2K28 v0.10 LITE")
        records = json.loads(sp.RELEASED_DISCS.read_text(encoding="utf-8"))["discs"]
        for disc in records:
            with self.subTest(disc["name"]):
                self.assertEqual(disc["image_sha256"].lower() in older, sp._release_number(disc["name"]) < (0, 10, 1))

    def test_a_renamed_v010_full_or_lite_is_skipped_and_the_real_error_shown(self):
        for key, name, disc in ((sp.FULL, FULL_NAME, V010_DISC), (sp.LITE, LITE_NAME, V010_LITE_DISC)):
            with self.subTest(key=key):
                path = self.folder / name
                path.write_bytes(pack_for(key, disc))
                self.assertTrue(sp.current_enough(key, name), "the name alone says repair")
                self.assertEqual(sp.older_release_in(path), "SOFTDRINK 2K28 v0.10" + (" LITE" if key == sp.LITE else ""))
                self.assertIsNone(sp.local_pack(key, [self.folder]))
                with self.assertRaisesRegex(sp.PackError, "secure connection to GitHub"):
                    self.get(key, find=self.offline)

    def test_a_genuine_v0101_file_still_passes(self):
        for key, name in ((sp.FULL, FULL_NAME), (sp.LITE, LITE_NAME)):
            with self.subTest(key=key):
                path = self.folder / name
                path.write_bytes(pack_for(key))
                self.assertIsNone(sp.older_release_in(path))
                self.assertEqual(sp.local_pack(key, [self.folder]), path)
                self.assertEqual(self.get(key, find=self.offline), (path, False))

    def test_the_genuine_file_wins_over_a_newer_renamed_older_one(self):
        genuine, renamed = self.folder / FULL_NAME, self.folder / FULL_NAME.replace(".2k5patch", " (1).2k5patch")
        genuine.write_bytes(pack_for(sp.FULL))
        renamed.write_bytes(pack_making(V010_DISC, b"newer on disk"))
        os.utime(genuine, (1_000_000_000, 1_000_000_000))
        self.assertEqual(sp.existing_files(sp.FULL, [self.folder])[0], renamed)
        self.assertEqual(self.get(find=self.offline), (genuine, False))

    def test_a_list_without_this_edition_takes_the_correct_local_file(self):
        self.page.add(sp.RELEASE, self.OLD_LITE, pack_for(sp.LITE, V010_LITE_DISC))      # only the old LITE is listed
        self.page.add(sp.PACK_RELEASE, FULL_NAME)
        self.assertFalse(self.page.find().available(sp.LITE))
        local = self.folder / LITE_NAME
        local.write_bytes(pack_for(sp.LITE))
        self.assertEqual(self.get(sp.LITE), (local, False))
        self.assertEqual(self.page.downloads(), [])

    def test_a_list_without_this_edition_and_only_a_renamed_older_file_keeps_its_error(self):
        self.page.add(sp.RELEASE, self.OLD_LITE, pack_for(sp.LITE, V010_LITE_DISC))
        self.page.add(sp.PACK_RELEASE, FULL_NAME)
        (self.folder / LITE_NAME).write_bytes(pack_for(sp.LITE, V010_LITE_DISC))
        with self.assertRaisesRegex(sp.PackError, "LITE is not available yet"):
            self.get(sp.LITE)
        self.assertEqual(self.page.downloads(), [])

    def test_a_listed_file_that_makes_an_older_disc_is_refused(self):
        self.page.add(sp.PACK_RELEASE, FULL_NAME, pack_making(V010_DISC))
        with self.assertRaisesRegex(sp.PackError, "makes the disc of SOFTDRINK 2K28 v0.10, not of v0.10.1"):
            self.get()
        # a second try finds the same file already downloaded and still refuses it
        with self.assertRaisesRegex(sp.PackError, "makes the disc of SOFTDRINK 2K28 v0.10,"):
            self.get()

    def test_the_manifest_is_read_once_per_file_and_change_and_a_failed_read_is_not_kept(self):
        path = self.folder / FULL_NAME
        path.write_bytes(b"not a zip yet")
        sp._FACTS.clear()
        reads = []
        real = sp._read_facts
        with mock.patch.object(sp, "_read_facts", side_effect=lambda p: reads.append(p) or real(p)):
            self.assertIsNone(sp.pack_facts(path))
            self.assertIsNone(sp.pack_facts(path))
            self.assertEqual(len(reads), 2, "a file that could not be read is read again")
            path.write_bytes(pack_for(sp.FULL))
            os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 1_000_000_000))
            for _ in range(3):
                self.assertEqual(sp.local_pack(sp.FULL, [self.folder]), path)
            self.assertEqual(len(reads), 3)
        path.write_bytes(pack_making(V010_DISC))
        os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 2_000_000_000))
        self.assertEqual(sp.older_release_in(path), "SOFTDRINK 2K28 v0.10")
        self.assertIsNone(sp.local_pack(sp.FULL, [self.folder]))


class StrictLocal(PackCase):
    """hf811 (Astra review of 4f7b8dfef, findings 2 to 4): a file is taken by itself only when its manifest can be read and
    says what it is; one that can't be read never hides a good copy, and nothing crashes on a damaged file."""

    @staticmethod
    def offline(**_options):
        raise sp.PackError("No connection to GitHub.")

    def test_a_newer_unreadable_copy_does_not_hide_a_good_one(self):
        good, bad = self.folder / FULL_NAME, self.folder / FULL_NAME.replace(".2k5patch", " (1).2k5patch")
        good.write_bytes(pack_for(sp.FULL))
        bad.write_bytes(b"PK\x03\x04 broken download")
        os.utime(good, (1_000_000_000, 1_000_000_000))
        self.assertEqual(sp.existing_files(sp.FULL, [self.folder])[0], bad)
        self.assertEqual(self.get(find=self.offline), (good, False))

    def test_a_full_pack_under_the_lite_name_is_not_taken_for_lite(self):
        (self.folder / LITE_NAME).write_bytes(pack_for(sp.FULL))
        self.assertIsNone(sp.local_pack(sp.LITE, [self.folder]))
        (self.folder / FULL_NAME).write_bytes(pack_for(sp.LITE))
        self.assertIsNone(sp.local_pack(sp.FULL, [self.folder]))
        with self.assertRaisesRegex(sp.PackError, "No connection"):
            self.get(sp.LITE, find=self.offline)

    def test_damaged_manifests_are_no_candidates_and_raise_nothing(self):
        def zipped(document, *, method=zipfile.ZIP_DEFLATED):
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w", method) as archive:
                archive.writestr("manifest.json", document)
            return buffer.getvalue()
        good = zipped(json.dumps({"format": 3, "result": {"sha256": REPAIR_DISC}, "recipe": {"overrides": {}}}))
        cases = {
            "not a zip": b"x" * 100,
            "broken json": zipped("{not json"),
            "format 1": zipped(json.dumps({"format": 1, "result": {"sha256": REPAIR_DISC}})),
            "no result": zipped(json.dumps({"format": 3})),
            "bad digest": zipped(json.dumps({"format": 3, "result": {"sha256": "abc"}})),
            "a list": zipped("[1, 2]"),
            "damaged deflate": good[:40] + bytes(b ^ 0x5A for b in good[40:60]) + good[60:],
            "encrypted flag": (lambda at: good[:at] + bytes([good[at] | 1]) + good[at + 1:])(good.index(b"PK\x01\x02") + 8),
        }
        for label, data in cases.items():
            with self.subTest(label):
                path = self.folder / FULL_NAME
                path.write_bytes(data)
                sp._FACTS.clear()
                self.assertIsNone(sp.pack_facts(path))
                self.assertIsNone(sp.local_pack(sp.FULL, [self.folder]))
                self.assertIsNone(sp.older_release_in(path))

    def test_without_the_record_of_released_discs_no_game_pack_is_taken_by_itself(self):
        (self.folder / FULL_NAME).write_bytes(pack_for(sp.FULL))
        (self.folder / SOURCES_NAME).write_bytes(BODY)
        with mock.patch.object(sp, "RELEASED_DISCS", self.folder / "missing.json"):
            self.assertIsNone(sp.older_disc_sums())
            self.assertIsNone(sp.local_pack(sp.FULL, [self.folder]))
            self.assertEqual(sp.local_pack(sp.SOURCES, [self.folder]), self.folder / SOURCES_NAME)
            with self.assertRaisesRegex(sp.PackError, "No connection"):
                self.get(find=self.offline)
        self.assertEqual(sp.local_pack(sp.FULL, [self.folder]), self.folder / FULL_NAME)

    def test_a_pack_of_a_disc_no_record_names_is_not_taken_under_the_current_name(self):
        """Astra (second review): a v0.7 pack is in no record of older discs; renamed, it was taken offline."""
        (self.folder / FULL_NAME).write_bytes(pack_making(hashlib.sha256(b"a v0.7 disc").hexdigest()))
        self.assertIsNone(sp.older_release_in(self.folder / FULL_NAME))
        self.assertIsNone(sp.local_pack(sp.FULL, [self.folder]))
        with self.assertRaisesRegex(sp.PackError, "No connection"):
            self.get(find=self.offline)

    def test_without_a_record_of_this_release_no_game_pack_is_taken_by_itself(self):
        (self.folder / FULL_NAME).write_bytes(pack_for(sp.FULL))
        with mock.patch.object(sp, "current_disc_sums", return_value={}):
            self.assertIsNone(sp.local_pack(sp.FULL, [self.folder]))
        self.assertEqual(sp.local_pack(sp.FULL, [self.folder]), self.folder / FULL_NAME)

    def test_a_copy_missing_its_payload_or_with_an_encrypted_or_doubled_member_is_no_candidate(self):
        def zipped(members):
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as archive:
                for name, data in members:
                    archive.writestr(name, data)
            return buffer.getvalue()
        manifest = json.dumps({"format": 3, "result": {"sha256": REPAIR_DISC}, "recipe": {"overrides": {}}})
        good = zipped([("manifest.json", manifest), ("payload.bin", b"x")])
        second = good.rindex(b"PK\x01\x02") + 8             # the payload's central directory flag
        cases = {"no payload": zipped([("manifest.json", manifest)]),
                 "payload encrypted": good[:second] + bytes([good[second] | 1]) + good[second + 1:]}
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            cases["a member twice"] = zipped([("manifest.json", manifest), ("payload.bin", b"x"), ("payload.bin", b"y")])
        good_copy = self.folder / FULL_NAME
        for label, data in cases.items():
            with self.subTest(label):
                bad = self.folder / FULL_NAME.replace(".2k5patch", " (1).2k5patch")
                bad.write_bytes(data)
                good_copy.write_bytes(pack_for(sp.FULL))
                os.utime(good_copy, (1_000_000_000, 1_000_000_000))
                sp._FACTS.clear()
                self.assertIsNone(sp.pack_facts(bad))
                self.assertEqual(sp.local_pack(sp.FULL, [self.folder]), good_copy)

    def test_an_unreadable_listed_copy_does_not_stop_the_install(self):
        data = pack_for(sp.FULL)
        self.page.add(sp.PACK_RELEASE, FULL_NAME, data)
        for locked in (self.folder / FULL_NAME.replace(".2k5patch", " (1).2k5patch"), self.folder / FULL_NAME):
            locked.write_bytes(data)          # Astra (third review): under the published name too, which download() looks at
        real, locked_ones = sp._hash, {self.folder / FULL_NAME.replace(".2k5patch", " (1).2k5patch"), self.folder / FULL_NAME}

        def hashing(path, *args):
            if Path(path) in locked_ones:
                raise PermissionError(13, "in use by another program", str(path))
            return real(path, *args)
        with mock.patch.object(sp, "_hash", side_effect=hashing):
            path, checked = self.get()
        self.assertTrue(checked)
        self.assertNotIn(path, locked_ones)                 # a new copy beside them, both kept as they are
        self.assertEqual(path.read_bytes(), data)
        self.assertTrue(all(p.read_bytes() == data for p in locked_ones))

    def test_the_memory_is_read_as_the_studio_reads_it(self):
        path = self.folder / LITE_NAME
        document = {"format": 3, "result": {"sha256": current()[sp.LITE]}, "recipe": {"overrides": {"console_memory": 64.0}}}
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("manifest.json", json.dumps(document))
            archive.writestr("payload.bin", b"x")
        path.write_bytes(buffer.getvalue())
        facts = sp.pack_facts(path)
        self.assertTrue(facts is None or facts.memory == 128)   # 64.0 is no console memory (nfl2k5_console_memory.of)
        self.assertIsNone(sp.local_pack(sp.LITE, [self.folder]))

    def test_offline_a_packs_bundle_never_takes_v010s_editable_files(self):
        (self.folder / OLD_SOURCES_NAME).write_bytes(BODY)
        with self.assertRaisesRegex(sp.PackError, "No connection"):
            self.get(sp.SOURCES, find=self.offline, bundle={"name": OLD_SOURCES_NAME, "size": 0})
        (self.folder / SOURCES_NAME).write_bytes(BODY)
        self.assertEqual(self.get(sp.SOURCES, find=self.offline, bundle={"name": SOURCES_NAME, "size": 0}),
                         (self.folder / SOURCES_NAME, False))

    def test_a_published_name_whose_file_can_not_even_be_looked_at_gets_a_new_copy_beside_it(self):
        data = pack_for(sp.FULL)
        self.page.add(sp.PACK_RELEASE, FULL_NAME, data)
        (self.folder / FULL_NAME).write_bytes(b"in use")
        real = Path.is_file

        def is_file(path):
            if path == self.folder / FULL_NAME:
                raise PermissionError(13, "no access", str(path))
            return real(path)
        with mock.patch.object(Path, "is_file", is_file), mock.patch.object(sp, "existing_files", return_value=[]):
            path, checked = self.get()
        self.assertTrue(checked)
        self.assertNotEqual(path.name, FULL_NAME)
        self.assertEqual(path.read_bytes(), data)
        self.assertEqual((self.folder / FULL_NAME).read_bytes(), b"in use")

    def test_the_flag_is_read_from_the_overrides_as_the_build_reads_it(self):
        self.assertTrue(sp.recipe_redskins({"overrides": {"keep_washington_redskins": True}}))
        self.assertFalse(sp.recipe_redskins({"keep_washington_redskins": True, "overrides": {}}))
        self.assertFalse(sp.recipe_redskins({"overrides": {"keep_washington_redskins": "yes"}}))
        self.assertFalse(sp.recipe_redskins(None))



class ReleaseRecords(unittest.TestCase):
    """The real data/nfl2k5_released_discs.json, nothing mocked (Astra, fourth review)."""

    def test_the_records_name_the_four_discs_of_this_release_or_none(self):
        """The release adds four records, named as CURRENT_DISC_NAMES; all four or (before it) none of them."""
        self.assertEqual(sorted(sp.CURRENT_DISC_NAMES.values()),
                         sorted(f"SOFTDRINK 2K28 {sp.PACK_RELEASE}{end}" for end in ("", " LITE", " Redskins", " Redskins LITE")))
        names = {disc["name"] for disc in json.loads(sp.RELEASED_DISCS.read_text(encoding="utf-8"))["discs"]}
        mine = names & set(sp.CURRENT_DISC_NAMES.values())
        self.assertIn(len(mine), (0, 4), sorted(mine))
        rows = [d for d in json.loads(sp.RELEASED_DISCS.read_text(encoding="utf-8"))["discs"] if d["name"] in mine]
        self.assertEqual(len(rows), len(mine), "a record of this release twice")
        if mine:            # Astra (third review): four usable, different discs
            self.assertEqual(set(sp.current_disc_sums()), set(sp.CURRENT_DISC_NAMES))
            self.assertEqual(len(set(sp.current_disc_sums().values())), 4)
            self.assertTrue(all(len(d) == 64 for d in sp.current_disc_sums().values()))
        self.assertIn("SOFTDRINK 2K28 v0.10", names)
        self.assertIn("SOFTDRINK 2K28 v0.10 LITE", names)       # the scheme the new names follow

    def test_editable_files_names(self):
        self.assertEqual(sp.file_key(f"SOFTDRINK-2K28-{sp.RELEASE}.1-editable-sources-optional.2k5sources"), None)   # no repair in the old way
        self.assertEqual(sp.file_key(OLD_SOURCES_NAME), sp.SOURCES)
        self.assertEqual(sp.file_key(SOURCES_NAME), sp.SOURCES)
        self.assertIn("817272221211911912caf03a0f540fb9151f4112a32fdc965e792a1a07302f42", sp.OLDER_SOURCES)   # v0.10's, from its packs

#: RC116's matcher, copied verbatim from mod_editor/core/softdrink_pack.py at 271bc4317 (the v0.10 Studio; the copy in its
#: published Setup is byte-identical), with its RELEASE of "v0.10". RC116 takes a file by itself only through this function:
#: from GitHub's list, from the list's fallback names and from the files already downloaded.
RC116_RELEASE = "v0.10"
RC116_FULL, RC116_LITE, RC116_SOURCES = "full", "lite", "sources"


def rc116_file_key(name: str) -> str | None:
    """Which of our files a file name is: full, lite, sources or None."""
    prefix = f"SOFTDRINK-2K28-{RC116_RELEASE}"
    if not name.startswith(prefix):
        return None
    rest = __import__("re").sub(r"^\.\d{1,3}(?![0-9A-Za-z])", "", name[len(prefix):]).lower()    # a repair: v0.10.1
    if rest[:1].isdigit():
        return None                             # v0.100 is another release
    lite = "64mb" in rest
    if rest.endswith(".2k5sources"):
        return None if lite else RC116_SOURCES
    if rest.endswith(".2k5patch"):
        return RC116_LITE if lite else RC116_FULL
    return None


class RedskinsPacks(PackCase):
    """hf811 (12/31): the Install page's Keep Washington Redskins box picks the Redskins pack of the edition. The four
    v0.10.1 packs never stand in for each other: not in RC116, not in this Studio, not by name and not by manifest."""
    NAMES = {sp.FULL: f"SOFTDRINK-2K28-{sp.PACK_RELEASE}.2k5patch",
             sp.LITE: f"SOFTDRINK-2K28-{sp.PACK_RELEASE}-LITE-64MB.2k5patch",
             sp.FULL_REDSKINS: f"SOFTDRINK-2K28-Redskins-{sp.PACK_RELEASE}.2k5patch",
             sp.LITE_REDSKINS: f"SOFTDRINK-2K28-Redskins-{sp.PACK_RELEASE}-LITE-64MB.2k5patch"}

    def publish_all_four(self):
        """The page as it will be: v0.10 with its packs and editable files, v0.10.1 with the four packs and its own."""
        self.page.add(sp.RELEASE, f"SOFTDRINK-2K28-{sp.RELEASE}.2k5patch", BODY + b"v0.10")
        self.page.add(sp.RELEASE, f"SOFTDRINK-2K28-{sp.RELEASE}-LITE-64MB.2k5patch", BODY + b"v0.10 lite")
        self.page.add(sp.RELEASE, OLD_SOURCES_NAME, BODY + b"old sources")
        self.page.add(sp.PACK_RELEASE, SOURCES_NAME, BODY + b"sources")
        for key, name in self.NAMES.items():
            self.page.add(sp.PACK_RELEASE, name, pack_for(key, filler=key.encode()))

    def test_the_names_are_the_ones_the_release_uploads(self):
        self.assertEqual({key: sp.file_of(key).file_name for key in self.NAMES}, self.NAMES)
        self.assertEqual({key: sp.file_key(name) for key, name in self.NAMES.items()}, {key: key for key in self.NAMES})
        self.assertEqual([sp.pack_key(sp.FULL, False), sp.pack_key(sp.LITE, False), sp.pack_key(sp.FULL, True),
                          sp.pack_key(sp.LITE, True)], [sp.FULL, sp.LITE, sp.FULL_REDSKINS, sp.LITE_REDSKINS])

    def test_rc116_never_takes_a_redskins_pack(self):
        self.assertEqual(RC116_RELEASE, sp.RELEASE)
        for key, name in self.NAMES.items():
            with self.subTest(name):
                self.assertEqual(rc116_file_key(name), None if sp.is_redskins(key) else key)
                self.assertEqual(rc116_file_key(name.replace(".2k5patch", " (1).2k5patch")), None if sp.is_redskins(key) else key)
        source = Path(__file__).resolve().parents[2]
        import subprocess
        try:
            old = subprocess.run(["git", "-C", str(source), "show", "271bc4317:mod_editor/core/softdrink_pack.py"],
                                 capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            old = None
        if old is None or old.returncode:
            self.skipTest("RC116's commit is not in this checkout; the copy above stands for it")
        import inspect
        body = inspect.getsource(rc116_file_key).replace("RC116_RELEASE", "RELEASE").replace("RC116_", "")
        body = body.replace("rc116_file_key", "file_key").replace('__import__("re").sub', "re.sub")
        self.assertIn(body, old.stdout, "the copy of RC116's matcher is not RC116's")

    def test_this_studio_takes_each_of_the_four_for_itself_only(self):
        self.publish_all_four()
        found = self.page.find()
        self.assertEqual({key: (found.assets[key].tag, found.assets[key].name) for key in self.NAMES},
                         {key: (sp.PACK_RELEASE, name) for key, name in self.NAMES.items()})
        for key in self.NAMES:
            with self.subTest(key=key):
                path, checked = self.get(key)
                self.assertEqual((path.name, checked), (self.NAMES[key], True))
                self.assertEqual(sp.pack_redskins(path), sp.is_redskins(key))
        offline = sp.expected_release(self.page.base + "dl/")
        self.assertEqual({key: offline.assets[key].name for key in self.NAMES}, self.NAMES)

    def test_rc116_reads_the_same_list_and_takes_only_the_normal_packs(self):
        self.publish_all_four()
        picked = {}
        for item in self.page.releases:     # RC116's find_release: every v0.10 release, the newest repair per file
            for row in item["assets"]:
                key = rc116_file_key(row["name"])
                if key is not None and (key not in picked or picked[key][0] < item["tag_name"]):
                    picked[key] = (item["tag_name"], row["name"])
        self.assertEqual(picked, {RC116_FULL: (sp.PACK_RELEASE, self.NAMES[sp.FULL]),
                                  RC116_LITE: (sp.PACK_RELEASE, self.NAMES[sp.LITE]),
                                  RC116_SOURCES: (sp.RELEASE, OLD_SOURCES_NAME)})      # RC116 keeps v0.10's editable files

    def test_the_editable_files_of_v0101_for_this_studio_and_v010s_for_rc116(self):
        """12/31: the new editable files under a name RC116 never matches; this Studio never takes v0.10's."""
        self.assertIsNone(rc116_file_key(SOURCES_NAME))
        self.assertEqual(rc116_file_key(OLD_SOURCES_NAME), RC116_SOURCES)
        self.assertEqual((sp.file_key(SOURCES_NAME), sp.current_enough(sp.SOURCES, SOURCES_NAME)), (sp.SOURCES, True))
        self.assertEqual((sp.file_key(OLD_SOURCES_NAME), sp.current_enough(sp.SOURCES, OLD_SOURCES_NAME)), (sp.SOURCES, False))
        for name in (SOURCES_NAME.replace(".2k5sources", ".2k5patch"), SOURCES_NAME.replace("editable", "64MB-editable")):
            self.assertIsNone(sp.file_key(name), name)        # no pack and no LITE under the editable files' name
        self.publish_all_four()
        found = self.page.find()
        self.assertEqual((found.assets[sp.SOURCES].tag, found.assets[sp.SOURCES].name), (sp.PACK_RELEASE, SOURCES_NAME))
        self.assertEqual([a.name for a in found.sources], [SOURCES_NAME])
        offline = sp.expected_release(self.page.base + "dl/")
        self.assertEqual((offline.assets[sp.SOURCES].tag, offline.assets[sp.SOURCES].name), (sp.PACK_RELEASE, SOURCES_NAME))
        # v0.10's editable files already downloaded: never taken by themselves, not even without a connection
        (self.folder / OLD_SOURCES_NAME).write_bytes(BODY + b"old sources")
        self.assertIsNone(sp.local_pack(sp.SOURCES, [self.folder]))
        with self.assertRaisesRegex(sp.PackError, "No connection"):
            self.get(sp.SOURCES, find=lambda **_o: (_ for _ in ()).throw(sp.PackError("No connection to GitHub.")))
        path, checked = self.get(sp.SOURCES)                     # online: the v0.10.1 file is downloaded beside it
        self.assertEqual((path.name, checked, path.read_bytes()), (SOURCES_NAME, True, BODY + b"sources"))
        self.assertEqual((self.folder / OLD_SOURCES_NAME).read_bytes(), BODY + b"old sources")

    def test_a_list_with_only_v010s_editable_files_never_gives_them_to_customize(self):
        self.page.add(sp.RELEASE, OLD_SOURCES_NAME, BODY + b"old sources")
        self.page.add(sp.PACK_RELEASE, self.NAMES[sp.FULL], pack_for(sp.FULL))
        self.assertFalse(self.page.find().available(sp.SOURCES))
        with self.assertRaisesRegex(sp.PackError, "Editable files is not available yet"):
            self.get(sp.SOURCES)
        self.assertEqual(self.page.downloads(), [])

    def test_already_downloaded_files_never_cross(self):
        for key, name in self.NAMES.items():
            (self.folder / name).write_bytes(pack_for(key))
        for key, name in self.NAMES.items():
            with self.subTest(key=key):
                self.assertEqual([path.name for path in sp.existing_files(key, [self.folder])], [name])
                self.assertEqual(sp.local_pack(key, [self.folder]).name, name)

    def test_a_pack_under_the_other_variants_name_is_skipped(self):
        swapped = {sp.FULL: sp.FULL_REDSKINS, sp.FULL_REDSKINS: sp.FULL, sp.LITE: sp.LITE_REDSKINS, sp.LITE_REDSKINS: sp.LITE}
        for key, other in swapped.items():
            with self.subTest(key=key):
                for path in self.folder.iterdir():
                    path.unlink()
                (self.folder / self.NAMES[key]).write_bytes(pack_for(key, redskins=sp.is_redskins(other)))
                self.assertTrue(sp.wrong_variant(key, self.folder / self.NAMES[key]))
                self.assertIsNone(sp.local_pack(key, [self.folder]))
                with self.assertRaisesRegex(sp.PackError, "No connection"):
                    self.get(key, find=lambda **_o: (_ for _ in ()).throw(sp.PackError("No connection to GitHub.")))

    def test_a_listed_pack_of_the_other_variant_is_refused(self):
        self.page.add(sp.PACK_RELEASE, self.NAMES[sp.FULL_REDSKINS], pack_for(sp.FULL_REDSKINS, redskins=False))
        with self.assertRaisesRegex(sp.PackError, "makes a disc without the Washington Redskins"):
            self.get(sp.FULL_REDSKINS)
        self.page.add(sp.PACK_RELEASE, self.NAMES[sp.LITE], pack_for(sp.LITE, redskins=True))
        with self.assertRaisesRegex(sp.PackError, "makes a disc with the Washington Redskins"):
            self.get(sp.LITE)

    def test_a_list_without_the_redskins_packs_says_so(self):
        self.page.add(sp.PACK_RELEASE, self.NAMES[sp.FULL], pack_making(REPAIR_DISC, redskins=False))
        with self.assertRaisesRegex(sp.PackError, "Full with the Washington Redskins is not available yet"):
            self.get(sp.FULL_REDSKINS)
        self.assertEqual(self.page.downloads(), [])


class Download(PackCase):
    def test_download_reports_progress_and_leaves_only_the_file(self):
        self.page.add(sp.RELEASE, FULL_NAME)
        seen = []
        path, checked = self.get(progress=lambda *row: seen.append(row))
        self.assertTrue(checked)
        self.assertEqual(path, self.folder / FULL_NAME)
        self.assertEqual(path.read_bytes(), BODY)
        self.assertEqual([p.name for p in self.folder.iterdir()], [FULL_NAME])
        self.assertIn(("Downloading", len(BODY), len(BODY)), seen)

    def test_a_break_goes_on_by_itself(self):
        self.page.add(sp.RELEASE, FULL_NAME)
        self.page.break_after = [400_000, 300_000]
        path, _checked = self.get()
        self.assertEqual(path.read_bytes(), BODY)
        self.assertEqual([row[1] for row in self.page.downloads()], [None, "bytes=400000-", "bytes=700000-"])

    def test_no_network_says_so_and_downloads_nothing(self):
        self.page.close()
        self.page.close = lambda: None
        self.addCleanup(setattr, self.page, "close", lambda: None)
        with self.assertRaisesRegex(sp.PackError, "No connection to GitHub"):
            self.get()
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_the_network_going_away_keeps_the_part_and_the_next_try_goes_on(self):
        self.page.add(sp.RELEASE, FULL_NAME)
        self.page.break_after = [500_000] + [0] * sp.RETRIES
        with self.assertRaisesRegex(sp.PackError, "is kept"):
            self.get()
        self.assertEqual(self.part.stat().st_size, 500_000)
        self.page.requests.clear()
        path, _checked = self.get()
        self.assertEqual(path.read_bytes(), BODY)
        self.assertEqual([row[1] for row in self.page.downloads()], ["bytes=500000-"])

    def test_404(self):
        self.page.add(sp.RELEASE, FULL_NAME)
        del self.page.files[f"{sp.RELEASE}/{FULL_NAME}"]
        with self.assertRaisesRegex(sp.PackError, "is not on the release page"):
            self.get()
        self.assertFalse((self.folder / FULL_NAME).exists())

    def test_wrong_checksum_is_thrown_away(self):
        self.page.add(sp.RELEASE, FULL_NAME)
        self.page.files[f"{sp.RELEASE}/{FULL_NAME}"] = BODY[:-1] + b"!"
        with self.assertRaisesRegex(sp.PackError, "arrived damaged"):
            self.get()
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_checksums_must_exist_and_agree(self):
        self.page.add(sp.RELEASE, FULL_NAME, sidecar_sha="0" * 64)
        with self.assertRaisesRegex(sp.PackError, "two different checksums"):
            self.get()
        self.page.releases.clear()
        self.page.add(sp.RELEASE, FULL_NAME, digest=False, sidecar=False)
        with self.assertRaisesRegex(sp.PackError, "has no checksum"):
            self.get()
        self.assertEqual(self.page.downloads(), [])

    def test_a_file_longer_than_announced_is_refused(self):
        self.page.add(sp.RELEASE, FULL_NAME, size=len(BODY) - 1000)
        with self.assertRaisesRegex(sp.PackError, "larger than"):
            self.get()
        self.assertFalse((self.folder / FULL_NAME).exists())

    def test_free_space_is_checked_before_the_first_byte(self):
        self.page.add(sp.RELEASE, FULL_NAME)
        with mock.patch.object(sp.shutil, "disk_usage", return_value=Usage(10**9, 10**9, 1000)):
            with self.assertRaisesRegex(sp.PackError, "Not enough free space"):
                self.get()
        self.assertEqual(self.page.downloads(), [])

    def test_a_drive_that_fills_up_keeps_the_part(self):
        self.page.add(sp.RELEASE, FULL_NAME)
        real, written = open, []

        def full(path, mode="r", *args, **kwargs):
            stream = real(path, mode, *args, **kwargs)
            if mode != "ab":
                return stream
            proxy = mock.MagicMock(wraps=stream)
            proxy.__enter__.return_value = proxy
            proxy.__exit__.side_effect = lambda *_a: stream.close()

            def write(block):
                if len(written) == 2:
                    raise OSError(errno.ENOSPC, "No space left on device")
                written.append(len(block))
                return stream.write(block)
            proxy.write.side_effect = write
            return proxy

        with mock.patch.object(sp, "open", full, create=True):
            with self.assertRaisesRegex(sp.PackError, "is full"):
                self.get()
        self.assertEqual(self.part.stat().st_size, sum(written))
        path, _checked = self.get()
        self.assertEqual(path.read_bytes(), BODY)

    def test_cancel_keeps_the_part_and_the_next_try_goes_on(self):
        self.page.add(sp.RELEASE, FULL_NAME)
        cancelled = threading.Event()
        with self.assertRaises(sp.PackCancelled):
            self.get(cancelled=cancelled, progress=lambda _s, done, _t: done and cancelled.set())
        kept = self.part.stat().st_size
        self.assertTrue(0 < kept < len(BODY))
        self.page.requests.clear()
        path, _checked = self.get()
        self.assertEqual(path.read_bytes(), BODY)
        self.assertEqual(self.page.downloads()[0][1], f"bytes={kept}-")

    def test_a_second_studio_does_not_write_into_the_same_part(self):
        self.page.add(sp.RELEASE, FULL_NAME)
        tried = []

        def second(_stage, done, _total):
            if done and not tried:
                tried.append(True)
                with self.assertRaisesRegex(sp.PackError, "Another open Studio"):
                    self.get()
        path, _checked = self.get(progress=second)
        self.assertTrue(tried)
        self.assertEqual(path.read_bytes(), BODY)
        self.assertEqual([item.name for item in self.folder.iterdir()], [FULL_NAME])

    def test_a_virus_scanner_on_the_finished_download_is_waited_for(self):
        self.page.add(sp.RELEASE, FULL_NAME)
        real, held = sp.publish_new, [PermissionError(13, "in use")] * 2

        def replace(old, new):
            if held:
                raise held.pop()
            return real(old, new)
        with mock.patch.object(sp, "publish_new", side_effect=replace):
            path, _checked = self.get()
        self.assertEqual(path.read_bytes(), BODY)

    def test_a_server_without_resume_starts_over(self):
        self.page.add(sp.RELEASE, FULL_NAME)
        self.page.break_after, self.page.ignore_range = [400_000], True
        path, _checked = self.get()
        self.assertEqual(path.read_bytes(), BODY)

    def test_a_part_of_another_file_is_not_continued(self):
        self.page.add(sp.RELEASE, FULL_NAME)
        self.part.write_bytes(b"old" * 1000)
        Path(str(self.part) + ".json").write_text(json.dumps({"sha256": "1" * 64}))
        path, _checked = self.get()
        self.assertEqual(path.read_bytes(), BODY)


class AlreadyThere(PackCase):
    def test_a_downloaded_file_is_used(self):
        self.page.add(sp.RELEASE, FULL_NAME)
        mine = self.folder / FULL_NAME.replace(".2k5patch", " (1).2k5patch")
        mine.write_bytes(BODY)
        self.assertEqual(self.get(), (mine, True))
        self.assertEqual(self.page.downloads(), [])

    def test_a_file_in_another_folder_is_used(self):
        self.page.add(sp.RELEASE, FULL_NAME)
        with tempfile.TemporaryDirectory() as other:
            mine = Path(other) / FULL_NAME
            mine.write_bytes(BODY)
            self.assertEqual(self.get(folders=[Path(other)]), (mine, True))

    def test_a_damaged_file_stays_and_a_good_one_is_loaded_beside_it(self):
        self.page.add(sp.RELEASE, FULL_NAME)
        bad = self.folder / FULL_NAME
        bad.write_bytes(b"x" * len(BODY))
        path, _checked = self.get()
        self.assertNotEqual(path, bad)
        self.assertEqual((path.read_bytes(), bad.read_bytes()[:1]), (BODY, b"x"))

    def test_without_a_connection_a_downloaded_file_is_used_unchecked(self):
        mine = self.folder / FULL_NAME
        mine.write_bytes(pack_for(sp.FULL))

        def offline(**_options):
            raise sp.PackError("No connection to GitHub.")
        self.assertEqual(self.get(find=offline), (mine, False))


class Words(unittest.TestCase):
    def test_time_left(self):
        self.assertEqual(sp.time_left(20), "less than a minute left")
        self.assertEqual(sp.time_left(61), "about 1 minute left")
        self.assertEqual(sp.time_left(600), "about 10 minutes left")
        self.assertEqual(sp.time_left(7200), "about 2.0 hours left")

    def test_only_https_leaves_this_computer(self):
        self.assertTrue(sp.RELEASES_API.startswith("https://api.github.com/"))
        self.assertTrue(sp.DOWNLOAD_BASE.startswith("https://github.com/"))
        handler = sp._HttpsOnly()
        request = sp.urllib.request.Request("https://github.com/a")
        with self.assertRaisesRegex(sp.PackError, "unsafe"):
            handler.redirect_request(request, None, 302, "", {}, "http://example.org/a")


if __name__ == "__main__":
    unittest.main()
