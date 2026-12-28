"""b81 triage T (12/12, the slow free agency): the economy's rank memo.

From economy revision 10 every price ranks the player among his whole position group (rank_twice -> rank_club, a native
rating 0x246D80 per rostered man of the group, for every price). Only team building's pace page (#45) memoized those
ratings, so an executable with the economy and without team building (the v0.9 update with the box unticked, the
Simulated injuries / CPU trades edits on v0.9, every 64 MB build with the economy) ran the offseason's free agency
(stage 3 -> 4, 45 days in one call) far slower. Measured at 1fe34e4ca (triage Q, runsQ; triage T profile, runsT) on the
released v0.9 executable (d78088f9) and its roster (8d2b2f50), year 1 stage 3 -> 4, emulated instructions:
  released v0.9 1.8e9; v0.10 release disc (team building on) 6.2e9; v0.9 + current economy + team building 8.9e9;
  v0.9 + current economy WITHOUT team building 21.4e9 (14.56 million rank ratings; about 80 s in the emulator).
nfl2k5_franchise_economy.with_rank_memo (tools/franchise_economy/rank_memo.c) memoizes the day's ratings (1,024 entries,
direct-mapped, on the day's own stack frame) and installs only without team building; mod_build takes it off before it
installs team building. These tests pin: the memo gives the native rating bit for bit and falls back to it when its
frame is not live; the memo's bytes come off exactly; team building over a memo image is byte for byte team building
from the start; every reader of the economy reads a memo image as it reads the image without it; the release
executable (team building on) and every plan with team building are untouched; the memory model adds no byte; and
(long) the two-draft walk on v0.9 + the current economy gives the same league with and without the memo, with the free
agency advance inside the budget.
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from mod_editor.core import nfl2k5_franchise_economy as economy  # noqa: E402

HAVE_UC = importlib.util.find_spec("unicorn") is not None
V09_XBE = Path(os.environ.get("NFL2K5_V09_RELEASED_XBE", "") or "missing")
V09_XBE_SHA256 = "d78088f9ba47c6197e99ea540d0bc3d2c9255f7cd49152a77946be70dacab866"
V09_BODY = Path(os.environ.get("NFL2K5_V09_RELEASED_ROST_BODY", "") or (V09_XBE.parent / "rost_body.bin"))
V09_BODY_SHA256 = "8d2b2f50aa19679e4e3a6a783d7137acef96a5975b2ce22bef8ede037c26f42c"
RELEASE_XBE = Path(os.environ.get("NFL2K5_B81_RELEASE_XBE", "") or "missing")   # the v0.10 release disc's default.xbe
RELEASE_XBE_SHA256 = "a133d03d07a92898e4c23d36c13e514a06d1963d6f010ec4fefd59c70d253939"
# Stage 3 -> 4 with the memo, year 1 and year 2. Measured 12/12 (triage T, runsT): see FREE_AGENCY_MEASURED below; the
# budget leaves headroom over both and stays under team building's 8.9e9 bar of the brief (9e9).
FREE_AGENCY_MEMO_BUDGET = int(9e9)
FREE_AGENCY_PLAIN_BUDGET = int(4e10)      # the same advance without the memo (21.4e9 and 22.1e9 at 1fe34e4ca)


def _pinned(path: Path, digest: str) -> bytes | None:
    try:
        data = path.read_bytes()
    except OSError:
        return None
    return data if hashlib.sha256(data).hexdigest() == digest else None


def _v09():
    xbe = _pinned(V09_XBE, V09_XBE_SHA256)
    if xbe is None:
        raise unittest.SkipTest(f"the released v0.9 default.xbe (private, sha256 {V09_XBE_SHA256[:8]}; "
                                "NFL2K5_V09_RELEASED_XBE) is absent or differs")
    return xbe


def _v09_body():
    body = _pinned(V09_BODY, V09_BODY_SHA256)
    if body is None:
        raise unittest.SkipTest(f"the released v0.9 roster body (private, sha256 {V09_BODY_SHA256[:8]}; "
                                "NFL2K5_V09_RELEASED_ROST_BODY or rost_body.bin beside the executable) is absent or differs")
    return body


def _economy_and_memo():
    plain, _ = economy.apply(_v09())
    memo, receipt = economy.with_rank_memo(plain)
    return plain, memo, receipt


class Bytes(unittest.TestCase):
    """The memo's sites, installation, removal and every reader of a memo image (the released v0.9 executable with the
    current economy: the v0.9 update's own starting point)."""

    @classmethod
    def setUpClass(cls):
        cls.plain, cls.memo, cls.receipt = _economy_and_memo()

    def test_sites_lie_in_the_economy_spare_bytes_and_the_day_routine(self):
        windows = {va: code for va, code in economy.WINDOWS.items()}
        for va, data in economy.rank_memo_sites():
            if va in (economy.MEMO_DAY_VA, economy.MEMO_BODY_VA):
                continue
            host = [w for w, code in windows.items() if w <= va and va + len(data) <= w + len(code)]
            self.assertEqual(len(host), 1, hex(va))
            code = windows[host[0]]
            if va in economy.MEMO_RATING_CALLS:     # the native call it retargets, inside the rank window
                self.assertEqual(code[va - host[0]:va - host[0] + 5], economy._call_bytes(va, economy.MEMO_RATING))
            else:                                    # a piece: wholly in the window's 0xCC tail
                self.assertEqual(code[va - host[0]:va - host[0] + len(data)], b"\xcc" * len(data), hex(va))
                self.assertEqual(code[va - host[0]:].strip(b"\xcc"), b"", hex(va))
        image = economy.XbeImage(self.plain)
        self.assertEqual(image.read(0x324600, 32), bytes.fromhex("51e85afaffff e8b5fcffff e860ffffff e90be9ffff")
                         + b"\x90" * 11)        # the retail day: push ecx, three calls, the tail jump, 11 nops

    def test_install_reads_applied_and_comes_off_exactly(self):
        self.assertEqual(economy.rank_memo_status(self.plain), "absent")
        self.assertEqual(economy.rank_memo_status(self.memo), "applied")
        self.assertEqual(self.receipt["resident_bytes"], 0)
        self.assertEqual(self.receipt["memo_frame_bytes"], 6152)
        self.assertEqual(economy.without_rank_memo(self.memo), self.plain)
        self.assertEqual(economy.with_rank_memo(self.memo)[1], {"already_applied": True, "changed_bytes": 0})
        self.assertEqual(economy.apply(self.memo)[0], self.memo)          # applied as it stands

    def test_an_earlier_revision_with_the_memo_is_upgraded_and_keeps_it(self):
        from mod_editor.core import mod_build
        from tests.mod_editor.test_b81_economy_revision_pins import as_revision_17
        old = economy._rewrite(as_revision_17(self.plain), economy.rank_memo_sites())
        self.assertEqual((economy.status(old), economy.rank_memo_status(old)), ("legacy", "applied"))
        self.assertEqual(economy.apply(old)[0], self.memo)
        self.assertEqual(mod_build._squads_upgrade(old)[0], mod_build._squads_upgrade(self.memo)[0])

    def test_every_partial_memo_is_foreign(self):
        for va, data in economy.rank_memo_sites():
            partial = economy._rewrite(self.plain, [(va, data)])
            self.assertEqual(economy.rank_memo_status(partial), "foreign", hex(va))
            self.assertEqual(economy.status(partial), "foreign", hex(va))
            missing = economy._rewrite(self.memo, [(va, dict(economy._memo_absent_sites())[va])])
            self.assertEqual(economy.rank_memo_status(missing), "foreign", hex(va))
            with self.assertRaises(economy.EconomyError):
                economy.without_rank_memo(missing)

    def test_readers_of_a_memo_image_read_it_as_without(self):
        from mod_editor.core import nfl2k5_practice_squad as squad, nfl2k5_roster_arena_growth as growth
        from mod_editor.core import nfl2k5_draft_class as draft_class, nfl2k5_qb_room as qb_room
        from mod_editor.core import nfl2k5_team_building as team_building
        for module in (economy, squad, growth, draft_class, qb_room, team_building):
            self.assertEqual(module.status(self.memo), module.status(self.plain), module.__name__)
        self.assertEqual(economy._standalone_status(self.memo), economy._standalone_status(self.plain))
        self.assertEqual(economy.status(self.memo), "applied")
        self.assertEqual(squad.status(self.memo), "applied")
        self.assertTrue(team_building.needs_met(self.memo))

    def test_revert_of_a_memo_image_is_the_revert_without(self):
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        retail = retail_bytes()
        self.assertEqual(economy.revert(self.memo, retail)[0], economy.revert(self.plain, retail)[0])

    def test_team_building_over_a_memo_image_is_team_building_from_the_start(self):
        from mod_editor.core import mod_build, nfl2k5_team_building as team_building
        start, _ = team_building.apply(self.plain)
        self.assertEqual(team_building.apply(mod_build._without_economy_rank_memo(self.memo))[0], start)
        self.assertEqual(mod_build._without_economy_rank_memo(start), start)
        # the economy's rank memo is never put on an executable with team building
        self.assertEqual(mod_build._economy_rank_memo(start), (start, None))
        with self.assertRaises(economy.EconomyError):
            economy.with_rank_memo(start)
        self.assertEqual(mod_build._economy_rank_memo(self.plain)[0], self.memo)

    def test_team_building_edit_route_takes_the_memo_off(self):
        from mod_editor.core import mod_build, nfl2k5_k128 as k128, nfl2k5_xbe_space as space
        from mod_editor.core import nfl2k5_team_building as team_building
        from unittest.mock import patch
        with patch.object(mod_build.tt.k128_patch, "read_settings", return_value={"require_128": True}), \
                patch.object(mod_build, "space_is_scaleout", return_value=True):
            from_memo = mod_build._team_building_edit_payload(self.memo)[0]
            from_plain = mod_build._team_building_edit_payload(self.plain)[0]
        self.assertEqual(from_memo, from_plain)
        self.assertEqual(economy.rank_memo_status(from_memo), "absent")
        self.assertEqual(team_building.status(from_memo), "applied")

    def test_in_place_routes_get_the_memo(self):
        from mod_editor.core import mod_build
        patched, receipt = mod_build._squads_upgrade(self.plain)
        self.assertEqual(economy.rank_memo_status(patched), "applied")
        self.assertIn("economy_rank_memo", receipt)
        # the released v0.9 executable itself: its economy is upgraded, then the memo goes on
        upgraded, receipt = mod_build._squads_upgrade(_v09())
        self.assertEqual(economy.rank_memo_status(upgraded), "applied")
        self.assertIn("franchise_economy", receipt)
        self.assertEqual(economy.status(upgraded), "applied")

    def test_mocked_economy_is_left_alone(self):
        from mod_editor.core import mod_build
        from unittest.mock import Mock, patch
        fake = Mock()
        fake.status.return_value = "applied"
        with patch.object(mod_build, "_core_module", side_effect=lambda name: fake if "economy" in name else None):
            self.assertEqual(mod_build._economy_rank_memo(b"payload"), (b"payload", None))
            self.assertEqual(mod_build._without_economy_rank_memo(b"payload"), b"payload")


class ReleaseUntouched(unittest.TestCase):
    """Constraint 1: every executable with team building keeps its bytes. The release disc's executable (team building
    on) reads the memo absent; the memo step and the strip step leave it as it is."""

    def test_release_executable(self):
        release = _pinned(RELEASE_XBE, RELEASE_XBE_SHA256)
        if release is None:
            self.skipTest("the v0.10 release disc's default.xbe (private, sha256 a133d03d; NFL2K5_B81_RELEASE_XBE: "
                          "final-1211/runs/release128-1211-1159/readback/default.xbe) is absent or differs")
        from mod_editor.core import mod_build, nfl2k5_team_building as team_building
        self.assertEqual(team_building.status(release), "applied")
        self.assertEqual(economy.status(release), "legacy")           # it carries revision 17, today's is 18
        current, _ = economy.apply(release)
        self.assertEqual((economy.status(current), team_building.status(current)), ("applied", "applied"))
        self.assertEqual(mod_build._squads_upgrade(release)[0], mod_build._squads_upgrade(current)[0])
        for payload in (release, current):
            self.assertEqual(economy.rank_memo_status(payload), "absent")
            self.assertEqual(mod_build._economy_rank_memo(payload), (payload, None))
            self.assertEqual(mod_build._without_economy_rank_memo(payload), payload)
        self.assertEqual(hashlib.sha256(release).hexdigest(), RELEASE_XBE_SHA256)

    def test_team_building_plans_never_reach_the_memo(self):
        """_apply_team_building installs the memo only when the plan leaves team building out (or it is left out)."""
        import inspect
        from mod_editor.core import mod_build
        source = inspect.getsource(mod_build._apply_team_building)
        head, rest = source.split("if not plan.team_building:", 1)
        self.assertIn("_apply_economy_rank_memo", rest.split("return", 1)[0])
        calls = [line.strip() for line in source.splitlines() if "_apply_economy_rank_memo" in line]
        self.assertEqual(len(calls), 2)     # the plan without team building, and team building left out


class MemoryModel(unittest.TestCase):
    """Constraint 3: the memo adds no resident byte at any memory size (code in the economy's own windows, the day's
    memo on the stack inside the day, its pointer in retail .bss); the model's prediction is unchanged."""

    def test_no_owner_and_no_resident_byte(self):
        from mod_editor.core import nfl2k5_memory_budget as budget
        self.assertNotIn("economy_rank_memo", budget.OWNER_BYTES)
        self.assertNotIn("economy_rank_memo", budget.BUILD_OWNER_BYTES)
        for mb in (64, 128):
            with_economy = {"franchise_economy": True, "team_building": False}
            self.assertEqual(budget.xbe_resident(with_economy, mb), budget.xbe_resident({"franchise_economy": True}, mb))
        image = economy.XbeImage(economy.apply(_v09())[0])
        data = next(s for s in image.sections if s.start <= economy.MEMO_STATE_VA < s.start + s.size)
        self.assertGreaterEqual(economy.MEMO_STATE_VA, data.start + data.raw_size)   # .bss: zero at boot, no file byte
        self.assertTrue(0xCC3810 <= economy.MEMO_STATE_VA and economy.MEMO_STATE_VA + 4 <= 0xCC3890)


@unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
class Rating(unittest.TestCase):
    """memo_rate against the native rating 0x246D80 on every player record of the released v0.9 roster, in Unicorn."""

    FRAME = 0x3009000          # above the harness call's stack pointer (0x3008000), inside its 64 KB stack region

    @classmethod
    def setUpClass(cls):
        from tests.nfl2k5_supersim_draft_fixture import Machine
        _plain, memo, _ = _economy_and_memo()
        body = _v09_body()
        m = Machine(memo, trace_writes=False)
        size = len(body) - 0x40
        m.uc.mem_write(m.ARENA + 0x300, body)
        m.put(0xB72804, m.ARENA + 0x300)
        m.put(0xB72808, size if size > 0x91000 else 0x91000)
        m.put(0xB7280C, size)
        m.fixup_roster(m.ARENA + 0x340)
        cls.m = m
        cls.count, cls.base = m.get(m.root), m.get(m.root + 4)

    OUT = 0x300FF00            # each routine's own stub in the harness's stop page: call it; fstp dword [OUT]; ret
    STUBS = {}                 # (a stub is written once: Unicorn keeps a translated block of the code it ran)

    def rate(self, address, p, flag=0):
        """The float the routine returns in st0, as stored to memory, and the FPU stack top after it is popped."""
        m = self.m
        stub = self.STUBS.get(address)
        if stub is None:
            stub = self.STUBS[address] = 0x3100100 + 0x40 * len(self.STUBS)
            m.uc.mem_write(stub, b"\xe8" + struct.pack("<i", address - (stub + 5)) + b"\xd9\x1d"
                           + struct.pack("<I", self.OUT) + b"\xc3")
        m.call(stub, ecx=p, edx=flag, budget=200000)
        return m.uc.mem_read(self.OUT, 4).hex(), (m.uc.reg_read(m.x.UC_X86_REG_FPSW) >> 11) & 7

    def live(self):
        m = self.m
        m.uc.mem_write(self.FRAME, struct.pack("<I", 0x4D454D30) + bytes(6148))
        m.put(economy.MEMO_STATE_VA, self.FRAME)

    def test_every_record_bit_for_bit_with_a_live_frame_twice(self):
        m, memo_rate = self.m, economy.MEMO_SYMBOLS["memo_rate"]
        self.live()
        records = [self.base + 84 * i for i in range(self.count)]
        native = {p: self.rate(0x246D80, p) for p in records}
        first = {p: self.rate(memo_rate, p) for p in records}
        second = {p: self.rate(memo_rate, p) for p in records[::-1]}       # direct-mapped: refills on the way back
        self.assertEqual(first, native)                      # (value, FPU stack top) for every record
        self.assertEqual(second, native)
        self.assertEqual({p: self.rate(memo_rate, p, 1)[0] for p in records[:300]},
                         {p: self.rate(0x246D80, p, 1)[0] for p in records[:300]})

    def test_a_hit_reads_the_memo(self):
        m, memo_rate = self.m, economy.MEMO_SYMBOLS["memo_rate"]
        self.live()
        p = self.base + 84 * 7
        self.rate(memo_rate, p)
        tag = struct.unpack("<H", m.uc.mem_read(self.FRAME + 4 + 2 * 7, 2))[0]
        self.assertEqual(tag, 8)
        m.uc.mem_write(self.FRAME + 0x804 + 4 * 7, struct.pack("<f", 123.5))      # poison the entry
        self.assertEqual(self.rate(memo_rate, p)[0], struct.pack("<f", 123.5).hex())
        m.uc.mem_write(self.FRAME + 4 + 2 * 7, struct.pack("<H", 1031 + 1))       # another record's tag: a miss
        self.assertEqual(self.rate(memo_rate, p), self.rate(0x246D80, p))

    def test_a_dead_frame_is_the_native_rating(self):
        m, memo_rate = self.m, economy.MEMO_SYMBOLS["memo_rate"]
        p = self.base + 84 * 11
        native = self.rate(0x246D80, p)[0]
        for pointer, magic in ((0, 0x4D454D30), (self.FRAME, 0), (0x3001000, 0x4D454D30), (0x2000000, 0x4D454D30)):
            m.uc.mem_write(self.FRAME, struct.pack("<I", magic) + b"\xff" * 6148)  # garbage tags and rates
            m.uc.mem_write(0x3001000, struct.pack("<I", 0x4D454D30) + b"\xff" * 64)
            m.put(economy.MEMO_STATE_VA, pointer)
            self.assertEqual(self.rate(memo_rate, p)[0], native, hex(pointer))
        m.put(economy.MEMO_STATE_VA, 0)

    def test_pointers_that_are_not_records_are_the_native_rating(self):
        m, memo_rate = self.m, economy.MEMO_SYMBOLS["memo_rate"]
        self.live()
        # inside the records but not on one, past the count, below the records: straight to the native routine with
        # the pointer and flag 0, every register it keeps as it was and the stack as at the call
        # (a hook stops at the native entry)
        seen = []

        def at_native(uc, *_):
            seen.append(tuple(m.reg(r) for r in ("ECX", "EDX", "ESP", "EBX", "ESI", "EDI", "EBP")))
            uc.emu_stop()

        hook = m.uc.hook_add(m.u.UC_HOOK_CODE, at_native, begin=0x246D80, end=0x246D80)
        m.uc.ctl_flush_tb()            # the blocks translated before the hook carry no call to it
        try:
            for p in (self.base + 84 * 5 + 4, self.base + 84 * 9 + 42, self.base + 84 * self.count, self.base - 84):
                seen.clear()
                m.reg("ESP", m.STACK)
                m.uc.mem_write(m.STACK, struct.pack("<I", m.STOP))
                for name, value in dict(ECX=p, EDX=0, EBX=0x11111111, ESI=0x22222222, EDI=0x33333333,
                                        EBP=0x44444444).items():
                    m.reg(name, value)
                m.uc.emu_start(memo_rate, m.STOP, count=10000)
                self.assertEqual(seen, [(p, 0, m.STACK, 0x11111111, 0x22222222, 0x33333333, 0x44444444)], hex(p))
        finally:
            m.uc.hook_del(hook)
        tags = m.uc.mem_read(self.FRAME + 4, 2048)
        self.assertEqual(tags, bytes(2048))                     # nothing kept for them


def _walk(payload, body, drafts=2):
    """tests/mod_editor/test_b779_rc1_roster_capacity.py::_drafts (the two-draft walk), returning per draft the
    undrafted leftovers by position, and after each stage 3 -> 4 advance the league as it stands (the roster arena,
    every team block, the data section) and the instructions the advance took (in chunks of 1e8: an upper bound)."""
    from tests.nfl2k5_supersim_draft_fixture import Machine
    m = Machine(payload, trace_writes=False)
    size = len(body) - 0x40
    m.uc.mem_write(m.ARENA + 0x300, body)
    m.put(0xB72804, m.ARENA + 0x300)
    m.put(0xB72808, size if size > 0x91000 else 0x91000)
    m.put(0xB7280C, size)
    m.fixup_roster(m.ARENA + 0x340)
    m.seed(12345)
    for a, v in ((0xE5FF80, 4), (0xE60120, 0), (0xE6000C, 5), (0xE60010, 5)):
        m.put(a, v)
    m.leaf(0x177990, lambda: m.ret(pop=4), reason="progress renderer only")
    m.leaf(0x14E520, lambda: m.ret(), reason="informational dialog acknowledgement only")
    leftovers, states, counts = [], [], []

    def census():
        n, base = m.get(m.root), m.get(m.root + 4)
        raw = bytes(m.uc.mem_read(base, 84 * n))
        owned = {m.get(m.team_base + 500 * t + 4 * i) for t in range(32) for i in range(65)}
        counts_ = [0] * 17
        for i in range(n):
            if raw[84 * i + 8] & 0x10 and base + 84 * i not in owned and raw[84 * i + 0x35] < 17:
                counts_[raw[84 * i + 0x35]] += 1
        leftovers.append(counts_)

    def advance(target, budget):
        """The stage call in chunks of 1e8 instructions, refused past the budget."""
        m.reg("ESP", m.STACK)
        for name, value in dict(ECX=m.ARENA + 0x1A0000, EDX=0, EAX=0, EBX=0x11111111, ESI=0x22222222, EDI=0x33333333,
                                EBP=0x44444444, EFLAGS=0x202).items():
            m.reg(name, value)
        m.uc.mem_write(m.STACK, struct.pack("<I", m.STOP))
        pc, used = target, 0
        while pc != m.STOP:
            if used >= budget:
                raise AssertionError(f"stage 3 -> 4 over its budget of {budget:.3g} instructions at {pc:#x}")
            m.uc.emu_start(pc, m.STOP, count=int(1e8))
            used += int(1e8)
            pc = m.reg("EIP")
        return used

    m.uc.hook_add(m.u.UC_HOOK_CODE, lambda *_: census(), begin=0x31E430, end=0x31E430)
    m.call(0x13EE10, budget=2_000_000_000)
    menu = m.ARENA + 0x1A0000
    data = next(s for s in economy.XbeImage(payload).sections if s.name == ".data")
    budget = FREE_AGENCY_MEMO_BUDGET if economy.rank_memo_status(payload) == "applied" else FREE_AGENCY_PLAIN_BUDGET
    for _ in range(200):
        if len(leftovers) >= drafts:
            break
        stage, week, end, year = (m.get(a) for a in (0xE576A4, 0xE576B4, 0xE576B0, 0xE576B8))
        if stage == 8 and week < end:
            m.put(0xE576B4, end)
        elif stage == 9 and week >= end:
            m.call(0xC4D30, ecx=m.team_base, edx=1)
        target = 0x247D40 if stage in (7, 9) and week < end else 0x2480B0
        if stage == 3:
            counts.append(advance(target, budget))
            print(f"stage 3 -> 4 ({'memo' if budget == FREE_AGENCY_MEMO_BUDGET else 'without'}): {counts[-1]:.4g}",
                  file=sys.stderr, flush=True)
            states.append(hashlib.sha256(bytes(m.uc.mem_read(m.ARENA, 0x200000))
                                         + bytes(m.uc.mem_read(data.start, data.size))).hexdigest())
            if m.get(economy.MEMO_STATE_VA) != 0:
                raise AssertionError("the memo pointer outlived the day")
        else:
            m.call(target, ecx=menu, budget=int(2e10))
        if m.get(0xE576B8) != year:
            for t in range(32):
                if m.call(0x13EC30, ecx=m.team_base + 500 * t):
                    m.call(0xC4D30, ecx=m.team_base + 500 * t, edx=0)
    return leftovers, states, counts


@unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
class TwoDraftWalk(unittest.TestCase):
    """Constraints 2 and 4 (long: about an hour): the released v0.9 executable with the current economy and no team
    building, the two-draft walk with and without the memo. After each free-agency advance the whole roster arena (who
    signed where, every contract) and the data section are identical; the drafts' leftovers per position are
    identical; with the memo each advance stays within FREE_AGENCY_MEMO_BUDGET."""

    def test_same_league_and_within_budget(self):
        plain, memo, _ = _economy_and_memo()
        body = _v09_body()
        memo_left, memo_states, memo_counts = _walk(memo, body)
        plain_left, plain_states, plain_counts = _walk(plain, body)
        print(f"stage 3 -> 4 instructions (upper bounds, 1e8 chunks): memo {memo_counts}, without {plain_counts}")
        self.assertEqual(len(memo_left), 2)
        self.assertEqual(memo_left, plain_left)
        self.assertEqual(len(memo_states), 2)
        self.assertEqual(memo_states, plain_states)
        self.assertTrue(all(count <= FREE_AGENCY_MEMO_BUDGET for count in memo_counts), memo_counts)


if __name__ == "__main__":
    unittest.main()
