"""No executable patch may write into a read-only section of default.xbe.

The Xbox kernel maps XBE sections with their header flags: .text (0x16) is read-only, .rdata and
.data (0x7) are writable. A cave that keeps a variable inside .text faults the first time it is
written; the 7-on-7 practice type did exactly that and froze the game when the Scrimmage screen
opened (2026-09-03). This test parses the section table, applies every XBE patch the studio ships to
the retail executable, disassembles the changed code, and checks every absolute memory write."""

from __future__ import annotations

import os
from pathlib import Path
import struct
import sys
import unittest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

try:
    from capstone import CS_ARCH_X86, CS_MODE_32, Cs
    from capstone.x86 import X86_OP_MEM
except Exception:  # noqa: BLE001
    Cs = None

XBE = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION", "/media/noah/Storage/for codex 1.0/extracted")) / "ESPN NFL 2K5 (USA)" / "default.xbe"
BASE = 0x10000
WRITING = {"mov", "movzx", "or", "and", "add", "sub", "xor", "inc", "dec", "not", "neg", "movsb", "movsd", "stosb", "stosd", "push", "pop", "xchg", "adc", "sbb", "shl", "shr", "sal", "sar", "bts", "btr", "btc", "cmpxchg", "setne", "sete", "setg", "setl"}


def sections(xbe: bytes) -> list[tuple[str, int, int, bool]]:
    base = struct.unpack_from("<I", xbe, 0x104)[0]
    count = struct.unpack_from("<I", xbe, 0x11C)[0]
    header = struct.unpack_from("<I", xbe, 0x120)[0] - base
    out = []
    for i in range(count):
        flags, vaddr, vsize, _raw, _rawsize, name_addr = struct.unpack_from("<IIIIII", xbe, header + i * 0x38)
        name = xbe[name_addr - base: name_addr - base + 16].split(b"\0")[0].decode("ascii", "replace")
        out.append((name, vaddr, vaddr + vsize, bool(flags & 1)))
    return out


def writable(table, va: int) -> bool | None:
    """True/False for a section byte; None for the alignment gaps between sections (writable when the
    neighbours on that page are)."""
    for _name, start, end, w in table:
        if start <= va < end:
            return w
    page = va & ~0xFFF
    neighbours = [w for _n, start, end, w in table if start < page + 0x1000 and end > page]
    return all(neighbours) if neighbours else None


@unittest.skipUnless(XBE.is_file(), "retail extraction not present")
class SectionTableTests(unittest.TestCase):
    def test_text_is_read_only_and_the_data_sections_are_writable(self) -> None:
        table = sections(XBE.read_bytes())
        names = {name: w for name, _s, _e, w in table}
        self.assertFalse(names[".text"])
        self.assertTrue(names[".rdata"])
        self.assertTrue(names[".data"])

    def test_the_uniform_flip_words_live_in_writable_memory(self) -> None:
        from mod_editor.core import nfl2k5_uniform_choice as uniform
        table = sections(XBE.read_bytes())
        for va in (uniform.HOME_FLIP_VA, uniform.AWAY_FLIP_VA, uniform.AWAY_VALUE_VA):
            self.assertTrue(writable(table, va), hex(va))
        for va in (uniform.RULE_BLOCK_VA, uniform.HOME_PREV_VA, uniform.RESET_TAIL_VA):
            self.assertFalse(writable(table, va), hex(va))

    def test_the_seven_on_seven_flag_lives_in_writable_memory(self) -> None:
        from mod_editor.core import nfl2k5_seven_on_seven as seven
        table = sections(XBE.read_bytes())
        self.assertTrue(writable(table, seven.FLAG_VA), hex(seven.FLAG_VA))
        # the cave itself is code and constants in .text: nothing may write there
        self.assertFalse(writable(table, seven.CAVE_VA))

    def test_oracle_agrees_on_writable_flags_and_rejects_text_data(self) -> None:
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        image = XbeImage(XBE.read_bytes())
        for section in image.sections:
            self.assertEqual(image.runtime_writable(section.start), writable(sections(image.data), section.start))
        for address, size in ((0xA69970, 1), (0xA69974, 4), (0xA69978, 4), (0xA6997C, 4)):
            self.assertTrue(image.runtime_writable(address, size), hex(address))
        self.assertFalse(image.section(0x1AC260).writable)


def ro_section_executable_by_design(payload) -> bool:
    """b773 sp2/ro1/tr1: named code spills in the allocator directory page make the shared general read-only section
    executable (never writable). Without a spill it stays plain read-only."""
    from mod_editor.core import nfl2k5_xbe_space as space
    return any(a["owner"] in space.DIRECTORY_CODE_OWNERS and a["kind"] == "code"
               for a in space.layout(payload)["allocations"])


# b777-ci2: this decorator had slipped onto ro_section_executable_by_design() when i4 (4ca7caec5) inserted that helper
# above the class, so PatchWriteTests and its three subclasses ran without the retail XBE and errored in setUpClass on
# every hosted CI runner. It belongs on the class.
@unittest.skipUnless(XBE.is_file() and Cs is not None, "retail extraction or capstone not present")
class PatchWriteTests(unittest.TestCase):
    """Every absolute memory write in every patch's changed code targets writable memory."""

    def test_beta69_rules_use_owned_permissions_and_verified_code(self):
        from tests.nfl2k5_allocator_stack import coin_defer, decided_clock, cpu_scrambles
        from mod_editor.core import nfl2k5_rules_patch as rules
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes
        image = XbeImage(self.patched)
        for module in (coin_defer, decided_clock, cpu_scrambles):
            self.assertEqual(module.verify(self.patched)['status'], 'applied')
            places = rules.allocations(self.patched, module)
            for kind, row in places.items():
                section = image.section(row['va'])
                self.assertEqual(section.writable, kind == 'data')
                self.assertEqual(section.executable, kind == 'code' or (kind == 'read_only' and ro_section_executable_by_design(self.patched)))
            start = places['code']['va']
            writes = absolute_writes(self.patched, [(start, start+len(module.assembly.CODE))])
            self.assertTrue(all(w['target'] is None or w['writable'] for w in writes), writes)

    def test_accelerated_clock_code_latch_and_options_have_separate_permissions(self):
        from mod_editor.core import nfl2k5_accelerated_clock as patch
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes
        places, image = patch.allocations(self.patched), XbeImage(self.patched)
        self.assertTrue(patch.verify(self.patched, enabled=True, minimum_seconds=20)['enabled'])
        self.assertFalse(image.runtime_writable(places['code']['va'], patch.CODE_SIZE))
        self.assertTrue(image.runtime_writable(places['data']['va'], patch.DATA_SIZE))
        self.assertFalse(image.runtime_writable(places['read_only']['va'], patch.OPTIONS_SIZE))
        start = places['code']['va']
        writes = absolute_writes(self.patched, [(start, start + len(patch.assembly.CODE))])
        absolute = [w for w in writes if w['target'] is not None]
        self.assertTrue(absolute)
        # its own state word, and the saved setting behind the Game Options row
        self.assertTrue(all(int(w['target'], 0) in (places['data']['va'], patch.SETTING_VA) and w['writable']
                            for w in absolute), absolute)

    def test_deep_zone_code_is_rx_and_runtime_records_are_rw(self):
        from mod_editor.core import nfl2k5_deep_zone as patch
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes
        places, image = patch.allocations(self.patched), XbeImage(self.patched)
        self.assertFalse(image.runtime_writable(places["code"]["va"], patch.CODE_SIZE))
        self.assertTrue(image.runtime_writable(places["data"]["va"], patch.DATA_SIZE))
        self.assertEqual(image.read(places["data"]["va"], patch.DATA_SIZE), bytes(patch.DATA_SIZE))
        for write in absolute_writes(self.patched, [(places["code"]["va"],
                places["code"]["va"]+patch.assembly.LABELS["config"])]):
            if write["target"] is not None:
                self.assertTrue(image.runtime_writable(int(write["target"], 0), write["size"]), write)

    def test_playbook_pair_state_and_tables_have_separate_permissions(self):
        from mod_editor.core import nfl2k5_playbook_pair as pair
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes
        owned = pair.allocations(self.patched)
        image = XbeImage(self.patched)
        self.assertTrue(image.runtime_writable(owned['data']['va'], pair.DATA_SIZE))
        self.assertFalse(image.runtime_writable(owned['read_only']['va'], pair.RO_SIZE))
        start = owned['code']['va']
        writes = absolute_writes(self.patched, [(start, start+len(pair.assembly.CODE))])
        self.assertTrue(writes)
        self.assertTrue(all(w['target'] is None or w['writable'] for w in writes), writes)

    def test_money_downs_owns_no_runtime_storage(self):
        from mod_editor.core import nfl2k5_cpu_money_downs as patch, nfl2k5_xbe_space as space
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes
        row = next(a for a in space.layout(self.patched)["allocations"] if a["owner"] == patch.OWNER)
        self.assertEqual((row["kind"], row["size"]), ("code", patch.CODE_SIZE))
        self.assertFalse(XbeImage(self.patched).runtime_writable(row["va"], row["size"]))
        writes = absolute_writes(self.patched, [(row["va"], row["va"] + patch.assembly.LABELS["level"])])
        self.assertTrue(writes)
        self.assertTrue(all(w["target"] is None for w in writes), writes)

    def test_contracts_editor_uses_only_owned_read_only_tables(self):
        from mod_editor.core import nfl2k5_franchise_edit_player as edit
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        row = edit.allocation(self.patched)
        image = XbeImage(self.patched)
        self.assertEqual((row["kind"], row["size"]), ("read_only", 704))
        self.assertFalse(image.section(row["va"]).writable)
        self.assertEqual(image.section(row["va"]).executable, ro_section_executable_by_design(self.patched))
        self.assertEqual(image.read(row["va"], 704), edit.read_only_bytes())

    def test_coverage_trail_owns_no_runtime_storage(self):
        from mod_editor.core import nfl2k5_coverage_trail as trail, nfl2k5_xbe_space as space
        from mod_editor.core import nfl2k5_coverage_trail_code as code
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes
        row = next(a for a in space.layout(self.patched)["allocations"] if a["owner"] == trail.OWNER)
        image = XbeImage(self.patched)
        self.assertEqual((row["kind"], row["size"]), ("code", trail.CODE_SIZE))
        self.assertFalse(image.runtime_writable(row["va"], row["size"]))
        writes = absolute_writes(self.patched, [(row["va"], row["va"] + code.LABELS["constants"])])
        self.assertTrue(writes)
        self.assertTrue(all(w["target"] is None for w in writes), writes)

    def test_static_scorebar_v3_composes_and_writes_only_existing_native_state(self):
        from mod_editor.core import nfl2k5_scorebug_ingame as scorebug, nfl2k5_scorebar_v3 as v3
        from mod_editor.core.nfl2k5_cave_oracle import absolute_writes
        self.assertEqual(scorebug.xbe_status(self.patched), 'applied')
        self.assertEqual(scorebug.apply_xbe(self.patched)[0], self.patched)
        allowed={0xa95a00,0xa95a70,0xa95ae0,0xa95b50,0xa95bc0,0xa95c30,0xba2f10}
        for write in absolute_writes(self.patched,[(v3.VISIBILITY_VA,v3.VISIBILITY_VA+len(v3.VISIBILITY_CODE))]):
            if write['target'] is not None:
                self.assertIn(int(write['target'],0),allowed)
                self.assertTrue(write['writable'],write)
        # The colour destination is an indirect native material +18 field.
        # The v3 native suite records every actual write and proves its bound.
        self.assertIn(bytes.fromhex('89443918'),v3.VISIBILITY_CODE)

    @classmethod
    def setUpClass(cls) -> None:
        from mod_editor.core import nfl2k5_throw_tuning as tt
        cls.retail = XBE.read_bytes()
        from mod_editor.core import nfl2k5_penalties as penalties, nfl2k5_throw_arc as flight
        # Standalone toggle composes before the bundled profile; flight preserves 80 yd.
        seed, _ = penalties.apply_chop_block(cls.retail)
        seed, _ = tt.plan_patch(seed, tt.curves_for(tt.TuningSettings(80)))
        seed, _ = flight.apply(seed)
        cls.table = sections(cls.retail)
        flags = {name: True for name in ("catch_slider", "accel_ramp", "draft_ai", "edge_rename", "returner_fix", "progression",
                                          "scheme_labels", "kick_rules", "widescreen", "overtime", "team_column")}
        cls.patched, cls.receipt = tt._apply_all(seed, None, **flags, arc_table=False, kick_power=False, penalties="nfl", uniform_choice="choice", kick_laces=True, punter_holder=True, franchise_practice=True, prospect_names="modern", player_star=True, dynamic_kickoff=True, practice_squad=True)
        # Pools and Tier 2 run after the shared XBE pass in mod_build.
        from mod_editor.core import nfl2k5_position_pools as pools
        from mod_editor.core import nfl2k5_depth_chart_rows as rows
        cls.patched, cls.pools_receipt = pools.apply(
            cls.patched, roster_has_olb=bool(getattr(cls, "reverse_owners", False)))
        cls.patched, cls.rows_receipt = rows.apply(cls.patched)
        if rows.status(cls.patched) != "applied":
            raise AssertionError("SPECIAL rows and summary spacing did not compose")
        from mod_editor.core import nfl2k5_depth_locks as locks
        cls.patched, _ = locks.apply(cls.patched)
        from mod_editor.core import nfl2k5_practice_reserves as practice_reserves
        cls.patched, _ = practice_reserves.apply(cls.patched)
        from mod_editor.core import nfl2k5_season_cap as season_cap
        cls.patched, _ = season_cap.apply(cls.patched)
        if season_cap.status(cls.patched) != "applied":
            raise AssertionError("season-cap owner missing from the composed XBE")
        from tests.nfl2k5_allocator_stack import compose
        cls.before_allocator = cls.patched
        # Camera's code and immutable Broadcast record are in the full union. No
        # allocation may be sealed by the earlier protected dispatcher pass.
        cls.patched, cls.music_receipt = compose(cls.patched, read_option_diagnostic=True, reverse=getattr(cls, "reverse_owners", False), scaleout=getattr(cls, "scaleout", False))
        from mod_editor.core import nfl2k5_seven_on_seven as seven
        if seven.status(cls.patched) != "applied" or seven.apply(cls.patched)[0] != cls.patched:
            raise AssertionError("7-on-7 v2 missing from the complete owner union")
        if getattr(cls, "reverse_owners", False):
            cls.patched, cls.pools_receipt = pools.apply(cls.patched, roster_has_olb=False)
        if pools.filter_list_status(cls.patched) != "applied":
            raise AssertionError("empty OLB selectors survived complete composition")
        from mod_editor.core import nfl2k5_espn25_rosters as espn25
        if espn25.xbe_status(cls.patched) != "applied" or espn25.apply_xbe(cls.patched)[0] != cls.patched:
            raise AssertionError("Historic team reload repair missing from the complete owner union")
        from mod_editor.core import nfl2k5_deep_zone as deep_zone
        if deep_zone.status(cls.patched) != "applied" or deep_zone.apply(cls.patched)[0] != cls.patched:
            raise AssertionError("Deep-zone owner failed gate composition/replay")
        from mod_editor.core import nfl2k5_cpu_money_downs as money_downs
        if money_downs.status(cls.patched) != "applied" or money_downs.apply(cls.patched)[0] != cls.patched:
            raise AssertionError("CPU money downs missing from the complete owner union")
        from mod_editor.core import nfl2k5_franchise_edit_player as edit_player
        if edit_player.status(cls.patched) != "applied" or edit_player.apply(cls.patched)[0] != cls.patched:
            raise AssertionError("Contracts Edit Player did not compose/replay")
        from mod_editor.core import nfl2k5_coverage_trail as coverage_trail
        if coverage_trail.status(cls.patched) != "applied" or coverage_trail.apply(cls.patched)[0] != cls.patched:
            raise AssertionError("Coverage trail missing from the complete owner union")
        from mod_editor.core import nfl2k5_playbook_pair as playbook_pair
        if playbook_pair.status(cls.patched) != "applied" or playbook_pair.apply(cls.patched)[0] != cls.patched:
            raise AssertionError("Playbook pair missing from the complete owner union")
        from mod_editor.core import nfl2k5_weekly_prep as weekly_prep
        if weekly_prep.status(cls.patched) != "applied" or weekly_prep.apply(cls.patched)[0] != cls.patched:
            raise AssertionError("Weekly prep missing from the complete owner union")
        from mod_editor.core import nfl2k5_franchise_autosave as autosave
        if autosave.status(cls.patched) != "applied" or autosave.apply(cls.patched)[0] != cls.patched:
            raise AssertionError("Franchise Auto Save missing from the complete owner union")
        from mod_editor.core import nfl2k5_camera as camera
        if camera.status(cls.patched) != "applied" or camera.apply(cls.patched)[0] != cls.patched:
            raise AssertionError("Paired Standard/Far framing and pass limits missing from complete owner union")
        for descriptors, values in ((camera.STANDARD_DESCRIPTORS, camera.STANDARD_VALUES),
                                   (camera.FAR_DESCRIPTORS, camera.PRESETS['far_look'])):
            for state, va in descriptors.items():
                actual = camera.decode_descriptor(camera._read(cls.patched, va, 80))
                if (actual['target'], actual['fov'], actual['offset']) != values[state]:
                    raise AssertionError("camera recipient differs in the complete owner union")
        for state, actual in camera.read_broadcast(cls.patched).items():
            expected = (*camera.BROADCAST_VALUES[:1], camera._f32(camera.BROADCAST_LENSES[camera.broadcast_slot(state)]), camera.BROADCAST_VALUES[2])
            if (actual['target'], actual['fov'], actual['offset']) != expected:
                raise AssertionError("Broadcast recipient differs in the complete owner union")
        from mod_editor.core import nfl2k5_animation_xbe as animation_xbe
        if animation_xbe.status(cls.patched) != "applied":
            raise AssertionError("Embedded animation owner missing from the composed XBE")
        from mod_editor.core import nfl2k5_guardian_overlay as guardian
        if guardian.status(cls.patched) != "applied":
            raise AssertionError("Guardian overlay missing from the composed XBE")
        from mod_editor.core import nfl2k5_momentum as momentum
        settings = momentum.read_settings(cls.patched)
        if not settings.get("momentum_collisions") or settings.get("momentum_collision_level") != 100:
            raise AssertionError("collision momentum missing from the composed XBE")
        from mod_editor.core import nfl2k5_defensive_try as defensive_try
        if defensive_try.status(cls.patched) != "applied":
            raise AssertionError("defensive conversion stat extension missing from the composed XBE")
        defensive_try._stats_sites(cls.patched)  # both named RX/RO reservations
        from mod_editor.core import nfl2k5_franchise_2026 as franchise_2026
        if franchise_2026.status(cls.patched) != "applied":
            raise AssertionError("franchise rule proof kernel missing from composed XBE")
        # The owner is dormant: composition is not native franchise enforcement.
        if franchise_2026.RUNTIME_READY:
            raise AssertionError("update the franchise shipping-gate evidence before enabling")
        from mod_editor.core import nfl2k5_roster_storage as roster_storage
        if roster_storage.status(cls.patched) != "applied":
            raise AssertionError("stadium-list owner missing from the composed XBE")
        from mod_editor.core import nfl2k5_music_playlist as playlist
        if playlist.status(cls.patched) != "applied":
            raise AssertionError("playlist owner missing from the composed XBE")
        from mod_editor.core import nfl2k5_practice_squad_screen as practice_screen
        if practice_screen.status(cls.patched) != "applied":
            raise AssertionError("Practice Squad screen missing from the composed XBE")
        from mod_editor.core import nfl2k5_abilities_runtime as abilities
        if abilities.status(cls.patched) != "applied":
            raise AssertionError("abilities owner missing from the composed XBE")
        if abilities.read_settings(cls.patched)["model_version"] != 2:
            raise AssertionError("abilities v2 effects missing from the composed XBE")
        from mod_editor.core import nfl2k5_qb_spy_runtime as qb_spy
        if qb_spy.status(cls.patched) != "applied":
            raise AssertionError("Zone/man/rush QB spy owner missing from the composed XBE")
        # The wider CB tiers remain deferred. Verify the shipped cap, Spy's
        # exclusive callback detours and separate Coverage/catch dependencies
        # on the real complete union in every inherited installation order.
        from mod_editor.core import nfl2k5_zone_facing as zone_facing
        cls.zone_evidence = zone_facing.assess(cls.patched)
        if cls.zone_evidence["states"]["initial_drop"] != "applied":
            raise AssertionError("Initial zone-drop owner missing from tier evidence")
        from mod_editor.core import nfl2k5_my_career_mode as my_career, nfl2k5_crib_reclaim as crib_reclaim
        if my_career.status(cls.patched) != "applied" or crib_reclaim.status(cls.patched) != "applied":
            raise AssertionError("MyCareer or Crib movie cut missing from the composed XBE")
        m3_state = [a for a in my_career.space.layout(cls.patched)["allocations"] if a["owner"] == my_career.EXTRA_OWNER]
        if len(m3_state) != 1 or (m3_state[0]["kind"], m3_state[0]["va"], m3_state[0]["size"]) != ("data", my_career.EXTRA_VA, 4096):
            raise AssertionError("MyCareer M3 state missing from the complete owner union")
        from mod_editor.core import nfl2k5_calendar_engine as calendar
        if calendar.status(cls.patched) != "applied":
            raise AssertionError("calendar owner missing from the composed XBE")
        from mod_editor.core import nfl2k5_widescreen as wide
        if wide.status(cls.patched) != "applied" or wide.apply(cls.patched)[0] != cls.patched:
            raise AssertionError("widescreen v3 sites/context did not compose and replay")
        from mod_editor.core import nfl2k5_read_option_runtime as read_option
        if read_option.status(cls.patched) != "applied":
            raise AssertionError("read option owner missing from the composed XBE")
        if read_option.read_settings(cls.patched)["model_version"] != 5:
            raise AssertionError("read option engagement diagnostic missing from the composed XBE")
        from mod_editor.core import nfl2k5_senior_bowl as senior_bowl
        if senior_bowl.status(cls.patched) != "applied":
            raise AssertionError("Senior Bowl dormant components missing from the composed XBE")
        from mod_editor.core import nfl2k5_screen_hooks as screen_hooks
        if screen_hooks.status(cls.patched) != "applied":
            raise AssertionError("screen hooks owner missing from the composed XBE")
        from mod_editor.core import nfl2k5_modern_naming as modern_naming
        cls.patched, _ = modern_naming.apply(cls.patched)
        if modern_naming.status(cls.patched) != "applied":
            raise AssertionError("Modern mode text missing from the composed XBE")
        from mod_editor.core import nfl2k5_roster_arena_growth as arena_growth
        if arena_growth.status(cls.patched) != "applied":
            raise AssertionError("arena growth missing from the composed XBE")
        from mod_editor.core import nfl2k5_modern_naming as modern_naming
        from mod_editor.core import nfl2k5_screen_hooks as screen
        cls.table = sections(cls.patched)
        cls.md = Cs(CS_ARCH_X86, CS_MODE_32)
        cls.md.detail = True

    def test_olb_filter_tables_are_pinned_data_edits_in_existing_owner(self):
        from mod_editor.core import nfl2k5_position_pools as pools, nfl2k5_probowl_order as probowl
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        image = XbeImage(self.patched)
        sites = pools.filter_list_sites(probowl_ordered=probowl.status(self.patched) == "applied")
        edits = [e for e in self.pools_receipt["edits"] if e["group"] == "filter_lists"]
        self.assertEqual(len(edits), 16)
        for site, edit in zip(sites, edits):
            self.assertEqual(image.section(site.va).name, ".rdata")
            self.assertEqual(image.section(site.va).flags, XbeImage(self.retail).section(site.va).flags)
            self.assertEqual(image.read(site.va, site.size), site.after)
            self.assertEqual(edit["after"], site.after.hex())
            self.assertEqual(site.after[-8:], bytes(8))
        self.assertEqual(pools.apply(self.patched, roster_has_olb=False)[0], self.patched)

    def _changed_ranges(self) -> list[tuple[int, int]]:
        text = next(s for s in self.table if s[0] == ".text")
        ranges: list[tuple[int, int]] = []
        start = None
        for off in range(text[1] - BASE, text[2] - BASE):
            if self.retail[off] != self.patched[off]:
                if start is None:
                    start = off
            elif start is not None:
                ranges.append((start, off))
                start = None
        if start is not None:
            ranges.append((start, text[2] - BASE))
        # merge neighbours closer than 64 bytes so an instruction straddling an unchanged byte is kept whole
        merged: list[list[int]] = []
        for a, b in ranges:
            if merged and a - merged[-1][1] < 64:
                merged[-1][1] = b
            else:
                merged.append([a, b])
        # b778 int2: nfl2k5_progression rewrites its form routine together
        # with two jump tables starting at 0x2BE419. The tables are data, so
        # stop the code scan there; disassembling table bytes finds phantom
        # writes. A range entirely inside the tables is data and is skipped.
        tables = 0x2BE419
        ranges: list[tuple[int, int]] = []
        for a, b in merged:
            if a + BASE >= tables:
                continue
            if b + BASE > tables:
                b = tables - BASE
            ranges.append((a, b))
        return [(a - 16, b + 16) for a, b in ranges]

    def test_stadium_ids_are_owned_immutable_data(self) -> None:
        from mod_editor.core import nfl2k5_roster_storage as storage
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        image = XbeImage(self.patched)
        allocation = storage.site(self.patched)
        self.assertEqual(image.read(allocation["va"], 82), storage.STADIUM_IDS)
        self.assertFalse(image.runtime_writable(allocation["va"], 82))
        self.assertNotEqual(image.section(allocation["va"]).name, ".text")
        self.assertTrue(image.section(allocation["va"]).flags & 2)

    def test_every_absolute_write_in_changed_code_targets_writable_memory(self) -> None:
        offenders = []
        checked = 0
        for a, b in self._changed_ranges():
            for insn in self.md.disasm(self.patched[a:b], a + BASE):
                if insn.mnemonic not in WRITING or not insn.operands:
                    continue
                dest = insn.operands[0]
                if dest.type != X86_OP_MEM or dest.mem.base != 0 or dest.mem.index != 0:
                    continue
                target = dest.mem.disp & 0xFFFFFFFF
                if not (BASE <= target < 0x1000000):
                    continue
                checked += 1
                if not writable(self.table, target):
                    offenders.append(f"{insn.address:#x}: {insn.mnemonic} {insn.op_str}")
        self.assertGreater(checked, 0, "no absolute writes found; the scan is broken")
        self.assertEqual(offenders, [], "writes into read-only sections:\n" + "\n".join(offenders))

    def test_oracle_checks_full_width_of_existing_absolute_writes(self) -> None:
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        image = XbeImage(self.patched)
        checked = 0
        for start, end in self._changed_ranges():
            for insn in self.md.disasm(self.patched[start:end], start + BASE):
                if insn.mnemonic not in WRITING or not insn.operands:
                    continue
                dest = insn.operands[0]
                if dest.type != X86_OP_MEM or dest.mem.base or dest.mem.index:
                    continue
                target = dest.mem.disp & 0xFFFFFFFF
                if BASE <= target < 0x1000000:
                    checked += 1
                    self.assertTrue(image.runtime_writable(target, max(dest.size, 1)),
                                    f"{insn.address:#x}: {insn.mnemonic} {insn.op_str}")
        self.assertGreater(checked, 0)

    def test_playoff_presentation_storage_and_complete_callback_spans(self) -> None:
        from mod_editor.core import nfl2k5_playoff_picture as picture, nfl2k5_season_length as season
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes
        self.assertEqual(season.group_status(self.patched, "playoffs_14"), "applied")
        dependency = self.patched
        patched, _ = picture.apply(dependency)
        image = XbeImage(patched)
        self.assertTrue(image.runtime_writable(picture.WIDGET_REGION, len(picture.widget_bytes())))
        self.assertTrue(image.runtime_writable(picture.HEADINGS_VA, len(picture.heading_bytes())))
        self.assertTrue(image.runtime_writable(picture.STATE_VA, 13 * picture.STATE_SIZE))
        for start, size in ((picture.TREE_UPDATE_VA, picture.TREE_UPDATE_SIZE),
                            (picture.TREE_SCORES_VA, picture.TREE_SCORES_SIZE)):
            self.assertFalse(image.runtime_writable(start, size))
            for write in absolute_writes(patched, [(start, start + size)]):
                if write["target"] is not None:
                    self.assertTrue(write["writable"], write)
        # Indexed writes are exercised with memory hooks and protected .text in
        # tests.nfl2k5_playoff_picture_test.InstructionTests.
    def test_special_table_is_preloaded_read_only_data_outside_text(self) -> None:
        from mod_editor.core import nfl2k5_depth_chart_rows as rows
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        image = XbeImage(self.patched)
        section = image.section(rows.TABLE_VA, rows.TABLE_SIZE)
        self.assertIsNotNone(section)
        self.assertNotEqual(section.name, ".text")
        self.assertFalse(section.writable)
        self.assertFalse(section.executable)
        self.assertTrue(section.flags & 2)
        self.assertFalse(image.runtime_writable(rows.TABLE_VA, rows.TABLE_SIZE))

    def test_grown_code_owner_writes_only_to_the_named_writable_data_allocation(self) -> None:
        from mod_editor.core import nfl2k5_xbe_space as space, nfl2k5_dynamic_kickoff_relocated as relocated
        from mod_editor.core import nfl2k5_scorebug_runtime as runtime
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes
        image = XbeImage(self.patched)
        self.assertEqual(space.status(self.patched), "applied")
        for module, getter in ((relocated, relocated._sites), (runtime, runtime.sites)):
            self.assertEqual(module.status(self.patched), "applied")
            code, data = getter(self.patched)
            writes = absolute_writes(self.patched, [(code["va"], code["va"] + code["size"])])
            checked = 0
            for write in writes:
                if write["target"] is not None:
                    self.assertTrue(write["writable"], write)
                    target = int(write["target"], 0)
                    if space.CODE_VA <= target < space.DATA_VA + space.PAGE:
                        checked += 1
                        self.assertTrue(data["va"] <= target < data["va"] + data["size"], write)
            self.assertGreater(checked, 0)
            if code["va"] >= space.POOL_VA:
                # b780 pres2 (Q51, 9b9d86f38): the 6,336-byte sprite scorebug code no longer fits the v3 RX run and
                # spills whole to the v4 pool, which is ONE preloaded writable + executable section by design (flags
                # 0x07, like retail .data; see test_beta61_allocator_integration). Code there is runtime-writable, so pin
                # that it is exactly that pool section; every code row in the v3 runs keeps the strict rule below.
                section = image.section(code["va"], code["size"])
                self.assertEqual((section.start, section.flags), (space.POOL_VA, space.POOL_FLAGS))
            else:
                self.assertFalse(image.runtime_writable(code["va"], code["size"]))
            self.assertTrue(image.runtime_writable(data["va"], data["size"]))

    def test_kickoff_fixes_retain_the_existing_code_and_state_budget(self) -> None:
        from mod_editor.core import nfl2k5_dynamic_kickoff as kickoff
        from mod_editor.core import nfl2k5_dynamic_kickoff_relocated as relocated
        code, data = relocated._sites(self.patched)
        self.assertEqual((code["size"], data["size"]), (1939, 10))
        self.assertEqual(len(kickoff.HOOKS), 20)
        self.assertTrue({"eligibility", "root_motion", "block_target", "diagram", "separation",
                         "ready", "head_pose", "block_tick", "commentary"}
                        <= kickoff.HOOKS.keys())
        self.assertEqual(relocated.status(self.patched), "applied")

    def test_defensive_try_grown_storage_and_writes(self) -> None:
        from mod_editor.core import nfl2k5_defensive_try as defensive_try
        from mod_editor.core import nfl2k5_xbe_space as space
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes
        self.assertEqual(defensive_try.status(self.patched), "applied")
        code, data = defensive_try._sites(self.patched)
        image = XbeImage(self.patched)
        self.assertFalse(image.runtime_writable(code["va"],code["size"]))
        self.assertTrue(image.runtime_writable(data["va"],data["size"]))
        checked=0
        for write in absolute_writes(self.patched,[(code["va"],code["va"]+1300)]):
            if write["target"] is not None:
                checked+=1
                self.assertTrue(write["writable"],write)
                target=int(write["target"],0)
                if space.CODE_VA<=target<space.DATA_VA+space.PAGE:
                    self.assertTrue(data["va"]<=target<data["va"]+data["size"],write)
        self.assertGreater(checked,0)


    def test_zone_drop_has_no_absolute_runtime_storage_and_only_stack_writes(self) -> None:
        from capstone import CS_AC_WRITE
        from capstone.x86 import X86_REG_ESP
        from mod_editor.core import nfl2k5_zone_drop as zone_drop
        from mod_editor.core import nfl2k5_dynamic_kickoff_relocated as relocated
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes
        self.assertEqual(zone_drop.status(self.patched), "applied")
        self.assertEqual(relocated.status(self.patched), "applied")
        image = XbeImage(self.patched)
        code = zone_drop.site(self.patched)
        self.assertFalse(image.runtime_writable(code["va"], code["size"]))
        writes = absolute_writes(self.patched, [(code["va"], code["va"] + zone_drop.BODY_SIZE)])
        self.assertTrue(all(w["target"] is None for w in writes), writes)
        insns = list(self.md.disasm(image.read(code["va"], zone_drop.BODY_SIZE), code["va"]))
        self.assertEqual(sum(i.size for i in insns), zone_drop.BODY_SIZE)
        for insn in insns:
            for operand in insn.operands:
                if operand.type == X86_OP_MEM and operand.access & CS_AC_WRITE:
                    self.assertEqual(operand.mem.base, X86_REG_ESP, str(insn))

    def test_special_spacing_is_an_existing_data_descriptor_not_code_storage(self) -> None:
        from mod_editor.core import nfl2k5_depth_chart_rows as rows
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        image = XbeImage(self.patched)
        self.assertEqual(image.section(rows.SUMMARY_STYLE_VA, 48).name, ".data")
        self.assertTrue(image.runtime_writable(rows.SUMMARY_STYLE_VA, 48))
        self.assertEqual(rows._read(self.patched, rows.SUMMARY_STYLE_VA, 48), rows.SUMMARY_STYLE_BYTES)
        self.assertTrue(any(e["label"] == "summary_row_spacing" and e["size"] == 48
                            for e in self.rows_receipt["edits"]))
        self.assertEqual(image.section(rows.SUMMARY_LABEL_WIDTH_VA, 4).name, ".rdata")

    def test_momentum_complete_code_writes_only_named_data_or_caller_state(self) -> None:
        from mod_editor.core import nfl2k5_momentum as momentum
        from mod_editor.core import nfl2k5_momentum_code as code
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes
        image = XbeImage(self.patched)
        owner, data = momentum._sites(self.patched)
        self.assertEqual(momentum.status(self.patched), "applied")
        self.assertFalse(image.runtime_writable(owner["va"], owner["size"]))
        self.assertTrue(image.runtime_writable(data["va"], data["size"]))
        self.assertEqual(image.read(data["va"], data["size"]), bytes(data["size"]))
        writes = absolute_writes(self.patched, [(owner["va"], owner["va"] + code.LABELS["config"])])
        checked = 0
        for write in writes:
            if write["target"] is not None:
                checked += 1
                self.assertTrue(write["writable"], write)
                self.assertTrue(data["va"] <= int(write["target"], 0) < data["va"] + data["size"], write)
        self.assertGreater(checked, 0)
        # Indexed state/stack writes are checked by bounded instruction tests
        # with protected executable pages in test_nfl2k5_momentum.py.

    def test_playlist_full_code_writes_only_writable_state(self):
        from mod_editor.core import nfl2k5_music_playlist as playlist
        from mod_editor.core import nfl2k5_music_playlist_code as assembly
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes
        code, data, ro = playlist.sites(self.patched)
        image = XbeImage(self.patched)
        self.assertTrue(image.runtime_writable(data["va"], data["size"]))
        self.assertFalse(image.runtime_writable(ro["va"], ro["size"]))
        self.assertFalse(image.runtime_writable(code["va"], code["size"]))
        writes = absolute_writes(self.patched, [(code["va"], code["va"] + len(assembly.CODE))])
        checked = 0
        for write in writes:
            if write["target"] is not None:
                checked += 1
                self.assertTrue(write["writable"], write)
                target = int(write["target"], 0)
                if target >= 0x14BA000:
                    self.assertTrue(data["va"] <= target < data["va"] + data["size"], write)
        self.assertGreater(checked, 0)

    def test_abilities_code_and_tables_are_read_only_and_writes_are_indirect(self):
        from mod_editor.core import nfl2k5_abilities_runtime as abilities
        from mod_editor.core import nfl2k5_abilities_runtime_code as code
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes
        image = XbeImage(self.patched)
        owner = abilities.allocation(self.patched)
        self.assertNotEqual(image.section(owner["va"]).name, ".text")
        self.assertFalse(image.runtime_writable(owner["va"], owner["size"]))
        self.assertTrue(image.section(owner["va"]).executable)
        writes = absolute_writes(self.patched, [(owner["va"], owner["va"] + code.LABELS["instructions_end"])])
        self.assertTrue(writes)
        self.assertTrue(all(write["target"] is None for write in writes), writes)
        # Actual indirect destinations are bounded in the instruction suite.

    def test_read_option_immutable_code_table_and_indirect_runtime_writes(self) -> None:
        from mod_editor.core import nfl2k5_read_option_runtime as read_option
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes
        image = XbeImage(self.patched)
        places = read_option.allocations(self.patched)
        self.assertEqual(set(places), {'code', 'data', 'read_only'})
        for kind, row in places.items():
            self.assertEqual(image.runtime_writable(row['va'], row['size']), kind == 'data')
            self.assertNotEqual(image.section(row['va']).name, '.text')
        code = places['code']
        self.assertTrue(image.section(code['va']).executable)
        writes = absolute_writes(self.patched, [(code['va'], code['va']+read_option.assembly.DIAGNOSTIC_LABELS['config'])])
        self.assertTrue(writes)
        data = places['data']
        for row in writes:
            if row['target'] is not None:
                target = int(row['target'], 0)
                self.assertTrue(row['writable'], row)
                # Displaced retail snap store plus exclusively owned new state.
                self.assertTrue(data['va'] <= target < data['va']+data['size']
                                or target == 0xE602C8, row)

    def test_senior_bowl_dormant_components_write_only_owned_or_caller_buffers(self):
        from mod_editor.core import nfl2k5_senior_bowl as bowl, nfl2k5_senior_bowl_code as code
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes
        image = XbeImage(self.patched)
        places = bowl.allocations(self.patched)
        rx, rw = places["code"], places["data"]
        self.assertFalse(image.runtime_writable(rx["va"], rx["size"]))
        self.assertTrue(image.runtime_writable(rw["va"], rw["size"]))
        self.assertEqual(image.read(rw["va"], rw["size"]), bytes(rw["size"]))
        writes = absolute_writes(self.patched, [(rx["va"], rx["va"] + code.LABELS["code_end"])])
        absolute = [w for w in writes if w["target"] is not None]
        self.assertTrue(absolute)
        for write in absolute:
            self.assertTrue(write["writable"], write)
            address = int(write["target"], 0)
            self.assertTrue(rw["va"] <= address < rw["va"]+rw["size"], write)
        self.assertFalse(bowl.NATIVE_EVENT_AVAILABLE)
    def test_guardian_code_is_owned_rx_and_all_runtime_writes_are_indirect(self):
        from mod_editor.core import nfl2k5_guardian_overlay as guardian
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes
        image = XbeImage(self.patched)
        owner = guardian.allocation(self.patched)
        self.assertNotEqual(image.section(owner["va"]).name, ".text")
        self.assertFalse(image.runtime_writable(owner["va"], owner["size"]))
        self.assertTrue(image.section(owner["va"]).executable)
        writes = absolute_writes(self.patched, [(owner["va"], owner["va"] + guardian.assembly.LABELS["instructions_end"])])
        self.assertTrue(writes)
        self.assertTrue(all(write["target"] is None for write in writes), writes)

    def test_qb_spy_complete_code_and_immutable_lookup_permissions(self) -> None:
        from mod_editor.core import nfl2k5_qb_spy_runtime as spy
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes
        image = XbeImage(self.patched)
        places = spy.allocations(self.patched)
        code, data, ro = (places[k] for k in ("code", "data", "read_only"))
        self.assertFalse(image.runtime_writable(code["va"], code["size"]))
        self.assertFalse(image.runtime_writable(ro["va"], ro["size"]))
        self.assertTrue(image.runtime_writable(data["va"], data["size"]))
        self.assertEqual(image.read(data["va"], data["size"]), bytes(768))
        self.assertEqual(spy.validate_intent_table(image.read(ro["va"], ro["size"])), 0)
        # Initializers retain their native dispatch-table destinations. Only
        # the immediate callback address changes, into this owner's RX span.
        for name, (va, old) in spy.INITIALIZERS.items():
            installed = image.read(va, len(old))
            self.assertEqual(installed[:6], old[:6])
            target = int.from_bytes(installed[6:], 'little')
            self.assertEqual(target, code['va']+spy.assembly.LABELS[name])
        writes = absolute_writes(self.patched, [(code["va"], code["va"] + spy.assembly.LABELS["config"])])
        absolute = [w for w in writes if w["target"] is not None]
        self.assertTrue(absolute)
        for write in absolute:
            self.assertTrue(write["writable"], write)
            address = int(write["target"], 0)
            self.assertTrue(data["va"] <= address < data["va"]+data["size"] or address == 0xE602B8, write)

    def test_screen_hooks_have_no_persistent_state_or_absolute_writes(self) -> None:
        from mod_editor.core import nfl2k5_screen_hooks as screen
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes
        image = XbeImage(self.patched)
        code = screen.allocation(self.patched)
        self.assertFalse(image.runtime_writable(code["va"], code["size"]))
        self.assertTrue(image.section(code["va"]).executable)
        self.assertNotEqual(image.section(code["va"]).name, ".text")
        self.assertEqual(screen.REQUESTS, ((screen.OWNER, "code", 640, 16),))
        writes = absolute_writes(self.patched, [(code["va"], code["va"]+len(screen.assembly.CODE))])
        self.assertTrue(writes)
        self.assertTrue(all(row["target"] is None for row in writes), writes)
        # Bounded Unicorn proves destinations: the native QB task+0x60 and
        # temporary stack saves. No persistent classifier state exists.

    def test_franchise_autosave_uses_owned_rw_and_native_save_context_only(self):
        from mod_editor.core import nfl2k5_franchise_autosave as autosave
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes
        owned = autosave.allocations(self.patched)
        image = XbeImage(self.patched)
        self.assertFalse(image.section(owned['code']['va']).writable)
        self.assertTrue(image.section(owned['code']['va']).executable)
        self.assertTrue(image.section(owned['data']['va']).writable)
        self.assertFalse(image.section(owned['data']['va']).executable)
        self.assertFalse(image.section(owned['read_only']['va']).writable)
        writes = absolute_writes(self.patched, [(owned['code']['va'], owned['code']['va']+len(autosave.assembly.CODE))])
        self.assertTrue(writes)
        for write in writes:
            if write['target'] is None:
                continue  # Bounded native tests cover serializer destination and stack.
            va = int(write['target'], 0)
            self.assertTrue(write['writable'], write)
            self.assertTrue(owned['data']['va'] <= va < owned['data']['va']+autosave.DATA_SIZE
                            or va in (0xE5FFE4, 0xBDBDA4), write)

@unittest.skipUnless(XBE.is_file() and Cs is not None, "retail extraction or capstone not present")
class ScorebugReferenceWrites(unittest.TestCase):
    def test_complete_scorebug_instructions_and_data_destinations(self):
        from mod_editor.core import nfl2k5_scorebug_ingame as scorebug
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage, absolute_writes
        retail=XBE.read_bytes()
        patched,_=scorebug.apply_xbe(retail)
        image=XbeImage(patched)
        for va,old,new,label in scorebug.xbe_specs():
            if va < 0x11000:
                continue  # existing reserved header constants, never runtime writes
            section=image.section(va,len(new))
            if section.name != ".text":
                if va in (0xe6c484,0xe6c4a8,0xe6c4c4):
                    # Immutable scorebug-only format strings, not runtime
                    # state. Native formatting writes the caller's buffer.
                    # Retail marks .string_ executable (0x26), but read-only.
                    # This is an in-place literal edit with identical section
                    # permissions, not newly allocated executable data.
                    self.assertEqual((section.name,section.flags),(".string_",0x26))
                    self.assertEqual(section,XbeImage(retail).section(va,len(old)))
                    self.assertFalse(image.runtime_writable(va,len(new)))
                    # Beta 76 N6 abbreviates the field-goal label so the
                    # native FONT4 text fits its info row (b325ef3f). Pin the
                    # exact 32-byte replacement, including its zero padding.
                    expected = ("%d yd FG\0".encode("utf-16le") + bytes(14)
                                if va == 0xe6c4c4 else old.replace(b'\x0a\x00', b'\x20\x00'))
                    self.assertEqual(new, expected)
                    self.assertEqual(len(old),len(new))
                else:
                    self.assertTrue(image.runtime_writable(va,len(new)),label)
            else:
                for write in absolute_writes(patched,[(va,va+len(new))]):
                    if write["target"] is not None:
                        self.assertTrue(write["writable"],write)
        self.assertEqual(scorebug.apply_xbe(patched)[0],patched)


class ReverseOwnerOrderTests(PatchWriteTests):
    """Run every gate against the same complete union installed in reverse."""
    reverse_owners = True

    def test_both_installation_orders_are_byte_identical(self):
        from tests.nfl2k5_allocator_stack import compose
        from mod_editor.core import nfl2k5_modern_naming as modern_naming
        from mod_editor.core import nfl2k5_position_pools as pools
        forward = pools.apply(self.before_allocator, roster_has_olb=False)[0]
        self.assertEqual(modern_naming.apply(compose(forward, read_option_diagnostic=True, scaleout=getattr(self, "scaleout", False))[0])[0], self.patched)


class ScaleoutOwnerTests(PatchWriteTests):
    """All existing owner gates against the v3 page map."""
    scaleout = True


class ScaleoutReverseOwnerTests(ReverseOwnerOrderTests):
    scaleout = True


if __name__ == "__main__":
    unittest.main()
