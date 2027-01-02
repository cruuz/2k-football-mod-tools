"""The first start of the Studio as a person has it: the archive, unpacked into an empty folder, opened by its own launcher.

    python3 .github/first_start.py WORK_FOLDER [--launcher NAME]

Nothing is prepared: the launcher finds a Python, makes its private runtime, installs the packages and opens the window. The
window then closes itself and the launcher must end with code 0. After that the unpacked Studio runs a few tests with its own
Python. No game file is used. Standard library only; the caller sets up nothing but Python and the retail-free build inputs.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
TOP = "2K5-Mod-Studio-first-start"
TESTS = ("test_hf812_build_standstill", "test_hf812_refused_disc", "test_hf812_finished_disc", "test_hf812_linux_start")
HELPERS = ("mod_editor/test_modpack_files.py", "nfl2k5_xiso_fixture.py")      # used by the tests above
#: put into the private runtime while it is being made: closes the window of the Studio from inside, as a click on X does
CLOSER = '''
import os, sys, threading
if os.environ.get("FIRST_START_RECEIPT") and "--studio" in sys.orig_argv:
    def watch():
        import json, platform, time
        while "PyQt5.QtWidgets" not in sys.modules or sys.modules["PyQt5.QtWidgets"].QApplication.instance() is None:
            time.sleep(.2)
        from PyQt5.QtCore import QObject, QTimer, pyqtSignal
        from PyQt5.QtWidgets import QApplication, QMainWindow
        class Closer(QObject):
            go = pyqtSignal()
            def look(self):
                app = QApplication.instance()
                open_now = [w for w in app.topLevelWidgets() if w.isVisible()]
                main = [w for w in open_now if isinstance(w, QMainWindow)]
                if not main or not os.path.exists(os.environ["FIRST_START_READY"]):
                    return QTimer.singleShot(500, self.look)
                numpy = sys.modules.get("numpy")
                with open(os.environ["FIRST_START_RECEIPT"], "w") as out:
                    json.dump({"window": main[0].windowTitle(), "size": [main[0].width(), main[0].height()],
                               "open": [type(w).__name__ for w in open_now], "qt": app.platformName(),
                               "python": platform.python_version(), "numpy": getattr(numpy, "__version__", "not loaded"),
                               "one thread": os.environ.get("OPENBLAS_NUM_THREADS")}, out)
                QTimer.singleShot(3000, lambda: self.close(main[0], 0))
            def close(self, window, tries):
                if window.close() or tries > 60:
                    return
                QTimer.singleShot(1000, lambda: self.close(window, tries + 1))
        closer = watch.closer = Closer()
        closer.moveToThread(QApplication.instance().thread())
        closer.go.connect(closer.look)
        closer.go.emit()
    threading.Thread(target=watch, daemon=True).start()
'''
#: each file the archive lists is there, and each file with a recorded checksum has it
CHANGED_FILES = '''
import hashlib, pathlib
from mod_editor.core import providers
listed = [line for line in pathlib.Path("install-manifest.txt").read_text(encoding="utf-8").splitlines() if line and line[0] != "#"]
missing = [name for name in listed if not pathlib.Path(name).is_file()]
pins = {}
for owner in vars(providers).values():
    for value in vars(owner).values() if isinstance(owner, type) else ():
        if isinstance(value, dict):
            pins.update({k: v for k, v in value.items() if isinstance(k, str) and isinstance(v, str) and len(v) == 64})
here = [name for name in pins if name in set(listed)]
changed = [name for name in here if hashlib.sha256(pathlib.Path(name).read_bytes()).hexdigest() != pins[name]]
print(f"{len(listed)} files listed, {len(missing)} missing; {len(here)} with a checksum, {len(changed)} changed", *missing[:20], *changed[:20])
assert listed and len(here) > 100 and not missing and not changed
'''
#: the part of a build that stood still: helper processes first, then the scorebug's team marks
PART_OF_A_BUILD = '''
import hashlib, sys, time
start = time.time()
import mod_editor
from mod_editor.core import nfl2k5_late_steps as late, nfl2k5_scorebug_resources as art, nfl2k5_scorebug_sprite as sprite
assert list(late.ordered_map(abs, range(-8, 0), 4)) == list(range(8, 0, -1))
digest, count = hashlib.sha256(), 0
for wide in (False, True):
    spec = sprite.compile_folder(None, wide, "auto").spec
    for team in sorted(art.TEAM_LOGOS):
        digest.update(sprite.mark_panel(spec, team).tobytes())
        count += 1
print(f"{count} team marks in {time.time() - start:.0f} s, sha256 {digest.hexdigest()}")
'''


def say(text: str) -> None:
    print(text, flush=True)


def run(*command, **more) -> None:
    say("$ " + " ".join(Path(part).name if os.sep in str(part) else str(part) for part in command))
    subprocess.run([str(part) for part in command], check=True, **more)


def unpack(work: Path) -> Path:
    """The archive, made as a release makes it, then unpacked as a person unpacks it."""
    stage, archive = work / "stage", work / (TOP + ".tar.gz")
    run(sys.executable, ROOT / "packaging/stage_release.py", ROOT / "packaging/release-allowlist.txt", stage, ROOT)
    code = ("import sys, pathlib; sys.path.insert(0, sys.argv[1]); import check_packaged_runtime as check; "
            "check.check_artifact = lambda *a, **k: None\n"        # that probe needs the packages a person does not have yet
            "import build_archive; build_archive.build(pathlib.Path(sys.argv[2]), sys.argv[3], pathlib.Path(sys.argv[4]), 1700000000)")
    run(sys.executable, "-c", code, ROOT / "packaging", stage, TOP, archive)
    shutil.rmtree(stage)
    downloads = work / "home" / "Downloads"
    downloads.mkdir(parents=True)
    run("tar", "-xzf", archive, cwd=downloads)
    archive.unlink()
    assert not (downloads / TOP / ".venv").exists()
    return downloads / TOP


def person(work: Path) -> dict[str, str]:
    """The environment of a person who never used the Studio; only the screen is replaced."""
    keep = {key: value for key, value in os.environ.items()
            if key in ("PATH", "LANG", "TERM", "USER", "LOGNAME", "SHELL", "TMPDIR", "SSL_CERT_FILE", "SSL_CERT_DIR")}
    return dict(keep, HOME=str(work / "home"), QT_QPA_PLATFORM="offscreen", MOD_STUDIO_NO_UPDATE_CHECK="1")


def add_closer(app: Path, stop: threading.Event) -> None:
    while not stop.wait(.1):
        for folder in app.glob(".venv/lib/python3*/site-packages"):
            (folder / "first_start_close.py").write_text(CLOSER, encoding="utf-8")
            (folder / "first_start_close.pth").write_text("import first_start_close\n", encoding="utf-8")
            return


def open_once(app: Path, launcher: str, work: Path, name: str, limit: int) -> None:
    receipt, ready = work / f"{name}.json", work / f"{name}.ready"
    env = dict(person(work), FIRST_START_RECEIPT=str(receipt), FIRST_START_READY=str(ready), MOD_STUDIO_UPDATE_READY=str(ready))
    stop, started = threading.Event(), time.monotonic()
    threading.Thread(target=add_closer, args=(app, stop), daemon=True).start()
    say(f"$ {launcher}    ({name})")
    process = subprocess.Popen([str(app / launcher)], cwd=work / "home", env=env, stdin=subprocess.DEVNULL, start_new_session=True)
    try:
        code = process.wait(timeout=limit)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        code = f"none: still running after {limit} s"
    finally:
        stop.set()
    if code != 0 or not receipt.is_file() or not ready.is_file():
        for log in (work / "home").rglob("last-launch.log"):
            say(log.read_text(encoding="utf-8", errors="replace")[-4000:])
        raise SystemExit(f"FAILED: {name}: exit code {code}, window {'opened' if receipt.is_file() else 'never opened'}")
    say(f"{name}: window opened and closed, exit code 0, {time.monotonic() - started:.0f} s: {receipt.read_text()}")
    seen = json.loads(receipt.read_text())
    assert seen["one thread"] == "1", seen


def own_tests(app: Path, work: Path) -> None:
    """In the unpacked Studio, with its own Python: the shipped files are what is tested."""
    python = app / ".venv/bin/python3"
    env = dict(person(work), PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(app))
    say("--- the files of the archive")
    subprocess.run([str(python), "-c", CHANGED_FILES], cwd=app, env=env, timeout=600, check=True)
    say("--- a part of a build: helper processes, then the scorebug's team marks")
    subprocess.run([str(python), "-c", PART_OF_A_BUILD], cwd=app, env=env, timeout=600, check=True)
    (app / "tests/mod_editor").mkdir(parents=True, exist_ok=True)
    for name in (*(f"mod_editor/{test}.py" for test in TESTS), *HELPERS):
        shutil.copy2(ROOT / "tests" / name, app / "tests" / name)
    failed = []
    for name in TESTS:
        say(f"--- {name}")
        if subprocess.run([str(python), str(app / "tests/mod_editor" / f"{name}.py")], cwd=app, env=env, timeout=900).returncode:
            failed.append(name)
    if failed:
        raise SystemExit("FAILED: " + ", ".join(failed))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("work", type=Path)
    parser.add_argument("--launcher", default="2K5-Mod-Studio.command")
    given = parser.parse_args()
    work = given.work.resolve()
    work.mkdir(parents=True)           # must be new: nothing of an earlier start
    app = unpack(work)
    open_once(app, given.launcher, work, "first start", 1200)
    open_once(app, given.launcher, work, "second start", 300)
    own_tests(app, work)
    say("FIRST START PASSED")


if __name__ == "__main__":
    main()
