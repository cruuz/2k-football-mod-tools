"""The shipped Studio owner retains known bytes through installs, edits, dependency changes and rollback."""
import struct
import unittest
from unittest import mock

from mod_editor.core import nfl2k5_edge_rename as edge, nfl2k5_k128 as memory
from mod_editor.core import nfl2k5_lineup_roles as lineup, nfl2k5_modern_positions as positions
from mod_editor.core import nfl2k5_position_pools as pools, nfl2k5_senior_bowl as senior
from mod_editor.core import nfl2k5_sim_qb_injuries as qb, nfl2k5_sim_qb_injuries_code as code
from mod_editor.core import nfl2k5_sim_realism as simulator, nfl2k5_xbe_space as space
from mod_editor.core import nfl2k5_sim_scoring as sim_scoring
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_supersim_draft_fixture import retail_bytes


class SettingTests(unittest.TestCase):
    def test_rate_round_trip_and_lower_upper_neighbors(self):
        for percent, units in [(0,0),('.001',1),('.309',309),(.310,310),(.311,311),(99.999,99999),(100,100000)]:
            with self.subTest(percent=percent):
                setting = qb._setting('custom', percent)
                self.assertEqual(setting.rate, units)
                self.assertEqual(qb._Setting.from_marker(setting.marker()), setting)
        self.assertNotEqual(qb._setting('realistic', None).marker(), qb._setting('custom', .31).marker())
        self.assertIsNone(qb._setting('retail', None))

    def test_invalid_percent_and_marker(self):
        for bad in (-1, '0.0001', '100.001', 'nan', 'inf', None, True):
            with self.subTest(rate=bad), self.assertRaises(qb.SimQbInjuriesError):
                qb._setting('custom', bad)
        with self.assertRaises(qb.SimQbInjuriesError):
            qb._setting('other', 1)
        for mode,rate,reserved in ((0,310,0),(1,309,0),(2,100001,0),(2,1,1)):
            with self.subTest(mode=mode,rate=rate), self.assertRaises(qb.SimQbInjuriesError):
                qb._Setting.from_marker(qb.MARK.pack(qb.SIGNATURE, mode, rate, reserved))
        self.assertEqual(qb.status(b'foreign'), 'foreign')


class NativeSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        clean = retail_bytes()
        labeled = positions.apply(edge.apply(clean)[0])[0]
        paired = pools.apply(labeled, roster_has_olb=True)[0]
        cls.standard = space.apply(paired, (*memory.REQUESTS, *simulator.REQUESTS, *lineup.REQUESTS), scaleout=True)[0]
        cls.standard = simulator.apply(memory.apply(cls.standard, require=True)[0])[0]
        cls.roles = lineup.apply(cls.standard, third_down=False)[0]
        cls.enabled = qb.apply(cls.roles)[0]

    def test_whole_executable_retuning_and_off(self):
        blank = space.extend_scaleout(self.roles, qb.REQUESTS)[0]
        self.assertEqual(qb.physical_view(self.enabled), blank)
        self.assertEqual(qb.apply(self.enabled)[0], self.enabled)
        for custom_rate in (0, .309, .310, .311, 100):
            with self.subTest(percent=custom_rate):
                reviewed, _ = qb.apply(self.enabled, 'custom', custom_rate=custom_rate)
                self.assertEqual(qb.read_settings(reviewed), {'mode':'custom','status':'applied','custom_rate':custom_rate,
                                                              'revision':qb.REVISION,'positions':custom_rate > 0})
                self.assertEqual(qb.physical_view(reviewed), blank)
                self.assertEqual(qb.apply(reviewed)[0], self.enabled)
                self.assertEqual(qb.apply(reviewed, 'retail')[0], blank)
                self.assertEqual(simulator.status(reviewed), simulator.status(blank))
                self.assertEqual(lineup.read_settings(reviewed), lineup.read_settings(blank))
                self.assertEqual(senior.status(reviewed), senior.status(blank))

    def test_enable_lineup_before_or_after_and_keep_existing_allocations(self):
        for mode,rate in (('realistic',.310),('custom',0)):
            with self.subTest(mode=mode):
                clinical, _ = qb.apply(self.standard,mode,custom_rate=rate)
                self.assertEqual(lineup.apply(clinical,third_down=False)[0], qb.apply(self.roles,mode,custom_rate=rate)[0])
        before = {(r['owner'],r['kind'],r['va'],r['raw']) for r in space.layout(self.roles)['allocations'] if r['owner'] != space.DIRECTORY_OWNER}
        after = {(r['owner'],r['kind'],r['va'],r['raw']) for r in space.layout(self.enabled)['allocations'] if r['owner'] != space.DIRECTORY_OWNER}
        self.assertTrue(before < after)
        self.assertEqual(len(after - before),1)
        bank = qb._bank_allocation(self.enabled)
        self.assertEqual(bank['va'] % space.PAGE,0)
        self.assertTrue(XbeImage(self.enabled).section(bank['va'],bank['size']).writable)

    def test_no_forced_install_on_stock_or_incomplete_standard(self):
        original=retail_bytes()
        self.assertEqual(qb.apply(original,'retail')[0],original)
        for image in (original, memory.apply(original,require=True)[0], simulator.apply(original)[0]):
            with self.subTest(bytes=len(image)),self.assertRaises(qb.SimQbInjuriesError):
                qb.apply(image)

    def test_refuse_partial_runtime_shared_edits_and_unknown_sibling_bytes(self):
        bank=qb._bank_allocation(self.enabled)
        image=XbeImage(self.enabled)
        guarded=qb._edits(self.enabled,bank,qb._setting('realistic',None))
        for name,address,old,new in guarded:
            if name=='simulated QB injury bank':
                continue
            with self.subTest(label=name):
                bad=qb._transform(self.enabled,[(name,address,new,old)],restoring=False)
                if name=='postgame defensive touchdown on an unclassed drive':
                    # b81 scoring2: reverting this one site reproduces the shipped revision 2 scoring list exactly, so the
                    # image still reads as that older install (recognised, not foreign) and the option restores it
                    self.assertEqual(sim_scoring.installed(bad),('applied',{**sim_scoring.parameters(),'revision':2}))
                    self.assertEqual(qb.status(bad),'applied')
                    continue
                self.assertEqual(qb.status(bad),'foreign')
                with self.assertRaises(ValueError):
                    qb.apply(bad,'retail')
        base=bank['va']
        sim,_=simulator._allocations(self.enabled)
        for address in (base,base+code.MARK_OFFSET,base+0x800,base+0x3b00+97*4,0x102887,sim['va']+12):
            with self.subTest(address=hex(address)):
                old=image.read(address,1)
                bad=qb._transform(self.enabled,[('damaged',address,old,bytes([old[0]^1]))],restoring=False)
                self.assertEqual(qb.status(bad),'foreign')
                self.assertEqual(simulator.status(bad),'foreign')
                with self.assertRaises(ValueError):
                    qb.apply(bad)
        emptied=qb._transform(self.enabled,[('cleared bank',base,image.read(base,code.CODE_SIZE),b'\xcc'*code.CODE_SIZE)],restoring=False)
        self.assertEqual(qb.status(emptied),'foreign')

    def test_pre_rule_realism_is_updated_beneath_the_option(self):
        """b81 fb-targets (review S2), retail-built: season realism from before the fullback target rule, the lineup roles
        and the option, then simulator.apply(): the same bytes as a fresh install of the current realism with the same
        option written over it, the option's settings unchanged, and reinstall_on() rewriting it exactly."""
        from mod_editor.core import nfl2k5_rdata_sites as rdata
        clean = retail_bytes()
        paired = pools.apply(positions.apply(edge.apply(clean)[0])[0], roster_has_olb=True)[0]
        allocated = memory.apply(space.apply(paired, (*memory.REQUESTS, *simulator.REQUESTS, *lineup.REQUESTS),
                                             scaleout=True)[0], require=True)[0]
        sim, data = simulator._allocations(allocated)
        old = space.install_code(allocated, simulator.OWNER, simulator._assemble(sim['va'], data['va'], fb=False)[1])[0]
        old = rdata.apply(old, simulator.sites(sim['va'], fb=False), simulator.OWNER)[0]
        fresh_roles = lineup.apply(simulator.apply(allocated)[0], third_down=False)[0]
        old_roles = lineup.apply(old, third_down=False)[0]
        for mode, rate in (('realistic', .310), ('custom', 1.5)):
            with self.subTest(mode=mode):
                pre_rule = qb.apply(old_roles, mode, custom_rate=rate)[0]
                self.assertEqual(simulator.status(pre_rule), 'legacy')
                self.assertEqual(simulator._recognize(pre_rule), 'b81')
                settings = qb.read_settings(pre_rule)
                self.assertEqual(settings['status'], 'applied')
                updated, receipt = simulator.apply(pre_rule)
                self.assertTrue(receipt['simulated_qb_injuries_kept'])
                fresh = qb.apply(fresh_roles, mode, custom_rate=rate)[0]
                self.assertEqual(updated, fresh)
                self.assertEqual(simulator.status(updated), 'applied')
                self.assertEqual(qb.read_settings(updated), settings)
                self.assertEqual(qb.physical_view(updated), space.extend_scaleout(fresh_roles, qb.REQUESTS)[0])
                # reinstall_on: the option written again over the updated physical executable, exactly
                physical = simulator.apply(qb.physical_view(pre_rule))[0]
                self.assertEqual(qb.reinstall_on(pre_rule, physical), updated)
                self.assertIsNone(qb.reinstall_on(fresh_roles, fresh_roles))     # no option: nothing to write
                self.assertEqual(simulator.apply(updated)[1]['status'], 'already_applied')

    def test_running_back_owner_installed_after_the_option_fails_closed(self):
        """Build installs the running-back owner first. Installed after the option, its weekly jump lands where the
        option expects the game's tail (0x133CC9): the option reads foreign and Retail and re-apply refuse instead of
        guessing (review rev-pos2 L2). Restoring Retail first, then the owner, then the option is the way through."""
        from mod_editor.core import nfl2k5_sim_rb_injuries as running_backs
        clean = retail_bytes()
        paired = pools.apply(positions.apply(edge.apply(clean)[0])[0], roster_has_olb=True)[0]
        base = space.apply(paired, (*memory.REQUESTS, *running_backs.REQUESTS, *simulator.REQUESTS, *lineup.REQUESTS),
                           scaleout=True)[0]
        base = lineup.apply(simulator.apply(memory.apply(base, require=True)[0])[0], third_down=False)[0]
        tail, site = bytes.fromhex('5f5e5bc390'), code.WEEKLY_HALFBACK_SITE
        built = qb.apply(running_backs.apply(base)[0])[0]           # Build's order
        self.assertEqual((qb.status(built), running_backs.status(built)), ('applied', 'applied'))
        self.assertEqual(XbeImage(built).read(site, 5), tail)
        option_first = qb.apply(base)[0]                             # the running-back cave is still empty
        self.assertEqual(XbeImage(option_first).read(site, 5), tail)
        late = running_backs.apply(option_first)[0]
        self.assertNotEqual(XbeImage(late).read(site, 5), tail)      # the owner's jump
        self.assertEqual(running_backs.status(late), 'applied')
        self.assertEqual(qb.status(late), 'foreign')
        for mode, rate in (('retail', .310), ('realistic', .310), ('custom', 0), ('custom', 100)):
            with self.subTest(mode=mode, rate=rate), self.assertRaises(qb.SimQbInjuriesError):
                qb.apply(late, mode, custom_rate=rate)
        through = qb.apply(running_backs.apply(qb.apply(option_first, 'retail')[0])[0])[0]
        self.assertEqual(through, built)

    def test_option_preserves_entire_foreign_span_outside_its_sites(self):
        src=qb.physical_view(self.enabled)
        image=XbeImage(src)
        address=0x10b96a  # Same Senior Bowl guard as the weekly entry, outside the five owned bytes.
        old=image.read(address,1)
        foreign=qb._transform(src,[('unrelated change',address,old,bytes([old[0]^1]))],restoring=False)
        self.assertEqual(senior.status(foreign),'foreign')
        enabled=qb.apply(foreign)[0]
        self.assertEqual(senior.status(enabled),'foreign')
        self.assertEqual(qb.apply(enabled,'retail')[0],foreign)



class RevisionFourUpgradesInPlace(unittest.TestCase):
    """b81 game outcomes (revision 5, the kicker and punter rows): a disc built before revision 5 holds a revision 4
    bank. It reads as revision 4 through the frozen revision 4 module (not "foreign"), keeps its thirteen stability
    references and its kicking parameters through an in-place upgrade, and Retail restores the same physical bytes from
    either revision. The revision 4 bank is linked by the frozen module, whose bytes are pinned on retail in
    test_b81_sim_qb_injuries_code.py; the real-disc counterpart is RealDiscRevisionFour below."""

    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_sim_qb_injuries_code_b81_v4 as v4
        from mod_editor.core import nfl2k5_sim_scoring as scoring
        clean = retail_bytes()
        labeled = positions.apply(edge.apply(clean)[0])[0]
        paired = pools.apply(labeled, roster_has_olb=True)[0]
        standard = space.apply(paired, (*memory.REQUESTS, *simulator.REQUESTS, *lineup.REQUESTS), scaleout=True)[0]
        standard = simulator.apply(memory.apply(standard, require=True)[0])[0]
        cls.roles = lineup.apply(standard, third_down=False)[0]
        cls.blank = space.extend_scaleout(cls.roles, qb.REQUESTS)[0]
        # A disc stability-measured to other references, so "kept" cannot pass by coincidence with the frozen R.
        cls.reference = qb._reference32(tuple(value + 1.5 for value in v4.STABILITY_REFERENCE))
        setting = qb._Setting('realistic', qb.REALISTIC_RATE, 4, cls.reference)
        bank = qb._bank_allocation(cls.blank)
        cls.kick = scoring.parameters(breakaway_stop_beyond=70)
        cls.v4 = qb._transform(cls.blank, qb._edits(cls.blank, bank, setting, kicking=cls.kick), restoring=False)
        cls.v4_bank = (bank['va'], bank['size'])

    def test_revision_four_reads_as_itself(self):
        from mod_editor.core import nfl2k5_sim_qb_injuries_code_b81_v4 as v4
        self.assertEqual(qb.read_settings(self.v4), {'status': 'applied', 'mode': 'realistic', 'custom_rate': .31,
                                                     'revision': 4, 'positions': True})
        self.assertEqual(qb.installed_reference(self.v4), self.reference)
        self.assertEqual(qb.physical_view(self.v4), self.blank)
        image = XbeImage(self.v4)
        self.assertEqual(image.read(self.v4_bank[0] + v4.MARK_OFFSET, 8), b'QBMEDv4\0')

    def test_upgrade_in_place_keeps_references_kicking_and_allocations(self):
        from mod_editor.core import nfl2k5_sim_scoring as scoring
        upgraded, receipt = qb.apply(self.v4, 'realistic', breakaway_stop=self.kick['breakaway_stop_beyond'])
        self.assertEqual((receipt['status'], receipt['revision'], receipt['upgraded_from']), ('applied', qb.REVISION, 'slice4'))
        self.assertEqual(receipt['file_growth'], 0)
        self.assertEqual(qb.read_settings(upgraded)['revision'], qb.REVISION)
        self.assertEqual(qb.installed_reference(upgraded), self.reference)
        self.assertEqual(scoring.installed(upgraded), ('applied', self.kick))
        self.assertEqual(space.layout(upgraded)['allocations'], space.layout(self.v4)['allocations'])
        self.assertEqual(qb.physical_view(upgraded), self.blank)
        self.assertEqual(qb.apply(upgraded, 'retail')[0], qb.apply(self.v4, 'retail')[0])
        # The same setting written fresh over the physical executable gives the same bytes as the upgrade.
        fresh, _ = qb.apply(self.blank, 'realistic', breakaway_stop=self.kick['breakaway_stop_beyond'],
                            reference=self.reference)
        self.assertEqual(upgraded, fresh)


class RealDiscRevisionFour(unittest.TestCase):
    """The frozen combined candidate 8b180ed5 (pos3 combined freeze; the base of every b81 season panel) is a real disc
    built before revision 5: Realistic, revision 4, roster references, breakaway stop 68. It reads as revision 4 and
    is upgraded in place. Private game data: the path comes from NFL2K5_B81_SIM_OUTCOMES_XBE or
    B81_HISTORY_POOL_FULL_XBE (skipped when absent)."""
    SHA256 = "8b180ed5bd69647c99ba7eb5f63c95471b1785d89afe4b489f2492ace37aa8aa"

    @classmethod
    def setUpClass(cls):
        import hashlib
        import os
        from pathlib import Path
        for variable in ("NFL2K5_B81_SIM_OUTCOMES_XBE", "B81_HISTORY_POOL_FULL_XBE"):
            path = Path(os.environ.get(variable) or "/nonexistent")
            if path.is_file():
                cls.disc = path.read_bytes()
                break
        else:
            raise unittest.SkipTest("the frozen combined candidate executable is absent")
        if hashlib.sha256(cls.disc).hexdigest() != cls.SHA256:
            raise unittest.SkipTest("the named executable is not the frozen combined candidate 8b180ed5")

    def test_reads_as_revision_four_and_upgrades_in_place(self):
        from mod_editor.core import nfl2k5_sim_scoring as scoring
        settings = qb.read_settings(self.disc)
        self.assertEqual((settings['status'], settings['mode'], settings['revision']), ('applied', 'realistic', 4))
        reference, kick = qb.installed_reference(self.disc), scoring.installed(self.disc)
        self.assertIsNotNone(reference)
        self.assertEqual(kick[0], 'applied')
        upgraded, receipt = qb.apply(self.disc, 'realistic', custom_rate=settings['custom_rate'],
                                     breakaway_stop=kick[1]['breakaway_stop_beyond'])
        self.assertEqual((receipt['revision'], receipt['upgraded_from'], receipt['file_growth']), (qb.REVISION, 'slice4', 0))
        self.assertEqual(qb.installed_reference(upgraded), reference)
        # b81 scoring2: the frozen candidate carries simulated scoring revision 1; the in-place upgrade writes the
        # module's current revision (3, the unclassed-drive gate) at the stop it was given (the Studio maps a
        # revision 1 disc's own default to the new default, modpack_sources).
        self.assertEqual(kick[1].get('revision'), 1)
        self.assertEqual(scoring.installed(upgraded), ('applied', {'breakaway_stop_beyond': kick[1]['breakaway_stop_beyond']}))
        self.assertEqual(scoring.read_settings(upgraded)['revision'], scoring.REVISION)
        self.assertEqual(space.layout(upgraded)['allocations'], space.layout(self.disc)['allocations'])
        self.assertEqual(simulator.status(upgraded), simulator.status(self.disc))
        self.assertEqual(qb.physical_view(upgraded), qb.physical_view(self.disc))
        self.assertEqual(qb.apply(upgraded, 'retail')[0], qb.apply(self.disc, 'retail')[0])


class BetaEightyOnePassingLevers(unittest.TestCase):
    """12/24: beta 81 wrote revision 6 with the passing level .982 and the completion chance's retail operand. Such an
    install reads with its template, is upgraded in place to what a fresh install writes, and Retail restores it.
    Before PREVIOUS_LEVERS the new constants made it read foreign."""

    def test_reads_upgrades_and_restores(self):
        base = RevisionFourUpgradesInPlace
        base.setUpClass()
        fresh = qb.apply(base.blank, 'realistic', reference=base.reference)[0]
        level, operand, (base_gain, elite, other) = code.PREVIOUS_LEVERS['beta 81']
        with mock.patch.object(code, 'PASSING_LEVEL', level), mock.patch.object(code, 'ELITE_GAIN', elite), \
                mock.patch.object(code, 'BASE_GAIN', base_gain), \
                mock.patch.object(code, 'OTHER_GAIN', other), \
                mock.patch.object(code, 'COMPLETION_BASE', (code.COMPLETION_BASE[0], operand)):
            qb._state.cache_clear()
            old = qb.apply(base.blank, 'realistic', reference=base.reference)[0]
        qb._state.cache_clear()
        self.assertNotEqual(old, fresh)
        self.assertEqual(XbeImage(old).read(code.COMPLETION_BASE_SITE, 4), struct.pack('<I', 0x4F0D6C))
        self.assertEqual(XbeImage(fresh).read(code.COMPLETION_BASE_SITE, 4), struct.pack('<I', 0x4E4184))
        self.assertEqual((qb.read_settings(old)['status'], qb.read_settings(old)['template']), ('applied', 'beta 81'))
        self.assertNotIn('template', qb.read_settings(fresh))
        self.assertEqual(simulator.status(old), 'applied')
        new, receipt = qb.apply(old, 'realistic')
        self.assertEqual((new, receipt['upgraded_from_template'], receipt['file_growth']), (fresh, 'beta 81', 0))
        self.assertEqual(qb.apply(old, 'retail')[0], base.blank)
        self.assertEqual(qb.apply(new, 'retail')[0], base.blank)


class RevisionFourBeforeTheLevers(unittest.TestCase):
    """b81 #49 ruling (11/28, pre-existing): every integration head from 621b101f7 (11/20) until ebca567b9 (11/22), the
    11/21 rehearsal disc bbf2235f7 included, wrote QBMEDv4 banks with the revision 4 template as it stood before the
    combined calibration levers (89d9d23c9; frozen as nfl2k5_sim_qb_injuries_code_b81_v4a). The frozen revision 4 module
    (bb5a408b1, after the levers) does not rebuild them, so they read foreign and the Studio disabled the quarterback
    controls. Fixture-free: such an install reads as revision 4 with that template, keeps its references and kicking
    through the in-place upgrade (the bytes of the current revision written fresh over the same physical executable with
    the same references), and Retail restores the physical bytes. On 7ac5ee33b the owner has no template field and the
    install reads foreign."""

    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_sim_qb_injuries_code_b81_v4a as v4a
        from mod_editor.core import nfl2k5_sim_scoring as scoring
        base = RevisionFourUpgradesInPlace
        base.setUpClass()
        cls.blank, cls.reference, cls.kick = base.blank, base.reference, base.kick
        bank = qb._bank_allocation(cls.blank)
        templates = getattr(qb, 'TEMPLATES', {}).get(4, ())
        cls.variant = 1 + templates.index('nfl2k5_sim_qb_injuries_code_b81_v4a') if templates else 1
        # written as that template wrote it (its own bank_bytes and edits), whatever the owner under test knows
        addresses = (bank['va'], *[r['va'] for r in simulator._allocations(cls.blank)], qb._lineup_va(cls.blank))
        marker = qb.MARK.pack(b'QBMEDv4\0', 1, qb.REALISTIC_RATE, 0)
        body = v4a.bank_bytes(XbeImage(cls.blank).read, *addresses, rate=qb.REALISTIC_RATE, marker=marker,
                              reference=cls.reference)
        edits = (*v4a.edits(*addresses, rate=qb.REALISTIC_RATE, rb_va=qb._running_back_va(cls.blank)),
                 *scoring.edits(**cls.kick), ('simulated QB injury bank', bank['va'], b'\xcc' * bank['size'], body))
        cls.v4a = qb._transform(cls.blank, edits, restoring=False)
        cls.v4 = base.v4

    def test_the_two_revision_four_templates_write_different_banks(self):
        self.assertNotEqual(self.v4a, self.v4)

    def test_it_reads_as_revision_four_with_its_template(self):
        self.assertEqual(qb.read_settings(self.v4a), {'status': 'applied', 'mode': 'realistic', 'custom_rate': .31,
                                                      'revision': 4, 'positions': True,
                                                      'template': 'nfl2k5_sim_qb_injuries_code_b81_v4a'})
        self.assertEqual(qb.installed_reference(self.v4a), self.reference)
        self.assertEqual(qb.physical_view(self.v4a), self.blank)
        self.assertEqual(simulator.status(self.v4a), 'applied')

    def test_upgrade_in_place_is_a_fresh_install_and_retail_restores(self):
        from mod_editor.core import nfl2k5_sim_scoring as scoring
        upgraded, receipt = qb.apply(self.v4a, 'realistic', breakaway_stop=self.kick['breakaway_stop_beyond'])
        self.assertEqual((receipt['status'], receipt['revision'], receipt['upgraded_from'],
                          receipt['upgraded_from_template'], receipt['file_growth']),
                         ('applied', qb.REVISION, 'slice4', 'nfl2k5_sim_qb_injuries_code_b81_v4a', 0))
        self.assertEqual(qb.installed_reference(upgraded), self.reference)
        self.assertEqual(scoring.installed(upgraded), ('applied', self.kick))
        fresh, _ = qb.apply(self.blank, 'realistic', breakaway_stop=self.kick['breakaway_stop_beyond'],
                            reference=self.reference)
        self.assertEqual(upgraded, fresh)
        back, receipt = qb.apply(self.v4a, 'retail')
        self.assertEqual((back, receipt['status']), (self.blank, 'retail'))
        self.assertEqual(qb.apply(upgraded, 'retail')[0], back)

    def test_the_first_revision_four_template_writes_the_same(self):
        """1839d9192's copy of the template (the first revision 4 on the integration line) writes the same bank and
        edits as the frozen 89d9d23c9 copy (at the frozen references, the only ones it had)."""
        import subprocess
        import sys
        import types
        from pathlib import Path
        from mod_editor.core import nfl2k5_sim_qb_injuries_code_b81_v4a as v4a
        try:
            source = subprocess.check_output(["git", "show", "1839d9192:mod_editor/core/nfl2k5_sim_qb_injuries_code.py"],
                                             cwd=Path(__file__).resolve().parents[2], text=True,
                                             stderr=subprocess.DEVNULL)
        except (subprocess.CalledProcessError, OSError):
            self.skipTest("git history unavailable")
        first = types.ModuleType("mod_editor.core._qb_1839d9192")
        first.__package__ = "mod_editor.core"
        sys.modules[first.__name__] = first
        exec(compile(source, first.__name__, "exec"), first.__dict__)
        bank = qb._bank_allocation(self.blank)
        addresses = (bank['va'], *[r['va'] for r in simulator._allocations(self.blank)], qb._lineup_va(self.blank))
        marker = qb.MARK.pack(b'QBMEDv4\0', 1, qb.REALISTIC_RATE, 0)
        read = XbeImage(self.blank).read
        for module in (first, v4a):
            self.assertEqual(module.MARK_SIGNATURE, b'QBMEDv4\0')
        # (1839d9192 predates the disc-measured references, a6a2e71e7: both at the frozen ones)
        self.assertEqual(first.bank_bytes(read, *addresses, rate=qb.REALISTIC_RATE, marker=marker),
                         v4a.bank_bytes(read, *addresses, rate=qb.REALISTIC_RATE, marker=marker))
        self.assertEqual(first.edits(*addresses, rate=qb.REALISTIC_RATE, rb_va=qb._running_back_va(self.blank)),
                         v4a.edits(*addresses, rate=qb.REALISTIC_RATE, rb_va=qb._running_back_va(self.blank)))


REHEARSAL_XBE_SHA256 = "9ace65e8ee457427a93703624eec0bade40d6a6b4bea16e143d01cb2e2ab24f0"


def rehearsal_executable():
    """The 11/21 rehearsal disc bbf2235f7's default.xbe (read-only private fixture: NFL2K5_B81_REHEARSAL_DISC, the disc
    image, or NFL2K5_B81_REHEARSAL_XBE, a copy of its executable); skips when absent or another file."""
    import hashlib
    import os
    from pathlib import Path
    from mod_editor.core import mod_build
    for variable in ("NFL2K5_B81_REHEARSAL_XBE", "NFL2K5_B81_REHEARSAL_DISC"):
        path = Path(os.environ.get(variable) or "/nonexistent")
        if path.is_file():
            payload = mod_build._xbe_bytes(path) if path.suffix == ".iso" else path.read_bytes()
            if hashlib.sha256(payload).hexdigest() != REHEARSAL_XBE_SHA256:
                raise unittest.SkipTest(f"{variable} is not the rehearsal bbf2235f7 disc")
            return payload
    raise unittest.SkipTest("the rehearsal bbf2235f7 disc is absent")


class RehearsalDisc(unittest.TestCase):
    """The rehearsal disc bbf2235f7 (11/21; a private test disc, read only): its QB bank is revision 4 before the
    levers. It reads as revision 4 (not foreign), season realism as the beta 81 revision before the fullback rule
    ("legacy"), and the option upgrades in place to the current revision with its references and kicking kept (the bytes
    of a fresh install over the same physical executable); Retail restores that physical executable."""

    @classmethod
    def setUpClass(cls):
        cls.disc = rehearsal_executable()

    def test_reads_as_revision_four_and_upgrades_in_place(self):
        from mod_editor.core import nfl2k5_sim_scoring as scoring
        settings = qb.read_settings(self.disc)
        self.assertEqual((settings['status'], settings['mode'], settings['revision'], settings.get('template')),
                         ('applied', 'realistic', 4, 'nfl2k5_sim_qb_injuries_code_b81_v4a'))
        self.assertEqual(simulator.status(self.disc), 'legacy')
        reference, kick = qb.installed_reference(self.disc), scoring.installed(self.disc)
        self.assertIsNotNone(reference)
        upgraded, receipt = qb.apply(self.disc, 'realistic', breakaway_stop=kick[1]['breakaway_stop_beyond'])
        self.assertEqual((receipt['revision'], receipt['upgraded_from'], receipt['file_growth']), (qb.REVISION, 'slice4', 0))
        # The rehearsal disc carries simulated scoring revision 1 (the beta 81 scoring slice) at its own stop, 72. Since
        # scoring revision 2 (56bdd7631; RealDiscRevisionFour followed it at 6b6b9707a and f90044243, this class was
        # skipped without its fixture and kept the slice-1 expectation) the in-place upgrade writes the scoring module's
        # current revision at the stop it was given, so installed() no longer names a revision. The references are kept.
        self.assertEqual(kick, ('applied', {'breakaway_stop_beyond': 72.0, 'revision': 1}))
        self.assertEqual((qb.installed_reference(upgraded), scoring.installed(upgraded)),
                         (reference, ('applied', {'breakaway_stop_beyond': kick[1]['breakaway_stop_beyond']})))
        self.assertEqual(scoring.read_settings(upgraded)['revision'], scoring.REVISION)
        physical = qb.physical_view(self.disc)
        fresh, _ = qb.apply(physical, 'realistic', breakaway_stop=kick[1]['breakaway_stop_beyond'], reference=reference)
        self.assertEqual(upgraded, fresh)
        back, receipt = qb.apply(self.disc, 'retail')
        self.assertEqual((back, qb.status(back)), (physical, 'retail'))


if __name__ == "__main__":
    unittest.main()
