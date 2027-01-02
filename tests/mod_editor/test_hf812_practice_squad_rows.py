"""hf812 (two reports): a free agent, or a man of the own 53, can go to the practice squad from the player popup.

The installed page of nfl2k5_mynfl_captains under Unicorn, entered as the game enters it (test_b81_mynfl_captains.League).  The
game's own routines it calls are stood in for; each does to the league in memory what the real one does.
"""
from __future__ import annotations

import base64
import struct
import unittest
import zlib

from mod_editor.core import nfl2k5_captain_patch as cap
from mod_editor.core import nfl2k5_hair_styles as hair
from mod_editor.core import nfl2k5_modern_numbers as numbers
from mod_editor.core import nfl2k5_mynfl_captains as mynfl
from mod_editor.core import nfl2k5_rdata_sites as rdata
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor import test_b81_mynfl_captains as captains

FREE, MINE = 99, 5
SIGN, MOVE = ("Sign to Practice Squad", 12), ("Move to Practice Squad", 13)
MINIMUM = 1240
# the page of beta 81 and 81.1 on a disc with the modern jersey numbers (our own code, as released)
RELEASED = zlib.decompress(base64.b85decode(
    "c-rk%e{2)i9e<ac6Pq|WGt6pQuT9&_HafQMG??a+R3vc|)G?6~lOKcz&{9|oq-"
    "%UmV2iqi!>EtjX^ox0RJ9tcoit6=HdK^k$=EJA+9WMgO|q5%QVUF*UUJC@q6@}AZr}GVAkYfhzmqu2@B4k<`~LWRf4q0v8j;6mNS_0tm~L3I==;1"
    "sS?ty4lvGYMPg^7ULI0sFgp^@x(1)H|M@C??p?2cPlXI3D6#1Aw;m$ZUx0%d>e9J`NZ$AY7g>2vt`<C{giKoAMYEIIXqC+kJKp9atWvLtqUAl4jE"
    "f6ZisiZjJfG%|FMzu6jRf)&qTUGwMTVuK`3f(gx*LM9yv6i$t@r*K@FZAeAvbZss;1H)=&5w@N#p^d2)m4>hg-"
    "6}xjg89B$1J(_K<~S6_}lw;a|n@NTb6~>%1m3MPOV56?4^;oTIMT2GnODFZF%5y<T1^=<m6<4?>bZ&;-W60d(Yn55NGB_9NM#-"
    "`3W8~&q#V5#M@tyt55RL40E5*J!tG-ojY)WSI!Hrldr7KHC8Jrem)~e!X4%}1d>AeprSjBuux;fagv+{2r)hSkXDjbQkks|Ws*1Zw31n6(gnsXnP"
    "F~2+=!FYb4<;lm00Fct;A&r-9Pn1O5tMLrBNk~;EyY@LH-"
    "U70|T;i<#JWdE;c`tbQ7G^)YTgu(kNN?`iFBy2kEC|eYIp&Nwd`GcVN^NxF~;7<@+g8QUC%{1Pk|Gx%p2#E?MN*ypA8I@i^&axIyz8AR~+BHP6)@"
    "sNeLwL4LfuXO6|YKpAy0ZS~hm{6#-"
    "`8ll#OfBX!POQTmVK@#HG5NCw5YMA!XAN5dJ6x4H=7s*i;@?UZZo?#FZv9r<4GILt>iU7f7LvTQL=3}t;!(Q8EDV8Olr5M*TSOH#)PMK#VeM23EM"
    "#E^YLH0uTsuhKvmJCU!5n<SrDL)R1Uh*qQ2pAuD90&UYK!+?Q@&N0$-}3uQ3-G`zK{4kK3zYMZd}lx?ABJP#Q5r-"
    "ylBR|35v`B|fiLi`TnyB!^1p$M0PZ&fhP;ftOp(n*A6FsEM&QF-ye1G5J<Yj7=b)qq{Gt%oA5C&W(fy3sBXsXOG#=stuxoZG7aumWW3$mrWhf5{C"
    "%icm$y6@7X93H@AiTJQ9!JuCgB2%dJ8Uwwwrr2Nn93EBMaRr_Q+!FS^x@>dq<4V0rR4U-"
    "y>Jq<!&!A)QW{l``>$NCtJnCapl)_ou+cu{gXZB7gxC!sSiW6&9H<A8*KXYEfITJg8}n20(RG-"
    "T>Fab#)|#J67R=Fus<*#)35ejNW`k}EtL&e=<>m#oP2`tep?Foesg|Y!!-"
    "CR}U}kis4dMx%lzKQN2~z~kaE6QP1C#Ri)L^F<id;mU%7rSQAP<1ga8?HtX;|2E1U&S%{LHe(Qp!0l&?Y*Yvz4~JZWQ$>bH%a?da*Ki)cbM<{<y^"
    "aJrzBx^6$_&Oy0QVruhqf%tczczzqdE-B1h!hHJ^?Ymng+5IIhJN_Ruxj6#|C7QJR>VUCO2+ia0spccM^Q{>N}MsI<!YphNJ9B(p8We3R-"
    "AZ6zJ6sE9eBY2qD221;KT7EXk&=K_|u~I9ul$5KrO>Okz5AZ1{=1Z|@c_;aKnz?K^ym|U<6ma})>TM)fV?sKwGx-"
    "{v?jl2W*j0dJIj~(|=){u;$qKsZJ9j3;kpNTa<>8nL&kSnbe?z{gY$&*Ba}F>#xM(Aei1w*pkN;YYPsOV$+ovk%ZF?RNs8J6s;AI<(2TF5Hhe;++"
    "fZK#wtnTyzqzK(~k&l3cowd;Hl7WEHoP#%t{IOL4!d%YmPJ`VDI7;*)V3lhQAxLlvzDxUPpmGoByXnzX%e{0cG+_G<0mzD8^h+MChmV-"
    "gO5#fz95eD@o<7%pyy9jpEAa=h5xEebgz|lxgsw8QU&m)U$Xg6~^idelg=xE4U$&FUi<1T_Nz_d^fYz~VWF2|HHr}SP@0&EMJ_(Jl-Tp}^a}$sKV"
    "uHL63JGxcsjcXz<Kna%ksIb~0)|j#Xf>SaOPD!Y=`4H&T3uS{71DQ=U4ZfeFo2{xuG0B<v*zY3K<L*~)Qhn97j!0X5C7Em_d=QFJnh7q`RH5h=wG"
    "7I_uDxx)JiRuJDXsM`5#n@=#_xva`Kflonm?&uY~LPk+h9w8NGOcKM3F2eBf8uz82tgf(%1eW)8gu>|kb@Ibh@6`s%%YuW}rhk-"
    ">2`$$$sl`4pfC%Aa2w+1i9&gmnk3O=uf>0X4&J3;e$i>kp9(Ya_h*#y#y@?_!gWR)fcU^aGGk-"
    "K`*RVUibFoSlr)eFRpjLs3MSx5(%Eq_QT|0JN1^G&4OJB2X{ez<vjNTY3xe|C0aR@rS^3<89iv<D`BXSXOp6RCDJ&uv0{}pc`dxcd*R2fQQ}l6|y"
    "U1`@GXKf|fBEwQT}vBkNT@qhXLyPt=Oi2<svBMe(l#N~?Uc>P?K&KG4d^|5c?s_3cdV#DY*U#A>+f+Y=|8j_fQK%5p3~4n8Z};dH{{$U->|hYKM-"
    "(|O|lbN{*j+<*QLpZ@?~Z=~b"))


class League(captains.League):
    """The captains' league with a free agent list, a squad behind the active list and a user who answers."""

    def __init__(self, xbe, page=True):
        super().__init__(xbe)
        self.squads, self.calls, self.yes, self.refuse_demote, self.asked = {}, [], 1, False, []
        self.word(0x52534C, 0x154EDC0 if page else 0x525168)
        self.list = captains.ROOT + 0x38
        self.word(self.list, 0)
        self.word(self.list + 4, captains.TEXT + 0x80000)
        block = captains.ROOT + 0x92000 - 0x400
        self.word(0xB72808, 0x92000)
        self.word(block, 0x52354B32)
        self.word(block + 28, 0x100)
        self.word(block + 24, 0)
        x, mu = self.x, self.mu
        new = {0x13EC80: (lambda c, d, e: self.club(1), 0), 0x2BD260: (self.jersey, 4), 0x295320: (self.insert, 0),
               0x2425C0: (self.fa_remove, 0), 0x2952FC: (self.fa_add, 0), 0x3DCBE8: (self.demote, 0), 0xC3EB0: (self.remove, 0),
               0x13ED30: (lambda c, d, e: self.call("penalty", c, d, self.contract(d)), 4), 0x2BB6E0: (lambda c, d, e: self.call("offers", c), 0),
               0xC3F00: (lambda c, d, e: self.call("recount", c), 0), 0x174C70: (lambda c, d, e: self.call("refresh", c), 0),
               0x14E540: (self.ask, 0), 0x31E580: (self.money, 0), self.minimum_at(): (lambda c, d, e: MINIMUM, 0)}

        def stub(uc, address, _size, _user):
            call, pops = new[address]
            esp = uc.reg_read(x.UC_X86_REG_ESP)
            value = int(call(uc.reg_read(x.UC_X86_REG_ECX), uc.reg_read(x.UC_X86_REG_EDX), esp) or 0)
            uc.reg_write(x.UC_X86_REG_EAX, value & 0xFFFFFFFF)
            uc.reg_write(x.UC_X86_REG_ECX, 0xDEADBEEF)
            uc.reg_write(x.UC_X86_REG_EDX, 0xDEADBEEF)
            uc.reg_write(x.UC_X86_REG_EIP, struct.unpack("<I", uc.mem_read(esp, 4))[0])
            uc.reg_write(x.UC_X86_REG_ESP, esp + 4 + pops)
        from unicorn import UC_HOOK_CODE
        for va in new:
            mu.hook_add(UC_HOOK_CODE, stub, begin=va, end=va)

    def minimum_at(self):
        return space.IR_SCREEN_VA + mynfl.squad_page.LABELS["minimum"]

    def call(self, *what):
        self.calls.append(what)
        return 1

    # ---- what the game's routines do
    def contract(self, p):
        return bytes(self.mu.mem_read(p + 0x24, 4)).hex(), struct.unpack("<H", self.mu.mem_read(p + 10, 2))[0] * 10

    def jersey(self, p, club, _esp):
        self.mu.mem_write(p + 0x1C, b"\x07")                                 # a new number: a refused signing must undo it
        return self.call("jersey", p, club)

    def insert(self, club, p, _esp):
        self.set_roster(club, self.roster(club) + [p])
        return 1

    def remove(self, club, p, _esp):
        self.set_roster(club, [q for q in self.roster(club) if q != p])
        return 1

    def free(self):
        return [self.word(self.word(self.list + 4) + 4 * i) for i in range(self.word(self.list))]

    def set_free(self, men):
        self.word(self.list, len(men))
        for i, p in enumerate(men):
            self.word(self.word(self.list + 4) + 4 * i, p)

    def fa_remove(self, at, p, _esp):
        assert at == self.list
        self.set_free([q for q in self.free() if q != p])
        return 1

    def fa_add(self, at, p, _esp):
        assert at == self.list
        self.set_free(self.free() + [p])
        return 1

    def demote(self, club, p, _esp):
        assert p in self.roster(club) and p not in self.free()
        if self.refuse_demote:
            return 0
        self.remove(club, p, 0)
        self.squads.setdefault(club, []).append(p)
        self.mu.mem_write(club + 0x1F2, bytes([len(self.squads[club])]))
        return 1

    def ask(self, ecx, edx, _esp):
        assert ecx == 0x11111111
        self.asked.append(self.text(edx))
        return self.yes

    def money(self, value, at, _esp):
        self.mu.mem_write(at, f"{value / 1000:.2f}M\0".encode("utf-16le"))
        return 0

    # ---- the cases
    def free_agent(self, **more):
        p = self.player(**more)
        self.mu.mem_write(p + 8, b"\x04")                                   # a free agent of the game's own list
        self.set_free(self.free() + [p])
        return p

    def signed(self, club, years=3, **more):
        p = self.player(club, **more)
        self.mu.mem_write(p + 0x24, bytes([years, 5, 0x42, 0x05]))
        self.mu.mem_write(p + 10, struct.pack("<H", 900))
        return p

    def picture(self):
        return (self.free(), self.roster(self.club(1)), dict(self.squads), bytes(self.mu.mem_read(captains.PLAYERS, 0x54 * self.count)))


@unittest.skipUnless(captains.HAVE_RETAIL and captains.HAVE_UC, "retail XISO and unicorn required")
class PracticeSquadRowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = cap.apply_xbe(hair.apply(captains._retail_xbe())[0])[0]
        cls.xbe = mynfl.apply(cls.base)[0]

    def league(self, **more):
        game = League(self.xbe, **more)
        game.users = {game.club(1)}
        for _ in range(45):
            game.signed(game.club(1), rating=60)
        return game

    def test_who_gets_the_row(self):
        game = self.league()
        club, other = game.club(1), game.club(2)
        free, mine, theirs = game.free_agent(rating=60), game.signed(club, rating=60), game.signed(other, rating=60)
        game.popup(free, 0, selected=FREE)
        self.assertEqual(game.rows[3:], [SIGN])
        game.popup(mine, club)
        self.assertEqual(game.rows[3:], [("Add as captain", 11), MOVE])
        game.popup(mine, club, rows=10)                                     # one free place in the popup: the captain's
        self.assertEqual(game.rows[10:], [("Add as captain", 11)])
        game.popup(theirs, other)
        self.assertEqual(len(game.rows), 3)
        for stage, there in ((7, True), (8, True), (9, True), (5, False), (6, False), (10, False)):
            game.stage(stage)
            game.popup(free, 0, selected=FREE)
            self.assertEqual(SIGN in game.rows, there, stage)
            game.popup(mine, club)
            self.assertEqual(MOVE in game.rows, there, stage)
        game.stage(captains.REGULAR)
        game.users = set()                                                  # a MyCareer season: nobody's club
        game.popup(free, 0, selected=FREE)
        self.assertEqual(len(game.rows), 3)

    def test_no_row_without_the_practice_squad_page(self):
        game = self.league(page=False)
        game.popup(game.free_agent(rating=60), 0, selected=FREE)
        self.assertEqual(len(game.rows), 3)
        game.popup(game.signed(game.club(1)), game.club(1))
        self.assertEqual(game.rows[3:], [("Add as captain", 11)])

    def test_a_free_agent_signs_for_one_year_at_the_minimum(self):
        game = self.league()
        club = game.club(1)
        p = game.free_agent(rating=70)
        active = game.roster(club)
        self.assertEqual(game.popup(p, 0, answer=12, selected=FREE), 0xFFFFFFFF)
        self.assertEqual(game.asked, ["Sign him to your practice squad? One year at $1.24M, the league minimum."])
        self.assertEqual((game.free(), game.roster(club), game.squads[club]), ([], active, [p]))
        self.assertEqual(game.contract(p), ("01050201", MINIMUM))
        self.assertEqual(game.notices, ["He is on your practice squad now."])
        self.assertIn(("recount", club), game.calls)
        self.assertIn(("refresh", 0), game.calls)
        self.assertNotIn("penalty", [c[0] for c in game.calls])

    def test_a_man_of_the_53_loses_his_contract_as_in_a_release(self):
        game = self.league()
        club = game.club(1)
        p = game.signed(club, rating=62, code=2)
        old = game.contract(p)
        game.popup(p, club, answer=13)
        self.assertEqual(game.asked, ["Move him to your practice squad? His contract ends, and any bonus still owed stays on your cap. "
                                      "One year at $1.24M, the league minimum."])
        self.assertEqual(game.squads[club], [p])
        self.assertNotIn(p, game.roster(club))
        self.assertIn(("penalty", club, p, old), game.calls)                # asked while the old contract still stands
        self.assertIn(("offers", p), game.calls)
        self.assertEqual(game.contract(p)[1], MINIMUM)
        self.assertEqual(game.contract(p)[0], "01050201")                    # one year of one; his years in the league stay
        self.assertFalse(1 <= game.code(p) <= 5)                            # no captain on a practice squad

    def test_refusals_change_nothing(self):
        game = self.league()
        club = game.club(1)
        cases = []
        for answer, make in ((12, game.free_agent), (13, lambda **m: game.signed(club, **m))):
            cases.append((answer, make(rating=71), "He is too good for the practice squad. He wants a place on a roster."))
            hurt = make(rating=60)
            hurt_at = game.mu.mem_read(hurt + 0x27, 1)[0] | 0x10      # the injury lies above the contract's length
            game.mu.mem_write(hurt + 0x27, bytes([hurt_at]))
            cases.append((answer, hurt, "Injured players cannot go to the practice squad."))
        for answer, p, words in cases:
            before = game.picture()
            game.popup(p, club if answer == 13 else 0, answer=answer, selected=FREE if answer == 12 else MINE)
            self.assertEqual((game.picture(), game.notices[-1], game.asked), (before, words, []))
        p = game.free_agent(rating=60)
        game.yes, before = 0, game.picture()
        game.popup(p, 0, answer=12, selected=FREE)                          # he answers no
        self.assertEqual((game.picture(), len(game.asked), len(game.notices)), (before, 1, 4))
        game.yes = 1
        game.mu.mem_write(club + 0x1F2, b"\x10")
        game.popup(p, 0, answer=12, selected=FREE)
        self.assertEqual((game.picture(), game.notices[-1]), (before, "Your practice squad is full. Elevate a player first."))
        game.mu.mem_write(club + 0x1F2, b"\0")
        game.set_roster(club, game.roster(club)[:42])
        before = game.picture()
        game.popup(game.roster(club)[0], club, answer=13)
        self.assertEqual((game.picture(), game.notices[-1]), (before, "You should aim to keep at least 42 players on your roster."))

    def test_a_move_the_squad_refuses_is_undone(self):
        game = self.league()
        club = game.club(1)
        free, mine = game.free_agent(rating=60), game.signed(club, rating=60)
        game.refuse_demote = True
        for p, answer in ((free, 12), (mine, 13)):
            before = game.picture()
            game.popup(p, club if answer == 13 else 0, answer=answer, selected=FREE if answer == 12 else MINE)
            self.assertEqual((game.picture(), game.notices[-1]), (before, "He cannot be moved now."))
        self.assertNotIn("penalty", [c[0] for c in game.calls])

    def test_a_released_disc_gets_the_new_page_in_place(self):
        new = mynfl.apply(numbers.apply(self.base)[0])[0]
        jersey = numbers.site_bytes(space.MODERN_NUMBERS_VA)
        old = space.install_code(new, mynfl.OWNER, RELEASED, previous=XbeImage(new).read(mynfl.PAGE_VA, mynfl.CODE_SIZE))[0]
        old = rdata.apply(old, [(n, va, now, was) for (n, va, _r, now), (_n, _v, _b, was)
                                in zip(mynfl.sites(jersey), mynfl.sites(jersey, mynfl.PREVIOUS_LABELS)) if now != was], mynfl.OWNER)[0]
        self.assertEqual((mynfl.status(old), numbers.status(old)), ("previous", "applied"))
        self.assertEqual(mynfl.apply(old)[0], new)
        self.assertEqual(mynfl.status(numbers.remove(old)[0]), "applied")   # the number rules off: renewed on the way
        broken = bytearray(old)
        broken[XbeImage(old).offset(mynfl.PAGE_VA + 200, 1)] ^= 1
        self.assertEqual(mynfl.status(bytes(broken)), "foreign")


if __name__ == "__main__":
    unittest.main()
