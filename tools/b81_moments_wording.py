"""Studio texts say NFL Moments where they said (25th) Anniversary. Re-runnable: run it again after a merge.

    python3 tools/b81_moments_wording.py [--check]

Only text a person reads is changed (string literals with a blank in them, no docstrings, no comments, no names of files or
keys), and the texts of the tests that quote it. The game's own original strings stay: the modules that look for them
are left out.
"""
import argparse
import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ["mod_editor/core/build_steps.py", "mod_editor/core/mod_build.py", "mod_editor/core/nfl2k5_project_check.py",
         "mod_editor/core/nfl2k5_disc_check.py", "mod_editor/core/nfl2k5_era_kits.py", "mod_editor/core/nfl2k5_era_rules.py",
         "mod_editor/core/nfl2k5_moment_kits.py", "mod_editor/core/nfl2k5_stadium_dry_run.py",
         "mod_editor/core/nfl2k5_period_goalposts.py"]
FILES += [f"mod_editor/core/nfl2k5_{n}.py" for n in (
    "anniversary_kickoff", "espn25_more_moments", "classic_teams", "commentary_final", "decided_clock", "freeze_capture",
    "kickoff_blocking", "moment_scans", "moment_venues", "safe_text_banks", "super_bowl_patch", "throw_tuning")]
#: user guides, plain text; the changelog keeps what it said at the time
GUIDES = [f"docs/mod_editor/{n}.md" for n in (
    "2k5_mod_studio_faq", "2k5_mod_studio_getting_started", "freeze_capture_and_disc_check", "nfl2k5_espn25_authoring",
    "nfl2k5_hires_pack", "nfl2k5_moment_coaches", "super_bowl_user_art", "troubleshooting_history_field_art")]
RULES = [(r"(> )ESPN (\"\s*f?\")?(?=(?:25th )?Anniversary|NFL Moments)", r"\1\2"),
         (r"(?:ESPN )?25th Anniversary Moment ", "NFL Moments: moment "), (r"or Anniversary moment\b(?!s)", "or NFL Moments game"),
         (r"Chronological ESPN 25th Anniversary moments", "Chronological NFL Moments"),
         (r"(?:the )?ESPN 25th Anniversary mode", "NFL Moments"), (r"25 more Anniversary moments", "25 more NFL Moments"),
         (r"(?:ESPN )?(?:25th )?(?:[Hh]istoric )?Anniversary moments", "NFL Moments"),
         (r"Anniversary moment (?=kits?|rosters|setup|titles)", "NFL Moments "),
         (r"Anniversary rules by season", "NFL Moments: rules by season"),
         (r"(?:ESPN )?(?:25th )?Anniversary", "NFL Moments")]
KEEP = re.compile(r"is called NFL Moments|ESPN25th|25THANNIVERSARY")


def reworded(text):
    if KEEP.search(text):
        return text
    for old, new in RULES:
        text = re.sub(old, new, text)
    return text


def literals(source):
    """(start, end) offsets of every string token that a person may read."""
    tree = ast.parse(source)
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.body
            and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
    lines = [0]
    raw = source.encode()
    for line in raw.splitlines(keepends=True):
        lines.append(lines[-1] + len(line))
    spans = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Constant, ast.JoinedStr)) and id(n) not in docs:
            if isinstance(n, ast.Constant) and not (isinstance(n.value, str) and "nniversary" in n.value and " " in n.value):
                continue
            a, b = lines[n.lineno - 1] + n.col_offset, lines[n.end_lineno - 1] + n.end_col_offset
            if b"nniversary" in raw[a:b]:
                spans.add((a, b))
    return raw, sorted(s for s in spans if not any(o != s and o[0] <= s[0] and s[1] <= o[1] for o in spans))


def change(path, only=None):
    source = path.read_text()
    if "nniversary" not in source:
        return source, source, []
    raw, spans = literals(source)
    out, at, said = b"", 0, []
    for a, b in spans:
        old = raw[a:b].decode()
        new = reworded(old)
        if only is not None and new != old and not any(k in old for k in only):
            new = old
        if new != old:
            said += re.findall(r"[^\"'\n{}]*nniversary[^\"'\n{}]*", old)
        out += raw[at:a] + new.encode()
        at = b
    return source, (out + raw[at:]).decode(), said


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    files = [ROOT / f for f in FILES] + sorted((ROOT / "mod_editor/gui").glob("*.py"))
    changed, said = [], set()
    for path in files:
        old, new, texts = change(path)
        said |= {t.strip() for t in texts if len(t.strip()) > 12}
        if new != old:
            changed.append(path)
            if not args.check:
                path.write_text(new)
    for path in (ROOT / g for g in GUIDES):
        old = path.read_text()
        new = reworded(old)
        if new != old:
            changed.append(path)
            if not args.check:
                path.write_text(new)
    if not args.check:
        for path in sorted((ROOT / "tests").rglob("test_*.py")):
            if path.name == "test_nfl2k5_moments_name.py":
                continue
            old, new, _ = change(path, said)
            if new != old:
                changed.append(path)
                path.write_text(new)
    print(json.dumps({"changed": [str(p.relative_to(ROOT)) for p in changed], "check": args.check}, indent=1))
    return 1 if args.check and changed else 0


if __name__ == "__main__":
    raise SystemExit(main())
