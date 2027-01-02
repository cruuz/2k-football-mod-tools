"""Hotfix 81.2, item 6: the Studio's first start on Linux and the Steam Deck.

Six people could not start it: the guide's lines ended in "No such file or directory" (also for everyone who still had an older
archive in the same folder), and on a fresh Ubuntu Qt said that it could not load "xcb" although it was found.
"""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
BASH = shutil.which("bash")
LINUX = BASH and sys.platform.startswith("linux")
QT_LOG = ('qt.qpa.plugin: Could not load the Qt platform plugin "xcb" in "" even though it was found.\n'
          "This application failed to start because no Qt platform plugin could be initialized.\n")


def load():
    spec = importlib.util.spec_from_file_location("linux_libraries", ROOT / "packaging" / "linux_libraries.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def script(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


class OneLine(unittest.TestCase):
    """The words and the package names, without asking this computer."""

    NAMES = ["libxcb-icccm.so.4", "libxcb-xinerama.so.0", "libxcb-xkb.so.1"]

    def setUp(self):
        self.tool = load()

    def test_each_linux_gets_its_own_line(self):
        for ids, line in (({"ubuntu", "debian"}, "sudo apt install -y libxcb-icccm4 libxcb-xinerama0 libxcb-xkb1"),
                          ({"linuxmint", "ubuntu", "debian"}, "sudo apt install -y libxcb-icccm4 libxcb-xinerama0 libxcb-xkb1"),
                          ({"fedora"}, "sudo dnf install -y xcb-util-wm libxcb"),
                          ({"cachyos", "arch"}, "sudo pacman -S --needed xcb-util-wm libxcb"),
                          ({"opensuse", "suse"}, "sudo zypper install -y libxcb-icccm4 libxcb-xinerama0 libxcb-xkb1")):
            with self.subTest(ids):
                self.assertEqual(self.tool.command(self.NAMES, ids), line)
                self.assertIn("    " + line + "\n", self.tool.message(self.NAMES, ids))
        self.assertIn("sudo rpm-ostree install xcb-util-wm libxcb", self.tool.message(self.NAMES, {"bazzite", "fedora"}, image=True))

    def test_setup_puts_python_and_the_window_into_one_line(self):
        self.assertEqual(self.tool.command(self.NAMES[:1], {"ubuntu"}, venv=True), "sudo apt install -y python3-venv libxcb-icccm4")
        self.assertEqual(self.tool.command([], {"ubuntu"}, venv=True), "sudo apt install -y python3-venv")

    def test_nothing_missing_says_nothing_and_an_unknown_system_names_the_files(self):
        self.assertEqual(self.tool.message([], {"ubuntu"}), "")
        for ids in ({"steamos", "arch"}, {"void"}, set()):
            text = self.tool.message(self.NAMES, ids)
            self.assertNotIn("sudo", text)
            self.assertIn("libxcb-icccm.so.4", text)
            self.assertIn("discord.gg", text)

    def test_reads_the_system_name(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "os-release"
            path.write_text('NAME="Linux Mint"\nID=linuxmint\nID_LIKE="ubuntu debian"\nVERSION_ID="22"\n', encoding="utf-8")
            self.assertEqual(self.tool.system(str(path)), {"linuxmint", "ubuntu", "debian"})
            path.write_text('ID="opensuse-tumbleweed"\nID_LIKE="opensuse suse"\n', encoding="utf-8")
            self.assertEqual(self.tool.system(str(path)), {"opensuse", "suse"})
        self.assertEqual(self.tool.system("/nowhere/os-release"), set())

    def test_reads_what_ldd_says(self):
        with tempfile.TemporaryDirectory() as folder:
            package = Path(folder) / "PyQt5"
            plugin = package / "Qt5/plugins/platforms/libqxcb.so"
            plugin.parent.mkdir(parents=True)
            plugin.write_bytes(b"")
            spec = mock.Mock(submodule_search_locations=[str(package)])
            said = "\tlibxcb-icccm.so.4 => not found\n\tlibc.so.6 => /lib/libc.so.6 (0x1)\n\tlibxcb-icccm.so.4 => not found\n"
            with mock.patch.object(self.tool.importlib.util, "find_spec", return_value=spec), \
                    mock.patch.object(self.tool.subprocess, "run", return_value=mock.Mock(stdout=said)):
                self.assertEqual(self.tool.missing(), ["libxcb-icccm.so.4"])

    def test_the_archive_ships_it(self):
        for name in ("packaging/release-allowlist.txt", "install-manifest.txt"):
            self.assertIn("packaging/linux_libraries.py", (ROOT / name).read_text(encoding="utf-8").splitlines())


@unittest.skipUnless(BASH and os.name == "posix", "the launcher of Linux and macOS")
class Launcher(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)
        self.app = self.tmp / "app"
        for name in ("2K5-Mod-Studio.sh", "tools/launch_2k5_mod_studio.sh", "packaging/requirements-studio.txt"):
            (self.app / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, self.app / name)
        (self.app / "mod_editor").mkdir()
        (self.app / "mod_editor" / "__main__.py").write_text("", encoding="utf-8")
        # the words come from a stand-in: this computer has all its libraries
        (self.app / "packaging" / "linux_libraries.py").write_text("", encoding="utf-8")
        self.words = "Your Linux needs a few small system packages before the Studio can run.\nOpen a terminal, paste this line and press Enter:\n\n    sudo apt install -y libxcb-icccm4"
        self.env = {k: v for k, v in os.environ.items() if k not in ("MOD_STUDIO_PYTHON", "DISPLAY", "WAYLAND_DISPLAY")}
        self.env.update(XDG_STATE_HOME=str(self.tmp / "state"), HOME=str(self.tmp))

    def python(self, log: str, words: str | None = None) -> Path:
        """A Python whose packages are there, whose Studio dies with ``log``, and whose helper says ``words``."""
        (self.tmp / "log").write_text(log, encoding="utf-8")
        (self.tmp / "words").write_text(self.words if words is None else words, encoding="utf-8")
        path = self.tmp / "py" / "python3"
        script(path, "#!/bin/bash\ncase \"$*\" in\n  -c*) exit 0 ;;\n"
                     f"  *linux_libraries.py*) cat '{self.tmp}/words' ;;\n"
                     f"  *) cat '{self.tmp}/log' >&2; exit 134 ;;\nesac\n")
        return path

    def start(self, log, *, dialog="", words=None):
        env = dict(self.env, MOD_STUDIO_PYTHON=str(self.python(log, words)))
        if dialog:
            script(self.tmp / "bin" / dialog, "#!/bin/bash\nfor a in \"$@\"; do printf '%s\\n' \"$a\"; done > \"$CAPTURE\"\n")
            env.update(DISPLAY=":99", CAPTURE=str(self.tmp / "dialog.txt"), PATH=f"{self.tmp / 'bin'}:{os.environ['PATH']}")
        return subprocess.run([BASH, str(self.app / "2K5-Mod-Studio.sh")], capture_output=True, text=True, env=env, timeout=60)

    def test_the_missing_xcb_library_shows_the_line(self):
        done = self.start(QT_LOG)
        self.assertEqual(done.returncode, 134)
        self.assertIn("    sudo apt install -y libxcb-icccm4\n", done.stderr)
        self.assertIn("Then start 2K5 Mod Studio again.", done.stderr)
        self.assertNotIn("Qt platform plugin", done.stderr)
        self.assertNotIn("\\n", done.stderr)

    def test_the_box_and_the_terminal_both_show_it(self):
        done = self.start(QT_LOG, dialog="zenity")
        box = (self.tmp / "dialog.txt").read_text(encoding="utf-8")
        for text in (box, done.stderr):
            self.assertIn("sudo apt install -y libxcb-icccm4", text)
            self.assertIn("Then start 2K5 Mod Studio again.", text)

    def test_no_screen_is_said_in_words(self):
        done = self.start("qt.qpa.xcb: could not connect to display :7\n" + QT_LOG)
        self.assertIn("found no screen", done.stderr)
        self.assertNotIn("sudo", done.stderr)

    def test_other_failures_keep_their_own_text(self):
        for log, words in (("Traceback (most recent call last):\nValueError: something else\n", None), (QT_LOG, "")):
            done = self.start(log, words=words)
            self.assertIn("2K5 Mod Studio could not start.", done.stderr)
            self.assertIn(log.splitlines()[-1], done.stderr)

    def test_the_real_helper_is_silent_on_a_mac(self):
        """The .command of macOS ends in the same launcher: a window fault there keeps its own text."""
        log = 'qt.qpa.plugin: Could not find the Qt platform plugin "cocoa" in ""\nno Qt platform plugin could be initialized.\n'
        helper = (ROOT / "packaging" / "linux_libraries.py").read_text(encoding="utf-8")
        words = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.platform = 'darwin'; exec(compile(sys.stdin.read(), 'helper', 'exec'))"],
                               input=helper,
                               capture_output=True, text=True, timeout=60)
        self.assertEqual((words.returncode, words.stdout), (0, ""), words.stderr)
        done = self.start(log, words=words.stdout)
        self.assertEqual(done.returncode, 134)
        self.assertIn('plugin "cocoa"', done.stderr)
        self.assertNotIn("Linux", done.stderr)

    @unittest.skipUnless(LINUX, "the setup script of Linux")
    def test_setup_ends_with_the_line_when_something_is_missing(self):
        base = self.tmp / "base"
        script(base, "#!/bin/bash\nif [ \"$1 $2\" = '-m venv' ]; then mkdir -p \"$3/bin\"; "
                     f"cp '{self.python(QT_LOG)}' \"$3/bin/python3\"; exit 0; fi\nexit 0\n")
        script(self.tmp / "py" / "python3", (self.tmp / "py" / "python3").read_text(encoding="utf-8")
               .replace("  *) cat", "  *pip*) exit 0 ;;\n  *) cat"))
        done = subprocess.run([BASH, str(self.app / "2K5-Mod-Studio.sh"), "--setup"], capture_output=True, text=True,
                              env=dict(self.env, MOD_STUDIO_PYTHON=str(base)), timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("One step is left.", done.stdout)
        self.assertIn("sudo apt install -y libxcb-icccm4", done.stdout)


@unittest.skipUnless(LINUX, "Linux bash required")
class GuideLines(unittest.TestCase):
    """The lines a person copies, run as written in a Downloads folder that holds two versions."""

    def blocks(self):
        for name, lead in (("README.md", "**Linux, SteamOS and Steam Deck"), ("docs/START_HERE.md", "- Linux and Steam Deck"),
                           ("docs/mod_editor/2k5_mod_studio_faq.md", '## Linux or Steam Deck: "No such file')):
            if name == "README.md" and not (ROOT / name).is_file():
                continue                            # the README stands on GitHub; the archive carries the two guides
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertEqual(text.count(lead), 1, name)
            yield name, re.search(r"```(?:bash)?\n(.*?)```", text.split(lead, 1)[1], re.S).group(1)

    def test_they_start_the_newest_version(self):
        for name, lines in self.blocks():
            with self.subTest(name), tempfile.TemporaryDirectory() as folder:
                home = Path(folder)
                (home / "Downloads").mkdir()
                for version, file in (("RC99", "2K5-Mod-Studio-v1.0-RC99-20261228.tar.gz"),
                                      ("RC117", "2K5-Mod-Studio-v1.0-RC117-20261231.tar.gz"),
                                      ("RC117", "2K5-Mod-Studio-v1.0-RC117-20261231(1).tar.gz")):
                    top = f"2K5-Mod-Studio-v1.0-{version}"
                    script(home / "make" / top / "2K5-Mod-Studio.sh", f"#!/bin/bash\necho {version} \"$@\"\n")
                    with tarfile.open(home / "Downloads" / file, "w:gz") as archive:
                        archive.add(home / "make" / top, top)
                (home / "Downloads" / "2K5-Mod-Studio-v1.0-RC99").mkdir()        # the older one is unpacked already
                done = subprocess.run([BASH, "-c", lines], cwd=home, capture_output=True, text=True, timeout=60,
                                      env=dict(os.environ, HOME=str(home)))
                self.assertEqual((done.stderr, done.stdout.splitlines()), ("", ["RC117 --setup", "RC117"]))


if __name__ == "__main__":
    unittest.main()
