"""b77.5 fast2: which repository code and data does a late build step actually use?

``trace(function)`` runs it with a profile hook and an audit hook and returns the repository files whose
functions ran and the non-code repository files or ``data/`` folders it opened. ``declaration(trace_result)`` widens that by one hop of
module-body imports (constants a used module takes from another), which is how nfl2k5_late_steps.STEP_CODE was
written. The test suite re-traces each step on real inputs and fails if a step runs a file or opens data that
STEP_CODE does not list.
"""
from __future__ import annotations

import ast
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]


def _relative(filename: str) -> str | None:
    if filename.startswith("<"):
        return None     # <frozen os>, <string>: not repository files
    try:
        relative = Path(filename).resolve().relative_to(ROOT)
    except (OSError, ValueError):
        return None
    if relative.parts[0] in ("tests", "reports") or "__pycache__" in relative.parts:
        return None
    return relative.as_posix()


# b81 (coordinator 11/29): sys.addaudithook cannot be undone, so the hook is installed once and does nothing unless a
# trace() call is running. trace() used to add a fresh hook each call and leave it on for the rest of the process: after
# any traced late step, every open() in a later test ran _relative's pathlib.Path(...).resolve(), and a test that sets
# os.name to "nt" (test_xdvdfs_compact's Windows replace test) got NotImplementedError out of its own read_bytes().
_OPEN_COLLECTORS: list = []     # the running trace() calls' open() collectors (innermost last)
_HOOK_INSTALLED = False


def _audit(event, arguments):
    if not _OPEN_COLLECTORS or event != "open":
        return
    try:
        _OPEN_COLLECTORS[-1](arguments)
    except Exception:  # noqa: BLE001 -- an audit hook must never break the program it watches
        pass


def trace(function, *args, **kwargs):
    """(result, {"code": sorted files whose functions ran, "data": sorted files or data/ folders it opened})."""
    global _HOOK_INSTALLED
    files: set[str] = set()
    data: set[str] = set()
    seen: dict[str, str | None] = {}

    def profile(frame, event, _arg):
        if event != "call":
            return
        code = frame.f_code
        if code.co_name == "<module>":
            return
        name = code.co_filename
        if name not in seen:
            try:
                seen[name] = _relative(name)
            except Exception:  # noqa: BLE001 -- a profile hook must never break the function it traces
                seen[name] = None
        if seen[name]:
            files.add(seen[name])

    def opened(arguments):
        if arguments and isinstance(arguments[0], str | Path):
            relative = _relative(str(arguments[0]))
            if relative and not relative.endswith((".py", ".pyc", ".so", ".pyd")) and not relative.startswith(".git/"):
                # a folder under data/ stands for all its files (the art a step reads varies with its input)
                data.add("/".join(relative.split("/")[:2]) if relative.startswith("data/") and relative.count("/") >= 2
                         else relative)

    if not _HOOK_INSTALLED:
        sys.addaudithook(_audit)
        _HOOK_INSTALLED = True
    _OPEN_COLLECTORS.append(opened)
    sys.setprofile(profile)
    try:
        result = function(*args, **kwargs)
    finally:
        sys.setprofile(None)
        _OPEN_COLLECTORS.remove(opened)
    return result, {"code": sorted(files), "data": sorted(data)}


def _module_file(name: str) -> str | None:
    parts = name.split(".")
    for base in (ROOT, ROOT / "tools"):
        path = base.joinpath(*parts)
        if path.with_suffix(".py").is_file():
            return path.with_suffix(".py").relative_to(ROOT).as_posix()
    return None


def body_imports(relative: str) -> set[str]:
    """Repository files a source file imports at module level (not inside functions)."""
    path = ROOT / relative
    tree = ast.parse(path.read_bytes())
    parts = list(Path(relative).with_suffix("").parts)
    package = parts[:-1]
    found: set[str] = set()

    def visit(nodes):
        for node in nodes:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    target = _module_file(alias.name)
                    if target:
                        found.add(target)
            elif isinstance(node, ast.ImportFrom):
                base = (node.module or "").split(".") if node.module else []
                if node.level:
                    keep = package[:len(package) - (node.level - 1)] if node.level > 1 else package
                    base = keep + base
                for alias in node.names:
                    for candidate in (".".join(base + [alias.name]), ".".join(base)):
                        target = _module_file(candidate) if candidate else None
                        if target:
                            found.add(target)
            elif isinstance(node, ast.ClassDef | ast.If | ast.Try | ast.With):
                for field in ("body", "orelse", "finalbody", "handlers"):
                    inner = getattr(node, field, None)
                    if inner:
                        visit(inner if field != "handlers" else [stmt for h in inner for stmt in h.body])
    visit(tree.body)
    found.discard(relative)
    return found


def declaration(traced: dict) -> dict:
    code = set(traced["code"])
    for relative in list(code):
        code |= body_imports(relative)
    return {"code": tuple(sorted(code)), "data": tuple(traced["data"])}
