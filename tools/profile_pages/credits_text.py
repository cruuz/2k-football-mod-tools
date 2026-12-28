"""credits.txt as tables for credits.h: source() -> C. Stops on a letter the game's font does not have and on what cannot fit."""
from pathlib import Path
import re

FILE = Path(__file__).resolve().parent / "credits.txt"
PARTS = {"CREATOR": (2, 2), "PAVING THE WAY": (4, 6), "SPECIAL THANKS": (2, 4), "TOOLS AND RESEARCH": (1, 5), "THANKS TO": (1, 390), "AI MODELS": (2, 40), "ORIGINAL GAME": (3, 3)}
LARGE, SMALL, OTHERS = 5, 2, 5                      # lines of models in the two large boxes and in the others; how many others


def read(path=FILE):
    """{part: its lines}; THANKS TO as (name,) or (name, idea) in order, each name once; AI MODELS as [(maker, what, [models])]."""
    parts, now = {}, None
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        if bad := [c for c in line if not " " <= c <= "~" or c == "|"]:
            raise ValueError(f"credits.txt line {number}: the game's font has no {bad[0]!r}")
        if line.startswith("["):
            now = line.strip()[1:-1]
            if now not in PARTS or now in parts:
                raise ValueError(f"credits.txt line {number}: unknown or second part {now!r}")
            parts[now] = []
        elif now is None:
            raise ValueError(f"credits.txt line {number}: no part before it")
        else:
            parts[now].append(line.rstrip())
    if list(parts) != list(PARTS):
        raise ValueError(f"credits.txt: the parts are {', '.join(PARTS)}, in this order")
    for name, (least, most) in PARTS.items():
        if not least <= len(parts[name]) <= most:
            raise ValueError(f"credits.txt: {name} has {len(parts[name])} lines, {least} to {most} fit")
    tools = [tuple(p.strip() for p in re.split(r": | / ", line)) for line in parts["TOOLS AND RESEARCH"]]
    if any(len(t) != 3 or not all(t) for t in tools):
        raise ValueError("credits.txt: a line of TOOLS AND RESEARCH is name: work / what we have from it")
    parts["TOOLS AND RESEARCH"] = tools
    names = [tuple(p.strip() for p in re.split(r":\s+", n, maxsplit=1)) for n in parts["THANKS TO"]]
    if any(len(n) == 2 and len(n[0]) + len(n[1]) > 24 for n in names):
        raise ValueError("credits.txt: an idea in THANKS TO is too long to stand beside its name")
    if len({n[0].casefold() for n in names}) != len(names):
        raise ValueError("credits.txt: a name stands twice in THANKS TO")
    parts["THANKS TO"] = sorted(names, key=lambda n: (n[0].casefold(), n[0]))
    makers = []
    for line in parts["AI MODELS"]:
        if line.startswith(" "):
            if not makers:
                raise ValueError("credits.txt: a model without a maker")
            makers[-1][2].append(line.strip())
        else:
            maker, colon, what = line.partition(":")
            if not colon or not what.strip():
                raise ValueError(f"credits.txt: {line!r} does not say what it did")
            makers.append((maker.strip(), what.strip(), []))
    if not 2 <= len(makers) <= 2 + OTHERS:
        raise ValueError(f"credits.txt: {len(makers)} makers, 2 to {2 + OTHERS} fit")
    for i, (maker, _, models) in enumerate(makers):
        if not 1 <= len(models) <= (LARGE if i < 2 else SMALL):
            raise ValueError(f"credits.txt: {maker} has {len(models)} lines of models")
        if makers[i][1].count(" / ") > (i < 2):
            raise ValueError(f"credits.txt: too many lines for what {maker} did")
    parts["AI MODELS"] = makers
    return parts


def source(path=FILE):
    quote = lambda s: 'u"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'
    table = lambda name, rows: f"static const Text {name}[] = {{{', '.join(map(quote, rows))}}};\n"
    parts, out = read(path), "// Written from credits.txt by credits_text.py.\n"
    for name, var in (("CREATOR", "creator"), ("PAVING THE WAY", "paving"), ("SPECIAL THANKS", "special"), ("ORIGINAL GAME", "original")):
        out += table(var, parts[name]) + f"#define N_{var.upper()} {len(parts[name])}\n"
    # one string of plain letters: name, zero; or name, one, idea, zero
    out += "static const char thanks[] = " + " ".join(" ".join(quote(w)[1:-1] + end for w, end in zip(n, ('\\0"',) if len(n) == 1 else ('\\1"', '\\0"'))) for n in parts["THANKS TO"]) + ";\n"
    out += f"#define N_THANKS {len(parts['THANKS TO'])}\n"
    tools = parts["TOOLS AND RESEARCH"]
    out += "static const struct { Text who, work, gave; } tools[] = {" + ", ".join("{" + ", ".join(map(quote, t)) + "}" for t in tools) + "};\n"
    out += f"#define N_TOOLS {len(tools)}\n"
    models = parts["AI MODELS"]
    out += table("model_lines", [line for _, _, lines in models for line in lines])
    out += "static const struct { Text maker, what, more; unsigned char n; } makers[] = {" + ", ".join(
        f"{{{quote(a)}, {quote(b.partition(' / ')[0])}, {quote(b.partition(' / ')[2]) if ' / ' in b else 0}, {len(c)}}}" for a, b, c in models) + "};\n"
    return out + f"#define N_MAKERS {len(models)}\n"
