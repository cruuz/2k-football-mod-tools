"""Hotfix 81.2: the update check, the update and the SOFTDRINK 2K28 download open GitHub the same way.

Reported after 81.1: "when i check for updates in the studio, its says there is no connection to github..." (Windows) and
the same from a Mac, while GitHub opened in the browser. Hotfix 81.1 had given only the download Mozilla's certificate list.
A real https server runs here with a certificate that only the list handed out by certifi knows, like a computer whose own
list lacks GitHub's root. The second half is the size of GitHub's answer: above 1 MB it read as "no connection".
"""
from __future__ import annotations

import contextlib
import hashlib
import http.server
import json
from pathlib import Path
import ssl
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import self_update, softdrink_pack, update_check  # noqa: E402

FIXTURES = ROOT / "tests/fixtures/hf812_https"      # a test authority and its certificate for 127.0.0.1, used nowhere else
NEWER = "beta-999"


def _release(tag: str, text: str = "notes", assets: list | None = None) -> dict:
    return {"tag_name": tag, "draft": False, "prerelease": True, "name": f"{tag} notes", "body": text, "assets": assets or [],
            "html_url": f"https://github.com/cruuz/2k-football-mod-tools/releases/tag/{tag}"}


@contextlib.contextmanager
def github(files: dict[str, bytes | int]):
    """A local https server; a number instead of bytes is answered as that error."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            answer = files.get(self.path, 404)
            if isinstance(answer, int):
                self.send_error(answer)
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(answer)))
            self.end_headers()
            with contextlib.suppress(OSError):
                self.wfile.write(answer)

        def log_message(self, *_args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(FIXTURES / "server.pem")
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"https://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@contextlib.contextmanager
def computer(*, knows_root: bool, has_certifi: bool):
    """The certificate lists of one computer: its own, and the one the Studio brings."""
    module = types.ModuleType("certifi")
    module.where = lambda: str(FIXTURES / "ca.pem")
    real = ssl.SSLContext.load_default_certs

    def load_default_certs(self, purpose=ssl.Purpose.SERVER_AUTH):
        if knows_root:
            self.load_verify_locations(cafile=str(FIXTURES / "ca.pem"))
        else:
            real(self, purpose)

    with mock.patch.dict(sys.modules, {"certifi": module if has_certifi else None}), \
            mock.patch.object(ssl.SSLContext, "load_default_certs", load_default_certs):
        yield


class EveryRequestKnowsTheSameCertificates(unittest.TestCase):
    def _check(self, address: str):
        with mock.patch.object(update_check, "RELEASES_API", address + "/releases"):
            return update_check.check("beta-81.1")

    def test_the_update_check_names_the_new_version_where_only_the_studios_own_list_knows_github(self):
        with github({"/releases": json.dumps([_release(NEWER)]).encode()}) as address, \
                computer(knows_root=False, has_certifi=True):
            status = self._check(address)
        self.assertEqual((status.checked, status.available, status.latest_tag), (True, True, NEWER), status.detail)

    def test_the_update_itself_downloads_there_too(self):
        body = b"the new studio" * 1000
        with github({"/setup": body}) as address, computer(knows_root=False, has_certifi=True), \
                tempfile.TemporaryDirectory() as folder:
            asset = self_update.ReleaseAsset("Setup.exe", address + "/setup", len(body))
            target = self_update.download(asset, Path(folder) / "Setup.exe")
            self.assertEqual(hashlib.sha256(target.read_bytes()).digest(), hashlib.sha256(body).digest())

    def test_the_softdrink_download_still_does(self):
        with github({"/list": b"[]"}) as address, computer(knows_root=False, has_certifi=True):
            with softdrink_pack.open_url(address + "/list") as response:
                self.assertEqual(response.read(), b"[]")

    def test_the_computers_own_list_still_counts(self):
        """A program that filters web traffic puts its root into the computer's list; certifi does not know it."""
        with github({"/releases": json.dumps([_release(NEWER)]).encode()}) as address, \
                computer(knows_root=True, has_certifi=False):
            self.assertTrue(self._check(address).available)

    def test_a_certificate_nobody_knows_is_refused_and_named(self):
        with github({"/releases": json.dumps([_release(NEWER)]).encode(), "/setup": b"x"}) as address, \
                computer(knows_root=False, has_certifi=False), tempfile.TemporaryDirectory() as folder:
            status = self._check(address)
            with self.assertRaisesRegex(self_update.SelfUpdateError, "secure connection to GitHub could not be checked"):
                self_update.download(self_update.ReleaseAsset("Setup.exe", address + "/setup", 1), Path(folder) / "Setup.exe")
            self.assertEqual(list(Path(folder).iterdir()), [])
        self.assertFalse(status.checked)
        self.assertFalse(status.available)
        self.assertIn("secure connection to GitHub could not be checked", status.detail)
        self.assertNotIn("No connection", status.detail)


class TheAnswerMayGrow(unittest.TestCase):
    def _check(self, files: dict):
        with github(files) as address, computer(knows_root=False, has_certifi=True), \
                mock.patch.object(update_check, "RELEASES_API", address + "/releases"):
            return update_check.check("beta-81.1")

    def test_an_answer_of_two_megabytes_still_names_the_new_version(self):
        rows = [_release(NEWER, "n" * 400_000)] + [_release(f"beta-{n}", "n" * 400_000) for n in range(81, 77, -1)]
        answer = json.dumps(rows).encode()
        self.assertGreater(len(answer), 2_000_000)
        status = self._check({"/releases": answer})
        self.assertEqual((status.checked, status.latest_tag), (True, NEWER), status.detail)

    def test_an_endless_answer_is_still_stopped(self):
        with mock.patch.object(update_check, "MAX_RESPONSE_BYTES", 1000):
            status = self._check({"/releases": json.dumps([_release(NEWER, "n" * 2000)]).encode()})
        self.assertFalse(status.checked)
        self.assertIn("too long", status.detail)

    def test_the_reason_is_said(self):
        for answer, words in ((403, "limiting requests"), (429, "limiting requests"), (502, "error 502"),
                              (b"<html>", "could not be read"), (b"{}", "could not be read")):
            with self.subTest(answer=answer):
                status = self._check({"/releases": answer})
                self.assertFalse(status.checked)
                self.assertIn(words, status.detail)


class NothingAsksGithubPastTheSharedWay(unittest.TestCase):
    def test_no_studio_module_opens_an_address_by_itself(self):
        found = [str(path.relative_to(ROOT)) for path in sorted((ROOT / "mod_editor").rglob("*.py"))
                 if path.name != "web_access.py" and ("urlopen(" in (text := path.read_text(encoding="utf-8"))
                                                      or "build_opener(" in text)]
        self.assertEqual(found, [])

    def test_both_packages_carry_the_shared_module(self):
        for name in ("release-allowlist.txt", "apf2k8-release-allowlist.txt"):
            self.assertIn("mod_editor/core/web_access.py", (ROOT / "packaging" / name).read_text(encoding="utf-8").splitlines())


if __name__ == "__main__":
    unittest.main()
