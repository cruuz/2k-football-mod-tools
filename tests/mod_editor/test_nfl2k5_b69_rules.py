"""Beta-69 rule writers and bounded USA native proofs; gameplay UNWITNESSED."""
from pathlib import Path
import hashlib
import contextlib
import io
import json
import tempfile
import itertools
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe, repin_edit
from tests.nfl2k5_b69_rules_native import Machine, uc, x86
from mod_editor.core import nfl2k5_coin_defer as coin
from mod_editor.core import nfl2k5_decided_clock as decided
from mod_editor.core import nfl2k5_cpu_scrambles as scrambles
from mod_editor.core import nfl2k5_rules_patch as common
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core import nfl2k5_espn_cards as cards
from mod_editor.core import nfl2k5_rdata_sites as rdata
from mod_editor.core import nfl2k5_accelerated_clock as accelerated
from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes

OWNERS = (coin, decided, scrambles)


class WriterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.payloads = {m: m.apply(cls.retail)[0] for m in OWNERS}

    def test_strict_status_verification_and_idempotence(self):
        for owner, payload in self.payloads.items():
            with self.subTest(owner=owner.OWNER):
                self.assertEqual(owner.status(self.retail), 'retail')
                self.assertEqual(owner.status(payload), 'applied')
                self.assertFalse(owner.verify(payload)['runtime_witnessed'])
                self.assertEqual(owner.apply(payload)[0], payload)
                self.assertEqual(owner.apply(payload)[1]['changed_bytes'], 0)
                for _, va, before, _ in owner.HOOKS:
                    bad = repin_edit(payload, va, b'\xcc')
                    self.assertEqual(owner.status(bad), 'foreign')
                    with self.assertRaises(ValueError):
                        owner.apply(bad)
                for va, _, _ in owner.GUARDS:
                    bad = repin_edit(payload, va, b'\xcc')
                    self.assertEqual(owner.status(bad), 'foreign')

    def test_readonly_rx_rw_permissions_and_resealed_corruption(self):
        for owner, payload in self.payloads.items():
            places = common.allocations(payload, owner)
            image = XbeImage(payload)
            for kind, row in places.items():
                self.assertEqual(image.section(row['va']).writable, kind == 'data')
                self.assertEqual(image.section(row['va']).executable, kind == 'code')
                for offset in (0, row['size']-1):
                    buf = bytearray(payload)
                    buf[row['raw']+offset] ^= 1
                    space._seal_scaleout(buf, space._validate(payload)[2])
                    self.assertEqual(owner.status(bytes(buf)), 'foreign', (owner.OWNER, kind, offset))
            start = places['code']['va']
            writes = absolute_writes(payload, [(start, start+len(owner.assembly.CODE))])
            self.assertTrue(all(w['target'] is None or w['writable'] for w in writes), writes)

    def test_scramble_neighbor_requires_complete_defensive_try_owner(self):
        from mod_editor.core import nfl2k5_defensive_try as defensive_try
        seed = space.apply(self.retail, scrambles.REQUESTS+defensive_try.REQUESTS, scaleout=True)[0]
        for order in ((scrambles, defensive_try), (defensive_try, scrambles)):
            payload = seed
            for owner in order:
                payload = owner.apply(payload)[0]
            self.assertEqual(scrambles.status(payload), 'applied')
            self.assertEqual(scrambles.apply(payload)[0], payload)
        bad = repin_edit(self.payloads[scrambles], 0x2E3786, b'\xcc')
        self.assertEqual(scrambles.status(bad), 'foreign')
        with self.assertRaises(ValueError):
            scrambles.apply(bad)

    def test_margin_time_choices_rebuild_and_postcondition(self):
        payload = self.payloads[decided]
        self.assertEqual(decided.verify(payload, margin=17, seconds=60)['settings'], decided.DEFAULTS)
        with self.assertRaises(ValueError):
            decided.verify(payload, margin=25, seconds=60)
        with self.assertRaises(ValueError):
            decided.apply(payload, margin=25)
        for value in (True, 17.0, '17', 0, 256):
            with self.assertRaises(ValueError):
                decided.encode_options(margin=value)
        for value in (True, 60.0, '60', 0, 121):
            with self.assertRaises(ValueError):
                decided.encode_options(seconds=value)
        for margin, seconds in itertools.product(decided.MARGINS, decided.SECONDS):
            content = decided.encode_options(margin=margin, seconds=seconds)
            self.assertEqual(decided.decode_options(content), dict(margin=margin, seconds=seconds))

    def test_cli_selected_union_status_and_exclusive_output(self):
        from tools.nfl2k5_modern_rules import main
        from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import XBE
        with tempfile.TemporaryDirectory(prefix='b69-rules-cli-') as folder:
            destination = Path(folder).resolve() / 'rules.xbe'
            output, error = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
                self.assertEqual(main(['apply', str(XBE), '--output', str(destination),
                    '--cpu-defer', '--decided-clock', '--modern-scrambles']), 0)
                installed = destination.read_bytes()
                for owner in OWNERS:
                    self.assertEqual(owner.status(installed), 'applied')
                output.seek(0); output.truncate()
                self.assertEqual(main(['status', str(destination)]), 0)
                self.assertTrue(all(v['status'] == 'applied' for v in json.loads(output.getvalue()).values()))
                self.assertEqual(main(['apply', str(XBE), '--output', str(destination)]), 2)
                self.assertEqual(destination.read_bytes(), installed)
                destination.unlink()
                self.assertEqual(main(['apply', str(XBE), '--output', str(destination)]), 0)
                self.assertEqual(destination.read_bytes(), self.retail)
                destination.unlink()
                foreign = destination.with_name('foreign.xbe')
                foreign.write_bytes(b'foreign')
                self.assertEqual(main(['apply', str(foreign), '--output', str(destination), '--cpu-defer']), 2)
                self.assertFalse(destination.exists())

    def test_selected_union_pairwise_and_legacy_neighbors(self):
        from mod_editor.core import nfl2k5_kick_rules as kicks, nfl2k5_overtime as ot
        from mod_editor.core import nfl2k5_scramble_tuning as slow
        requests = sum((m.REQUESTS for m in OWNERS), ()) + accelerated.REQUESTS + slow.REQUESTS
        seed = space.apply(self.retail, requests, scaleout=True)[0]
        owners = [(m, {}) for m in OWNERS] + [(accelerated, dict(enabled=True)), (kicks, {}), (ot, {}), (slow, {})]
        for left, right in itertools.combinations(owners, 2):
            results = []
            for order in ((left, right), (right, left)):
                p = seed
                for module, settings in order:
                    p = module.apply(p, **settings)[0]
                for module, settings in order:
                    self.assertEqual(module.status(p), 'applied', module.__name__)
                    if module in OWNERS or module in (accelerated, slow):
                        self.assertEqual(module.apply(p, **settings)[0], p)
                results.append(hashlib.sha256(p).digest())
            self.assertEqual(*results)


@unittest.skipUnless(uc is not None, 'Unicorn required for bounded native rule execution')
class CoinTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.payload = coin.apply(cls.retail)[0]
        cls.state = common.allocations(cls.payload, coin)['data']['va']

    def finish_choices(self, m, choice):
        self.assertEqual(m.get(m.MENU+8), 2)
        m.choose_row(choice)  # native kick/receive callback builds side menu/notice
        if m.get(0xC3917C):                      # a notice, not a question: what follows it
            m.run(m.get(0xC3917C), count=200000)  # presentation acknowledgement
        m.choose_row(0)
        if m.get(0xE602B4) == 0:
            self.assertEqual(m.get(0xC3917C), 0xB8200)
            m.run(m.get(0xC3917C), count=200000)
        self.assertEqual((m.get(0xE602C4), m.get(0xE602B4)), (1, 2))

    def test_cpu_that_defers_answers_itself_and_has_the_second_half(self):
        """Hotfix 81.2: nobody else is asked, so no answer can cost the other team both kickoffs."""
        for human_side, outcome in ((1, 0), (2, 1)):          # outcome 0 wins away, 1 wins home, with accepted tails call
            winner = Machine.AWAY if outcome == 0 else Machine.HOME
            with self.subTest(human=human_side, outcome=outcome):
                m = Machine(self.payload)
                m.toss(outcome=outcome, human_side=human_side)
                self.assertEqual((m.get(0xB72684), m.get(0xB72688)), (winner, winner))
                self.assertEqual(m.get(self.state), winner)
                self.assertNotEqual(m.text(0xC38334), coin.NOTICE)
                # the question is the computer's own and its menu stands on the row that kicks off now
                self.assertEqual((m.get(m.MENU+0x45C), m.get(m.MENU+0x460), m.row(0)), (3-human_side, 0, 0x25E580))
                m.run(0x25EAF0)
                self.assertEqual(m.uc.reg_read(x86.UC_X86_REG_EAX), int(outcome == 0))
                self.finish_choices(m, m.get(m.MENU+0x460))
                self.assertEqual(m.get(0xE60280), winner)
                self.assertAlmostEqual(abs(m.readf(m.CTX+24)), 1828.8, places=2)
                m.next_half()
                self.assertEqual((m.get(0xE602C4), m.get(0xE602B4)), (3, 2))
                self.assertEqual(m.get(0xE60284), winner)

    def test_human_winner_stays_retail_through_both_kickoffs(self):
        for human_side, outcome, choice in itertools.product((1, 2), (0, 1), (0, 1)):
            winner = Machine.AWAY if outcome == 0 else Machine.HOME
            if winner != (Machine.HOME if human_side == 1 else Machine.AWAY):
                continue
            results = []
            for payload in (self.retail, self.payload):
                m = Machine(payload)
                m.toss(outcome=outcome, human_side=human_side)
                self.assertEqual(m.get(self.state), 0)
                self.finish_choices(m, choice)
                first = m.get(0xE60280)
                m.next_half()
                results.append((first, m.get(0xE60280), m.get(0xE602B4)))
            self.assertEqual(*results)

    def test_native_rng_all_seventeen_defer_buckets_and_ot_reset(self):
        choices = []
        m = Machine(self.payload)
        for draw in range(17):
            m.toss(draw=draw)
            choices.append(bool(m.get(self.state)))
        self.assertEqual(choices, [True]*15+[False]*2)
        m.toss(draw=0)
        self.assertNotEqual(m.get(self.state), 0)
        m.toss(draw=0, period=5)
        self.assertEqual(m.get(self.state), 0)

    def test_rejected_unsigned_draw_uses_the_next_accepted_draw_on_either_side(self):
        places = common.allocations(self.payload, coin)
        # The CMP immediately following the native random-word call in the draw loop.
        compare = places["code"]["va"] + coin.assembly.LABELS["draw"] + 10
        for human, outcome in ((1, 0), (2, 1)):
            m = Machine(self.payload)
            draws = []
            m.uc.hook_add(uc.UC_HOOK_CODE, lambda emulator, *_: draws.append(
                emulator.reg_read(x86.UC_X86_REG_EAX)), begin=compare, end=compare)
            m.toss(outcome=outcome, human_side=human, draw=0xFFFFFFFF)
            self.assertGreater(len(draws), 1)
            self.assertEqual(set(draws[:-1]), {0xFFFFFFFF})
            self.assertLess(draws[-1], 0xFFFFFFFF)
            self.assertEqual(bool(m.get(self.state)), draws[-1] % 17 < 15)

    def test_cpu_that_defers_kicks_off_whatever_any_profile_prefers(self):
        for human, outcome in ((1, 0), (2, 1)):
            for mode, kicks, receives in ((0, 1, 0), (2, 0, 0), (2, 1, 0), (2, 0, 1), (2, 5, 5)):
                with self.subTest(human=human, mode=mode, counts=(kicks, receives)):
                    m = Machine(self.payload)
                    for side, pointer in enumerate((0x2008000, 0x200A000)):
                        m.put(0xBA04B0 + side*4, pointer)
                        m.put(pointer+0x38, mode)
                        m.put(pointer+0xE9C, receives | (kicks << 16))
                    m.toss(human_side=human, outcome=outcome)
                    winner = m.get(0xB72684)
                    self.assertEqual(m.get(self.state), winner)
                    self.assertEqual((m.get(m.MENU+0x45C), m.get(m.MENU+0x460)), (3-human, 0))
                    self.assertEqual((m.row(0), m.row(1)), (0x25E580, 0x25E660))
                    self.finish_choices(m, m.get(m.MENU+0x460))
                    self.assertEqual(m.get(0xE60280), winner)
                    m.next_half()
                    self.assertEqual(m.get(0xE60284), winner)

    def test_opening_period_phase_and_controller_gates(self):
        for period, phase in itertools.product(range(7), range(3)):
            for human, others in ((1, ()), (2, ()), (0, ()), (1, (2,))):
                for outcome in (0, 1):
                    with self.subTest(period=period, phase=phase, sides=(human, *others), outcome=outcome):
                        m = Machine(self.payload)
                        m.toss(period=period, phase=phase, human_side=human,
                               other_controllers=others, outcome=outcome)
                        winner = m.get(0xB72684)
                        winning_side = 1 if winner == Machine.HOME else 2
                        deferred = (period == phase == 0 and winning_side not in (human, *others))
                        self.assertEqual(m.get(self.state), winner if deferred else 0)

    def test_no_deferral_preserves_full_menu_and_both_kickoffs_with_a_kick_preference(self):
        def selection(payload, human, outcome, draw):
            m = Machine(payload)
            for side, pointer in enumerate((0x2008000, 0x200A000)):
                m.put(0xBA04B0 + side*4, pointer)
                m.put(pointer+0x38, 2)
                m.put(pointer+0xE9C, 3 << 16)
            m.toss(human_side=human, outcome=outcome, draw=draw)
            menu = bytes(m.uc.mem_read(m.MENU, 0x468))
            text = bytes(m.uc.mem_read(0xC382B4, 0x180))
            sides = tuple(m.get(a) for a in (0xB72680, 0xB72684, 0xB72688))
            self.assertEqual((m.get(m.MENU+0x460), m.get(m.MENU+4)), (0, 0))
            self.finish_choices(m, m.get(m.MENU+4))
            def kickoff():
                return tuple(m.get(a) for a in (0xE60280, 0xE60284, 0xE602B4, 0xE602C4, 0xE602F0))
            first = kickoff()
            m.next_half()
            return menu, text, sides, first, kickoff()

        for human, outcome in itertools.product((1, 2), (0, 1)):
            cpu_won = (outcome == 0) == (human == 1)
            for draw in ((15, 16) if cpu_won else (0, 14, 15, 16)):
                with self.subTest(human=human, outcome=outcome, draw=draw):
                    self.assertEqual(selection(self.payload, human, outcome, draw),
                                     selection(self.retail, human, outcome, draw))

    def test_third_retail_row_overwrites_controller_at_exact_instruction(self):
        m = Machine(self.retail)
        m.toss()
        self.assertEqual(m.get(m.MENU+8), 2)
        self.assertIn(m.get(m.MENU+0x45C), (1, 2))
        m.run(0x1BE1F0, ecx=m.MENU, edx=0xE8B658, args=(1, 0x25E660))
        self.assertEqual(m.get(m.MENU+0x45C), 0x25E660)
        self.assertIn(0x1BE219, m.hits)


class CoinWithTheCardTests(CoinTests):
    """Beta 81: the same tosses, answers and both kickoffs with the ESPN coin toss card in the program."""
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.plain = cls.payload
        cls.payload = cls.with_card(cls.plain)

    @staticmethod
    def with_card(payload):
        rows = [(name, va, XbeImage(payload).read(va, len(new)), new) for name, (va, _digest, new) in cards.program().items()
                if 0x25DFE0 <= va < 0x25E1C0]
        assert len(rows) == 2, rows
        return rdata.apply(payload, rows, "nfl2k5_espn_cards")[0]

    def test_the_card_is_a_known_neighbour_and_any_other_byte_is_foreign(self):
        self.assertEqual((coin.status(self.plain), coin.status(self.payload)), ("applied", "applied"))
        self.assertEqual(coin.status(self.with_card(self.retail)), "retail")
        at = coin.CARD_VA + 9
        other = rdata.apply(self.payload, [("other", at, XbeImage(self.payload).read(at, 1), b"\x90")], "test")[0]
        self.assertEqual(coin.status(other), "foreign")
        before = XbeImage(self.retail).read(coin.CARD_VA, len(coin.CARD_BEFORE))
        self.assertEqual((before, len(before)), (coin.CARD_BEFORE, len(cards._toss_question())))

    def test_a_press_during_the_notice_cannot_answer_again(self):
        """The two old answers stay in the notice's menu, but the menu's kind is 0: the pop-up's update never reads a button."""
        m = Machine(self.payload)
        m.toss(outcome=1, human_side=1)       # the person wins and kicks off; the computer then picks its goal
        self.assertEqual(m.get(m.MENU), 2)
        m.choose_row(0)
        m.choose_row(0)
        self.assertEqual((m.get(m.MENU), m.get(0xC3917C)), (0, 0xB8200))
        m.hits.clear()
        m.run(0x1BD660, ecx=0xC38268, args=(0,))
        self.assertNotIn(0x1BE290, m.hits)
        self.assertEqual(m.get(0xE602B4), 0)


def _revision_1(module, payload, **options):
    """The beta-69 .. v0.9 RC image of a rules owner: its revision-1 code in the same allocation, its own hooks only."""
    from mod_editor.core import nfl2k5_rdata_sites as rdata
    places = common.allocations(payload, module)
    code, sites = module.previous(places)[0]
    old = space.install_code(payload, module.OWNER, code, previous=module.code_for(places))[0]
    listed = {va for _n, va, _b, _a in sites}
    extra = [(n, va, after, before) for n, va, before, after in module.sites(places) if va not in listed]
    return rdata.apply(old, extra, "revision 1")[0] if extra else old


@unittest.skipUnless(uc is not None, 'Unicorn required for bounded native rule execution')
class B780Modes2CoinTests(unittest.TestCase):
    """Q25: the match reset FUN_00055dd0 (once per game, before any toss) clears the CPU deferral, so a game without
    an opening toss (a Situation game, a moment) takes its second-half kickoff as retail does."""

    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.current = coin.apply(cls.retail)[0]
        cls.previous = _revision_1(coin, cls.current)
        cls.state = common.allocations(cls.current, coin)['data']['va']

    def game_b(self, payload):
        a = Machine(payload)
        # Isolate the reset with a prior deferral. Revision 1 only takes that branch at supplied period 1.
        a.toss(outcome=0, human_side=1, period=int(payload is self.previous))
        deferred = a.get(self.state) if payload is not self.retail else None
        a.run(0x55DD0, count=5_000_000)                  # game B starts: the game's own match reset
        carried = a.get(self.state) if payload is not self.retail else 0
        b = Machine(payload)                             # game B's first half: home kicks (human toss records) ...
        b.toss(outcome=1, human_side=1)
        b.choose_row(0)
        if b.get(b.MENU+8) == 1:
            b.run(b.get(0xC3917C), count=200000)
        b.choose_row(0)
        if b.get(0xE602B4) == 0:
            b.run(b.get(0xC3917C), count=200000)
        self.assertEqual(b.get(0xE60280), b.HOME)
        b.put(self.state, carried)                       # ... and the coin state it carries, as with no toss
        b.next_half()
        return deferred, carried, (b.get(0xE60280), b.get(0xE60284))

    def test_statuses_and_in_place_upgrade(self):
        self.assertEqual((coin.status(self.current), coin.status(self.previous), coin.status(self.retail)),
                         ("applied", "previous", "retail"))
        up, receipt = coin.apply(self.previous)
        self.assertEqual((up, receipt["upgraded"]), (self.current, True))
        self.assertEqual([e["label"] for e in receipt["edits"]], ["game_init"])
        self.assertEqual(coin.apply(up)[1]["changed_bytes"], 0)
        self.assertNotIn(coin.INIT_HOOK, coin.HOOKS)     # the era rules wrap HOOKS only

    def test_five_hook_beta80_upgrades_without_moving_era_entry_points(self):
        places = common.allocations(self.current, coin)
        code, old_sites = coin.previous(places)[1]
        self.assertEqual(old_sites, coin.sites(places))
        previous = space.install_code(self.current, coin.OWNER, code, previous=coin.code_for(places))[0]
        self.assertEqual(coin.status(previous), "previous")
        self.assertEqual(coin.verify(previous)["status"], "previous")
        upgrade, receipt = coin.apply(previous)
        self.assertEqual((upgrade, receipt["upgraded"], receipt["edits"]), (self.current, True, []))
        before = Machine(previous)
        before.toss()
        self.assertEqual(before.get(self.state), 0)
        after = Machine(upgrade)
        after.toss()
        self.assertEqual(after.get(self.state), Machine.AWAY)

    def test_the_previous_games_deferral_no_longer_decides_the_second_half(self):
        retail = self.game_b(self.retail)
        old = self.game_b(self.previous)
        new = self.game_b(self.current)
        self.assertEqual(retail[2], (Machine.AWAY, Machine.HOME))         # retail: home kicked H1, away kicks H2
        self.assertEqual(old[:2], (Machine.AWAY, Machine.AWAY))           # revision 1 keeps game A's deferral ...
        self.assertEqual(old[2], (Machine.HOME, Machine.AWAY))            # ... and home kicks both halves (Q25)
        self.assertEqual(new[:2], (Machine.AWAY, 0))                      # revision 2: the reset clears it
        self.assertEqual(new[2], retail[2])


@unittest.skipUnless(uc is not None, 'Unicorn required for bounded native clock execution')
class ClockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        seed = space.apply(cls.retail, decided.REQUESTS+accelerated.REQUESTS, scaleout=True)[0]
        cls.payload = decided.apply(seed)[0]
        cls.paired = accelerated.apply(cls.payload, enabled=True)[0]

    def machine(self, payload=None, *, period=4, phase=4, state=12, seconds=60, margin=17, possession=1):
        m = Machine(payload or self.payload)
        m.configure(period=period, phase=phase, seconds=seconds)
        m.put(0xA83A18, 3)
        m.put(0xE602B8, state)
        m.put(0xE60280, m.HOME if possession == 1 else m.AWAY)
        m.put(0xE60284, m.AWAY if possession == 1 else m.HOME)
        m.put(m.get(m.HOME+8), 30+margin)
        m.put(m.get(m.AWAY+8), 30)
        return m

    def test_cutoff_boundaries_and_exclusions(self):
        for options, zero in (({}, True), (dict(seconds=60.001), False), (dict(margin=16), False),
                (dict(possession=2), False), (dict(possession=2, margin=-17), True),
                (dict(state=14), False), (dict(state=13), False), (dict(state=18), True),
                (dict(period=3), False), (dict(period=5), False), (dict(period=6), False),
                (dict(phase=0), False), (dict(phase=2), False), (dict(phase=3), False),
                (dict(seconds=float('nan')), False), (dict(seconds=-1), False)):
            with self.subTest(options=options):
                m = self.machine(**options)
                before = bytes(m.uc.mem_read(m.GAME+16, 4))
                m.run(0xB6E80)
                self.assertEqual(bytes(m.uc.mem_read(m.GAME+16, 4)), bytes(4) if zero else before)
        m = self.machine()
        m.put(m.GAME+24, 5)
        m.run(0xB6E80)
        self.assertEqual(m.readf(m.GAME+16), 60)

    def test_b780_modes2_situation_and_moments_play_to_their_end(self):
        """Q26: revision 2 never ends the clock in game mode 8 (moments; Situation = mode 8 + flag 0xE6014C)."""
        previous = _revision_1(decided, self.payload)
        self.assertEqual((decided.status(self.payload), decided.status(previous)), ("applied", "previous"))
        for payload, mode, flag, zero in ((self.payload, 4, 0, True), (self.payload, 8, 1, False),
                                          (self.payload, 8, 0, False), (previous, 8, 1, True),
                                          (previous, 4, 0, True)):
            with self.subTest(revision=1 if payload is previous else 2, mode=mode, situation=flag):
                m = self.machine(payload)
                m.put(0xE5FF80, mode)
                m.put(0xE6014C, flag)
                before = bytes(m.uc.mem_read(m.GAME+16, 4))
                m.run(0xB6E80)
                self.assertEqual(bytes(m.uc.mem_read(m.GAME+16, 4)), bytes(4) if zero else before)
        up, receipt = decided.apply(previous)
        self.assertEqual((up, receipt["upgraded"], receipt["edits"]), (self.payload, True, []))
        self.assertEqual(decided.verify(up)["settings"], decided.DEFAULTS)
        other = decided.apply(self.payload)[0]
        self.assertEqual(other, self.payload)

    def test_with_the_accelerated_clock_the_time_runs_out_in_plain_sight(self):
        """hf812: the clock keeps its time and its speed word asks for the run-out, 2.0; the accelerated clock's part in the
        play clock's tick then counts it down. Not asked twice, not for a clock that stands still, not when that clock is Off."""
        def ask(*, setting=20, speed=1.0, flags=1, **options):
            m = self.machine(self.paired, **options)
            m.put(0xE60038, setting)
            m.f32(m.GAME+20, speed)
            m.put(m.GAME+24, flags)
            m.run(0xB6E80)
            return m.readf(m.GAME+16), m.readf(m.PLAY+16), m.readf(m.GAME+20)
        self.assertEqual(ask(), (60, 40, 2))
        self.assertEqual(ask(setting=1), (60, 40, 2))
        for options in (dict(margin=16), dict(setting=0), dict(flags=3), dict(state=14), dict(period=3), dict(seconds=61)):
            with self.subTest(options=options):
                self.assertEqual(ask(**options), (options.get("seconds", 60), 40, 1))
        self.assertEqual(ask(speed=24), (60, 40, 24))

    def test_the_released_revision_upgrades_in_place(self):
        """hf812: beta 81 and 81.1 ended the clock at once."""
        places = common.allocations(self.payload, decided)
        released = [code for code, _sites in decided.previous(places)]
        for code in released:
            old = space.install_code(self.payload, decided.OWNER, code, previous=decided.code_for(places))[0]
            if decided.status(old) != "previous":
                continue          # (the revision before had one hook less: covered above)
            self.assertEqual(decided.apply(old)[0], self.payload)
            break
        else:
            self.fail("no earlier revision is recognized")


class EscapeMachine(Machine):
    PLAYER, COMMAND, ROSTER = 0x2008000, 0x2008100, 0x2008200

    def _code(self, u, va, size, data):
        if va == 0x2E36F0:  # both native branch destinations are finite boundaries
            self.stop_at = va
        super()._code(u, va, size, data)

    def escape(self, bucket, *, cpu=True, position=0, timer=.5, pressure=.9, attempt=True, phase=4, state=14, elapsed=1.0):
        self.put(self.PLAYER+12, self.COMMAND)
        self.put(self.PLAYER+0x3C, self.ROSTER)
        self.put(self.COMMAND, -1 if cpu else 0)
        self.uc.mem_write(self.ROSTER+0x35, bytes([position]))
        self.put(0xE602B4, phase)
        self.put(0xE602B8, state)
        self.f32(self.STACK+12, timer)
        self.f32(self.STACK+16, pressure)
        self.f32(0xBE47C0, pressure)                       # native smoothed pocket pressure
        self.put(0xE6029C, self.ROSTER + 0x100)
        self.f32(self.ROSTER + 0x110, elapsed)              # seconds since snap
        self.f32(self.STACK+32, .8)  # effective Scramble supplied by upstream rating helper
        rng = 0xE5FCA0
        self.uc.mem_write(rng, bytes(8+55*8))
        self.put(rng+4, 1)
        self.put(rng+8, int(bucket/100 * 2**23))
        self.uc.reg_write(x86.UC_X86_REG_EDI, self.PLAYER)
        self.uc.reg_write(x86.UC_X86_REG_ESI, int(attempt))
        self.run(0x19C120, stop=0x19C38A, count=2000)
        return 0x2E36F0 in self.hits


@unittest.skipUnless(uc is not None, 'Unicorn required for bounded native scramble execution')
class ScrambleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.payload = scrambles.apply(cls.retail)[0]

    def test_verified_beta80_factor_and_code_upgrade_together(self):
        from mod_editor.core import nfl2k5_xbe_space as space
        from mod_editor.core import nfl2k5_rules_patch as patch
        places = patch.allocations(self.payload, scrambles)
        legacy_code, _ = scrambles.previous(places)[0]
        old, _ = space.install_code(self.payload, scrambles.OWNER, legacy_code, previous=scrambles.code_for(places))
        self.assertEqual(scrambles.status(old), "foreign")
        old, _ = space._install_scaleout(old, scrambles.OWNER, scrambles.BETA80_FACTOR, "read_only",
                                         previous=scrambles.encode_options())
        self.assertEqual(scrambles.verify(old)["modern_factor"], 0.5)
        upgraded, receipt = scrambles.apply(old)
        self.assertTrue(receipt["upgraded"])
        self.assertEqual(upgraded, self.payload)

    def test_more_native_escape_branches_under_identical_inputs(self):
        m, p = EscapeMachine(self.retail), EscapeMachine(self.payload)
        before = [m.escape(i) for i in range(100)]
        after = [p.escape(i) for i in range(100)]
        self.assertGreater(sum(after), sum(before))
        self.assertTrue(all(not b or a for b, a in zip(before, after)))
        self.assertEqual((sum(before), sum(after)), (21, 25))

    def test_clean_pocket_reads_then_takes_the_open_lane_and_early_native_gate(self):
        # b81 I46: after the 2.5 s of reads a clean pocket (pressure under 0.70) uses the 0.50 factor, twice retail's
        # 0.25 (41 of 100 draws against 21); the first 2.5 s stay at no lottery and 0.70 pressure keeps 0.3125 (25).
        # fail-first: the revision before I46 returned the retail factor here, (21, 21) for the third row.
        m, p = EscapeMachine(self.retail), EscapeMachine(self.payload)
        for settings, expected in ((dict(pressure=0.0, elapsed=1.0), (21, 0)),
                                   (dict(pressure=0.69, elapsed=2.49), (21, 0)),
                                   (dict(pressure=0.0, elapsed=2.5), (21, 41)),
                                   (dict(pressure=0.69, elapsed=2.5), (21, 41)),
                                   (dict(pressure=0.0, elapsed=9.0), (21, 41)),
                                   (dict(pressure=0.7, elapsed=1.0), (21, 25)),
                                   (dict(pressure=0.7, elapsed=9.0), (21, 25)),
                                   (dict(timer=.25), (0, 0)), (dict(attempt=False), (0, 0))):
            self.assertEqual(tuple(sum(machine.escape(i, **settings) for i in range(100))
                                   for machine in (m, p)), expected, settings)

    def test_clean_pocket_open_lane_is_a_superset_of_retail_draws_and_never_for_humans(self):
        m, p = EscapeMachine(self.retail), EscapeMachine(self.payload)
        before = [m.escape(i, pressure=0.0, elapsed=3.0) for i in range(100)]
        after = [p.escape(i, pressure=0.0, elapsed=3.0) for i in range(100)]
        self.assertTrue(all(a or not b for a, b in zip(after, before)))      # every retail escape is still an escape
        self.assertGreater(sum(after), sum(before))
        for settings in (dict(cpu=False), dict(position=3)):
            self.assertEqual([EscapeMachine(self.retail).escape(i, pressure=0.0, elapsed=3.0, **settings)
                              for i in range(100)],
                             [EscapeMachine(self.payload).escape(i, pressure=0.0, elapsed=3.0, **settings)
                              for i in range(100)])

    def test_human_non_qb_and_non_live_inputs_keep_retail(self):
        for settings in (dict(cpu=False), dict(position=3), dict(phase=2), dict(state=13)):
            m, p = EscapeMachine(self.retail), EscapeMachine(self.payload)
            self.assertEqual([m.escape(i, **settings) for i in range(100)],
                             [p.escape(i, **settings) for i in range(100)])

    def test_roster_parity_bit_selects_native_animation_record_family(self):
        # Native selector, rating helper and table interpolation, no AI branch seam.
        image = XbeImage(self.retail)
        self.assertEqual(hashlib.sha256(image.read(0x2D9290, 0x300)).hexdigest(),
                         "a58049e761aae07c7f4fe2cd5b45f344632a08a895086636fab18d39091c477a")
        records = []
        for rating in (10, 11):
            m = Machine(self.retail)
            player, roster = 0x2008000, 0x2008200
            for at, value in ((player+0x3C, roster), (player+0x18, 0x2008400),
                    (player+0x10, 0x2008500), (player+0x14, 0x2008600),
                    (player+0x38, m.HOME), (0x2008674, 0x2008900),
                    (0x2008900, 0x2008A00), (m.get(m.HOME+8)+12, 0x5103D0),
                    (roster+0x30, 0x2008B00), (0x2008B04, 0x2008C00)):
                m.put(at, value)
            m.f32(0x2008C04, 1)  # loaded roster condition coefficient
            m.uc.mem_write(roster+0x34, b'\1')
            for offset, value in ((0x4F, rating), (0x37, 80), (0x3C, 80)):
                m.uc.mem_write(roster+offset, bytes([value]))
            m.f32(0x2008708, 100)  # same target vector for both parity values
            m.run(0x2D9290, edx=0x2008700, args=(player, 0x2008800))
            records.append(m.uc.reg_read(x86.UC_X86_REG_EAX))
            self.assertIn(0x17B010, m.hits)
            self.assertIn(0x2D92B1, m.hits)
            self.assertIn(0x2D9589, m.hits)
            self.assertNotIn(0x197DE0, m.hits)
        self.assertEqual(records, [0xAD13E8, 0xAD14C8])

    def test_native_timer_and_attempt_gates_survive(self):
        p = EscapeMachine(self.payload)
        for settings in (dict(timer=.25), dict(attempt=False)):
            self.assertFalse(any(p.escape(i, **settings) for i in range(100)))


if __name__ == '__main__':
    unittest.main()
