"""Every data FILE a shipped module names by a constant path ships (merge 12/10, the jax.png miss).

stream-art I35's nfl2k5_jaguars_logo_2026 reads ``ROOT / "data" / "nfl2k5_scorebug_assets" / "logos" / "jax.png"`` at
build time, but packaging/check_build_data_allowlist.py excluded that file as a legacy authoring helper, so the Setup and
the archives did not carry it and every SOFTDRINK (and Advanced) build from them stopped at the Jaguars step. The
allowlist audit could not see it: it does not read path constants.

This test reads every shipped Python module (an allowlisted .py under mod_editor/ or tools/) for constant paths into
data/: ``<ROOT|REPO|_ROOT|parents[n]> / "data" / "a" / "b" ...`` chains and ``"data/..."`` string literals. Each one
that names an existing FILE in the repo must be in packaging/release-allowlist.txt. Folders are left to the
allowlist's own per-file entries, and names built at run time are out of reach of a scan; the gate builds from the
extracted Setup are the behavioural proof. A constant that names a development-only file must say so in EXCEPTIONS.
"""
from __future__ import annotations

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHAIN = re.compile(r'(?:\bROOT|\bREPO|\b_ROOT|\bREPO_ROOT|parents\[\d\])\s*/\s*"data"((?:\s*/\s*"[^"]+")+)')
LITERAL = re.compile(r'["\'](data/[A-Za-z0-9_./-]+\.[A-Za-z0-9]+)["\']')
# constant paths in shipped code that are deliberately not shipped (never read by a Studio user's build), with why
EXCEPTIONS: dict[str, str] = {}


def _allowlist() -> set[str]:
    return {s.strip() for s in (ROOT / "packaging/release-allowlist.txt").read_text(encoding="utf-8").splitlines()
            if s.strip() and not s.startswith("#")}


def _allowed(path: str, entries: set[str]) -> bool:
    parts = path.split("/")
    return path in entries or any("/".join(parts[:i]) + "/" in entries for i in range(1, len(parts)))


def _shipped_modules(entries: set[str]) -> list[Path]:
    try:
        tracked = subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "mod_editor", "tools"], text=True).split()
    except (OSError, subprocess.CalledProcessError):
        tracked = [p.relative_to(ROOT).as_posix() for p in list((ROOT / "mod_editor").rglob("*.py")) + list((ROOT / "tools").rglob("*.py"))]
    return [ROOT / f for f in tracked if f.endswith(".py") and _allowed(f, entries)]


def named_data_files(entries: set[str]) -> dict[str, set[str]]:
    """{data file path: {modules naming it}} for every constant path that names an existing file."""
    found: dict[str, set[str]] = {}
    for module in _shipped_modules(entries):
        text = module.read_text(encoding="utf-8", errors="ignore")
        names = ["data/" + "/".join(re.findall(r'"([^"]+)"', m.group(1))) for m in CHAIN.finditer(text)]
        names += [m.group(1) for m in LITERAL.finditer(text)]
        for name in names:
            if (ROOT / name).is_file():
                found.setdefault(name, set()).add(module.relative_to(ROOT).as_posix())
    return found


def data_files_named_by_shipped_documents(entries: set[str]) -> dict[str, set[str]]:
    """{data file: {shipped JSON documents naming it}}: string values in a shipped data/*.json that resolve, under data/
    or the repo root, to an existing tracked file (the b81u kit document's "emblem": "nfl2k5_scorebug_assets/logos/no.png",
    read through nfl2k5_kit_rule_emblem's DATA / op["emblem"])."""
    import json
    found: dict[str, set[str]] = {}
    shipped = [p for p in (ROOT / "data").rglob("*.json") if _allowed(p.relative_to(ROOT).as_posix(), entries)]

    def strings(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, dict):
            for v in value.values():
                yield from strings(v)
        elif isinstance(value, list):
            for v in value:
                yield from strings(v)
    for doc in shipped:
        try:
            body = json.loads(doc.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError):
            continue
        for value in set(strings(body)):
            if "/" not in value or len(value) > 200 or value.startswith(("/", "http")):
                continue
            for name in ("data/" + value, value):
                if name.startswith("data/") and (ROOT / name).is_file():
                    found.setdefault(name, set()).add(doc.relative_to(ROOT).as_posix())
    return found


class ShippedDataPaths(unittest.TestCase):
    def test_every_data_file_a_shipped_document_names_ships(self):
        entries = _allowlist()
        missing = {name: sorted(docs) for name, docs in data_files_named_by_shipped_documents(entries).items()
                   if not _allowed(name, entries) and name not in EXCEPTIONS}
        self.assertEqual(missing, {}, "shipped data documents name data files the Setup does not carry")
        self.assertIn("data/nfl2k5_scorebug_assets/logos/no.png", data_files_named_by_shipped_documents(entries))

    def test_the_allowlist_match_uses_posix_paths_whatever_the_os(self):
        """Windows regression (hosted run 48779213883): str(Path.relative_to) gives backslashes there, so no document
        matched the POSIX allowlist and the scan came back empty. The allowlist test takes the posix form."""
        from pathlib import PureWindowsPath
        entries = {"data/nfl2k5_kit_rules.json", "data/nfl2k5_scorebug_assets/"}
        win = PureWindowsPath(r"C:\repo\data\nfl2k5_kit_rules.json").relative_to(PureWindowsPath(r"C:\repo"))
        self.assertFalse(_allowed(str(win), entries))
        self.assertTrue(_allowed(win.as_posix(), entries))
        self.assertTrue(_allowed(PureWindowsPath(r"data\nfl2k5_scorebug_assets\logos\no.png").as_posix(), entries))

    def test_every_data_file_a_shipped_module_names_ships(self):
        entries = _allowlist()
        missing = {name: sorted(users) for name, users in named_data_files(entries).items()
                   if not _allowed(name, entries) and name not in EXCEPTIONS}
        self.assertEqual(missing, {}, "shipped code names data files the Setup does not carry "
                                      "(add them to packaging/release-allowlist.txt, or to EXCEPTIONS with the reason)")

    def test_the_jaguars_logo_ships(self):
        self.assertIn("data/nfl2k5_scorebug_assets/logos/jax.png", _allowlist())
        self.assertIn("data/nfl2k5_scorebug_assets/logos/jax.png", named_data_files(_allowlist()))

    def test_the_scan_sees_the_jaguars_constant(self):
        """Fail-first witness: without the allowlist line the rule names exactly the Jaguars logo."""
        entries = _allowlist() - {"data/nfl2k5_scorebug_assets/logos/jax.png"}
        missing = {n for n in named_data_files(entries) if not _allowed(n, entries) and n not in EXCEPTIONS}
        self.assertIn("data/nfl2k5_scorebug_assets/logos/jax.png", missing)


class InstallManifest(unittest.TestCase):
    """install-manifest.txt (packaging/write_install_manifest.py) lists exactly what the allowlist ships."""

    def test_the_manifest_is_current_and_lists_itself(self):
        sys_path = str(ROOT / "packaging")
        import importlib.util
        spec = importlib.util.spec_from_file_location("write_install_manifest", ROOT / "packaging/write_install_manifest.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual((ROOT / "install-manifest.txt").read_text(encoding="utf-8"), mod.text(),
                         "run python3 packaging/write_install_manifest.py")
        lines = (ROOT / "install-manifest.txt").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], "# 2K5 Mod Studio install manifest v1")
        self.assertIn("install-manifest.txt", lines)
        self.assertIn("install-manifest.txt", _allowlist())
        self.assertIn("data/nfl2k5_scorebug_assets/logos/jax.png", lines)
        self.assertEqual(lines[1:], sorted(set(lines[1:])))
        self.assertFalse([l for l in lines[1:] if l.startswith("/") or "\\" in l or ".." in l.split("/")])
        gone = [l for l in lines[1:] if not (ROOT / l).is_file()]
        self.assertEqual(gone, [], "a listed file that is not in the tree stops every build in its first check")


if __name__ == "__main__":
    unittest.main()
