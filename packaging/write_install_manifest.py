"""Write install-manifest.txt (the app root, beside mod_editor/): every file a 2K5 Mod Studio release ships (packaging/release-allowlist.txt).

The Studio's first checks read it when it is present (a Setup or archive install; a git checkout ships no manifest
check because the file is staged like any other allowlisted file, see below) and refuse a build before anything is
written when a listed file is missing, so a damaged or incomplete install is named in a second instead of failing
20 minutes into a build (integrator 12/10, the jax.png miss).

Format (v1): UTF-8 text, "\n" line ends. Line 1 is the header "# 2K5 Mod Studio install manifest v1". Every other
non-empty line is one shipped file, a POSIX relative path from the app root (the folder holding mod_editor/ and this file), sorted,
no duplicates; lines starting with "#" are comments. The manifest lists itself. It is committed and allowlisted, and
tests/mod_editor/test_b81_shipped_data_paths.py fails when it no longer equals the allowlist (re-run this script).

usage: python3 packaging/write_install_manifest.py [--check]
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALLOWLIST = ROOT / "packaging/release-allowlist.txt"
MANIFEST = ROOT / "install-manifest.txt"
HEADER = "# 2K5 Mod Studio install manifest v1"
SELF = "install-manifest.txt"


def entries() -> list[str]:
    rows = {s.strip() for s in ALLOWLIST.read_text(encoding="utf-8").splitlines() if s.strip() and not s.startswith("#")}
    rows.add(SELF)
    return sorted(rows)


def text() -> str:
    return "\n".join([HEADER, *entries()]) + "\n"


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--check" in argv:
        ok = MANIFEST.is_file() and MANIFEST.read_text(encoding="utf-8") == text()
        print("install manifest current" if ok else "install manifest is stale: run packaging/write_install_manifest.py")
        return 0 if ok else 1
    MANIFEST.write_text(text(), encoding="utf-8", newline="\n")
    print(f"wrote {MANIFEST.relative_to(ROOT)}: {len(entries())} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
