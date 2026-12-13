"""b81 art2 SM2: the classic Seamen's kit choice and menu colours. EXPERIMENTAL / UNWITNESSED in game.

The Seamen (classic team identity 230, team +0x118) ride the Dolphins' art code "14" and the 1984 Dolphins template's
team record. Their own kit is style 14 (14h14 / 14a14); style 0 of code 14 is the 2026 Dolphins primary.

Causes (PROVED OFFLINE: static reading of the USA executable, then Unicorn below):
 1. Kit. FUN_000e2a90 says style 0 always exists and styles 1..14 exist when the team's year pair is non-zero; the
    Seamen's record keeps the template's ten Dolphins pairs (1..10) next to their own 14, so Team Select's uniform
    handlers (0xE2F70 / 0xE2FB0 / 0xE3050 / 0xE3090) step them through eleven Dolphins kits, the 2026 primary
    ("Current Uniform") among them. Every game setup writes slot 0 (0x2C0AE2, 0x63A47, 0x77CA2, ...), the kit loader
    0x615A0 names "%s%c%d.iff" from FUN_000e2f20 (the step-down) and the slot getters 0xE3010 / 0xE30F0 feed the card,
    helmet and loading-screen names directly ("helm_h%s_%1d", "unif", 0x31EF10, 0x34AD40, ...).
 2. Colours. The eight readers of the menu colour table 0x4E7FE0 (0x68D70, 0x68DC0, 0x68E10, 0x68E60, 0x68EB0,
    0x68F10, 0x6B5B0, 0x6B630) find a team's row by its art code, so the Seamen get the Dolphins' aqua/orange row.

The fix (nfl2k5_classic_crowd, the Seamen's fixed page): only their own style exists for the Seamen and every
step-down and slot read lands on it; their colour readers use the Seamen's own row. Every other team runs retail.
"""
from __future__ import annotations

from functools import lru_cache
import importlib.util
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(ROOT / "tests")]
from mod_editor.core import nfl2k5_classic_crowd as crowd  # noqa: E402
from mod_editor.core import nfl2k5_classic_teams as ct  # noqa: E402
from tests.nfl2k5_supersim_draft_fixture import XBE  # noqa: E402

HAVE_UC = importlib.util.find_spec("unicorn") is not None
RETAIL = XBE.parent
HAVE_RETAIL = XBE.is_file() and (RETAIL / "vc_53450030/0").is_file()

SEAMEN = 230
OWN_STYLE = 14
# The Seamen's menu colour row the fix installs (see DesignTests for where each value comes from)
SEAMEN_PRIMARY, SEAMEN_SECONDARY, SEAMEN_ACCENT, SEAMEN_BACKGROUND = 0xFF009284, 0xFF101010, 0xFF009284, 0xC0005A52
SEAMEN_SCALE = 0.90
HOME_SLOT, AWAY_SLOT, HOME_TEAM, AWAY_TEAM = 0xE60210, 0xE60214, 0xE5FE68, 0xE5FE6C
COLOUR_READERS = (0x68D70, 0x68DC0, 0x68E10, 0x68E60, 0x68EB0, 0x68F10, 0x6B5B0, 0x6B630)
# Team Select's uniform handler wrappers: home next / prev (0xE2FB0 / 0xE2F70), away next / prev (0xE3090 / 0xE3050)
HOME_NEXT, HOME_PREV, AWAY_NEXT, AWAY_PREV = 0x2C0BA0, 0x2C0BE0, 0x2C0BC0, 0x2C0C00


@lru_cache(maxsize=1)
def composed():
    """(make, files, receipts, payload) on the private retail extraction: the classic teams' native harness with the
    Seamen compiled on their own kit (style 14), as a real build does once the classic kit step has authored
    14h14/14a14 (the retail disc alone lacks them, so the plain harness compiles them on the modern fallback)."""
    from nfl2k5_classic_teams_native import build
    real = ct.compile_files

    def compile_files(main, templates, data, *, spares, has_kit, **kw):
        return real(main, templates, data, spares=spares,
                    has_kit=lambda code, style: (code, style) == ("14", OWN_STYLE) or has_kit(code, style), **kw)
    with patch.object(ct, "compile_files", compile_files):
        make, _data, _moments, files, _receipt, receipts = build(RETAIL)
    return make, files, receipts, make.payload


@lru_cache(maxsize=1)
def installed():
    """The composed executable with the Seamen's page installed (the classic crowd step's executable half)."""
    return crowd.apply_xbe(composed()[3])[0]


def seamen_record():
    """The Seamen's team record (500 bytes) from their compiled file."""
    _make, files, _receipts, _payload = composed()
    raw = next(r for n, r in files if n.endswith("-2006-dolphins-8.iff"))
    at = ct._team_offset(raw)
    return bytes(raw[at:at + 0x1F4])


def luma709(argb):
    r, g, b = (argb >> 16) & 255, (argb >> 8) & 255, argb & 255
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


# ------------------------------------------------------------------------------------------------- design (no fixtures)

class DesignTests(unittest.TestCase):
    def test_the_seamen_row_takes_their_own_colours_by_the_2026_rules(self):
        kits = json.loads((ROOT / "data/nfl2k5_classic_teams/kits.json").read_text(encoding="utf-8"))
        look = next(k for k in kits["kits"] if k["id"] == "K14")["look"]
        self.assertIn("Primary colour 009284", look)                       # sampled from the video's Information screen
        row = crowd.SEAMEN_COLOURS
        self.assertEqual(row["primary"], 0xFF000000 | 0x009284)
        self.assertEqual(tuple((row["primary"] >> s) & 255 for s in (16, 8, 0)), crowd.TEAL)   # the crowd's teal
        # black is written as retail's near-black 0x101010 (data/nfl2k5_team_colours_2026.json rules)
        self.assertEqual(row["secondary"], SEAMEN_SECONDARY)
        # the menu background scale: the primary's Rec.709 luma brought into retail's band (light down to 105),
        # rounded to 0.05 as every 2026 row (Dolphins 0.95, Titans 0.75, Seahawks 1.55)
        scale = round(min(1.0, 105 / luma709(row["primary"])) / 0.05) * 0.05
        self.assertAlmostEqual(row["scale"], scale, places=6)
        self.assertAlmostEqual(row["scale"], SEAMEN_SCALE, places=6)
        self.assertEqual((row["flag10"], row["flag12"]), (0, 1))           # background = primary; secondary is darker
        self.assertLess(luma709(row["secondary"]), luma709(row["primary"]))
        self.assertEqual(row["accent"], row["primary"])                    # a slot colour (the Jaguars' teal/black rule)
        # the translucent background: the kit's own dark teal (tools/b77/ss2_kit.py TEAL_DARK), no brighter than the
        # Dolphins' retail one (C00A5F60), alpha C0 as every row
        self.assertIn('TEAL_DARK = "#005A52"', (ROOT / "tools/b77/ss2_kit.py").read_text(encoding="utf-8"))
        self.assertEqual(row["background"], 0xC0005A52)
        self.assertLessEqual(luma709(row["background"]), luma709(0xC00A5F60))
        self.assertEqual((SEAMEN_PRIMARY, SEAMEN_ACCENT, SEAMEN_BACKGROUND),
                         (row["primary"], row["accent"], row["background"]))

    def test_the_page_keeps_the_crowd_helpers_and_adds_the_kit_and_colour_block(self):
        va = 0x1532000
        code, labels = crowd.code_for(va)
        self.assertEqual(len(code), crowd.CODE_SIZE)
        self.assertEqual(crowd.SM2_OFFSET, 0x100)
        for name, *_rest in crowd.SITES:                                   # the crowd's six helpers: first 256 bytes
            self.assertLess(labels[name], va + crowd.SM2_OFFSET, name)
        row = code[crowd.SM2_OFFSET:crowd.SM2_OFFSET + 28]
        key, scale, primary, secondary, flag10, flag12, accent, background = struct.unpack("<IfIIHHII", row)
        self.assertEqual(key, va)                                           # the "SM" text (never read by the hooks)
        self.assertEqual((primary, secondary, flag10, flag12, accent, background),
                         (SEAMEN_PRIMARY, SEAMEN_SECONDARY, 0, 1, SEAMEN_ACCENT, SEAMEN_BACKGROUND))
        self.assertAlmostEqual(scale, SEAMEN_SCALE, places=6)
        names = [s[0] for s in crowd.KIT_SITES] + [s[0] for s in crowd.COLOUR_SITES]
        self.assertEqual(len(names), 13)
        self.assertEqual([s[1] for s in crowd.COLOUR_SITES], list(COLOUR_READERS))
        for name, va_site, retail, hook in crowd.sm2_site_edits(va):
            self.assertEqual(len(hook), len(retail), name)
            self.assertIn(hook[0], (0xE8, 0xE9), name)
            self.assertEqual(va_site + 5 + struct.unpack_from("<i", hook, 1)[0], labels[name], name)
            self.assertTrue(va + crowd.SM2_OFFSET <= labels[name] < va + crowd.CODE_SIZE, name)
            self.assertEqual(hook[5:], b"\x90" * (len(retail) - 5), name)

    def test_the_hooks_stay_out_of_other_owners_guards_or_are_recognised_by_them(self):
        from mod_editor.core import nfl2k5_resource_load_guard as guard
        from mod_editor.core import nfl2k5_scorebug_ingame as scorebug
        hooked = [(name, va, len(retail)) for name, va, retail, _hook in crowd.sm2_site_edits(0x1532000)]
        # the step-down is hooked at its exit 0xE2F42, past the resource guard's pin over 0xE2F10..0xE2F2D
        for va, size, _digest in guard.GUARDS:
            for name, at, n in hooked:
                self.assertFalse(at < va + size and va < at + n, (name, hex(va)))
        # the primary and secondary readers lie inside the scorebar's native guards: the scorebug recognises the two
        # five-byte hooks whole (as it recognises the 2026 colour rows), anything else there stays foreign
        fields = {va: (old, new) for va, old, new, label in scorebug.shared_fields() if label.startswith("classic_crowd.")}
        self.assertEqual(sorted(fields), [0x68D70, 0x68DC0])
        for name, va, retail, hook in crowd.sm2_site_edits(0x1532000):
            if va in fields:
                self.assertEqual(fields[va], (retail, hook), name)


# ------------------------------------------------------------------------------------- Unicorn, the hooked paths alone

class _Machine:
    """The executable's sections and a synthetic team record; nothing else. Runs one routine to a halt address."""
    STOP, TEAMS, STACK = 0x02200000, 0x02000000, 0x02100000

    def __init__(self, payload, *, high=False):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.uc.mem_map(0x10000, 0x1600000)
        image = XbeImage(payload)
        for s in image.sections:
            if s.raw_size:
                self.uc.mem_write(s.start, payload[s.raw:s.raw + min(s.raw_size, s.end - s.start)])
        for base in (self.TEAMS, self.STACK, self.STOP):
            self.uc.mem_map(base, 0x10000)
        self.uc.mem_write(self.STOP, b"\xf4")
        if high:                       # the console's stack and heap sit at 0xD00xxxxx: negative as signed 32-bit
            self.uc.mem_map(0xD0000000, 0x40000)
            self.TEAMS, self.STACK = 0xD0020000, 0xD0010000
        self.team = self.TEAMS + 0x1000
        self.uc.mem_write(self.TEAMS + 0x800, "14\0".encode("utf-16le"))

    def put_team(self, record, identity, style=None):
        raw = bytearray(record)
        struct.pack_into("<H", raw, 0x118, identity & 0xFFFF)
        if style is not None:
            raw[0x192] = style
        struct.pack_into("<I", raw, 0x10C, self.TEAMS + 0x800)
        self.uc.mem_write(self.team, bytes(raw))

    def w(self, va, value):
        self.uc.mem_write(va, struct.pack("<I", value & 0xFFFFFFFF))

    def r(self, va):
        return struct.unpack("<I", bytes(self.uc.mem_read(va, 4)))[0]

    def run(self, at, until=None, **regs):
        from unicorn import x86_const as x
        names = ("eax", "ebx", "ecx", "edx", "esi", "edi", "ebp")
        for i, n in enumerate(names):
            self.uc.reg_write(getattr(x, "UC_X86_REG_" + n.upper()), regs.get(n, 0x1111 * (i + 1)))
        sp = self.STACK + 0x8000
        self.uc.mem_write(sp, struct.pack("<I", self.STOP))
        self.uc.reg_write(x.UC_X86_REG_ESP, sp)
        self.uc.emu_start(at, self.STOP if until is None else until, count=200_000)
        out = {n: self.uc.reg_read(getattr(x, "UC_X86_REG_" + n.upper())) for n in names + ("esp", "eip")}
        out["esp"] -= sp
        return out

    def paths(self, *, team=True):
        """Every hooked path's outputs for the team record (or a NULL team)."""
        t = self.team if team else 0
        out = {}
        for slot in range(15):
            out[("valid", slot)] = self.run(0xE2A90, eax=t, ecx=slot)
            out[("step", slot)] = self.run(0xE2F20, ecx=t, edx=slot)
            for side, getter, slot_va, team_va in (("home", 0xE3010, HOME_SLOT, HOME_TEAM),
                                                   ("away", 0xE30F0, AWAY_SLOT, AWAY_TEAM)):
                self.w(slot_va, slot)
                self.w(team_va, t)
                out[(side, slot)] = self.run(getter)
            self.w(HOME_SLOT, slot)
            out[("managed", slot)] = self.run(0x320A9F, until=0x320AA4, ebx=t)
        for va in COLOUR_READERS:
            self.w(0xB35050, 0xA5A5A5A5)
            out[("colour", va)] = dict(self.run(va, ecx=t), written=self.r(0xB35050))
        return out


@unittest.skipUnless(HAVE_UC and HAVE_RETAIL, "Unicorn and the private retail extraction are required")
class SweepTests(unittest.TestCase):
    """Same outputs for every identity but the Seamen's, before and after the install, on every hooked path."""

    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = composed()[3], installed()
        cls.record = seamen_record()

    def test_every_other_identity_runs_byte_for_byte_as_before(self):
        a, b = _Machine(self.before), _Machine(self.after)
        identities = [i for i in range(256) if i != SEAMEN] + [SEAMEN + 0x100, SEAMEN + 0x200, 0xFF00 | SEAMEN]
        for identity in identities:
            for style in (OWN_STYLE, 0, 3):
                a.put_team(self.record, identity, style)
                b.put_team(self.record, identity, style)
                self.assertEqual(a.paths(), b.paths(), (identity, style))
        self.assertEqual(a.paths(team=False), b.paths(team=False))         # a NULL team

    def test_the_seamen_have_only_their_own_style_and_their_own_colours(self):
        m = _Machine(self.after)
        m.put_team(self.record, SEAMEN)
        out = m.paths()
        for slot in range(15):
            self.assertEqual(out[("valid", slot)]["eax"], int(slot == OWN_STYLE), slot)
            self.assertEqual((out[("valid", slot)]["ecx"], out[("valid", slot)]["edx"]), (slot, 0x4444), slot)
            step = out[("step", slot)]
            self.assertEqual((step["eax"], step["ecx"], step["edx"], step["esi"]), (OWN_STYLE,) * 3 + (0x5555,), slot)
            for key in ("home", "away", "managed"):          # the slot reads change EAX only, as the retail getter
                kept = dict(ebx=m.team if key == "managed" else 0x2222, ecx=0x3333, edx=0x4444, esi=0x5555,
                            edi=0x6666, ebp=0x7777, esp=0 if key == "managed" else 4)
                self.assertEqual(out[(key, slot)]["eax"], OWN_STYLE, (key, slot))
                self.assertEqual({k: out[(key, slot)][k] for k in kept}, kept, (key, slot))
        got = {va: out[("colour", va)]["eax"] for va in COLOUR_READERS}
        self.assertEqual(got[0x68D70], SEAMEN_PRIMARY)
        self.assertEqual(got[0x68DC0], SEAMEN_SECONDARY)
        self.assertEqual(got[0x68E10], SEAMEN_ACCENT)
        self.assertEqual(got[0x68E60], SEAMEN_BACKGROUND)
        self.assertEqual(got[0x68EB0], SEAMEN_SECONDARY)                   # the darker slot (flag +0x12 = 1)
        self.assertEqual(got[0x68F10], SEAMEN_PRIMARY)                     # the lighter slot
        scaled = {}
        for colour in (SEAMEN_PRIMARY, SEAMEN_SECONDARY):                   # 0x69FA0: the menu background shade
            sp = m.STACK + 0x8000
            m.uc.mem_write(sp + 4, struct.pack("<f", SEAMEN_SCALE))
            scaled[colour] = m.run(0x69FA0, ecx=colour)["eax"]
        self.assertEqual(got[0x6B5B0], scaled[SEAMEN_PRIMARY])             # flag +0x10 = 0: the primary
        self.assertEqual(got[0x6B630], scaled[SEAMEN_SECONDARY])           # (no caller) the other slot
        # the Seamen without their own kit on the disc (style byte 0: the modern fallback) keep the retail kit rules;
        # their colours are theirs whatever kit they wear
        before = _Machine(self.before)
        for machine in (m, before):
            machine.put_team(self.record, SEAMEN, 0)
        bare, retail = m.paths(), before.paths()
        for key in retail:
            if key[0] != "colour":
                self.assertEqual(bare[key], retail[key], key)
        self.assertEqual(bare[("colour", 0x68D70)]["eax"], SEAMEN_PRIMARY)

    def test_a_console_stack_and_high_team_pointers_change_nothing(self):
        # the hooks compare the team pointer with zero only (JECXZ / TEST), never signed
        for payload in (self.before, self.after):
            low, high = _Machine(payload), _Machine(payload, high=True)
            for identity in (SEAMEN, 14, 0, 229, 231):
                low.put_team(self.record, identity)
                high.put_team(self.record, identity)
                a, b = low.paths(), high.paths()
                for key in a:                                  # the results, the stack balance and the written index
                    pick = lambda out: (out["eax"], out["esp"], out.get("written"))  # noqa: E731
                    self.assertEqual(pick(a[key]), pick(b[key]), (identity, key))


# ------------------------------------------------------------------------------------ native Team Select and match load

def kit_cpu(payload):
    """ClassicCPU plus one boundary: 0x42FF0 (does LOADINGLOGOS hold this texture), answered no and recorded."""
    import nfl2k5_classic_teams_native as native
    base = native.ClassicCPU

    class KitCPU(base):
        BOUNDARIES = base.BOUNDARIES | {0x42FF0}

        def archive_stubs(self):
            super().archive_stubs()
            if not hasattr(self, "looked_up"):
                self.looked_up = []

            def exists():
                self.looked_up.append(self.text(self.r(self.reg("esp") + 4)))
                self.ret(0, 4)
            self.stubs[0x42FF0] = exists
    with patch.object(native, "ClassicCPU", KitCPU):
        return composed()[0](payload)


def seamen_file():
    return next(n for n, _r in composed()[1] if n.endswith("-2006-dolphins-8.iff"))


def pick_seamen(test, cpu, side):
    """Team Select from the 49ers / Giants, stepping that side back until it loads the Seamen; their team record."""
    cpu.team_select(cpu.team(0), cpu.team(15))
    for _ in range(151):
        step = cpu.press(side, -1)
        if step["loaded"] and step["loaded"][0] == seamen_file():
            test.assertEqual(step[side]["identity"], SEAMEN)
            return cpu.r(0xACF63C if side == "home" else 0xACF640)
    test.fail("the Seamen are not in the Quick Game list")


def uniform_state(cpu, side):
    """(the slot the game reads, the Uniform select label, the kit index the loader steps down to)."""
    team = cpu.r(HOME_TEAM if side == "home" else AWAY_TEAM)
    slot = cpu.run(0xE3010 if side == "home" else 0xE30F0)
    label = cpu.text(cpu.run(0xE3700 if side == "home" else 0xE3720))
    return slot, label, cpu.run(0xE2F20, ecx=team, edx=cpu.r(HOME_SLOT if side == "home" else AWAY_SLOT))


@unittest.skipUnless(HAVE_UC and HAVE_RETAIL, "Unicorn and the private retail extraction are required")
class NativeKitTests(unittest.TestCase):
    """The real Team Select setters, uniform handlers, labels, slot writers, card store, loading-screen helmets and
    the kit loader 0x615A0, on the composed executable with the Seamen's page."""

    def cpu(self, payload=None):
        return kit_cpu(installed() if payload is None else payload)

    def test_uniform_select_offers_the_seamen_only_their_own_kit(self):
        for side, prev, nxt in (("home", HOME_PREV, HOME_NEXT), ("away", AWAY_PREV, AWAY_NEXT)):
            cpu = self.cpu()
            team = pick_seamen(self, cpu, side)
            self.assertEqual(cpu.read(team + 0x192, 1)[0], OWN_STYLE)
            seen = [uniform_state(cpu, side)]
            for handler in (prev,) * 14 + (nxt,) * 14 + (prev,) * 3:
                cpu.run(handler, args=(0,))
                seen.append(uniform_state(cpu, side))
            self.assertEqual(set(seen), {(OWN_STYLE, "2006 Uniform", OWN_STYLE)}, side)

    def test_a_setup_that_writes_slot_0_still_loads_their_kit(self):
        for side, writer, kit_name, letter in (("home", 0xE3000, 0xB30710, "h"), ("away", 0xE30E0, 0xB30730, "a")):
            cpu = self.cpu()
            pick_seamen(self, cpu, side)
            cpu.run(writer, ecx=0)                     # what 0x2C0AE2, 0x63A47, 0x77CA2, 0x15DBA6 ... do
            self.assertEqual(cpu.r(HOME_SLOT if side == "home" else AWAY_SLOT), 0)
            self.assertEqual(uniform_state(cpu, side), (OWN_STYLE, "2006 Uniform", OWN_STYLE))
            cpu.run(0x617E0)                           # the real game-day staging (match contexts from the setup)
            cpu.run(0x615A0)                           # the real kit loader's names
            self.assertEqual(cpu.text(kit_name), f"14{letter}{OWN_STYLE}.iff", side)

    def test_the_card_and_loading_screen_names_take_style_14(self):
        cpu = self.cpu()
        pick_seamen(self, cpu, "home")
        cpu.run(0xE3000, ecx=0)
        cpu.run(0x2C0B70)                               # Team Select's uniform card store (0x31EF10)
        self.assertEqual(cpu.r(0xAE2B3C), OWN_STYLE)
        cpu.looked_up.clear()
        cpu.run(0xF47F0)                               # the loading screen's two helmets
        self.assertEqual(cpu.looked_up[0], f"helm_h14_{OWN_STYLE}")

    def test_other_teams_cycle_and_load_as_before(self):
        def lap(payload):
            cpu = self.cpu(payload)
            dolphins = next(cpu.team(i) for i in range(32) if cpu.text(cpu.r(cpu.team(i) + 0x10C)) == "14")
            cpu.team_select(dolphins, cpu.team(4))
            seen = [uniform_state(cpu, "home") + uniform_state(cpu, "away")]
            for handler in (HOME_PREV, HOME_NEXT) * 3 + (HOME_NEXT,) * 12 + (AWAY_NEXT,) * 12 + (AWAY_PREV,) * 4:
                cpu.run(handler, args=(0,))
                seen.append(uniform_state(cpu, "home") + uniform_state(cpu, "away"))
            cpu.run(0x617E0)
            cpu.run(0x615A0)
            cpu.run(0x2C0B70)
            cpu.looked_up.clear()
            cpu.run(0xF47F0)
            return seen, cpu.text(0xB30710), cpu.text(0xB30730), cpu.r(0xAE2B3C), cpu.r(0xAE2B40), list(cpu.looked_up)
        before, after = lap(composed()[3]), lap(installed())
        self.assertEqual(before, after)
        self.assertIn(("Current Uniform"), {s[1] for s in before[0]})     # the Dolphins keep their 2026 primary


@unittest.skipUnless(HAVE_UC and HAVE_RETAIL, "Unicorn and the private retail extraction are required")
class NativeColourTests(unittest.TestCase):
    def test_the_eight_readers_give_the_seamen_their_row_and_every_club_its_own(self):
        cpus = {name: kit_cpu(payload) for name, payload in (("before", composed()[3]), ("after", installed()))}
        for cpu in cpus.values():
            pick_seamen(self, cpu, "home")
        user1 = cpus["after"].r(0xACF63C)
        got = {va: cpus["after"].run(va, ecx=user1) for va in COLOUR_READERS}
        self.assertEqual((got[0x68D70], got[0x68DC0], got[0x68E10], got[0x68E60], got[0x68EB0], got[0x68F10]),
                         (SEAMEN_PRIMARY, SEAMEN_SECONDARY, SEAMEN_ACCENT, SEAMEN_BACKGROUND, SEAMEN_SECONDARY,
                          SEAMEN_PRIMARY))
        before = cpus["before"]
        self.assertNotEqual(before.run(0x68D70, ecx=before.r(0xACF63C)), SEAMEN_PRIMARY)    # the Dolphins' row before
        after = cpus["after"]
        count = after.r(after.root() + 0x18)
        seamen = []
        for i in range(count):                       # every team record of the roster: its own row, the Seamen theirs
            identity = struct.unpack("<H", after.read(after.team(i) + 0x118, 2))[0]
            for va in COLOUR_READERS:
                got_after, got_before = after.run(va, ecx=after.team(i)), before.run(va, ecx=before.team(i))
                if identity == SEAMEN:
                    self.assertEqual(got_after, got[va], (i, hex(va)))
                else:
                    self.assertEqual(got_after, got_before, (i, hex(va)))
            if identity == SEAMEN:
                seamen.append(i)
        self.assertEqual(seamen, [after.index(user1)])                       # the spare slot the Seamen were imported to


# ------------------------------------------------------------------------------------------------- install and refusal

@unittest.skipUnless(HAVE_RETAIL, "the private retail extraction is absent")
class InstallTests(unittest.TestCase):
    def test_refused_cleanly_without_the_classic_teams(self):
        retail = XBE.read_bytes()
        with self.assertRaises(crowd.ClassicCrowdError) as caught:
            crowd.apply_xbe(retail)
        self.assertIn("classic teams", str(caught.exception))
        self.assertEqual(crowd.xbe_status(retail), "retail")

    def test_install_edits_only_the_page_the_sites_and_the_digests_and_restores_exactly(self):
        from mod_editor.core.nfl2k5_bump_strength import _sections, section_digest
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        from mod_editor.core import nfl2k5_xbe_space as space
        before, after = composed()[3], installed()
        self.assertEqual(crowd.xbe_status(before), "retail")
        self.assertEqual(crowd.xbe_status(after), "applied")
        self.assertEqual(crowd.apply_xbe(after)[1]["status"], "already_applied")
        receipt = crowd.apply_xbe(before)[1]
        self.assertEqual(len(receipt["edits"]), 6 + 13)
        image = XbeImage(after)
        # every site holds its hook; putting each site's retail bytes back and emptying the page reads retail again
        restored = bytearray(after)
        for edit in receipt["edits"]:
            va = int(edit["va"], 16)
            off = image.offset(va, len(bytes.fromhex(edit["before"])))
            self.assertEqual(bytes(after[off:off + len(bytes.fromhex(edit["after"]))]), bytes.fromhex(edit["after"]))
            restored[off:off + len(bytes.fromhex(edit["before"]))] = bytes.fromhex(edit["before"])
        reserved, _ = space.extend_scaleout(before, crowd.REQUESTS)     # the fixed page reserved, nothing installed
        page = image.offset(space.CLASSIC_CROWD_VA, crowd.CODE_SIZE)
        filler = reserved[page:page + crowd.CODE_SIZE]
        self.assertIn(filler, (bytes(crowd.CODE_SIZE), b"\xcc" * crowd.CODE_SIZE))
        restored[page:page + crowd.CODE_SIZE] = filler
        _, _, requests = space._validate(after)                             # the allocator re-seals its own directory
        space._seal_scaleout(restored, requests)
        for section in _sections(restored):
            restored[section.header_offset + 36:section.header_offset + 56] = section_digest(restored, section)
        self.assertEqual(crowd.xbe_status(bytes(restored)), "retail")
        self.assertEqual(bytes(restored), reserved)                         # byte for byte: only the reservation stays
        for name, va, retail, _hook in crowd.sm2_site_edits(space.CLASSIC_CROWD_VA):   # option off: retail bytes
            self.assertEqual(XbeImage(before).read(va, len(retail)), retail, name)

    def test_a_first_version_page_is_upgraded_in_place_to_exactly_the_fresh_install(self):
        # b81 art2: every beta 81 build before SM2 carries the page with the crowd's helpers alone and only the six crowd
        # sites hooked. It reads "previous" (not foreign) and apply_xbe gives byte for byte what a fresh install gives.
        from mod_editor.core.nfl2k5_bump_strength import _sections, section_digest
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        from mod_editor.core import nfl2k5_xbe_space as space
        after = installed()
        image = XbeImage(after)
        first = bytearray(after)
        for name, va, retail, _hook in crowd.sm2_site_edits(space.CLASSIC_CROWD_VA):
            off = image.offset(va, len(retail))
            first[off:off + len(retail)] = retail
        page = image.offset(space.CLASSIC_CROWD_VA, crowd.CODE_SIZE)
        first[page + crowd.SM2_OFFSET:page + crowd.CODE_SIZE] = b"\xcc" * (crowd.CODE_SIZE - crowd.SM2_OFFSET)
        _, _, requests = space._validate(after)
        space._seal_scaleout(first, requests)
        for section in _sections(first):
            first[section.header_offset + 36:section.header_offset + 56] = section_digest(first, section)
        first = bytes(first)
        self.assertEqual(crowd.xbe_status(first), "previous")
        upgraded, receipt = crowd.apply_xbe(first)
        self.assertTrue(receipt.get("upgraded_from_previous"))
        self.assertEqual(len(receipt["edits"]), 13)                          # the SM2 sites only
        self.assertEqual(upgraded, after)
        self.assertEqual(crowd.xbe_status(upgraded), "applied")
        damaged = bytearray(first)                                           # one crowd site not the first version's
        va, retail = crowd.SITES[0][1], crowd.SITES[0][2]
        off = image.offset(va, len(retail))
        damaged[off:off + len(retail)] = retail
        self.assertEqual(crowd.xbe_status(bytes(damaged)), "foreign")

    def test_the_scorebug_still_reads_its_own_state(self):
        from mod_editor.core import nfl2k5_scorebug_ingame as scorebug
        self.assertEqual(scorebug.xbe_version(installed()), scorebug.xbe_version(composed()[3]))


if __name__ == "__main__":
    unittest.main()
