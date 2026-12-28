"""Getting the SOFTDRINK 2K28 pack: the release list, the download and everything that can go wrong with it.

Every test talks to a small server on 127.0.0.1; nothing here reaches the internet.
"""
from __future__ import annotations

import errno
import hashlib
import json
from collections import namedtuple
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import unittest
from unittest import mock

from mod_editor.core import softdrink_pack as sp

BODY = bytes(range(256)) * 6000          # 1.5 MB, six blocks
SHA = hashlib.sha256(BODY).hexdigest()
FULL_NAME = sp.EDITIONS[sp.FULL].file_name
LITE_NAME = sp.EDITIONS[sp.LITE].file_name
SOURCES_NAME = sp.SOURCES_FILE.file_name
Usage = namedtuple("Usage", "total used free")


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
        self.assertTrue(sp.RELEASE_PAGE.endswith("/" + sp.RELEASE))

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
        self.page.add(sp.RELEASE, FULL_NAME)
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
        mine.write_bytes(BODY)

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
