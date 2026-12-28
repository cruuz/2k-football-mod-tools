"""Every module a shipped module imports, and every file the providers pin, is itself on the release list.

The 12/22 merge had five new files that the program imports or pins and the list did not name: the source tree passed every test,
and a user's copy would have stopped at the import."""
from __future__ import annotations

import ast
import re
import unittest
from fnmatch import fnmatch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIST = [line.strip() for line in (ROOT / "packaging/release-allowlist.txt").read_text(encoding="utf-8").splitlines()]
LISTED = {line for line in LIST if line and not line.startswith("#")}
PATTERNS = [line for line in LISTED if any(c in line for c in "*?")]


def shipped(relative: str) -> bool:
    return relative in LISTED or any(fnmatch(relative, p) for p in PATTERNS)


# The APF 2K8 studio ships as its own product; the shared code asks for it inside a guard.
def other_product(relative: str) -> bool:
    return relative.startswith(("mod_editor/apf_studio/", "tools/apf_"))


def module_file(dotted: str) -> str | None:
    base = dotted.replace(".", "/")
    return next((p for p in (base + ".py", base + "/__init__.py") if (ROOT / p).is_file()), None)


def imported(relative: str):
    package = relative.removesuffix(".py").split("/")[:-1]
    for node in ast.walk(ast.parse((ROOT / relative).read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else []
            base = ".".join([*base, *([node.module] if node.module else [])])
            names = [base, *(f"{base}.{alias.name}" for alias in node.names)]
        else:
            continue
        for name in names:
            found = module_file(name) if name.startswith("mod_editor") else None
            if found:
                yield found


class ReleaseListClosureTests(unittest.TestCase):
    def test_every_imported_module_is_on_the_list(self):
        missing = {}
        for relative in sorted(p for p in LISTED if p.startswith("mod_editor/") and p.endswith(".py")):
            for name in imported(relative):
                if not shipped(name) and not other_product(name):
                    missing.setdefault(name, relative)
        self.assertEqual(missing, {})

    def test_every_pinned_file_is_on_the_list(self):
        text = (ROOT / "mod_editor/core/providers.py").read_text(encoding="utf-8")
        pinned = {p for p in re.findall(r'"((?:mod_editor|data|tools|scripts)/[^"]+)": "[0-9a-f]{64}"', text)}
        self.assertGreater(len(pinned), 500)
        self.assertEqual(sorted(p for p in pinned if (ROOT / p).is_file() and not shipped(p) and not other_product(p)), [])


if __name__ == "__main__":
    unittest.main()
