"""Bounded native weekly prep probes on a signed private Franchise fixture.

No game boot or I/O. By default every native prep, roster fixup, season and
front-office routine executes. Individual tests name any substituted service.
"""
from __future__ import annotations

import struct

from mod_editor.core import nfl2k5_weekly_prep as patch
from mod_editor.core import nfl2k5_weekly_prep_save as prep
from mod_editor.core import nfl2k5_xbe_space as space
from tests.nfl2k5_supersim_draft_fixture import Machine as NativeMachine, HAVE_UC, retail_bytes, signed_save


def older(payload, revision, **options):
    """The owner as an earlier release has it, on a clean base or one with its allocation: that revision's code and sites."""
    base = payload if space.status(payload) != "retail" else space.apply(payload, patch.REQUESTS, scaleout=True)[0]
    va = patch.allocation(base)["va"]
    code, _ = space.install_code(base, patch.OWNER, patch.code_for(va, revision=revision, **options))
    return patch._write_sites(code, patch.sites(va, revision))


def full_week():
    """A week as a player who cares makes it: every day the full drill for all three teams and one drill a position group."""
    groups = ((35, 4), (39, 5), (44, 5), (49, 5), (54, 5), (59, 5), (64, 5), (69, 6), (75, 7), (82, 4), (86, 4))
    rows = [prep.encode(activity=activity, hours=2, day=day, repeat=True) for day in range(5)
            for activity in (93, 96, 99) + tuple(first + day % count for first, count in groups)]
    rows += [prep.encode(activity=103, day=day, repeat=True) for day in (5, 6)]
    return rows + [prep.EMPTY] * (prep.WORDS - len(rows))


class Machine(NativeMachine):
    def __init__(self, payload, save=None):
        super().__init__(payload, trace_writes=False)
        for region in space.layout(payload)["regions"]:
            self.uc.mem_protect(region["va"], region["size"], self.u.UC_PROT_READ |
                                (self.u.UC_PROT_EXEC if region["kind"] == "code" else self.u.UC_PROT_WRITE))
        self.labels = {}
        self.copied = False
        if patch.status(payload) in ("applied", "previous"):
            base = patch.allocation(payload)["va"]
            self.labels = {k: base + v for k, v in patch.SOURCES[patch.installed_revision(payload)].LABELS.items()}
        self.uc.reg_write(self.x.UC_X86_REG_FPCW, 0x37F)
        self.uc.reg_write(self.x.UC_X86_REG_MXCSR, 0x1F80)
        if save is not None:
            self.load_franchise(save)
            self.uc.mem_write(0xE5FF80, save[:0x2E0])
            self.seed(12345)

    def call(self, address, **kwargs):
        value = super().call(self.labels.get(address, address), **kwargs)
        if kwargs.get("stop") is None:
            expected = self.STACK + 4 + 4 * len(kwargs.get("args", ()))
            if self.reg("ESP") != expected:
                raise AssertionError(f"unbalanced native stack at {address}: {self.reg('ESP'):#x}")
        return value

    def team(self, index):
        return self.get(0xE5786C + index * 4)

    def players(self, team):
        at = self.team(team)
        count = self.uc.mem_read(at + 0x11C, 1)[0]
        return [self.get(at + i * 4) for i in range(count)]

    def plan(self, team, words=None):
        va = prep.PLAN_VA + team * 2000
        if words is not None:
            self.uc.mem_write(va, struct.pack("<500I", *words))
        return struct.unpack("<500I", self.uc.mem_read(va, 2000))

    def game(self, home=0, away=1, *, week=0, slot=0, stage=8):
        for va, value in ((0xE576A0, 2), (0xE576A4, stage), (0xE576AC, 32),
                          (0xE576B4, week), (0xE576BC, slot), (0xE6011C, 1)):
            self.put(va, value)
        self.uc.mem_write(0xE57C40 + (week * 17 + slot) * 8, bytes((0, home, away, 0, 0, 0, 0, 0)))

    def ratings(self, team):
        return tuple(bytes(self.uc.mem_read(p + 0x36, 28)) for p in self.players(team))

    def snapshot(self, team):
        for i, player in enumerate(self.players(team)):
            self.uc.mem_write(prep.SNAPSHOT_VA + team * 195 + i * 3,
                              bytes(self.uc.mem_read(player + at, 1)[0] for at in (0x4C, 0x39, 0x3B)))

    def copy_rosters(self, home, away, *, played=False):
        """The game's own copy of two clubs for a game -> the ratings in the two match rosters."""
        if played:
            self.put(0xE5FE68, self.team(home))
            self.put(0xE5FE6C, self.team(away))
            self.call(0x617E0, stop=0x617FD, budget=400_000_000)
        else:
            if not self.copied:
                self.leaf(0x1D3060, lambda: self.ret(), reason="The simulation's next step after the roster copy")
                self.copied = True
            self.call(0x10B460, args=(0, 0, 0, self.team(home), self.team(away)), stop=0x10B472, budget=400_000_000)
        if self.reg("ESP") != self.STACK - (12 if played else 0):
            raise AssertionError("the roster copy left the stack off balance")
        return tuple(tuple(bytes(self.uc.mem_read(at + 84 * i + 0x36, 28)) for i in range(len(self.players(team))))
                     for at, team in ((0xB30C4C, home), (0xB321A0, away)))

    def make_final(self, team, words=None):
        """A person's "final" on the desk, the native routine 0x2AC500."""
        self.put(0xE5775C + team * 4, 1)
        self.put(0xE3C0A0, self.team(team))
        self.plan(team, words if words is not None else full_week())
        self.call(0x2AC500, budget=400_000_000)

    def after_game(self, *teams):
        for team in teams:
            self.call(0x2AC520, ecx=team, budget=400_000_000)

    def leave(self, team, player):
        self.call(0x2BD900, ecx=self.team(team), edx=player, args=(0, 0), budget=50_000_000)
        if player in self.players(team):
            raise AssertionError("the native routine left the man on the club")

    def join(self, team, player):
        at = self.team(team)
        count = self.uc.mem_read(at + 0x11C, 1)[0]
        self.put(at + count * 4, player)
        self.uc.mem_write(at + 0x11C, bytes([count + 1]))

    def eligible(self, player, activity):
        self.put(self.ARENA + 0x180000, prep.encode(activity=activity))
        return self.call(0x2AB610, ebx=self.ARENA + 0x180000, edi=player, args=(self.team(0),))
