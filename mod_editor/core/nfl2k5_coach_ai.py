"""Automatic current-NFL coach playback and generated-coach portraits.

Profiles are authored targets compiled against exact PLAY bytes, never bundled
retail resources. The reserved tail stays inside the original resource span.
"""
from __future__ import annotations

import functools
import hashlib
import json
import os
from pathlib import Path
import struct

from . import nfl2k5_vip as vip
from . import nfl2k5_playbook_inspector as ip

ROOT = Path(__file__).resolve().parents[2]
PROFILE_OFFSET, PROFILE_SIZE, HEADER_SIZE = 0x13000, 896, 128
BODY_SIZE, CONTEXT_SIZE = 0x13390, 0x21A0
MAGIC = b"COACHAI1"
VALID_MARKER = 0x314B4F43
OWNER = "nfl2k5_coach_ai"
CODE_SIZE, DATA_SIZE = 5120, 128
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (OWNER, "data", DATA_SIZE, 16))
BUILD_CAPTION = "Automatic 2026 CPU coach profiles (experimental)"
HELP_TEXT = ("Retail: CPU teams use their native coach tendencies. Patch: use automatic 2026 coach "
             "profiles for current NFL CPU teams in Play Now, Season, Franchise and playoffs. "
             "Explicit Coach Matchup choices win. Rebuilds profiles for the final playbooks and "
             "includes VIP-aware Modern 2. Each club uses the profile of the 2026 head coach it has, "
             "also after a coaching staff change; a club whose coach has no 2026 profile keeps its "
             "native tendencies. Enabled in the SOFTDRINK experimental preset; "
             "turn this setting off to keep native coach tendencies.")


class CoachAIError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise CoachAIError(message)


def compact_tendency(value):
    """Keep compiler inputs, observed counts and source audit; omit full grids."""
    require(value.get("schema") == "nfl2k5_coach_tendencies/v1", "Unknown coach tendency schema")
    keys = ("schema", "team", "coach", "provenance", "sources", "charting_sources", "participation_sources",
            "charting_join", "participation_join", "games", "season_calls", "overall", "native_statistics",
            "fourth_down", "two_point", "native_decision_projections", "defense", "native_offense_pools", "limitations")
    return {k: value[k] for k in keys if k in value}


def portrait_rows():
    return json.loads((ROOT / "data/vip/coach_portraits_2026.json").read_text(encoding="utf-8"))


# b780 c2-staff: the kernel's 32-row table (``struct Portrait portraits[32]`` in tools/nfl2k5_coach_ai.c) says, per
# club book, which coach's profile that book may carry: identity, legacy identity, book, team asset, picture, alias
# picture and profile name. It is one contiguous block in the kernel's read-only data with no relocation inside
# (recompiling the kernel with other rows changes only these bytes: tablecheck), so a build
# whose clubs employ other coaches writes other rows into the same kernel code. A club without a 2026 profile gets a
# vacant row (identity 0, asset 0xFFFF, name 13 x U+FFFF): no profile tag and no VIP portrait can match it.
TABLE_ROWS, TABLE_ROW_SIZE = 32, 44
TABLE_SIZE = TABLE_ROWS * TABLE_ROW_SIZE
VACANT_ASSET = 0xFFFF
VACANT_NAME = b"\xff\xff" * 13
_ROW = struct.Struct("<IIHHHH26sH")


@functools.lru_cache(maxsize=1)
def _default_rows():
    rows = sorted(portrait_rows(), key=lambda r: r["book_index"])
    return tuple(tuple(sorted(dict(identity=r["identity"], legacy_identity=r["legacy_identity"],
                                   book_index=r["book_index"], asset=r["asset"], portrait=r["portrait"],
                                   alternate_portrait=r.get("alternate_portrait", 0), name=r["name"]).items()))
                 for r in rows)


def default_table():
    """The shipped rows: every club's own 2026 head coach (data/vip/coach_portraits_2026.json). A fresh list."""
    return [dict(row) for row in _default_rows()]


def vacant_row(index):
    return dict(identity=0, legacy_identity=0, book_index=index, asset=VACANT_ASSET, portrait=0,
                alternate_portrait=0, name=None)


def _encode_row(row):
    if row["name"] is None:
        name = VACANT_NAME
    else:
        name = row["name"].encode("utf-16le").ljust(26, b"\0")
    return _ROW.pack(row["identity"], row["legacy_identity"], row["book_index"], row["asset"], row["portrait"],
                     row.get("alternate_portrait") or 0, name, 0)


def encode_table(rows):
    check_table(rows)
    return b"".join(_encode_row(r) for r in rows)


def decode_table(raw):
    require(len(raw) == TABLE_SIZE, "Coach AI table has the wrong size")
    rows = []
    for index in range(TABLE_ROWS):
        identity, legacy, book, asset, photo, alternate, name, pad = _ROW.unpack_from(raw, index * TABLE_ROW_SIZE)
        require(pad == 0, "Coach AI table padding is not zero")
        if name == VACANT_NAME:
            text = None
        else:
            units = struct.unpack("<13H", name)
            require(0 in units, "Coach AI table name is unterminated")
            end = units.index(0)
            require(all(u == 0 for u in units[end:]), "Coach AI table name has bytes after its end")
            text = name[:end * 2].decode("utf-16le")
        rows.append(dict(identity=identity, legacy_identity=legacy, book_index=book, asset=asset, portrait=photo,
                         alternate_portrait=alternate, name=text))
    check_table(rows)
    return rows


def check_table(rows):
    """Refuse junk: 32 rows in book order; a row is vacant (exactly) or names a coach on that club's book (the club's
    own team asset, a picture, a 1..12-unit name, a nonzero identity), and no coach appears in two rows."""
    require(isinstance(rows, (list, tuple)) and len(rows) == TABLE_ROWS, "Coach AI table needs 32 rows")
    assets = [r["asset"] for r in default_table()]
    identities = set()
    for index, row in enumerate(rows):
        require(set(row) >= {"identity", "legacy_identity", "book_index", "asset", "portrait", "name"},
                f"Coach AI table row {index} is incomplete")
        require(row["book_index"] == index, f"Coach AI table row {index} names book {row['book_index']}")
        if row["name"] is None:
            require((row["identity"], row["legacy_identity"], row["asset"], row["portrait"],
                     row.get("alternate_portrait") or 0) == (0, 0, VACANT_ASSET, 0, 0),
                    f"Coach AI table row {index} is neither a coach nor vacant")
            continue
        name = row["name"]
        require(isinstance(name, str) and name and "\0" not in name and "\uffff" not in name
                and len(name.encode("utf-16le")) <= 24, f"Coach AI table row {index} has an invalid name")
        require(row["asset"] == assets[index], f"Coach AI table row {index} is not that club's team asset")
        for key in ("identity", "legacy_identity"):
            require(type(row[key]) is int and 0 < row[key] <= 0xFFFFFFFF, f"Coach AI table row {index}: bad {key}")
        for key in ("portrait", "alternate_portrait"):
            require(type(row.get(key) or 0) is int and 0 <= (row.get(key) or 0) <= 0xFFFF,
                    f"Coach AI table row {index}: bad {key}")
        require(row["portrait"] != 0, f"Coach AI table row {index} has no picture")
        require(row["identity"] not in identities, f"Coach AI table row {index} repeats a coach")
        identities.add(row["identity"])


def table_offset(variant="b780"):
    """Byte offset of the table inside the kernel template, found by its symbol and checked by content."""
    code, relocations, labels = _template(variant)
    at = labels.get("portraits")
    if at is None:
        at = code.find(_default_table_bytes())
    require(at is not None and at >= 0 and code[at:at + TABLE_SIZE] == _default_table_bytes(),
            f"Coach AI {variant} kernel table not found")
    require(not any(at - 4 < off < at + TABLE_SIZE for off, _, _, _ in relocations),
            "Coach AI table overlaps a relocation")
    return at


@functools.lru_cache(maxsize=1)
def _default_table_bytes():
    return b"".join(_encode_row(r) for r in default_table())


def fnv(data):
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xFFFFFFFF
    return value


def tag_checksum(tag):
    copy = bytearray(tag)
    copy[0x14:0x18] = bytes(4)
    copy[0x1C:0x20] = bytes(4)
    return fnv(copy)


def _shape(resource):
    require(len(resource) == BODY_SIZE + 32, "Unsupported PLAY resource size")
    require(resource[32 + 12:32 + 16] == b"PLAY", "Expected native PLAY resource")
    used = struct.unpack_from("<I", resource, 32 + 0x1083C)[0]
    require(0x10840 + used * 2 <= PROFILE_OFFSET, "Declared PLAY strings overlap coach profile storage")


def _tag_header(resource):
    """The parsed, self-consistent tag of an exact compiled book (magic, version, checksum, exact-book digest and
    raw fingerprint, terminated name); CoachAIError for missing, foreign or stale tails."""
    _shape(resource)
    lo = 32 + PROFILE_OFFSET
    tag = resource[lo:lo + PROFILE_SIZE]
    require(tag[:8] == MAGIC, "Missing or foreign coach profile tag")
    version, book, asset, photo = struct.unpack_from("<4H", tag, 8)
    fingerprint, checksum, identity, marker = struct.unpack_from("<4I", tag, 16)
    require(version == 1 and book < 32 and marker == 0, "Unsupported or runtime-mutated coach profile header")
    require(checksum == tag_checksum(tag), "Corrupt coach profile checksum")
    original = resource[:lo] + bytes(PROFILE_SIZE) + resource[lo + PROFILE_SIZE:]
    digest = hashlib.sha256(original).digest()
    require(digest == tag[32:64], "Coach profile does not match the exact compiled book")
    require(fingerprint == fnv(resource[32 + 0x30:lo]), "Coach raw-book fingerprint mismatch")
    units = struct.unpack_from("<13H", tag, 64)
    require(0 in units, "Coach profile name is unterminated")
    name = tag[64:64 + units.index(0) * 2].decode("utf-16le")
    return dict(book=book, asset=asset, photo=photo, identity=identity, name=name, digest=digest,
                fingerprint=fingerprint, tag=tag)


def _table_row(table, book):
    if table is None:
        return default_table()[book]
    if isinstance(table, dict):
        return table.get(book) or vacant_row(book)
    return table[book]


def inspect_profile(resource, table=None):
    """The tag of an exact compiled book, checked against the kernel table rows ``table`` (the shipped rows when
    None; a list of 32 rows or {book: row})."""
    header = _tag_header(resource)
    book = header["book"]
    row = _table_row(table, book)
    require(row["name"] is not None and (header["asset"], header["photo"], header["identity"], header["name"])
            == (row["asset"], row["portrait"], row["identity"], row["name"]),
            "Coach profile identity does not match the current NFL directory")
    team = next(r["team"] for r in portrait_rows() if r["book_index"] == book)
    return dict(team=team, book_index=book, asset=header["asset"], portrait=header["photo"],
                identity=header["identity"], name=header["name"], book_sha256=header["digest"].hex(),
                raw_fingerprint=header["fingerprint"], profile_sha256=hashlib.sha256(header["tag"]).hexdigest())


def _studio_identity(header):
    """A tag the Studio writes: a 2026 head coach's identity (on any club's book, b780 staff moves) or a created
    coach's (nfl2k5_coach_staff)."""
    from . import nfl2k5_coach_staff as staff
    if any((r["identity"], r["name"]) == (header["identity"], header["name"]) for r in portrait_rows()):
        return True
    return header["identity"] == vip.coach_identity(staff.CREATED_IDENTITY_TEAM, header["name"])


def strip_profile(resource):
    _shape(resource)
    lo = 32 + PROFILE_OFFSET
    tag = resource[lo:lo + PROFILE_SIZE]
    if tag != bytes(PROFILE_SIZE):
        # Refuse stale/foreign data; never erase blindly. A b780 staff build moves coaches between books, so a valid
        # Studio tag is any exact-book tag with a Studio coach identity, not only the book's shipped row.
        require(_studio_identity(_tag_header(resource)), "Coach profile identity does not match the current NFL directory")
    return resource[:lo] + bytes(PROFILE_SIZE) + resource[lo + PROFILE_SIZE:]


def expand_profile(resource, table=None):
    """Reference expansion for byte comparison with the actual native kernel (``table``: as ``inspect_profile``).

    Unmapped statistics are zero here; runtime seeds them with native 2818D0.
    """
    info = inspect_profile(resource, table)
    p = resource[32 + PROFILE_OFFSET + HEADER_SIZE:32 + PROFILE_OFFSET + PROFILE_SIZE]
    out = bytearray(CONTEXT_SIZE)
    struct.pack_into("<i", out, 0x34, info["book_index"])
    at = 0
    for i in range(20):
        base = 0x3C + i * 128
        out[base] = 1
        for j in range(1, 9):
            flip, form, play = p[at:at + 3]
            out[base + 2 + j * 14] = flip
            out[base + 2 + j * 14 + 7:base + 2 + j * 14 + 9] = bytes((form, play))
            at += 3
    for i in range(15):
        base = 0xA3C + i * 62
        out[base] = 1
        for j in range(1, 5):
            out[base + 2 + j * 12 + 3:base + 2 + j * 12 + 6] = p[at:at + 3]
            at += 3
    struct.pack_into("<4H", out, 0xDF6, 1, 0, 1, 0)
    out[0xE90:0xE98] = p[660:668]
    out[0x20B8:0x2118] = p[668:764]
    out[0x2186:0x218A] = p[764:768]
    return bytes(out)


def build_profile(resource, tendency, *, varied=True, row=None, defense=None):
    """Compile ``tendency`` against the exact book ``resource``. ``row`` (a kernel table row; b780 c2-staff) binds the
    profile to that book's club and coach (a moved or created coach); the default is the coach's own 2026 club.
    ``defense``: book code of the defensive coordinator whose rings are fitted (default: the coach's 2026 club)."""
    original = strip_profile(resource)
    spec = tendency["provenance"]
    if row is None:
        own = next((r for r in portrait_rows() if r["team"] == tendency["team"]), None)
        require(own is not None, "No current NFL coach identity for team")
        require((spec["native_book_index"], spec["profile_name"]) == (own["book_index"], own["name"]),
                "Coach tendency directory and portrait identity disagree")
        row = default_table()[own["book_index"]]
    else:
        require(row.get("name") is not None, "A vacant table row has no profile")
        check = [vacant_row(i) for i in range(TABLE_ROWS)]
        check[row["book_index"]] = row
        check_table(check)
    book_index = row["book_index"]
    # A clean context, not a person's USR record or preferences.
    empty = bytearray(vip.SIZE)
    struct.pack_into("<I", empty, 0, 1)
    save, receipt = vip.build_coach(vip.VipSave.decode(bytes(empty)), original, tendency,
                                   row["name"], book_index, varied=varied, defense_team=defense)
    ctx = bytearray(save.payload[vip.CONTEXT:vip.CONTEXT + CONTEXT_SIZE])
    passes, runs = struct.unpack_from("<HH", ctx, 0x20B8)
    # Native game-start 281A90 decays pass and run totals independently at
    # 254, unlike its paired denominator/numerator groups. Keep their ratio
    # below that boundary so a short-history coach is not biased toward the
    # category whose count happened to stay below it. Original counts remain
    # in the source audit; no observations are invented.
    scale = min(1, 253 / max(passes, runs)) if passes or runs else 1
    serialized = round(passes * scale), round(runs * scale)
    struct.pack_into("<HH", ctx, 0x20B8, *serialized)
    receipt["automatic_overall_counts"] = dict(source_passes=passes, source_runs=runs,
                                                serialized_passes=serialized[0], serialized_runs=serialized[1],
                                                reason="Preserve ratio across independent native game-start decay")
    packed = bytearray()
    for i in range(20):
        for j in range(1, 9):
            at = 0x3C + i * 128 + 2 + j * 14
            packed.extend((ctx[at], ctx[at + 7], ctx[at + 8]))
    for i in range(15):
        for j in range(1, 5):
            at = 0xA3C + i * 62 + 2 + j * 12
            packed.extend(ctx[at + 3:at + 6])
    packed += ctx[0xE90:0xE98] + ctx[0x20B8:0x2118] + ctx[0x2186:0x218A]
    require(len(packed) == 768, "Coach payload size changed")
    book = ip.parse_playbook_resource(original)
    require(all(c["formation"] < len(book.formations) and c["play"] < min(256, len(book.plays))
                for p in receipt["pools"] for c in p["choices"]), "Offensive recorded index out of bounds")
    require(all(c["formation"] < len(book.formations) and max(c["front"], c["coverage"]) < min(256, len(book.plays))
                for p in receipt["defense_pools"] for c in p["choices"]), "Defensive recorded index out of bounds")
    tag = bytearray(HEADER_SIZE) + packed
    tag[:8] = MAGIC
    struct.pack_into("<4H", tag, 8, 1, book_index, row["asset"], row["portrait"])
    struct.pack_into("<4I", tag, 16, fnv(original[32 + 0x30:32 + PROFILE_OFFSET]), 0, row["identity"], 0)
    tag[32:64] = hashlib.sha256(original).digest()
    name = row["name"].encode("utf-16le")
    tag[64:64 + len(name)] = name
    tag[96:128] = hashlib.sha256(json.dumps(compact_tendency(tendency), sort_keys=True,
                                           separators=(",", ":"), allow_nan=False).encode()).digest()
    struct.pack_into("<I", tag, 20, tag_checksum(tag))
    lo = 32 + PROFILE_OFFSET
    result = original[:lo] + tag + original[lo + PROFILE_SIZE:]
    info = inspect_profile(result, {book_index: row})
    receipt.update(automatic_profile=info, resource_sha256=hashlib.sha256(result).hexdigest(),
                   profile_offset=lo, profile_size=PROFILE_SIZE,
                   context_offense_hex=ctx[0x3C:0xA3C].hex(), context_defense_hex=ctx[0xA3C:0xDDE].hex(),
                   decision_counts_hex=ctx[0xE90:0xE98].hex(),
                   attachment="automatic current-NFL CPU only, native modes 4..7; explicit choice wins",
                   portrait=str(row["portrait"]))
    return bytes(result), receipt


# Pinned native instructions. Selectors and RNG remain native; automatic
# choices enter the ordinary CPU publication path without VIP presentation.
HOOKS = (
    ("source", 0x161E30, "5356578bfa8bf1", 0xE9),
    ("setup", 0xF6E9D, "8b4c241c8b048db004ba00", 0xE9),
    ("takeover", 0xF7BFC, "e8effeffff", 0xE8),
    ("cleanup", 0x6195A, "b92c16e600", 0xE9),
    ("matchup", 0x367BD0, "6bd2588b927824cc00", 0xE9),
    ("viewer", 0x350890, "833d0892cb00ff", 0xE9),
    ("resource", 0xE0D90, "5355568bf1", 0xE9),
    ("controller_commit", 0x1569CF, "e89cfeffff", 0xE8),
    ("presentation", 0xF6FEC, "c7473801000000", 0xE9),
    ("offense", 0x20B68E, "0f84d9000000", 0xE9),
    ("defense", 0x20B83D, "0f858d000000", 0xE9),
)
SYMBOLS = dict(source_continue=0x161E37, resource_continue=0xE0D95,
               setup_continue=0xF6EA8, takeover_native=0xF7AF0, controller_native=0x156870,
               cleanup_continue=0x6195F, matchup_continue=0x367BD9, matchup_finish=0x367C3D,
               viewer_continue=0x350897, viewer_finish=0x3508C0, setup_original=0xF6E60,
               stats_bind_native=0xF7A90, heap_native=0x38FB0, allocate_native=0x48700,
               free_native=0x48870, stats_native=0x2818D0, portrait_native=0xE71E0,
               presentation_continue=0xF6FF3, offense_native=0x17F1D0,
               defense_native=0x17DFC0, category_native=0xE1A80, vip_native=0xF71E0,
               offense_publish=0x20B7C0, offense_special=0x20B76D,
               offense_continue=0x20B694, defense_publish=0x20B977,
               defense_ordinary=0x20B8D0, defense_continue=0x20B843,
               late_native=0x205FE0, half_time_native=0x205F80,  # b778: clock-window deferral
               margin_native=0x205F40)                           # b780 modes2: the two-score window


def allocations(payload):
    from . import nfl2k5_xbe_space as space
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    require(len(rows) == 2 and {(r["kind"], r["size"], r["align"]) for r in rows} ==
            {(k, n, a) for _, k, n, a in REQUESTS}, "Missing or foreign coach AI allocation")
    return {r["kind"]: r for r in rows}


def career_state_va(payload):
    from . import nfl2k5_xbe_space as space
    return next((r["va"] for r in space.layout(payload)["allocations"]
                 if r["owner"] == "nfl2k5_my_career" and r["kind"] == "data"), 0)


# b778: the kernel defers fourth downs and the clock windows to the native CPU caller; the beta-77.1 kernel ("v061")
# is kept as an exact recognizer so neighbors and the upgrade path accept a v0.6.1 executable.
# b780 modes2 (Q7): the current kernel ("b780") also defers Modern CPU clock management's fourth-quarter two-score
# window (10:00 or less, a margin of 9 or more either way), where the native caller has the estimate and urgency and
# the playback pools know no clock (REV2: they chose every 1st and 2nd down there). The beta-78 .. v0.9 RC kernel
# ("b778") reads "previous" and apply() upgrades it in place through upgrade().
VARIANTS = ("b780", "b778", "v061")
CURRENT = VARIANTS[0]
UPGRADES_PREVIOUS = True


def _template(variant):
    from . import nfl2k5_coach_ai_code as assembly
    require(variant in VARIANTS, f"Unknown coach AI kernel {variant!r}")
    suffix = {"b780": "", "b778": "_B778", "v061": "_V061"}[variant]
    return (getattr(assembly, "CODE" + suffix), getattr(assembly, "RELOCATIONS" + suffix),
            getattr(assembly, "LABELS" + suffix))


def code_for(code_va, data_va, career_va=0, variant=CURRENT, table=None):
    """The kernel bytes for an allocation; ``table`` (1,408 bytes or rows) replaces the shipped 32-row table."""
    code, relocations, _ = _template(variant)
    symbols = dict(SYMBOLS, code=code_va, state=data_va, career_state=career_va)
    out = bytearray(code)
    for off, kind, symbol, value in relocations:
        target = symbols[symbol] + value + struct.unpack_from("<I", out, off)[0]
        if kind == 2:
            target -= code_va + off
        struct.pack_into("<I", out, off, target & 0xFFFFFFFF)
    if table is not None:
        raw = table if isinstance(table, (bytes, bytearray)) else encode_table(table)
        require(len(raw) == TABLE_SIZE, "Coach AI table has the wrong size")
        at = table_offset(variant)
        out[at:at + TABLE_SIZE] = raw
    require(len(out) <= CODE_SIZE, "Coach AI exceeds its RX allocation")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def sites(code_va=0, variant=CURRENT):
    labels = _template(variant)[2]
    result = []
    for name, va, pin, op in HOOKS:
        before = bytes.fromhex(pin)
        after = bytes((op,)) + struct.pack("<i", code_va + labels[name] - va - 5)
        result.append((name, va, before, after.ljust(len(before), b"\x90")))
    return result


def _owned(payload, variant=CURRENT):
    """Validate complete owned spans without recursively checking neighbors."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    present = any(r["owner"] == OWNER for r in space.layout(payload)["allocations"])
    owned = allocations(payload) if present else None
    edits = sites(owned["code"]["va"] if owned else 0, variant)
    states = set()
    for name, va, before, after in edits:
        raw = image.read(va, len(before))
        states.add("retail" if raw == before else "applied" if owned and raw == after else "foreign")
    if owned:
        c, d = owned["code"]["va"], owned["data"]["va"]
        require(image.read(d, DATA_SIZE) == bytes(DATA_SIZE), "Foreign initialized coach AI state")
        raw = image.read(c, CODE_SIZE)
        if raw == b"\xcc" * CODE_SIZE:
            states.add("retail")
        else:
            # b780 c2-staff: the code must be exactly the kernel, with a valid 32-row table (shipped or assigned).
            at = table_offset(variant)
            table = raw[at:at + TABLE_SIZE]
            try:
                decode_table(table)
                valid = True
            except CoachAIError:
                valid = False
            states.add("applied" if valid and raw == code_for(c, d, career_state_va(payload), variant, table=table)
                       else "foreign")
    require(states in ({"retail"}, {"applied"}), "Foreign or mixed coach AI hooks/code")
    return next(iter(states)), edits


def normalized_sites(payload):
    """Neighbor recognizers may normalize only the fully verified owner."""
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    if all(image.read(va, len(bytes.fromhex(pin))) == bytes.fromhex(pin) for _, va, pin, _ in HOOKS):
        return []
    for variant in VARIANTS:
        try:
            state, edits = _owned(payload, variant)
        except CoachAIError:
            continue
        if state == "applied":
            return edits
    raise CoachAIError("Foreign coach AI neighbor")


def _recognize(payload, variant=CURRENT):
    from . import nfl2k5_playbook_pair as pair
    from .nfl2k5_cave_oracle import XbeImage
    state, edits = _owned(payload, variant)
    image = XbeImage(payload)
    neighbors = []
    for name, va, pin, _ in pair.HOOKS:
        if name not in ("cleanup", "vip"):
            continue
        before = bytes.fromhex(pin)
        if image.read(va, len(before)) != before:
            require(pair.status(payload) == "applied", "Foreign playbook-pair lifecycle neighbor")
            neighbors.append((name, va, before, None))
    from . import nfl2k5_play_calling as calling          # b81: its hook sits on the publication tail this owner jumps to
    for name, va, before, _entry in calling.HOOKS:
        if name == "offense_publish" and image.read(va, len(before)) != before:
            require(calling.status(payload) == "applied", "Foreign play calling neighbor")
            neighbors.append((name, va, before, None))
    from . import nfl2k5_career_starter as starter, nfl2k5_substitution_limit as limit
    for name, va, before, owner in (("starter", starter.SITE, starter.RETAIL_SITE, starter),       # hf812: both write in the
                                    ("substitutions", limit.SITE_VA, limit.RETAIL, limit)):        # playbook loader, behind our jump
        if image.read(va, len(before)) != before:
            require(owner.status(payload) == "applied", f"Foreign playbook loader neighbor: {name}")
            neighbors.append((name, va, before, None))
    for va, size, digest in GUARDS:
        content = bytearray(image.read(va, size))
        for _, at, before, _ in edits + neighbors:
            if va <= at and at + len(before) <= va + size:
                content[at - va:at - va + len(before)] = before
        require(hashlib.sha256(content).hexdigest() == digest, f"Foreign coach AI prerequisite at {va:#x}")
    return state


def status(payload):
    """'retail', 'applied', 'previous' (the beta-78 .. v0.9 RC kernel; apply() upgrades it) or 'foreign'."""
    try:
        return _recognize(payload)
    except (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError):
        pass
    try:
        return "previous" if _recognize(payload, "b778") == "applied" else "foreign"
    except (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError):
        return "foreign"


def installed_variant(payload):
    """'b780', 'b778' (the beta-78 .. v0.9 RC kernel), 'v061' (the beta-77.1 kernel) or None."""
    for variant in VARIANTS:
        try:
            if _recognize(payload, variant) == "applied":
                return variant
        except (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError):
            continue
    return None


def upgrade(payload):
    """Native repair: a verified beta-77.1 (b778) or beta-78 .. v0.9 RC (b780 modes2) kernel becomes the current kernel
    in its own allocation (code bytes, hook displacements and the .text digest only). Idempotent; refuses anything
    else. Returns (payload, receipt)."""
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    variant = installed_variant(payload)
    if variant == CURRENT:
        return payload, dict(owner=OWNER, status="already_applied", changed_bytes=0)
    require(variant in ("v061", "b778"), "Coach AI upgrade needs a verified earlier kernel")
    owned = allocations(payload)
    c, d = owned["code"]["va"], owned["data"]["va"]
    image = XbeImage(payload)
    buf = bytearray(payload)
    code_off = image.offset(c, CODE_SIZE)
    # b780 c2-staff: the club assignment the old kernel carries comes along unchanged
    old_at = table_offset(variant)
    table = image.read(c, CODE_SIZE)[old_at:old_at + TABLE_SIZE]
    buf[code_off:code_off + CODE_SIZE] = code_for(c, d, career_state_va(payload), table=table)
    for (_, va, _, old), (_, _, _, new) in zip(sites(c, variant), sites(c)):
        off = image.offset(va, len(old))
        require(bytes(buf[off:off + len(old)]) == old, "Coach AI upgrade: foreign hook bytes")
        buf[off:off + len(new)] = new
    from . import nfl2k5_xbe_space as space
    space._seal_scaleout(buf, space._read_scale_directory(payload))
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require(status(result) == "applied", "Coach AI upgrade postcondition failed")
    return result, dict(owner=OWNER, status="upgraded", from_variant=variant,
                        changed_bytes=sum(a != b for a, b in zip(payload, result)),
                        before_sha256=hashlib.sha256(payload).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest())


def apply(payload):
    from . import nfl2k5_xbe_space as space, nfl2k5_cpu_money_downs as money
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    if status(payload) == "previous":           # b780 modes2: the beta-78 .. v0.9 RC kernel, upgraded in place
        return upgrade(payload)
    state = _recognize(payload)
    policy = money.read_settings(payload)
    # b778: the beta-77.1 VIP-aware template is still accepted; with it, deferred fourth downs use the retail chart.
    require(policy and policy["level"] == "modern2" and policy["vip_policy"],
            "Coach AI requires VIP-aware Modern 2; install/upgrade it first")
    before = payload
    allocation_receipt = {}
    if state == "applied":
        return payload, dict(owner=OWNER, status="already_applied", changed_bytes=0)
    if not any(r["owner"] == OWNER for r in space.layout(payload)["allocations"]):
        require(space.is_scaleout(payload), "Coach AI requires the scale-out allocator")
        payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    owned = allocations(payload)
    c, d = owned["code"]["va"], owned["data"]["va"]
    result, _ = space.install_code(payload, OWNER, code_for(c, d, career_state_va(payload)))
    image = XbeImage(result)
    buf = bytearray(result)
    edits = sites(c)
    for _, va, old, new in edits:
        off = image.offset(va, len(old))
        buf[off:off + len(old)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require(status(result) == "applied" and space.status(result) == "applied", "Coach AI postcondition failed")
    require(len(result) == len(before), "Coach AI installation must be fixed-span")
    return result, dict(owner=OWNER, status="applied", experimental=True, runtime_witnessed=False,
                        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=sum(a != b for a, b in zip(before, result)), allocation=allocation_receipt,
                        code_va=c, state_va=d, rx_bytes=CODE_SIZE, rw_bytes=DATA_SIZE,
                        maximum_context_heap_bytes=2 * CONTEXT_SIZE, user_slots_used=0, save_growth=0,
                        supported_modes=[4, 5, 6, 7],
                        edits=[dict(name=n, va=hex(v), size=len(o), before=o.hex(), after=a.hex())
                               for n, v, o, a in edits])


GUARDS = (
    (0x20b7c0, 85, "9e311b0052c714d9612580c4518e6b285a1846ea3400bfcf48016951152c29e3"),
    (0x20b977, 87, "1e4cb67c8c03d7dffb346f6b4bd9ecb1d4051f9eedea5c3ed583d4237072c519"),
    (0xe0d90, 443, "94205d158baef4714e193ec2766d45a6ee7bb899c6b764966f1ebf9675b881a5"),
    (0x1665a0, 14, "51b06a9965cc2703be9b2bfb04f71587f78f65743d048629ec7bee538e23989f"),
    (0x1665f0, 25, "47beeb5ea7af7c4e2220dcc0ce44776f461396ba7b58894d5f065b57cd6c759c"),
    (0x27d050, 35, "e32f59f431754d717c0552ab6956f6bdb0b55080a94b492041f822ff1ef4af09"),
    (0xf7b30, 164, "5ed062a0aa7d1a1ff5a7a455847f4e386967b45fa1723add8a56983fb06a97c2"),
    (0x1b1ee0, 867, "7ea550783ad544a9609cefbcc7ab96f1d79ac7da7e93469c073ce1c4568c0fa8"),
    (0x281a90, 217, "da664a9f75586309e18506e72214e8a0f760c252fabf189a1f5fb632f0f241c8"),
    (0x2812b0, 37, "3200d06d83de028859077b61e1ec0af18f02c1d821b0ed9b26374ac86299809f"),
    (0x2812e0, 32, "186592f6d36cc0c49c1d382a64afb172c6adfa023586f23b40d27914e0fb1a78"),
    (0x161e30, 497, "775282ba400cb00b05892157089d8c02855ea49eaf7d764bc4fe3e7cd6abfa3f"),
    (0xf6e60, 424, "b5ff5abdc7060a2c7be8209ba21846fd3c8a1c16e2c573c9f019805f25c0901e"),
    (0xf7a90, 96, "bb9c6572069d2280f3e69431c63f9b0d7903d2f7b30b273a53680783ea4953e5"),
    (0xf7be0, 35, "c192858ca8b8d6c6bdfbd094bbddd1210150432ddb3190a28e62928f09b7743b"),
    (0x1569c0, 21, "0897f8631a01920c8c39c8c37e4cdd193e23c2bc408ebf5b495d918dd88a13ba"),
    (0x156877, 316, "4037b7405eb067341328ee33523156aef4ca2338dc2ffb0baeeb1bfca33b2f4e"),
    (0x771f0, 10, "e94fedfd4b5865214b4dba8cd6a7c2c893a66c4f4443c731313408e2834410fa"),
    (0x61950, 170, "d85a7efb8fb54926be24d716ef2bea7b50b5129525cef1c4300a5620544c8414"),
    (0xf71e0, 19, "5c08a7153ba0c9a94ddeb94b8a76215462a00393acb1b490c146c15397ef10d5"),
    (0x367bd0, 151, "6f3fcf016d199541c45aa8f12d6b8e44c9d5f706ae7156f5b31858ae806a067a"),
    (0x350890, 75, "2f3a923fd8c63268e7be238733d24248bc3dc712a649b672967c38433e71c8d8"),
    (0xe71e0, 93, "9577c623ec5493b2adb22dccd34c92ebc6882d35cf3ed9cb49169fa9446034bc"),
    (0x2818d0, 433, "66606192647bac6217d69df8ba42e74ee6f8ae442891713b9d6a2370c0d6876e"),
    (0x38fb0, 6, "cc3ad517ec546fdbfa574fe66093f15a5f30ce9dfa7457e426a684a84a063e98"),
    (0x48700, 39, "2afa1c64c28563d908a6f69d13fc1944f151aa7fc7c9baf50e4ded284cf88d01"),
    (0x48870, 185, "e010d1b355cbd4cf150dc9993b918c46f6805d4c410bc570207a695dc073fa3c"),
)


class PreparedProfiles(list):
    """``plan_profiles``' result: (entry, before, after, receipt) for every club book, in club order, plus the
    kernel table rows this build writes (``table``) and the plain reasons of the clubs that play native (``native``)."""
    table: list
    native: list
    bindings: list


def _final_roster(archive):
    from . import nfl2k5_roster_records as rr
    return rr.RosterDocument(archive.read_entry(5)[32:])


def _profile_job(job):
    """(resource, receipt) of one club, or (None, reason) for a book that cannot carry a profile."""
    _place, original, value, row, defense = job
    try:
        return build_profile(original, value, row=row, defense=defense)
    except vip.VipError as exc:
        return None, str(exc)


def plan_profiles(image, *, tendencies=None, progress=None, staff=None):
    """Read-only preflight of the 32 exact books and the image's FINAL coach roster.

    b780 c2-staff: per club. Each club gets the profile of the head coach it employs (his 2026 play-calling fitted to
    the club's own final book, the defensive rings of the club's coordinator from ``staff``); a club whose coach has
    no 2026 profile gets none (its book's tail is cleared and its table row is vacant), and only that club plays
    native. Returns complete before/after resources; callers publish only after every book has compiled. Unknown or
    stale existing tags are never silently removed. Refuses when no club at all can have a profile."""
    from . import nfl2k5_playbook_pack as packs, nfl2k5_coach_staff as staff_module
    archive_module = packs._outer_image()
    directory_path = Path(tendencies) if tendencies else ROOT / "data/vip/coaches"
    prepared = PreparedProfiles()
    with archive_module.OuterImage(image) as archive:
        roster = _final_roster(archive)
        bindings, reasons = staff_module.profile_bindings(roster.body, roster.teams, staff)
        require(any(bindings), "Automatic coach AI needs at least one 2026 NFL head coach on the roster: "
                + "; ".join(reasons[:3]))
        rows = [b.table_row() if b else vacant_row(i) for i, b in enumerate(bindings)]
        check_table(rows)
        clubs = staff_module.clubs()
        books = [archive.read_entry(archive_module.BOOK_ENTRIES[club.book]) for club in clubs[:len(bindings)]]

        def jobs():
            for club, book, binding in zip(clubs, books, list(bindings)):
                if binding is None:
                    continue
                value = json.loads((directory_path / (binding.tendency + ".json")).read_text(encoding="utf-8"))
                if binding.profile_name == next(r["name"] for r in portrait_rows() if r["team"] == binding.tendency):
                    require(value["coach"] == binding.coach,
                            f"{club.team}: roster coach {binding.coach!r} differs from profile coach {value['coach']!r}")
                yield club.place, book, value, binding.table_row(), binding.defense

        # A profile depends on its club's book, coach and coordinator alone: helper processes change the time and no byte.
        from . import nfl2k5_late_steps as late
        compiled = late.stream_map(_profile_job, jobs(), late.worker_count(sum(map(bool, bindings)), per_worker_mb=250))
        for i, binding in enumerate(bindings):
            index = archive_module.BOOK_ENTRIES[clubs[i].book]
            original = books[i]
            if binding is None:
                reason = next((r for r in reasons if r.startswith(clubs[i].place + ":")), "no 2026 profile")
                prepared.append((index, original, strip_profile(original),
                                 dict(team=clubs[i].team, book_index=i, status="native", reason=reason)))
                continue
            result, receipt = next(compiled)
            if result is None:                      # b81-playbooks: a book with too few plays of a kind (somebody's own book)
                line = f"Custom playbook for {clubs[i].place}, original play calling"
                bindings[i], rows[i] = None, vacant_row(i)
                reasons.append(f"{clubs[i].place}: {line}")
                prepared.append((index, original, strip_profile(original), dict(
                    team=clubs[i].team, book_index=i, status="native", reason=f"{line} ({receipt})", user_note=line + ".")))
                if progress:
                    progress(line)
                continue
            team = roster.teams[i]
            receipt["roster_portrait"] = struct.unpack_from("<H", roster.body, team.coach_offset + 0x40)[0]
            receipt["team"] = clubs[i].team
            receipt["staff"] = dict(club=clubs[i].team, coach=binding.coach, play_calling=binding.tendency,
                                    defensive_coordinator=binding.defense, profile_name=binding.profile_name,
                                    changed=binding.table_row() != default_table()[i]
                                    or binding.defense != clubs[i].book)
            prepared.append((index, original, result, receipt))
            if progress:
                progress(f"Compiled {clubs[i].team} coach profile against its final playbook")
    prepared.table, prepared.native, prepared.bindings = rows, reasons, bindings
    return prepared


SKIP_MESSAGE = ("2026 CPU coach profiles skipped: this disc's rosters do not have the 2026 head coaches. "
                "Install the SOFTDRINK 2K28 pack to use them.")


def partial_message(native_reasons, ready_count):
    """One plain line for a build where some clubs play native (b780 c2-staff: per club, no longer all or nothing)."""
    shown = "; ".join(native_reasons[:4]) + (f"; and {len(native_reasons) - 4} more" if len(native_reasons) > 4 else "")
    return (f"2026 CPU coach profiles: {ready_count} of 32 clubs. These clubs play with their head coach's own "
            f"tendencies instead: {shown}.")


def roster_readiness(image, *, roster_edits=None, tendencies=None):
    """Read-only, before a build writes anything: which clubs of the roster this build ends with get a 2026 profile.

    The roster is the source image's main roster with the build's roster-edits coach edits applied in memory by the
    same writers the build uses (``nfl2k5_roster_records.apply_coach_edits``: the ``coaches`` names and careers, then
    the coaching ``staff``). Returns {"ready": at least one club, "all_ready": all 32, "checked": 32,
    "ready_clubs": [...], "native_clubs": [...], "mismatches": [plain lines for the clubs that play native]}. A roster
    that cannot be read is not ready (its reason is the first mismatch)."""
    from . import nfl2k5_playbook_pack as packs, nfl2k5_roster_records as rr, nfl2k5_coach_staff as staff_module
    directory_path = Path(tendencies) if tendencies else ROOT / "data/vip/coaches"
    mismatches, ready_clubs, native_clubs, checked = [], [], [], 0
    try:
        with packs._outer_image().OuterImage(image) as archive:
            roster = rr.RosterDocument(archive.read_entry(5)[32:])
        body = bytearray(roster.body)
        document = {}
        if roster_edits:
            document = roster_edits if isinstance(roster_edits, dict) else rr.read_edits(Path(roster_edits))
            rr.apply_coach_edits(body, roster.teams, document, [])
        bindings, reasons = staff_module.profile_bindings(body, roster.teams, document.get("staff"))
        checked = len(bindings)
        for club, binding in zip(staff_module.clubs(), bindings):
            if binding is None:
                native_clubs.append(club.team)
                continue
            if not (directory_path / (binding.tendency + ".json")).is_file():
                native_clubs.append(club.team)
                reasons.append(f"{club.place}: no 2026 tendency file for {binding.tendency}")
                continue
            ready_clubs.append(club.team)
        mismatches.extend(reasons)
    except staff_module.StaffError:
        raise                       # a coaching staff that cannot be written stops the build in its own words
    except (OSError, ValueError, IndexError, KeyError, struct.error) as exc:
        mismatches.insert(0, f"the roster could not be read: {exc}")
        ready_clubs = []
    return dict(ready=bool(ready_clubs), all_ready=len(ready_clubs) == 32, checked=checked,
                ready_clubs=ready_clubs, native_clubs=native_clubs, mismatches=mismatches)


def installed_table(payload):
    """The 32 rows of the kernel installed in ``payload`` (shipped or assigned)."""
    from .nfl2k5_cave_oracle import XbeImage
    variant = installed_variant(payload)
    require(variant is not None, "Coach AI is not installed")
    at = table_offset(variant)
    return decode_table(XbeImage(payload).read(allocations(payload)["code"]["va"], CODE_SIZE)[at:at + TABLE_SIZE])


def install_table(payload, rows):
    """b780 c2-staff: write the club assignment ``rows`` into the installed kernel (1,408 bytes inside its own code
    allocation; owner seals and section digests resealed). Idempotent. Returns (payload, receipt)."""
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    from . import nfl2k5_xbe_space as space
    raw = encode_table(rows)
    variant = installed_variant(payload)
    require(variant is not None, "Coach AI table needs the installed kernel")
    owned = allocations(payload)
    image = XbeImage(payload)
    va = owned["code"]["va"] + table_offset(variant)
    offset = image.offset(va, TABLE_SIZE)
    before = bytes(payload[offset:offset + TABLE_SIZE])
    receipt = dict(owner=OWNER, kind="table", variant=variant, va=hex(va), size=TABLE_SIZE,
                   vacant_rows=sum(r["name"] is None for r in rows),
                   assigned=[dict(book_index=r["book_index"], name=r["name"], portrait=r["portrait"])
                             for r, d in zip(rows, default_table()) if r != d])
    if before == raw:
        return payload, dict(receipt, status="already_applied", changed_bytes=0)
    buf = bytearray(payload)
    buf[offset:offset + TABLE_SIZE] = raw
    space._seal_scaleout(buf, space._read_scale_directory(payload))
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require(len(result) == len(payload), "Coach AI table install must be fixed-span")
    require(installed_variant(result) == variant and installed_table(result) == [
        dict(r, alternate_portrait=r.get("alternate_portrait") or 0) for r in rows], "Coach AI table postcondition failed")
    require(space.status(result) == "applied", "Coach AI table install broke the owner seals")
    return result, dict(receipt, status="applied", changed_bytes=sum(a != b for a, b in zip(payload, result)),
                        before_sha256=hashlib.sha256(payload).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest())


def _image_xbe(image, write=None):
    from . import nfl2k5_throw_tuning as tt
    from . import platform_compat
    flags = (os.O_RDWR if write is not None else os.O_RDONLY) | getattr(os, "O_BINARY", 0)
    fd = os.open(image, flags)
    try:
        offset, length = tt.image_xbe_extent(fd, os.fstat(fd).st_size)
        if write is None:
            return platform_compat.pread(fd, length, offset)
        require(len(write) == length, "Coach AI table install changed the executable size")
        platform_compat.pwrite(fd, write, offset)
        os.fsync(fd)
        require(platform_compat.pread(fd, length, offset) == write, "Coach AI executable readback mismatch")
        return write
    finally:
        os.close(fd)


def install_table_to_image(image, rows):
    """``install_table`` on the executable inside the disc ``image`` (written back only when it changes)."""
    xbe = _image_xbe(image)
    patched, receipt = install_table(xbe, rows)
    if patched != xbe:
        _image_xbe(image, write=patched)
    return receipt


def write_profiles(image, prepared, table=None, *, defer_table=False):
    """Fixed-span writes/readback after a complete read-only preflight; then, with ``table`` (b780 c2-staff), the
    kernel's club assignment in the image's executable.

    ``defer_table`` (b780 n8): the Studio build writes these PLAY resources before its patch space step installs the
    kernel, so it takes the rows (``result["kernel_table_rows"]``) and installs them with ``install_table_to_image``
    once the kernel is in. Without it a build from the retail disc stopped here ("Coach AI table needs the installed
    kernel")."""
    from . import nfl2k5_playbook_pack as packs
    archive_module = packs._outer_image()
    lo = 32 + PROFILE_OFFSET
    rows, notes = [], []
    table = getattr(prepared, "table", None) if table is None else table
    lookup = {i: r for i, r in enumerate(table)} if table is not None else None
    with archive_module.OuterImage(image, writable=True) as archive:
        # Check every input again before the first mutation.
        for index, before, after, receipt in prepared:
            require(archive.read_entry(index) == before, "PLAY changed after coach profile preflight")
            require(len(after) == len(before) and before[:lo] == after[:lo]
                    and before[lo + PROFILE_SIZE:] == after[lo + PROFILE_SIZE:], "Coach edit escaped fixed tail span")
            if receipt.get("status") == "native":
                require(after[lo:lo + PROFILE_SIZE] == bytes(PROFILE_SIZE), "A native club's book keeps a profile")
            else:
                inspect_profile(after, lookup)
        for index, before, after, receipt in prepared:
            changed = sum(a != b for a, b in zip(before, after))
            offset = archive.entries[index].virtual_offset + lo
            if changed:
                archive.write(offset, after[lo:lo + PROFILE_SIZE])
            require(archive.read_entry(index) == after, "Coach PLAY readback mismatch")
            row = dict(team=receipt["team"], entry=index, resource_before_sha256=hashlib.sha256(before).hexdigest(),
                       resource_after_sha256=hashlib.sha256(after).hexdigest(),
                       virtual_offset=offset, profile_size=PROFILE_SIZE, changed_bytes=changed,
                       readback_verified=True)
            if receipt.get("status") == "native":
                row.update(status="native", reason=receipt["reason"])
                if "user_note" in receipt:
                    notes.append(receipt["user_note"])
            else:
                row.update(profile=receipt["automatic_profile"], staff=receipt.get("staff"),
                           roster_portrait=receipt.get("roster_portrait"))
            rows.append(row)
    result = dict(schema="nfl2k5_automatic_coach_resources/v1", profiles=rows,
                  changed_bytes=sum(r["changed_bytes"] for r in rows), resource_growth=0,
                  all_preflighted=True, readback_verified=True,
                  clubs_with_profiles=sum(r.get("status") != "native" for r in rows),
                  native_clubs=[dict(team=r["team"], reason=r["reason"]) for r in rows if r.get("status") == "native"])
    if notes:
        result["user_notes"] = notes
    if table is not None and defer_table:
        check_table(list(table))
        result["kernel_table"] = dict(owner=OWNER, kind="table", status="deferred",
                                      reason="installed after the kernel (the build's patch space step)")
        result["kernel_table_rows"] = list(table)
    elif table is not None:
        table_receipt = install_table_to_image(image, table)
        result["kernel_table"] = table_receipt
        result["changed_bytes"] += table_receipt["changed_bytes"]
    return result


def apply_profiles_to_image(image, *, tendencies=None, progress=None, staff=None, defer_table=False):
    return write_profiles(image, plan_profiles(image, tendencies=tendencies, progress=progress, staff=staff),
                          defer_table=defer_table)


# hf812: a club's hurry-up share stands on a disc twice: in its head coach's roster record (whole percent, what MyCareer, LITE and
# a club without a profile play with) and in its book's profile (of 10000, what the kernel gives a CPU club). Both from one rate.
HURRY_UP_AT = HEADER_SIZE + 766             # in the tag; expand_profile puts it at context 0x2188, behind its 10000
SOURCE_DIGEST_AT = 96                       # in the tag: the digest of the tendency data the profile was compiled from
ROSTER_HURRY_UP = 0xA5                      # in the coach record (nfl2k5_coach_staff "no_huddle")
ROSTER_ENTRY = 5


def hurry_up_numbers(tendency):
    """(of 10000, whole percent): the start of a hurry-up run that gives this rate, as ``nfl2k5_vip.build_coach`` computes it."""
    rate = tendency["native_decision_projections"]["no_huddle"]["rate"]
    start = rate / (4 - 3 * rate)
    return min(10000, round(start * 10001)), round(100 * start)


def plan_hurry_up(image, *, tendencies=None):
    """The writes that bring the 2026 hurry-up share to a finished disc's clubs in both places, and nothing else.

    For a disc whose profiles were compiled from the same data but for this rate (the released v0.9 disc): its book then is
    what ``build_profile`` makes of it with today's data. A club is left alone, and named in ``kept``, when it has no valid
    profile, when its 2026 head coach does not run it, or when its two numbers do not belong together (somebody's own).
    Returns {"writes": [(outer entry, offset, before, after)], "clubs": [...], "kept": [...]}."""
    from . import nfl2k5_playbook_pack as packs, nfl2k5_coach_staff as staff_module
    archive_module = packs._outer_image()
    directory_path = Path(tendencies) if tendencies else ROOT / "data/vip/coaches"
    lo = 32 + PROFILE_OFFSET
    writes, clubs, kept = [], [], []
    with archive_module.OuterImage(image) as archive:
        roster = _final_roster(archive)
        bindings, _reasons = staff_module.profile_bindings(roster.body, roster.teams)
        places = staff_module.clubs()
        for i, binding in enumerate(bindings):
            club = places[i]
            entry = archive_module.BOOK_ENTRIES[club.book]
            try:
                header = _tag_header(archive.read_entry(entry))
            except CoachAIError as exc:
                kept.append(f"{club.team}: {exc}")
                continue
            tag = header["tag"]
            denominator, before = struct.unpack_from("<HH", tag, HURRY_UP_AT - 2)
            at = roster.teams[i].coach_offset + ROSTER_HURRY_UP
            number = roster.body[at]
            if binding is None or binding.tendency != club.team or header["name"] != binding.profile_name:
                kept.append(f"{club.team}: another head coach")
                continue
            if denominator != 10000 or number != round(before / 100):
                kept.append(f"{club.team}: its own number ({number} in the roster, {before} of {denominator} in the profile)")
                continue
            value = json.loads((directory_path / (club.team + ".json")).read_text(encoding="utf-8"))
            after, percent = hurry_up_numbers(value)
            new = bytearray(tag)
            struct.pack_into("<H", new, HURRY_UP_AT, after)
            new[SOURCE_DIGEST_AT:SOURCE_DIGEST_AT + 32] = hashlib.sha256(json.dumps(
                compact_tendency(value), sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).digest()
            struct.pack_into("<I", new, 20, tag_checksum(new))
            if bytes(new) != tag:
                writes.append((entry, lo, tag, bytes(new)))
            if number != percent:
                writes.append((ROSTER_ENTRY, 32 + at, bytes([number]), bytes([percent])))
            if (before, number) != (after, percent):
                clubs.append(dict(team=club.team, profile_before=before, profile_after=after,
                                  roster_before=number, roster_after=percent))
    return dict(writes=writes, clubs=clubs, kept=kept)


def write_hurry_up(image, planned):
    """Write ``plan_hurry_up``'s spans into ``image`` (a private copy); every span is compared before and read back after."""
    from . import nfl2k5_playbook_pack as packs
    with packs._outer_image().OuterImage(image, writable=True) as archive:
        for entry, offset, before, after in planned["writes"]:
            at = archive.entries[entry].virtual_offset + offset
            require(len(before) == len(after) and archive.read(at, len(before)) == before,
                    "The disc changed while the hurry-up numbers were read")
            archive.write(at, after)
            require(archive.read(at, len(after)) == after, "The hurry-up numbers did not read back")
    return dict(clubs=planned["clubs"], kept=planned["kept"],
                bytes_changed=sum(a != b for _e, _o, x, y in planned["writes"] for a, b in zip(x, y)))


def call_lists(image):
    """Which clubs' 2026 call lists the game will use on this finished disc: {"on": [clubs], "off": {club: reason}}.

    The same conditions as ``coach_validate_source`` and ``coach_prepare`` in the kernel, which drop a list without a word:
    the exact book it was written for, the club's row in the kernel's table, and the head coach's picture in the roster."""
    from . import nfl2k5_coach_staff as staff_module, nfl2k5_playbook_pack as packs
    archive_module = packs._outer_image()
    table = installed_table(_image_xbe(image))
    result = {"on": [], "off": {}, "photos": {}, "places": {}}
    with archive_module.OuterImage(image) as archive:
        roster = _final_roster(archive)
        for index, club in enumerate(staff_module.clubs()):
            try:
                info, row = inspect_profile(archive.read_entry(archive_module.BOOK_ENTRIES[club.book]), table), table[index]
                require(info["book_index"] == index, f"the list was written for book {info['book_index']}")
                photo = struct.unpack_from("<H", roster.body, roster.teams[index].coach_offset + 0x40)[0]
                result["places"][club.team] = club.place
                if photo not in {row["portrait"], row.get("alternate_portrait") or row["portrait"]}:
                    result["photos"][club.team] = photo             # the only thing wrong is the picture
                require(photo in {row["portrait"], row.get("alternate_portrait") or row["portrait"]},
                        f"the head coach's picture is {photo}, the list wants {row['portrait']}")
                result["on"].append(club.team)
            except (CoachAIError, ValueError, KeyError, StopIteration) as exc:
                result["off"][club.team] = str(exc) or type(exc).__name__
    return result


def main(argv=None):
    """Development XBE component CLI; Studio also builds the PLAY resources. ``lists DISC`` is the release check: exit 1
    unless all 32 clubs keep their 2026 call list on the finished disc."""
    import argparse
    parser = argparse.ArgumentParser(description=HELP_TEXT)
    parser.add_argument("operation", choices=("status", "apply", "lists"))
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args(argv)
    try:
        if args.operation == "lists":
            lists = call_lists(args.source)
            print(json.dumps(dict(clubs_on=len(lists["on"]), off=lists["off"])))
            return 0 if len(lists["on"]) == 32 else 1
        with args.source.open("rb") as stream:
            payload = stream.read(12_300_289)
        require(len(payload) <= 12_300_288, "Expected a bounded XBE, not a disc")
        if args.operation == "status":
            value = status(payload)
            print(json.dumps(dict(status=value)))
            return 2 if value == "foreign" else 0
        require(args.output is not None and args.output.resolve() != args.source.resolve(),
                "Apply requires a new output XBE; use Studio Build for disc resources")
        result, receipt = apply(payload)
        with args.output.open("xb") as stream:
            stream.write(result)
        require(args.output.read_bytes() == result, "Executable readback failed")
        print(json.dumps(receipt, indent=2))
        return 0
    except (ValueError, OSError) as exc:
        parser.exit(2, f"Coach AI refused: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
