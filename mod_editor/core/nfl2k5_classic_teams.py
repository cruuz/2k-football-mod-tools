"""Classic teams in Quick Game: the Anniversary team-seasons and new classic team-seasons (USA Xbox). EXPERIMENTAL /
UNWITNESSED.

Job ct1 (2026-10-17): classic teams of the last decade that are not in the 25th Anniversary mode, with their stadium, uniforms, rosters and
depth charts; and every 25th
Anniversary team must be a selectable classic team too, and existing stadiums and kits are reused wherever the real
ones exist in the game.

How classic teams work (PROVED OFFLINE, see the h1 and ht reports): a classic team is a one-team ROST file in pack F
("h-<code>-<season>-<name>-<n>.iff"). Quick Game Team Select (option nfl2k5_historic_teams_quick_game) steps past
the last resident team into the roster's historic list (75 entries of 16 bytes, root +0x58/+0x5C) and imports the
picked file into the side's spare slot (USER1 home, USER2 away) with the game's own loader and importer (C1030).
Nothing is resident: the teams cost no main-roster players and no name bytes; two classic sides need the same 106
import vacancies an Anniversary moment needs (nfl2k5_spare_capacity.restore_import_floor keeps them).

This option:
- writes one new file per classic team-season (data/nfl2k5_classic_teams: 53 players, depth chart, ratings and
  appearance; the m1 team compiler, so names, own faces or none, star tags and special teams follow the Anniversary
  rules), with identity numbers 226..249 and 252 (moments use 176..225; the extra created teams 250/251 are skipped), its home venue row
  (the stadium record's id byte, which the importer maps to the main roster's row) and its kit (team +0x192 with a
  non-zero year pair at +0x15A, the same rule the Anniversary kits use);
- installs a small late allocator owner (read-only, executable page) holding four helpers and a 4-byte row per new
  team ({u16 season, u8 file digit, u8 retail entry whose franchise text and asset code it borrows});
- switches the Quick Game code to its classic variant: the list length becomes 75 + M + N (M = the moment
  team-seasons of nfl2k5_espn25_more_moments, read from its own table, N = the new teams), entry k < 75 is the roster's
  own entry, then the moment table, then the new rows; a moment entry loads its plain "h-" file even when the season
  route (HTS- files) is on.
Create a Team's own "Load Historic Team" list stays the retail 75. Franchise and season modes are unchanged.

Job b780 modes2 (Q23/Q24): the Seamen keep their own name without a label holder. b778 ss1 wrote SEAMEN/SEA, asset
code 14 and their own label pair into the two empty created-team rows (32/33, the spare slots USER1/USER2) so that
Quick Game's last-match label loop named the imported Seamen; the same rows then named every Miami team (the '72
and '84 Dolphins, the Miami moments) SEAMEN and ran Seattle's book for them, and once the other side loaded a team
the Seamen took that team's name. The main roster is no longer changed. Quick Game revision 2 takes the first club
with the entry's asset code, and the classic variant names the one team that keeps its own label pair: the classic
team whose nickname is not its franchise's (own_name_identity: the Seamen, identity 230). A disc that carries the
b778 holder rows (beta-78 .. the v0.9 RC) reads "previous" and upgrades in place: rows 32/33 get the retail
created-team texts and label back, and the Quick Game code takes revision 2. Create a Team was never affected
(Q24, settled in Unicorn): its new-team path 319E30 picks logo 0 (319310, code 51) and writes TEAM1/XXX (C22A0)
over the row, so the holder's code 14 and SEAMEN/SEA never reached a created team; only the row's label pointer
(its own pair, retail: the 49ers' pair) came from the holder.

Job sm1 (2026-10-18): Team Select used to
step through the list in storage order (the retail 75 in franchise order, then the moments, then the classic rows). The
list is now one chronological run. The Quick Game code still steps a list POSITION k; the entry helper (ENTRY_SORTED)
turns k into the STORAGE index j whose rank is k, then falls into the unchanged entry body, so the stepping, the
remembered position, the loader and the label lookup keep working on storage indexes. Rank = position in the sort by
(season, franchise asset code, storage index): the season is the word at +0 of an entry, the asset code the two UTF-16
digits at +4 and +6 of the retail entry the team borrows, and the storage index (retail, moments, classic) breaks exact
ties, so a retail season and the moment of the same team-season sit side by side. The helper finds j by counting, for each
candidate, the entries that sort before it (149 entries: about 20 thousand key reads per button press). It needs no
table, which the all-owner allocator union has no room for (its read-only pages are full: this block may not grow past
288 bytes), and it needs no build-time year lookup, so a moment table or a classic row is ordered by what the executable
itself holds. Registers: it keeps EBX and clobbers the rest; the only call site (the loader's entry lookup) has no other
live register.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path
import struct

from . import nfl2k5_front_schemes as front
from . import nfl2k5_classic_face as classic_face
from . import nfl2k5_xbe_space as space
from .nfl2k5_cave_oracle import XbeImage

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data/nfl2k5_classic_teams"
OWNER = "nfl2k5_classic_teams"
RETAIL_ENTRIES = 75                                # the roster's own historic list
# sm1: the helper block, repacked (offsets into the owned read-only block). total, cmp_total and fmt keep their bytes
# and move; ENTRY_KEY and ENTRY_SORTED are the chronological entry helper; ENTRY_BODY is the unchanged entry body.
OFF_TOTAL, OFF_CMP_TOTAL, OFF_FMT, OFF_KEY, OFF_SORTED, OFF_BODY = 0x00, 0x06, 0x0C, 0x27, 0x3E, 0x74
ROWS_OFFSET = 0xB4                                 # 25 four-byte rows follow the helpers
# b778-ss1: identities 250/251 belong to the two extra created teams. The classic list takes 226..249 and 252
# (the next byte-wide identity), so 25 rows need 280 of the 288 bytes and the created teams keep their numbers.
IDENTITIES = tuple([*range(226, 250), 252])
MAX_ROWS = len(IDENTITIES)                         # 25
# b780 modes2: the last 8 bytes carry the own-name team's abbreviation (up to 3 UTF-16 characters and the NUL), the
# text Quick Game's own-name label pair points at (its playbook key); zero on a beta-78 .. v0.9 RC page.
ABBR_OFFSET = ROWS_OFFSET + 4 * MAX_ROWS           # 280
ABBR_CHARS = 3
RO_SIZE = 288                                      # the all-owner union holds 304 here and keeps 16 for a synthetic constant
REQUESTS = ((OWNER, "read_only", RO_SIZE, 16),)
FIRST_ID, LAST_ID = IDENTITIES[0], IDENTITIES[-1]  # free team identities: the ceiling for new files
FILE_NUMBER = 8                                    # the file-name digit (moments use 9)
FILLER = "ct1_classic_teams_end.bin"
UI_LABEL = "Classic teams in Quick Game"
BUILD_CAPTION = "NFL Moments and classic team-seasons in Quick Game Team Select"
HELP_TEXT = ("EXPERIMENTAL / UNWITNESSED. With historic teams in Quick Game on, the list runs on past the 75 retail "
             "historic teams into every NFL Moments team-season and 25 classic teams of 2005-2025 plus the 2006 Seamen (season "
             "rosters, depth charts, their kit and home stadium). Needs the historic teams in Quick Game option.")
ROOT_PTR = 0xB72918
FMT_FILE = 0xE9F984


class ClassicTeamsError(ValueError):
    """Foreign prerequisites, invalid data or a failed read-back."""


def require(ok, message):
    if not ok:
        raise ClassicTeamsError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


# ------------------------------------------------------------------------------------------------------------ data

class Data:
    def __init__(self, teams, rosters, appearance, presentation):
        self.teams, self.rosters, self.appearance, self.presentation = teams, rosters, appearance, presentation

    @classmethod
    def load(cls, folder=DATA_DIR):
        folder = Path(folder)
        teams = json.loads((folder / "teams.json").read_text(encoding="utf-8"))["teams"]
        presentation = json.loads((folder / "classic.json").read_text(encoding="utf-8"))["teams"]
        appearance = json.loads((folder / "appearance.json").read_text(encoding="utf-8"))["teams"]
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["teams"]
        rosters = {}
        for key in teams:
            raw = (folder / f"{key}.csv").read_bytes()
            require(sha(raw) == manifest[key]["csv_sha256"], f"{key}.csv differs from its generated manifest")
            rosters[key] = list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))
        data = cls(teams, rosters, appearance, presentation)
        data.validate()
        return data

    def order(self):
        """Team-seasons in list order: by season, then key (the identity numbers follow it)."""
        return sorted(self.teams, key=lambda k: (self.teams[k]["season"], k))

    def validate(self):
        keys = self.order()
        require(0 < len(keys) <= MAX_ROWS, "classic team count outside the capacity")
        require(set(keys) == set(self.presentation) == set(self.appearance), "teams, classic.json and appearance differ")
        for key in keys:
            t, rows = self.teams[key], self.rosters[key]
            require(key == f"{t['selector']}_{t['season']}" or t.get("key") == key, f"{key}: key")
            require(len(rows) == 53, f"{key}: 53 players")
            require(len({int(r["jersey"]) for r in rows}) == 53, f"{key}: jersey numbers must be unique")
            looks = self.appearance[key]
            require(len(looks) == 53 and all(l["name"] == f"{r['first']} {r['last']}" for l, r in zip(looks, rows)),
                    f"{key}: appearance rows")
            kit = self.presentation[key]["kit"]
            require(kit in ("modern", "retail") or (type(kit) is int and 0 <= kit <= 14)
                    or (isinstance(kit, dict) and set(kit) == {"prefer", "fallback"}), f"{key}: kit")
            require(self.presentation[key]["stadium"] == "franchise", f"{key}: stadium")
            if "stadium_id" in self.presentation[key]:
                require(type(self.presentation[key]["stadium_id"]) is int
                        and 0 <= self.presentation[key]["stadium_id"] <= 255, f"{key}: stadium_id")
            if "stadium_info" in self.presentation[key]:
                require(isinstance(self.presentation[key]["stadium_info"], dict), f"{key}: stadium_info")
            hide = self.presentation[key].get("hide_styles", [])
            require(isinstance(hide, list) and all(type(i) is int and 1 <= i <= 14 for i in hide) and kit not in hide,
                    f"{key}: hide_styles")
            if "announcer" in self.presentation[key]:
                require(self.presentation[key]["announcer"] == "generic", f"{key}: announcer")   # b81-seamen
            if "coach" in self.presentation[key]:                                              # b81 art2 (SM2)
                coach = self.presentation[key]["coach"]
                require(isinstance(coach, dict) and set(coach) <= COACH_FIELDS and {"first", "last"} <= set(coach)
                        and coach.get("created") is True, f"{key}: coach")
                for part in ("first", "last"):
                    text = coach[part]
                    require(isinstance(text, str) and 1 <= len(text) <= COACH_NAME_MAX and text.isascii()
                            and "\0" not in text, f"{key}: coach {part} name")
            for tag in self.presentation[key].get("players", ()):
                _validate_tag(key, tag, rows)

    def filename(self, key, prefix=""):
        t = self.teams[key]
        return f"{prefix}h-{t['asset_code']}-{t['season']}-{t['selector']}-{FILE_NUMBER}.iff"


# b81-seamen: classic.json may name players whose record footer is authored. The +0x52 word holds
# the depth locks (0x001F), the stored move flags (0x1EE0), the star tag (0x0100: the star under him), the Guardian
# cap (0x2000) and the ability tier (0xC000, nfl2k5_abilities_runtime: Unranked, Star, Superstar, X-Factor). A tag sets
# only what it names; the import copies the whole word (nfl2k5_espn25_more_moments.star_code), so the Quick Game record
# carries it. The 90-overall star rule still decides every other player.
PLAYER_TAG_FIELDS = frozenset(("name", "star", "ability_tier", "abilities", "why"))
# The stored flags the right stick and its special moves read (the Right-Stick Moves permission and the five moves).
RIGHT_STICK_ABILITIES = ("right_stick_moves", "juke", "spin", "truck", "hurdle", "stiff_arm")


def _tag_row(rows, name):
    hits = [i for i, r in enumerate(rows) if f"{r['first']} {r['last']}" == name]
    require(len(hits) == 1, f"player tag {name!r} names no player of the roster (or more than one)")
    return hits[0]


def _validate_tag(key, tag, rows):
    from . import nfl2k5_abilities_editor as editor
    from . import nfl2k5_roster_records as rr
    require(isinstance(tag, dict) and "name" in tag and set(tag) <= PLAYER_TAG_FIELDS,
            f"{key}: player tag fields are {sorted(PLAYER_TAG_FIELDS)}")
    _tag_row(rows, tag["name"])
    require(type(tag.get("star", False)) is bool, f"{key} {tag['name']}: star is true or false")
    tier = tag.get("ability_tier", 0)
    require(type(tier) is int and 0 <= tier < len(rr.ABILITY_TIERS), f"{key} {tag['name']}: ability tier 0..3")
    abilities = tag.get("abilities", [])
    require(isinstance(abilities, list) and len(set(abilities)) == len(abilities), f"{key} {tag['name']}: abilities")
    for name in abilities:
        require(name in rr.ABILITY_BITS, f"{key} {tag['name']}: unknown ability {name!r}")
    require(len(abilities) <= editor.LIMITS[tier],
            f"{key} {tag['name']}: {len(abilities)} abilities exceed the {rr.ABILITY_TIERS[tier]} capacity "
            f"({editor.LIMITS[tier]})")


def tag_players(raw, rows, tags):
    """A compiled one-team file with each authored player tag set on his record (row k is record k, as compile_team
    lays them out): the star tag, the ability tier and the stored move flags it names. Nothing else changes."""
    if not tags:
        return raw
    from . import nfl2k5_roster_records as rr
    body = bytearray(raw[32:])
    players = sorted(rr.RosterDocument(bytes(body)).players, key=lambda p: p.index)
    expected = {}
    for tag in tags:
        slot = players[_tag_row(rows, tag["name"])]
        require(f"{slot.first} {slot.last}" == tag["name"], f"player tag {tag['name']!r}: record order")
        record = rr.PlayerRecord.decode(bytes(body[slot.offset:slot.offset + rr.PLAYER_SIZE]))
        if tag.get("star"):
            record.values["star_tag"] = 1
        if "ability_tier" in tag:
            record.ability_tier = tag["ability_tier"]
        for name in tag.get("abilities", ()):
            record.set_ability(name, True)
        encoded = record.encode()
        body[slot.offset:slot.offset + rr.PLAYER_SIZE] = encoded
        expected[slot.offset] = encoded
    result = raw[:32] + bytes(body)
    for offset, encoded in expected.items():
        require(result[32 + offset:32 + offset + rr.PLAYER_SIZE] == encoded, "player tag read-back")
    return result



def own_name(page_va, data=None):
    """(identity, nickname, abbreviation VA) for Quick Game's own-name label pair, or None: the team's nickname in
    capitals (SEAMEN, as the b778 holder showed it) and its abbreviation on this owner's page (page_va + ABBR_OFFSET)."""
    from . import nfl2k5_historic_teams_quick_game as h1
    data = Data.load() if data is None else data
    identity = own_name_identity(data)
    if identity is h1.NO_OWN_NAME:
        return h1.NO_OWN_NAME
    key = data.order()[IDENTITIES.index(identity)]
    return identity, data.teams[key]["nickname"].upper(), page_va + ABBR_OFFSET


def own_abbreviation(data=None):
    """The own-name team's abbreviation (its playbook key), or None."""
    data = Data.load() if data is None else data
    identity = own_name_identity(data)
    return None if identity is None else data.teams[data.order()[IDENTITIES.index(identity)]]["abbreviation"]


def own_name_identity(data=None):
    """The identity of the one classic team that keeps its own label pair (Team Select name and playbook key): the
    team whose nickname is not its franchise's (its file borrows the franchise text ``selector``). The Seamen
    (selector "dolphins") are the only one; NO_OWN_NAME when no team qualifies. At most one is supported."""
    from . import nfl2k5_historic_teams_quick_game as h1
    data = Data.load() if data is None else data
    own = [IDENTITIES[n] for n, key in enumerate(data.order())
           if data.teams[key]["nickname"].lower() != data.teams[key]["selector"]]
    require(len(own) <= 1, "Quick Game names at most one classic team by its own label pair")
    return own[0] if own else h1.NO_OWN_NAME


HOLDER_ROWS = (32, 33)
HOLDER_TEXTS = ((0x104, "SEAMEN", 34), (0x108, "SEA", 12), (0x10C, "14", 6))


def holder_present(main):
    """True when rows 32/33 carry the b778 ss1 label holder (beta-78 .. the v0.9 RC discs)."""
    from . import nfl2k5_roster_records as rr
    body = main[32:]
    doc = rr.RosterDocument(bytes(body))
    if len(doc.teams) < 34:
        return False
    for index in HOLDER_ROWS:
        t = doc.teams[index].offset
        if struct.unpack_from("<i", body, t + 0x110)[0] != -11:
            return False
        for field, text, _capacity in HOLDER_TEXTS:
            at = t + field + struct.unpack_from("<i", body, t + field)[0] - 1
            if body[at:at + 2 * len(text) + 2] != text.encode("utf-16le") + b"\0\0":
                return False
    return True


def restore_spare_rows(main, retail_main):
    """Rows 32/33 with the retail created-team texts (nickname, abbreviation, asset code) and label (the label pair
    the retail row points at) in place of the b778 holder. Only those 4 fields of those 2 rows change."""
    from . import nfl2k5_roster_records as rr
    body, retail = bytearray(main[32:]), retail_main[32:]
    doc, rdoc = rr.RosterDocument(bytes(body)), rr.RosterDocument(bytes(retail))
    require(holder_present(main), "the roster carries no label holder")
    for index in HOLDER_ROWS:
        t, r = doc.teams[index].offset, rdoc.teams[index].offset
        for field, _text, capacity in HOLDER_TEXTS:
            at = t + field + struct.unpack_from("<i", body, t + field)[0] - 1
            raw = _wide_at(retail, r + field).encode("utf-16le") + b"\0\0"
            require(len(raw) <= capacity, "retail created-team text exceeds the holder capacity")
            body[at:at + capacity] = raw + bytes(capacity - len(raw))
        # the retail label pair (the same pair the retail row names), found by its texts in this roster's label table
        rpair = r + 0x110 + struct.unpack_from("<i", retail, r + 0x110)[0] - 1
        texts = [_wide_at(retail, rpair + 4 * k) for k in range(2)]
        target = next(row.offset + 0x110 + struct.unpack_from("<i", body, row.offset + 0x110)[0] - 1
                      for row in doc.teams[:32]
                      if [_wide_at(body, row.offset + 0x110 + struct.unpack_from("<i", body, row.offset + 0x110)[0]
                                   - 1 + 4 * k) for k in range(2)] == texts)
        struct.pack_into("<i", body, t + 0x110, target - (t + 0x110) + 1)
    result = main[:32] + bytes(body)
    require(not holder_present(result), "spare row restore read-back")
    return result


def _wide_at(body, field):
    """The UTF-16 text a self-relative text pointer at ``field`` names."""
    at = field + struct.unpack_from("<i", body, field)[0] - 1
    out = bytearray()
    while body[at:at + 2] != b"\0\0":
        out += body[at:at + 2]
        at += 2
    return out.decode("utf-16le")


def label_holder(main):
    """RECOGNITION ONLY (b780 modes2): the b778 ss1 roster, the main roster with the two empty created-team rows made
    into the Seamen's label holder. No build writes it any more (see the module docstring). Quick Game's
    historic import copies the label of the resident team with the entry's asset code; both user rows take code 14,
    their own name as the label pair (nickname/abbreviation), so the last matching row names the imported team SEAMEN
    (Sarasota's abbreviation is SEA, whose playbook exists) without renaming any real team. The rows stay category 2
    with no players, so they remain hidden; only the label lookup sees them."""
    from . import nfl2k5_roster_records as rr
    body = bytearray(main[32:])
    doc = rr.RosterDocument(bytes(body))
    require(len(doc.teams) >= 34, "the main roster has no two created-team rows")
    for index in (32, 33):
        t = doc.teams[index].offset
        for field, text, capacity in ((0x104, "SEAMEN", 34), (0x108, "SEA", 12), (0x10C, "14", 6)):
            at = t + field + struct.unpack_from("<i", body, t + field)[0] - 1
            require(0 < at < len(body) - capacity, f"created-team row {index}: text outside the roster")
            raw = text.encode("utf-16le") + b"\0\0"
            require(len(raw) <= capacity, "created-team label text does not fit")
            body[at:at + capacity] = raw + bytes(capacity - len(raw))
        struct.pack_into("<i", body, t + 0x110, -11)   # label pair = this row's nickname and abbreviation
    result = main[:32] + bytes(body)
    check = rr.RosterDocument(result[32:])
    for index in (32, 33):
        t = check.teams[index].offset
        require(struct.unpack_from("<i", result, 32 + t + 0x110)[0] == -11, "label holder read-back")
        for field, text in ((0x104, "SEAMEN"), (0x108, "SEA"), (0x10C, "14")):
            at = 32 + t + field + struct.unpack_from("<i", result, 32 + t + field)[0] - 1
            require(result[at:at + 2 * len(text)] == text.encode("utf-16le"), "label holder text read-back")
    return result


# ------------------------------------------------------------------------------------------------- the executable

# The chronological entry helper: the key function and the ranking loop (77 bytes, OFF_KEY..OFF_BODY), assembled with GNU as
# (intel syntax) at its final offsets; its one variable is the list length, the imm8 marked below (the length is at most
# 151, and the loop counter is compared in DL). Source:
#   key:    call body; movzx ecx,word [edi]; shl ecx,8; mov cl,[eax+4]; shl ecx,8; mov cl,[eax+6]; mov eax,ecx; ret
#           (EAX = key of list entry EAX = season<<16 | the two asset code characters; the body returns EAX/EDI = the entry)
#   sorted: push ebx; mov ebp,eax; xor esi,esi
#     Lj:   mov eax,esi; call key; push eax; xor ebx,ebx; xor edx,edx
#     Li:   mov eax,edx; call key; cmp eax,[esp]; jb Lcount; ja Lnext; cmp edx,esi; jae Lnext
#     Lcount: inc ebx
#     Lnext:  inc edx; cmp dl,TOTAL; jb Li
#           pop eax; cmp ebx,ebp; je Ldone; inc esi; jmp Lj
#     Ldone: mov eax,esi; pop ebx; nop       ; falls into the entry body with EAX = the storage index
_SORT_TOTAL_MARK = bytes.fromhex("80fa7f")
_SORT_CODE = bytes.fromhex(
    "e8480000000fb70fc1e1088a4804c1e1088a480689c8c3"
    "5389c531f689f0e8ddffffff5031db31d289d0e8d1ffffff3b04247206770539f27301434280fa7f72e75839eb740346ebd389f05b90")


def helper_code(va, *, moment_table, moment_count, rows, default_fmt, own_abbreviation=None):
    """The owned bytes: total, cmp_total, fmt, the chronological entry helper (key, sorted) and the entry body, then one
    4-byte row per new team, then (b780 modes2) the own-name team's abbreviation at ABBR_OFFSET. rows: [(season, digit,
    retail entry index)]. The list length is a constant (the build checks the roster's own count is 75)."""
    require(len(rows) <= MAX_ROWS and 0 <= moment_count <= 50, "too many classic rows or moment team-seasons")
    root = struct.pack("<I", ROOT_PTR)
    p32 = lambda v: struct.pack("<I", v & 0xFFFFFFFF)  # noqa: E731
    total = RETAIL_ENTRIES + moment_count + len(rows)
    require(total <= 151, "the list length exceeds the ranking loop's byte counter")
    out = bytearray(b"\xcc" * ROWS_OFFSET)

    def put(offset, code, size):
        require(len(code) == size, "helper size drift")
        out[offset:offset + len(code)] = code
    # total: EAX = the list length (the roster's 75 + moments + classic rows); only EAX changes
    put(OFF_TOTAL, b"\xb8" + p32(total) + b"\xc3", OFF_CMP_TOTAL - OFF_TOTAL)
    # cmp_total: flags = cmp EAX, the list length (ECX is no longer loaded: no caller reads it)
    put(OFF_CMP_TOTAL, b"\x3d" + p32(total) + b"\xc3", OFF_FMT - OFF_CMP_TOTAL)
    # fmt: EDX = the file-name format; a moment entry (EDI inside the moment table) keeps the plain "h-" file
    end = moment_table + 16 * moment_count
    put(OFF_FMT, b"\xba" + p32(default_fmt) + b"\x81\xff" + p32(moment_table) + b"\x72\x0d"
        + b"\x81\xff" + p32(end) + b"\x73\x05" + b"\xba" + p32(FMT_FILE) + b"\xc3", OFF_KEY - OFF_FMT)
    # chronological entry helper (key + sorted): EAX = list position k -> storage index, then the entry body
    require(_SORT_CODE.count(_SORT_TOTAL_MARK) == 1, "sorted entry marker")
    put(OFF_KEY, _SORT_CODE.replace(_SORT_TOTAL_MARK, b"\x80\xfa" + bytes([total])), OFF_BODY - OFF_KEY)
    # entry body: EAX = a STORAGE index -> EAX = the entry (asset code at +4, franchise text at +12), EDI = season (+0) and digit (+2)
    entry = bytearray(b"\x8b\x0d" + root + bytes.fromhex("3b4158"))      # mov ecx,[root]; cmp eax,[ecx+58h]
    retail = bytes.fromhex("c1e004" "03415c" "8bf8" "c3")                 # shl eax,4; add eax,[ecx+5Ch]; mov edi,eax
    moment = bytes.fromhex("2b4158") + b"\x3d" + p32(moment_count)      # sub eax,[ecx+58h]; cmp eax,M
    moment_hit = bytes.fromhex("c1e004") + b"\x05" + p32(moment_table) + bytes.fromhex("8bf8c3")
    classic = (b"\x2d" + p32(moment_count) + b"\x8d\x3c\x85" + p32(va + ROWS_OFFSET)
               + bytes.fromhex("0fb64703" "c1e004" "03415c" "c3"))
    entry += b"\x73" + bytes([len(retail)]) + retail
    entry += moment + b"\x73" + bytes([len(moment_hit)]) + moment_hit + classic
    put(OFF_BODY, bytes(entry), ROWS_OFFSET - OFF_BODY)
    for season, digit, index in rows:
        require(0 <= index < 75 and 0 <= digit <= 9 and 1900 < season < 2100, "classic row")
        out.extend(struct.pack("<HBB", season, digit, index))
    out = out.ljust(ABBR_OFFSET, b"\0")
    if own_abbreviation is not None:
        require(isinstance(own_abbreviation, str) and own_abbreviation.isascii() and own_abbreviation.isalnum()
                and 0 < len(own_abbreviation) <= ABBR_CHARS, "own-name abbreviation must be 1..3 letters or digits")
        out.extend(own_abbreviation.encode("utf-16le"))
    require(len(out) <= RO_SIZE - 2, "classic helper page layout")
    return bytes(out).ljust(RO_SIZE, b"\0")


def allocation(payload):
    rows = [a for a in space.layout(payload)["allocations"] if a["owner"] == OWNER]
    require(len(rows) == 1 and rows[0]["kind"] == "read_only" and rows[0]["size"] == RO_SIZE,
            "the classic teams' owner is not allocated")
    return rows[0]


def reserved(payload):
    try:
        allocation(payload)
        return True
    except (ValueError, KeyError):
        return False


def reserve(payload):
    """A late owner: the build's own request set does not carry it, so it is appended to the sealed scale-out image
    (space.extend_scaleout proves no existing allocation moves). A union that already carries it is kept."""
    if reserved(payload):
        return payload, dict(status="already_reserved")
    return space.extend_scaleout(payload, REQUESTS)


def executable(payload, va):
    from .nfl2k5_bump_strength import _sections
    hit = [s for s in _sections(payload) if s.virtual_address <= va < s.virtual_address + s.raw_size]
    if len(hit) != 1:
        return False
    flags = struct.unpack_from("<I", payload, hit[0].header_offset)[0]
    return bool(flags & 0x4)                         # XBE section flag: executable


def moment_table(payload):
    """(table VA, team-season count) of the installed Anniversary moments, else (0, 0)."""
    from . import nfl2k5_espn25_more_moments as more
    try:
        if more.status(payload) != "applied":
            return 0, 0
        code, _data = more.allocations(payload)
    except (ValueError, KeyError, IndexError, struct.error):
        return 0, 0
    image = XbeImage(payload)
    va = code["va"] + more.TABLE_OFFSET
    count = 0
    while count < more.MAX_TEAMS and image.read(va + 16 * count, 2) != b"\0\0":
        count += 1
    return va, count


def _page_rows(body):
    return [struct.unpack_from("<HBB", body, ROWS_OFFSET + 4 * i)
            for i in range((len(body[:ABBR_OFFSET].rstrip(b"\0")) - ROWS_OFFSET + 3) // 4)]


def _page_abbreviation(body):
    raw = body[ABBR_OFFSET:RO_SIZE]
    if raw == bytes(len(raw)):
        return None
    end = next(i for i in range(0, len(raw), 2) if raw[i:i + 2] == b"\0\0")
    return raw[:end].decode("utf-16le")


def xbe_status(payload, data=None):
    """'retail' (the owner reserved and empty), 'applied' (helpers installed and the revision-2 Quick Game classic
    variant on, naming own_name_identity), 'previous' (helpers installed under the revision-1 classic variant:
    beta-78 .. the v0.9 RC; apply_to_image upgrades it), else 'foreign'."""
    from . import nfl2k5_historic_teams_quick_game as h1
    try:
        if not reserved(payload):
            return "retail" if h1.classic_status(payload) not in ("applied", "previous") else "foreign"
        a = allocation(payload)
        body = XbeImage(payload).read(a["va"], RO_SIZE)
        if body == bytes(RO_SIZE):
            return "retail" if h1.classic_status(payload) not in ("applied", "previous") else "foreign"
        rows = _page_rows(body)
        table, count = moment_table(payload)
        default = struct.unpack_from("<I", body, OFF_FMT + 1)[0]
        abbreviation = _page_abbreviation(body)
        expected = helper_code(a["va"], moment_table=table, moment_count=count, default_fmt=default,
                               rows=rows, own_abbreviation=abbreviation)
        if body != expected:
            return "foreign"
        variant = h1.classic_status(payload)
        if variant == "previous":
            return "previous" if abbreviation is None else "foreign"
        return ("applied" if variant == "applied" and abbreviation == own_abbreviation(data)
                and h1.classic_own_name(payload) == own_name(a["va"], data) else "foreign")
    except (ValueError, KeyError, IndexError, struct.error):
        return "foreign"


def authored_kits():
    """The classic teams' authored kit document (data/nfl2k5_classic_teams/kits.json), validated in the shared
    moment-kit shape. It is kept out of the Anniversary data so the moment stage never expects these packages."""
    from . import nfl2k5_moment_kits as kits
    return kits.validate_document(json.loads((DATA_DIR / "kits.json").read_text(encoding="utf-8")))


def authored_kits_status(path, retail=None):
    """'applied' when the classic teams' authored kit packages and cards are installed, 'retail' when none is,
    'foreign' otherwise."""
    from . import nfl2k5_moment_kits as kits
    try:
        doc = authored_kits()
        if not doc["kits"]:
            return "not_applicable"
        return kits.image_status(path, doc, retail, allow_skip=False)
    except (ValueError, KeyError, IndexError, struct.error, OSError):
        return "foreign"


def install_authored_kits(path, retail=None):
    """Install the classic teams' authored kit packages and aggregate cards before the classic files are compiled.
    Replay is a no-op; a partly installed or foreign kit refuses."""
    from . import nfl2k5_moment_kits as kits
    doc = authored_kits()
    if not doc["kits"]:
        return dict(status="none")
    state = kits.image_status(path, doc, retail, allow_skip=False)
    if state == "applied":
        return dict(status="already_applied")
    require(state == "retail", f"classic teams: the authored kit is {state}")
    return dict(kits.apply_to_image(path, doc, retail, allow_skip=False, feature="Classic teams' kits"), status="applied")


def upgrade_xbe(payload, data=None):
    """'previous' -> 'applied' in place (b780 modes2): the Quick Game code takes revision 2 with the own-name identity,
    and with the season route the helpers' file-name format follows that format's new address (the revision-2 body is
    16 bytes shorter, and the HTS- format string sits right after it). The rows, the list and the allocation stay."""
    from . import nfl2k5_historic_teams_quick_game as h1
    require(xbe_status(payload, data) == "previous", "classic teams: only a previous executable upgrades")
    a = allocation(payload)
    image = XbeImage(payload)
    body = image.read(a["va"], RO_SIZE)
    rows = _page_rows(body)
    table, count = moment_table(payload)
    code, state = h1.allocations(payload)
    seasons = h1.season_routing_status(payload)
    default = (code["va"] + len(h1.assembly.CODE)) if seasons else FMT_FILE
    content = helper_code(a["va"], moment_table=table, moment_count=count, rows=rows, default_fmt=default,
                          own_abbreviation=own_abbreviation(data))
    own = own_name(a["va"], data)
    buffer = bytearray(payload)
    buffer[a["raw"]:a["raw"] + RO_SIZE] = content
    buffer[code["raw"]:code["raw"] + h1.CODE_SIZE] = h1.code_for(code["va"], state["va"], seasons=seasons,
                                                                 classic_va=a["va"], own_name=own)
    _, _, requests = space._validate(payload)
    require(space.is_scaleout(payload), "classic teams live in a scale-out image")
    space._seal_scaleout(buffer, requests)
    result = bytes(buffer)
    require(xbe_status(result, data) == "applied" and h1.status(result) == "applied"
            and h1.season_routing_status(result) == seasons, "classic teams executable upgrade read-back")
    return result, dict(status="upgraded", owner_va=hex(a["va"]), own_name=own, season_route=seasons,
                        changed_bytes=sum(x != y for x, y in zip(payload, result)))


def apply_xbe(payload, rows, data=None):
    """Install the helpers for these rows and switch Quick Game to the classic variant (after the season route). A
    'previous' executable (the revision-1 classic variant) is upgraded in place: the helpers stay, the Quick Game
    code takes revision 2 with the own-name identity."""
    from . import nfl2k5_historic_teams_quick_game as h1
    state = xbe_status(payload, data)
    require(state in ("retail", "applied", "previous"), f"classic teams: the executable is {state}")
    if state == "previous":
        a = allocation(payload)
        installed = XbeImage(payload).read(a["va"], RO_SIZE)
        require([struct.unpack_from("<HBB", installed, ROWS_OFFSET + 4 * i) for i in range(len(rows))] == list(rows),
                "classic teams: installed with other rows")
        return upgrade_xbe(payload, data)
    require(h1.status(payload) == "applied", "classic teams need historic teams in Quick Game")
    original = payload
    payload, reservation = reserve(payload)
    a = allocation(payload)
    require(executable(payload, a["va"]), "the classic helper page is not executable")
    table, count = moment_table(payload)
    code, _data = h1.allocations(payload)
    seasons = h1.season_routing_status(payload)
    default = (code["va"] + len(h1.assembly.CODE)) if seasons else FMT_FILE
    content = helper_code(a["va"], moment_table=table, moment_count=count, rows=rows, default_fmt=default,
                          own_abbreviation=own_abbreviation(data))
    if state == "applied":
        require(XbeImage(payload).read(a["va"], RO_SIZE) == content, "classic teams: installed with other rows")
        return payload, dict(status="already_applied", changed_bytes=0)
    result, _ = space.install_read_only(payload, OWNER, content)
    result = h1.enable_classic(result, a["va"], own_name(a["va"], data))
    require(xbe_status(result, data) == "applied", "classic teams executable read-back")
    return result, dict(status="applied", owner_va=hex(a["va"]), moment_table=hex(table), moment_teams=count,
                        classic_rows=len(rows), list_length=75 + count + len(rows), season_route=seasons,
                        reservation={k: v for k, v in reservation.items() if k != "allocations"},
                        changed_bytes=sum(x != y for x, y in zip(original, result)) + abs(len(result) - len(original)))


# ------------------------------------------------------------------------------------------------------ the files

def _descriptors(main):
    from . import nfl2k5_espn25_more_moments as more
    return more._retail_descriptors(main)


def _team_offset(raw):
    from . import nfl2k5_roster_records as rr
    doc = rr.RosterDocument(raw[32:])
    require(len(doc.teams) == 1, "one-team file")
    return 32 + doc.teams[0].offset


def _stadium_offset(raw):
    """File offset of the file's single stadium record (root +0x10 count, +0x14 relative pointer)."""
    body = 32
    count, relative = struct.unpack_from("<Ii", raw, body + 0x40 + 0x10)
    require(count == 1 and relative, "a one-team file carries one stadium record")
    return body + 0x40 + 0x14 + relative - 1


def franchise_stadium_ids(main):
    """{asset code: stadium id (+0x7C)} of each NFL team's home row in the main roster."""
    from . import nfl2k5_historic_styles as hs
    from . import nfl2k5_roster_storage as storage
    body = main[32:]
    stadiums = storage.read_stadiums(body, root=0x40, end=len(body))
    out = {}
    for at, code in hs.team_records(main)[:32]:
        s = storage.team_stadium(body, at, stadiums)
        require(s is not None, f"franchise {code} has no home row")
        out[code] = body[s.offset + 0x7C]
    return out


def resolve_kit(choice, code, spares, has_kit):
    """(style index, how) for a kit choice; has_kit(code, style) says whether both kit files exist on the disc."""
    if isinstance(choice, dict):
        if has_kit(code, choice["prefer"]):
            return choice["prefer"], "preferred"
        return resolve_kit(choice["fallback"], code, spares, has_kit)[0], "fallback"
    if choice == "modern":
        return 0, "modern"
    if choice == "retail":
        if code in spares:
            return spares[code], "retail spare"
        return 0, "modern (no spare)"
    require(has_kit(code, choice), f"kit {code} style {choice} is not on the disc")
    return choice, "existing"


# b81-seamen: the team play-by-play id (team +0x154, Finn facts TEAM_AND_HISTORY: the match handler 0x138200 hands it
# to the speech archive check 0x67390 and returns 99 when the "lines" archive has no cue for it). A template's id names
# its franchise in the booth; a team of its own (the Seamen ride the Dolphins' 1984 template, id 14) takes 99, a
# play-by-play id with no team line: no team-keyed array of the "lines" or "teams" SPCI holds 99 (review, 11/25), so the
# booth uses its generic calls (the team-name resolver 0x1398E0 falls back to 997/998), as for a created team. In the
# retail roster 99 is also the "Los Angeles DreamTeam" row's id; nothing recorded is keyed to it.
GENERIC_ANNOUNCER = 0x63

# b81 art2 (SM2): a team of its own riding a franchise template kept
# the template's head coach. The Seamen's Dolphins template carries the 2004 Dolphins' coach (Dave Wannstedt: his name,
# biography, 81-79 career, model c14 and photo 7014), shown in their menus and on their sideline. classic.json "coach"
# {"created": true, "first", "last"} replaces that record with the game's own created-team coach read from the user's
# roster (nfl2k5_coach_staff: the first free record, model c50, no photo; free flag cleared, generic-announcer flag set,
# career and seasons with the team zeroed) under the given name; the biography lines are empty. Only the coach record
# and three new strings change; every other team's file is untouched.
COACH_FIELDS = frozenset(("created", "first", "last", "why"))
COACH_NAME_MAX = 24


def created_coach_template(main):
    """The game's created-team coach record (bytes) from the main roster resource ``main`` (ROST with its header).
    The classic step runs last of the roster writers, so ``main`` is the FINAL roster of a build: grown by the capacity
    arena, whose tables move but whose coach table does not (nfl2k5_coach_staff._coach_table reads both forms; the
    retail-size parser refused a grown roster and stopped the build at this step). Only the record's non-string bytes
    (CONTENT_START..) are used, and they are the same on the retail and the grown roster."""
    from . import nfl2k5_coach_staff as staff
    body = bytes(main[32:])
    return staff._template_record(body, staff._coach_table(body))


def finish_coach(raw, spec, template):
    """A compiled one-team file whose head coach record becomes a created-team coach named by ``spec``."""
    from . import nfl2k5_coach_staff as staff
    from . import nfl2k5_roster_records as rr
    require(raw[:4] == b"ROST", "finish_coach: not a ROST resource")
    body = bytearray(raw[32:])
    team = rr.RosterDocument(bytes(body)).teams[0]
    at = team.coach_offset
    require(at is not None and at + staff.RECORD_SIZE <= len(body), "finish_coach: the team has no coach record")
    content = bytearray(staff.created_record({"body": staff.CREATED_BODY, "photo": staff.NO_PHOTO}, template, None))
    # b81 art2 (SM2 witness 11/30): in game the first version showed the main roster's spare record (asterisk names, no
    # tendencies) instead of this coach: its strings were appended after the file's text and its announcer flag was set.
    # The record now keeps the template coach's flag byte as it was (no generic bit; the Seamen's speech id is already
    # the generic 99, so no recorded coach line can name him) and its strings are written INSIDE the old coach's own
    # string span (first name .. end of the last biography line), so every pointer stays in the file's text region and
    # the file keeps its size.
    content[staff.FLAGS - staff.CONTENT_START] = body[at + staff.FLAGS] & ~staff.FLAG_FREE & 0xFF
    body[at + staff.CONTENT_START:at + staff.RECORD_SIZE] = content
    targets = [at + field + struct.unpack_from("<i", body, at + field)[0] - 1 for field in staff.STRING_FIELDS]
    start = min(targets)
    end = max(targets)
    while bytes(body[end:end + 2]) != b"\0\0":
        end += 2
    end += 2                                                    # the old span: first string .. last terminator
    texts = (spec["first"], spec["last"], "", "", "")
    packed, where = bytearray(), []
    for text in texts:
        where.append(start + len(packed))
        packed += text.encode("utf-16le") + b"\0\0"
    require(len(packed) <= end - start, "finish_coach: the new coach strings do not fit the old coach's string span")
    body[start:end] = bytes(packed) + bytes(end - start - len(packed))
    for field, target in zip(staff.STRING_FIELDS, where):
        struct.pack_into("<i", body, at + field, target - (at + field) + 1)
    out = bytearray(raw[:32])
    out.extend(body)
    return bytes(out)


def finish_file(raw, team, *, identity, stadium_id, style, announcer=None, hide=()):
    """Identity, home row id, kit and (when named) the play-by-play id on a compiled team file. ``hide``: styles whose
    year pair is cleared, so Team Select does not offer them: the template lists the franchise's 2003/2004 alternates
    there, and the 2026 alternates have taken those places."""
    out = bytearray(raw)
    t = _team_offset(out)
    struct.pack_into("<H", out, t + 0x118, identity)
    if announcer == "generic":
        struct.pack_into("<H", out, t + 0x154, GENERIC_ANNOUNCER)
    out[_stadium_offset(out) + 0x7C] = stadium_id
    out[t + 0x192] = style
    for index in hide:
        struct.pack_into("<HH", out, t + 0x15A + 4 * (index - 1), 0, 0)
    if style:
        season = team["season"]
        struct.pack_into("<HH", out, t + 0x15A + 4 * (style - 1), season, season)
    return bytes(out)



def finish_stadium(raw, info):
    """The one-team file's stadium record with the named venue's asset code and text. The importer resolves the
    venue through this record, so both the id byte and the asset string must name the chosen venue."""
    if not info:
        return raw
    require(set(info) <= {"asset", "name", "location", "display", "secondary"}, "stadium_info fields")
    body = bytearray(raw[32:])
    off = _stadium_offset(raw) - 32
    fields = ((0x00, info.get("name", "")), (0x08, info.get("location", "")),
              (0x0C, info.get("asset", "")), (0x10, info.get("display", info.get("name", ""))),
              (0x14, info.get("secondary", "")))
    for field, text in fields:
        if not text:
            continue
        require(isinstance(text, str) and text.isascii() and "\0" not in text, "stadium text")
        at = len(body)
        body.extend(text.encode("utf-16le") + b"\0\0")
        struct.pack_into("<i", body, off + field, at - (off + field) + 1)
    body.extend(bytes(-len(body) % 16))
    out = bytearray(raw[:32])
    struct.pack_into("<II", out, 4, len(body), len(body))
    out.extend(body)
    return bytes(out)

def compile_files(main, templates, data, *, spares, has_kit, prefix="", one_pool=False):
    """[(file name, bytes)] in list order, plus per-team receipts."""
    from . import nfl2k5_espn25_more_moments as more
    from . import nfl2k5_roster_records as rr
    main_doc = rr.RosterDocument(main[32:])
    colleges = main_doc.colleges
    main_photos = more.named_photos(main_doc)
    people = more.main_people(main)
    homes = franchise_stadium_ids(main)
    coach_template = None                                           # b81 art2 (SM2): read once, only when a team asks
    files, receipts = [], {}
    for n, key in enumerate(data.order()):
        team = dict(data.teams[key], team_key=key)
        identity = IDENTITIES[n]
        missing = []
        raw = more.compile_team(templates[key], team, data.rosters[key], colleges, identity, people,
                                appearance=data.appearance[key], main_photos=main_photos, missing_colleges=missing)
        if one_pool:
            raw = more._one_pool(raw, front.mapping_scheme("classic", key, team["abbreviation"], team["season"]))
        tags = data.presentation[key].get("players", ())
        raw = tag_players(raw, data.rosters[key], tags)       # b81-seamen: authored stars, tiers and move flags
        code = team["asset_code"]
        style, how = resolve_kit(data.presentation[key]["kit"], code, spares, has_kit)
        stadium_id = data.presentation[key].get("stadium_id", homes[code])
        raw = finish_file(raw, team, identity=identity, stadium_id=stadium_id, style=style,
                          announcer=data.presentation[key].get("announcer"),
                          hide=data.presentation[key].get("hide_styles", ()))
        raw = finish_stadium(raw, data.presentation[key].get("stadium_info"))
        if data.presentation[key].get("coach"):
            if coach_template is None:
                coach_template = created_coach_template(main)
            raw = finish_coach(raw, data.presentation[key]["coach"], coach_template)
        files.append((data.filename(key, prefix), raw))
        receipts[key] = dict(file=data.filename(key, prefix), identity=identity, style=style, kit=how,
                             stadium_id=stadium_id, template=team["template"], sha256=sha(raw),
                             template_colleges=missing, player_tags=[t["name"] for t in tags])
    return files, receipts


def rows_for(main, data):
    by_name = {}
    for d in _descriptors(main):
        by_name.setdefault((d["selector"], d["code"]), d["index"])
    rows = []
    for key in data.order():
        t = data.teams[key]
        index = by_name.get((t["selector"], t["asset_code"]))
        if index is None:   # franchise text under another nickname (Oilers files carry the Titans' code)
            index = next(d["index"] for d in _descriptors(main) if d["code"] == t["asset_code"])
        rows.append((t["season"], FILE_NUMBER, index))
    return rows


# ------------------------------------------------------------------------------------------------------ the image

def _inputs(path, source, data):
    from . import nfl2k5_historic_styles as hs
    from . import nfl2k5_music_archive as archive
    with archive.Disc(Path(path), descriptors=()) as disc, hs.Source(source) as src:
        target = hs.Target(disc)
        main = target.get(identity=hs.ROSTER_OUTER_ID)
        templates = {k: target.get(data.teams[k]["template"]) for k in data.order()}
        try:
            plan = hs.plan_spares(target, src)
            spares = dict(plan["spares"])
            # plan_spares names only the franchises that still have a team on style 0. Once the historic styles step
            # has run there are none, so every "retail" classic team fell back to the 2026 kit (seen 12/23 on the 2006
            # Chargers). The installed spares are found by their index; has_kit below keeps those that are there.
            for code in {data.teams[k]["asset_code"] for k in data.order()} & set(plan["styles"]) - {hs.EAGLES}:
                if code not in spares:
                    try:
                        spares[code] = hs.spare_style(code, plan["styles"], plan["taken"])
                    except hs.HistoricStylesError:
                        pass
        except (ValueError, KeyError):
            spares = {}
        kits = {name for name in (f"{c}{s}{i}.iff" for c in {data.teams[k]["asset_code"] for k in data.teams}
                                  for s in "ha" for i in range(15)) if target.has(name)}
        present = {name for name in (data.filename(k, p) for k in data.order() for p in ("", "HTS-"))
                   if target.has(name)}
    has_kit = lambda code, style: f"{code}h{style}.iff" in kits and f"{code}a{style}.iff" in kits  # noqa: E731
    # A spare counts only once its kit files are installed on this copy (historic styles ran).
    spares = {c: s for c, s in spares.items() if has_kit(c, s)}
    return main, templates, spares, has_kit, present


def image_status(path, source, data=None):
    """'retail' (no classic file, executable retail), 'applied' (files equal a fresh compile, executable applied, the
    created-team rows untouched), 'previous' (a complete b778 .. v0.9 RC install: the label holder rows and the
    revision-1 Quick Game classic variant; apply_to_image upgrades it in place), else 'foreign'."""
    from . import nfl2k5_espn25_rosters as e
    from . import nfl2k5_historic_styles as hs
    from . import nfl2k5_historic_teams_quick_game as h1
    from . import nfl2k5_music_archive as archive
    from . import nfl2k5_position_pools as pools
    from . import nfl2k5_classic_field as field
    data = Data.load() if data is None else data
    try:
        payload = e.read_xbe(path)
        state = xbe_status(payload)
        authored = authored_kits_status(path, source)
        if authored == "foreign":
            return "foreign"
        field_state = field.status(path, source)
        if field_state == "foreign":
            return "foreign"
        main, templates, spares, has_kit, present = _inputs(path, source, data)
        if not present and state == "retail":
            return "retail" if field_state == "retail" and authored in ("retail", "not_applicable") else "foreign"
        holder = holder_present(main)
        prefix = "HTS-" if h1.season_routing_status(payload) else ""
        # The created-team rows never reach a classic file (no players, not a college, photo or person row), so a
        # holder roster compiles the same files as the retail rows.
        files, _ = compile_files(main, templates, data, spares=spares, has_kit=has_kit, prefix=prefix,
                                 one_pool=pools.status(payload) == "applied")
        with archive.Disc(Path(path), descriptors=()) as disc:
            target = hs.Target(disc)
            same = all(target.has(name) and target.get(name) == raw for name, raw in files)
        rows_ok = state in ("applied", "previous") and XbeImage(payload).read(
            allocation(payload)["va"] + ROWS_OFFSET, 4 * len(files)) == b"".join(
            struct.pack("<HBB", *r) for r in rows_for(main, data))
        if not (same and rows_ok and present == {n for n, _ in files}
                and authored == "applied" and field_state == "applied"):
            return "foreign"
        return "applied" if state == "applied" and not holder else "previous"
    except (ValueError, OSError, KeyError, IndexError, struct.error):
        return "foreign"


def upgrade_image(path, source, data=None):
    """A 'previous' disc (b778 .. the v0.9 RC) in place: rows 32/33 of the main roster get the retail created-team
    texts and label back (restore_spare_rows, from the retail source), and the executable takes the revision-2
    Quick Game classic variant (upgrade_xbe). The classic files, kits, field and face spans stay as they are."""
    from . import nfl2k5_espn25_rosters as e
    from . import nfl2k5_historic_styles as hs
    from . import nfl2k5_historic_rosters as seasons_bank
    from . import nfl2k5_music_archive as archive
    data = Data.load() if data is None else data
    require(image_status(path, source, data) == "previous", "classic teams: only a previous disc upgrades")
    payload = e.read_xbe(path)
    patched, xbe_receipt = (upgrade_xbe(payload, data) if xbe_status(payload, data) == "previous"
                            else (payload, dict(status="already_applied", changed_bytes=0)))
    with archive.Disc(Path(path), descriptors=()) as disc, hs.Source(source) as src:
        target = hs.Target(disc)
        main = target.get(identity=hs.ROSTER_OUTER_ID)
        roster_outer = target.outer(identity=hs.ROSTER_OUTER_ID)
        retail_main = src.get(identity=hs.ROSTER_OUTER_ID)
    receipt = {}
    if holder_present(main):
        receipt = hs.rewrite_archive(path, {roster_outer: restore_spare_rows(main, retail_main)}, [])
    seasons_bank.write_xbe(path, patched)
    require(image_status(path, source, data) == "applied", "classic teams upgrade read-back failed")
    return dict(status="upgraded", experimental=True, runtime_witnessed=False, xbe=xbe_receipt,
                spare_rows_restored=bool(receipt), **receipt)


def apply_to_image(path, source, data=None):
    """Append the classic files to pack F, then install the helpers and the Quick Game variant. Run it after every
    other roster, style and season-route pass (it reads their results)."""
    from . import nfl2k5_espn25_rosters as e
    from . import nfl2k5_historic_styles as hs
    from . import nfl2k5_historic_teams_quick_game as h1
    from . import nfl2k5_position_pools as pools
    from . import nfl2k5_historic_rosters as seasons_bank
    data = Data.load() if data is None else data
    state = image_status(path, source, data)
    if state == "applied":
        return dict(status="already_applied", teams=len(data.teams))
    if state == "previous":
        return upgrade_image(path, source, data)
    require(state == "retail", f"classic teams: the disc is {state}")
    payload = e.read_xbe(path)
    require(h1.status(payload) == "applied", "classic teams need historic teams in Quick Game")
    require(xbe_status(payload) == "retail", "classic teams: the executable is not clean")
    authored_receipt = install_authored_kits(path, source)
    from . import nfl2k5_classic_field as field
    field_edits, field_receipts = field.edits(path, source)
    prefix = "HTS-" if h1.season_routing_status(payload) else ""
    main, templates, spares, has_kit, _present = _inputs(path, source, data)
    files, receipts = compile_files(main, templates, data, spares=spares, has_kit=has_kit, prefix=prefix,
                                    one_pool=pools.status(payload) == "applied")
    rows = rows_for(main, data)
    patched, xbe_receipt = apply_xbe(payload, rows, data)      # computed before any disc write
    # b780 modes2: the main roster is not edited (no label holder); the field bundles are.
    edits = dict(field_edits)
    receipt = hs.rewrite_archive(path, edits, files + [(FILLER, bytes(2048))])
    seasons_bank.write_xbe(path, patched)
    try:
        face_receipt = dict(classic_face.patch_image(path), status="applied")
    except (ValueError, OSError) as exc:
        # The authored spans target the retail pack layout. A build whose face/portrait packs were rebuilt by the
        # face pipeline cannot take the raw spans; the PNGs and the fragment are delivered for that pipeline.
        face_receipt = dict(status="not_applied", reason=str(exc))
    require(image_status(path, source, data) == "applied", "classic teams read-back failed")
    return dict(status="applied", experimental=True, runtime_witnessed=False, teams=receipts, xbe=xbe_receipt,
                authored_kits=authored_receipt, field=field_receipts, face=face_receipt, file_prefix=prefix, **receipt)
