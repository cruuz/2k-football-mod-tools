"""Integration boundaries: ordering, selected owner replay and atomic publication."""
from dataclasses import replace
from pathlib import Path
import json
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core import mod_build as build
from mod_editor.core import nfl2k5_throw_tuning as tt


class BuildIntegrationTests(unittest.TestCase):
    def test_presets_reset_policy_and_runtime_without_replacing_personal_inputs(self):
        plan = build.BuildPlan('source', 'target', music_policy='jukebox_menus', music_unlock=True,
                               music_userlist=True, music_library='mine.json', music_project='mine.2k5music')
        for name in build.PRESETS:
            selected = build.apply_preset(plan, name)
            self.assertEqual((selected.music_policy, selected.music_unlock, selected.music_userlist),
                             ('retail', False, False))
            self.assertEqual((selected.music_library, selected.music_project), ('mine.json', 'mine.2k5music'))
            self.assertEqual(selected.scorebug, name == 'softdrink_experimental')
            # Beta 62: the runtime scorebug (logos, live events) is off in every preset until the
            # community freeze report is resolved; the static bar still rides Experimental.
            # b773 nm1/i4: the Experimental preset (and only it) installs the sprite scorebug, because the private
            # indicator-name FONT occupies its appended sprite scene (the SOFTDRINK recipe already overrides it on).
            self.assertEqual(selected.scorebug_runtime, name == 'softdrink_experimental')
            self.assertEqual(build.BuildPlan('source', 'target', **selected.to_recipe()).to_recipe(), selected.to_recipe())

    def test_library_metadata_is_a_selected_content_transaction(self):
        with tempfile.TemporaryDirectory() as folder:
            recipe = Path(folder) / 'music.json'
            for bank in ('femusic', 'cribmusic'):
                recipe.write_text(json.dumps({'schema':'nfl2k5_music_library/v1','bank':bank,
                                               'tracks':[{'source_index':0}]}), newline='\n')
                plan = build.BuildPlan('source', 'target', music_library=str(recipe))
                self.assertEqual(plan.wants_xbe_patch(), bank == 'cribmusic')

    def test_runtime_then_library_replans_on_intermediate_and_publishes_once(self):
        for fail in (False, True):
            with self.subTest(fail=fail), tempfile.TemporaryDirectory() as folder:
                root = Path(folder); source = root / 'source.iso'; target = root / 'target.iso'
                source.write_bytes(b'original'); target.write_bytes(b'previous output')
                planned = []
                def plan(path, recipe):
                    snapshot = Path(path).read_bytes(); planned.append(snapshot)
                    return {'source_bytes':snapshot, 'layout':{'image_size':32}, 'scratch_bytes':64}
                def runtime(path, *, with_kickoff, extra_requests=(), scorebug_folder=None, widescreen=False, **_kwargs):
                    self.assertEqual(extra_requests, ())
                    self.assertFalse(with_kickoff)
                    Path(path).write_bytes(Path(path).read_bytes() + b' runtime')
                    return {'status':'applied', 'requires_resources':False}
                def rebuild(source, destination, recipe, *, expected_plan, progress):
                    self.assertEqual(Path(source).read_bytes(), expected_plan['source_bytes'])
                    Path(destination).write_bytes(Path(source).read_bytes() + b' music')
                    if fail:
                        raise ValueError('cancelled during music rebuild')
                    return {'status':'applied', 'source_sha256':'intermediate', 'runtime_witnessed':False}
                def revalidate_playlist(path, *, expected=None):
                    self.assertIsNone(expected)  # no shuffle selected: the library-only validation
                    return {'status': 'validated', 'expected': None}
                modules = {'nfl2k5_music_banks':SimpleNamespace(plan=plan,rebuild=rebuild,revalidate_playlist=revalidate_playlist),
                           'nfl2k5_scorebug_ingame':SimpleNamespace(runtime_apply_in_place=runtime),
                           'nfl2k5_unc_bowl_uniforms':SimpleNamespace(apply_to_image=lambda target: {'synthetic': True}),
                           'nfl2k5_menu_icon_orientation':SimpleNamespace(apply_to_image=lambda target: {'state': 'not_applicable', 'written': 0}),
                           # b81 sb-booth: the pregame welcome and stale booth lines run on every disc image
                           'nfl2k5_stadium_welcome':SimpleNamespace(apply_to_image=lambda target, **kw: {'state': 'not_needed'}),
                           'nfl2k5_stale_speech':SimpleNamespace(apply_to_image=lambda target, **kw: {'state': 'not_needed'}),
                           'nfl2k5_menu_icon_uf3':SimpleNamespace(apply_to_image=lambda target: {'state': 'not_applicable', 'written': 0}),
                           # b772 ny1/uf1/uf2: the uniform block's pinned kit repairs; a synthetic image matches none
                           'nfl2k5_nyg_numbers':SimpleNamespace(apply_to_image=lambda target: {'state': 'retail'}),
                           'nfl2k5_kit_fixes_2026':SimpleNamespace(apply_to_image=lambda target, **_keep: {'state': 'retail'},
                                                                   apply_alternates=lambda target, **_keep: {'state': 'retail'},
                                                                   apply_finish=lambda target, **_keep: {'state': 'retail'},
                                                                   apply_seattle=lambda target, **_keep: {'state': 'retail'},
                                                            apply_overlaps=lambda target, **_keep: {'state': 'retail'},
                                                            apply_chiefs=lambda target, **_keep: {'state': 'retail'},
                                                            apply_swooshes=lambda target, **_keep: {'state': 'retail'},
                                                            apply_nameplates=lambda target, **_keep: {'state': 'retail'},
                                                            apply_sideline=lambda target, **_keep: {'state': 'retail'},
                                                            # b81-art/b81-uniforms: the helmet cleanup and the kit
                                                            # textures, pinned spans a synthetic image does not hold
                                                            apply_helmets_b81=lambda target, retail=None, **_keep: {'state': 'retail'},
                                                            apply_uniforms_b81=lambda target, **_keep: {'state': 'retail'},
                                                            # b81-uniforms R54: the far-player atlas compose
                                                            apply_sideline_b81u=lambda target, **_keep: {'state': 'retail'}),
                           'nfl2k5_nameplate_fixes_2026':SimpleNamespace(apply_to_image=lambda target, retail=None: {'state': 'retail'})}
                selected = build.BuildPlan(str(source), str(target), overwrite=True,
                                            scorebug_runtime=True, music_library='recipe.json')
                # The ordering sentinel is plain text, not an XDVDFS image.
                # Its copy, music handoff and atomic publication remain real.
                # b780-p3: the runtime score bar also brings the audible panel lift (reserved in this pass, installed as a
                # late step). This synthetic image is plain text and the lift has its own tests (beta62 integration,
                # the audible legend suite), so this ordering test keeps the lift out. The trade story's repair needs a real
                # program too (test_b81_trade_story_guard). The note of the finished build reads the
                # program back from a real disc and has its own test (test_b81_shield_everywhere).
                with patch.object(build, '_core_module', side_effect=modules.get), patch.object(tt, 'is_disc_image', return_value=True), \
                        patch.object(build, '_audible_panel_choice', return_value=None), \
                        patch.object(build, '_apply_uniform_art_2026', return_value=None), \
                        patch.multiple(build, _apply_roster_refusals_in_place=lambda *_: None, _apply_playing_hurt_in_place=lambda *_: None), \
                        patch.object(build, '_apply_trade_value_in_place'), \
                        patch.object(build, '_apply_moments_name_in_place'), \
                        patch.object(build, '_apply_trade_story_guard'), \
                        patch.object(build, '_apply_save_room'), \
                        patch.object(build, '_apply_import_places'), \
                        patch.object(build, 'inspect', side_effect=lambda p, **k:{'path':str(p)}), \
                        patch.object(build, '_identity_note', return_value=''), \
                        patch.object(build, '_note_finished_build'), \
                        patch.object(build, '_check_playbook_scoring', return_value={'synthetic': True}), \
                        patch('mod_editor.core.xdvdfs_compact.finish_private',
                              side_effect=lambda path, **_kwargs: {'output_bytes': Path(path).stat().st_size}), \
                        patch('mod_editor.core.nfl2k5_disc_extents.validate_image', return_value={'synthetic': True}):
                    if fail:
                        with self.assertRaisesRegex(ValueError, 'cancelled'):
                            build.build(selected)
                        self.assertEqual(target.read_bytes(), b'previous output')
                    else:
                        receipt = build.build(selected)
                        self.assertEqual(target.read_bytes(), b'original runtime music')
                        self.assertEqual([r['step'] for r in receipt['steps']], ['copy','scorebug_runtime','music_library','unc_bowl_uniforms','nameplate_fixes_2026','menu_icon_orientation','stadium_welcome','stale_speech'])
                        # every step ran: none was left out (a stale stand-in module above would be)
                        self.assertNotIn('left_out', receipt)
                        # macOS temp paths resolve under /private/var: compare resolved paths.
                        self.assertEqual(Path(receipt['source']).resolve(), source.resolve())
                        self.assertTrue(receipt['plan']['scorebug'] and receipt['plan']['xbe_space'])
                    self.assertEqual(planned, [b'original', b'original runtime'])
                    self.assertEqual(source.read_bytes(), b'original')
                    self.assertEqual(set(root.iterdir()), {source,target})

    def test_invalid_policy_refuses_before_copy(self):
        for values in ({'music_policy':True},{'music_unlock':1},{'music_userlist':True}):
            with self.subTest(values=values), tempfile.TemporaryDirectory() as folder:
                source=Path(folder)/'source.xbe';source.write_bytes(b'XBEH')
                target=Path(folder)/'target.xbe'
                with self.assertRaises(ValueError):
                    build.build(build.BuildPlan(str(source),str(target),**values))
                self.assertFalse(target.exists())


RETAIL = Path('/media/noah/Storage/for codex 1.0/extracted/ESPN NFL 2K5 (USA)/default.xbe')

@unittest.skipUnless(RETAIL.is_file(), 'private retail XBE unavailable')
class ComposedMusicTests(unittest.TestCase):
    def test_metadata_and_policy_orders_and_exact_replay(self):
        from mod_editor.core import nfl2k5_music_metadata as metadata, nfl2k5_music_policy as policy
        original=RETAIL.read_bytes()
        records=[dict(title=f'Tone {i}',artist='Synthetic',frames=256) for i in range(200)]
        first,_=tt._apply_all(original,None,catch_slider=False,music_unlock=True)
        first,_=tt._apply_all(first,None,catch_slider=False,music_policy='jukebox_menus',music_userlist=True,
                              music_metadata=records)
        other,_=metadata.apply(original,records)
        other,_=tt._apply_all(other,None,catch_slider=False,music_policy='jukebox_menus',music_unlock=True,music_userlist=True)
        self.assertEqual(first,other)
        self.assertEqual(policy.read_any(first)['music_policy'],'applied')
        self.assertEqual(metadata.status(first),'applied')
        self.assertEqual(tt._apply_all(first,None,catch_slider=False,music_metadata=records)[0],first)
        with self.assertRaisesRegex(ValueError,'different jukebox recipe'):
            tt._apply_all(first,None,catch_slider=False,music_metadata=[{**r,'title':'Changed'} for r in records])


if __name__ == '__main__':
    unittest.main()
