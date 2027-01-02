"""The finished 2026 uniforms: packing the painters' pictures and writing them into a kit package. Synthetic data only."""
import json
import os
import struct
import sys
import types
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools'), str(ROOT / 'tools' / 'b81_uniforms')]
import nfl_txtr as T
import pack_final as P
from mod_editor.core import nfl2k5_uniform_art_2026 as U
from mod_editor.core import nfl2k5_uniform_far_2026 as far
from mod_editor.core import nfl2k5_kit_fixes_2026 as kf

WHITE, NAVY, RED = (250, 250, 250, 255), (10, 20, 60, 255), (190, 20, 40, 255)


class Info: stream_tag = 1


real_encode = U.encode


def flat(w, h, *colours):
    """Stripes, one colour after the other."""
    a = np.zeros((h, w, 4), np.uint8)
    for y in range(h): a[y] = colours[y * len(colours) // h]
    return a


def tset(names, w, h, levels, art, stored=None, twins=True):
    """A TSET with one shared plane and a palette per picture ({name: RGBA}, drawings must agree)."""
    every = [n + t for n in names for t in (('', '_mud') if twins else ('',))]; size = (0x18 + 0x24 * len(every) + 0x40 * len(every) + 0x7f) & ~0x7f
    s = bytearray(size); struct.pack_into('<I', s, 4, len(every)); at = 0x18 + 0x24 * len(every); chain = sum((w * h) >> 2 * i for i in range(levels))
    joint, inv = np.unique(np.concatenate([art[n].reshape(-1, 4) for n in names], 1), axis=0, return_inverse=True); plane = inv.reshape(h, w).astype(np.uint8)
    video = U.plane_bytes([plane[::1 << i, ::1 << i] for i in range(levels)], False)
    for i, n in enumerate(every):
        base = 0x18 + i * 0x24; raw = n.encode('utf-16le'); s[at:at + len(raw)] = raw; desc = at + 0x28
        struct.pack_into('<ii', s, base + 4, at - base - 4 + 1, desc - base - 8 + 1)
        struct.pack_into('<6I', s, desc, 0, 0, chain + 1024 * i, 0xB29 | levels << 16 | (w.bit_length() - 1) << 20 | (h.bit_length() - 1) << 24, 0, 0x80000000); at += 0x40
        k = names.index(n.removesuffix('_mud')); p = np.zeros((256, 4), np.int64); p[:len(joint)] = joint[:, 4 * k:4 * k + 4]
        if n.endswith('_mud'): p = kf.wet(p)
        video += p[:, [2, 1, 0, 3]].astype(np.uint8).tobytes()

    class Chunk: system_bytes, kind = size, 'TSET'
    return U.encode(bytes(s) + video, Info, Chunk, stored)


GLOVES = {'glove01': flat(64, 32, WHITE, NAVY), 'glove02': flat(64, 32, NAVY, WHITE)}


def package():
    unif = T.HEADER.pack(b'Unif', 32, 32, 0, 0, 0, 0, 0) + bytes(32)
    return unif + tset(['jersey00'], 128, 64, 4, {'jersey00': flat(128, 64, WHITE, NAVY)}, 30000 // 16 * 16) + b''.join([
        tset(['pants00'], 64, 64, 4, {'pants00': flat(64, 64, WHITE, RED)}), tset(['sleeve00'], 128, 128, 5, {'sleeve00': flat(128, 128, NAVY, WHITE)}),
        tset(['socks00'], 64, 64, 4, {'socks00': flat(64, 64, NAVY)}), tset(['elbowpad01'], 64, 32, 3, {'elbowpad01': flat(64, 32, WHITE)}),
        tset(['glove01', 'glove02'], 64, 32, 3, GLOVES, twins=False), tset(['longsleeve01'], 32, 32, 3, {'longsleeve01': flat(32, 32, WHITE)})])


@pytest.fixture
def small(monkeypatch):
    """No name chunks and no bench picture in the synthetic package."""
    monkeypatch.setattr(P.U.glyphs, 'name_widths', lambda span: [(0, 1)] * 29); monkeypatch.setattr(P, 'FAR', {})
    real = T.parse_chunks

    def padded(data):
        cs = real(data); return cs + [cs[-1]] * (45 - len(cs)) if len(cs) == 8 else cs
    monkeypatch.setattr(P, 'T', type('T7', (), dict(parse_chunks=staticmethod(padded), decode_chunk=staticmethod(T.decode_chunk))))


def deliver(folder, **art):
    folder.mkdir(parents=True, exist_ok=True)
    for n, a in art.items(): Image.fromarray(a).save(folder / f'{n}.png')
    return folder


def pack(tmp_path, old, **art):
    rows, digest, report = P.pack_kit(deliver(tmp_path / 'final' / '99H0', **art), old, tmp_path, '99H0')
    return rows, U.load_sheet('99H0', digest, tmp_path), report


def level0(package, part, name=None):
    i, n = U.PARTS[part]; cs = T.parse_chunks(package); return U.picture(T.decode_chunk(package, cs[i])[0], cs[i], name or n)


def test_a_complete_kit_is_written_exactly_and_a_second_run_changes_nothing(tmp_path, small):
    old = package(); logo = flat(64, 32, WHITE, NAVY); logo[4:9, 10:30] = RED
    sleeve = flat(256, 256, NAVY, WHITE); sleeve[40:90, 40:90] = np.random.default_rng(2).integers(0, 9, (50, 50, 4)) * 9; sleeve[..., 3] = 255
    art = dict(torso=flat(128, 64, WHITE, RED), pants=flat(64, 64, WHITE, NAVY), sleeve=flat(128, 128, RED, WHITE), sleeve256=sleeve, socks00=flat(64, 64, RED), glove02=logo)
    rows, sheet, _ = pack(tmp_path, old, **art); new, info = U.rebuild_kit(old, rows, sheet)
    assert len(new) == len(old) and info['written'] == sorted(set(art) - {'sleeve'}) and not info['kept']
    for part in set(art) - {'sleeve', 'sleeve256'}: assert (level0(new, part) == art[part]).all()
    assert (level0(new, 'sleeve256') == P.load(tmp_path / 'final/99H0/sleeve256.png', 'sleeve256', None)[0]).all()
    assert (level0(new, 'glove01') == GLOVES['glove01']).all()                      # shares its plane with the painted glove02
    assert (level0(new, 'torso', 'jersey00_mud') == kf.wet(art['torso'].reshape(-1, 4).astype(int)).reshape(64, 128, 4)).all()
    a, b = T.parse_chunks(old), T.parse_chunks(new); assert new[b[5].offset:b[5].end_offset] == old[a[5].offset:a[5].end_offset]
    again, info = U.rebuild_kit(new, rows, sheet); assert again is None and info['already'] == len(art) - 1
    small64, _ = U.rebuild_kit(old, rows, sheet, big_sleeve=False); assert (level0(small64, 'sleeve') == art['sleeve']).all()


def test_pictures_that_cannot_share_a_plane_get_their_own(tmp_path):
    old = package(); c = T.parse_chunks(old)[6]; i = np.random.default_rng(5).permutation(2048).reshape(32, 64) % 250
    noisy = np.dstack([i, 255 - i, i // 2, np.full_like(i, 255)]).astype(np.uint8)       # 250 colours, on both halves of glove01
    joint = U.replace(old[c.offset:c.end_offset], {'glove02': noisy}); decoded, _, chunk, notes = joint
    assert notes == ['own plane for glove02'] and (U.picture(decoded, chunk, 'glove02') == noisy).all() and (U.picture(decoded, chunk, 'glove01') == GLOVES['glove01']).all()


def test_a_kit_that_does_not_fit_is_refused(tmp_path, small):
    noise = np.random.default_rng(1).integers(0, 6, (256, 256, 4)).astype(np.uint8) * 40; noise[..., 3] = 255
    rows, sheet, _ = pack(tmp_path, package(), sleeve256=noise, sleeve=noise[::2, ::2])
    with pytest.raises(ValueError, match='short by'): U.rebuild_kit(package(), rows, sheet)


def test_the_last_block_of_a_package_can_change():
    """Kit 36 changes its flip chip, the last block: there is no block behind it to measure from."""
    old = package(); cs = T.parse_chunks(old); n = len(cs) - 1; decoded, info = T.decode_chunk(old, cs[n]); other = bytes(decoded[:-64]) + bytes(64)
    new, _ = U.rebuild_chunks(old, {n: (other, info, cs[n])}); after = T.parse_chunks(new)
    assert len(new) == len(old) and len(after) == len(cs) and T.decode_chunk(new, after[n])[0] == other
    for i in range(1, n): assert T.decode_chunk(new, after[i])[0] == T.decode_chunk(old, cs[i])[0]


def test_a_kit_that_is_a_little_too_big_is_packed_tighter(monkeypatch):
    """Cardinals 00H5 and 00A5 missed 32 bytes: the slower packing makes room, the pictures stay exact, and known widths give the same bytes."""
    real = U.encode; tight = lambda name, w, h, levels, art: (lambda raw: real(*T.decode_chunk(raw, T.parse_chunks(raw)[0]), T.parse_chunks(raw)[0]))(tset([name], w, h, levels, {name: art}))
    old = package()[:T.parse_chunks(package())[0].end_offset] + tight('jersey00', 128, 64, 4, flat(128, 64, WHITE, NAVY)) + tight('pants00', 64, 64, 4, flat(64, 64, WHITE, RED)) \
        + tight('sleeve00', 128, 128, 5, flat(128, 128, NAVY, WHITE)) + tight('socks00', 64, 64, 4, flat(64, 64, NAVY))

    def loose(decoded, info, chunk, stored=None, optimal=False, bits=None):
        a = decoded, info, chunk; raw = real(*a, stored=stored, optimal=optimal, bits=bits); return raw if stored or optimal else real(*a, stored=len(raw) - 32 + 64, bits=U.width(raw))
    monkeypatch.setattr(U, 'encode', loose); cs = T.parse_chunks(old); art = flat(64, 64, WHITE, NAVY); made = U.replace(old[cs[2].offset:cs[2].end_offset], {'pants00': art})[:3]
    new, info = U.rebuild_chunks(old, {2: made}); assert len(new) == len(old) and info['tight'] and info['spare'] >= 0
    after = T.parse_chunks(new); assert (U.picture(T.decode_chunk(new, after[2])[0], after[2], 'pants00') == art).all()
    for i in (1, 3, 4): assert T.decode_chunk(new, after[i])[0] == T.decode_chunk(old, cs[i])[0]
    assert U.rebuild_chunks(old, {2: made}, info['widths'])[0] == new


def border_kit():
    """The kit packages of the last release or of the current build: folder in B81_KIT_PACKAGES."""
    folder = Path(os.environ.get('B81_KIT_PACKAGES', 'none'))
    if not (folder / '04A0.IFF').is_file(): pytest.skip('needs the kit packages, folder in B81_KIT_PACKAGES')
    return folder


def test_a_new_helmet_alone_leaves_every_other_block_of_the_kit_as_it_lies():
    """Jersey and pants are not packed again when neither changes: one second a kit instead of seven. With the modern helmet alone the digits stay byte for byte too."""
    old = (border_kit() / '08H0.IFF').read_bytes(); cs = T.parse_chunks(old); art = U.picture(T.decode_chunk(old, cs[12])[0], cs[12], 'helmet02'); new = art.copy()
    new[100:104, 100:104] = new[60, 100]; recolour, paint = U.pack_picture(art, new); assert paint is None or paint.shape == art.shape; sheet = paint if paint is not None else art
    row = dict(before=U.sha_rgba(art), after=U.sha_rgba(new), recolour=recolour, **({'paint': [0, 0, 256, 256, 0, 0]} if paint is not None else {}))
    out, info = U.rebuild_kit(old, {'helmet_helmet02': row}, sheet, True); assert info['in_place'] and len(out) == len(old)
    ns = T.parse_chunks(out); assert [c.offset for c in ns] == [c.offset for c in cs] and (U.picture(T.decode_chunk(out, ns[12])[0], ns[12], 'helmet02') == new).all()
    assert out[:cs[12].offset] == old[:cs[12].offset] and out[cs[12].end_offset:] == old[cs[12].end_offset:]


def faults(package):
    """(chunk, level, alpha) of every digit whose outermost row or column is not clear."""
    out = []
    for i, c in enumerate(T.parse_chunks(package)):
        if i in U.DIGITS: out += [(i, level, a) for level, a in enumerate(U.digit_border(T.decode_chunk(package, c)[0], c)) if a]
    return out


def test_the_edge_check_finds_the_bar_beside_the_panthers_numbers():
    """Beta 80: the outline of the shoulder digits lies on the first and last row; the game drew it as a pale blue bar across the stripe."""
    old = (border_kit() / '04A0.IFF').read_bytes(); d = U.document(); row = d['kits']['04A0']['digit_arm_8']; c = T.parse_chunks(old)[41]
    soft = np.zeros((32, 32, 4), np.uint8); soft[:] = (0, 133, 202, 0); soft[0:32, 8:24] = (0, 133, 202, 136); soft[2:30, 10:22] = (0, 0, 0, 255)
    span = old[c.offset:c.end_offset]; made = U.replace(span, {'an48': soft} if U.PARTS['digit_arm_8'][1] == 'an48' else {U.PARTS['digit_arm_8'][1]: soft}); assert U.digit_border(made[0], made[2])[0] == 136
    assert row['size'] == 64                                                         # the shipped one is drawn in 64 with its margin


def test_every_digit_of_every_kit_ends_in_clear_texels():
    """All levels, all kits, as the build writes them. Only the digits are built here, not the whole package."""
    folder = border_kit(); d = U.document(); bad = {}; seen = 0
    for kit, rows in d['kits'].items():
        old = (folder / f'{kit}.IFF').read_bytes(); cs = T.parse_chunks(old); sheet = U.load_sheet(kit, d['sheets'].get(kit))
        for part, (i, name) in U.PARTS.items():
            if not part.startswith('digit_'): continue
            decoded, info = T.decode_chunk(old, cs[i]); chunk = cs[i]; row = rows.get(part); now = U.picture(decoded, chunk, name)
            if row and U.sha_rgba(now) == row['before']:
                size = row.get('size', now.shape[1]); art = U.unpack_picture(now, row.get('recolour'), U._paint(sheet, row, (size, size, 4)), size); span = old[chunk.offset:chunk.end_offset]
                if size != now.shape[1]: span = U.encode(*U.build_digit(span, art))
                decoded, info, chunk, _ = U.replace(span, {name: art})
            decoded = U.clear_digit_border(decoded, chunk) or decoded; edge = U.digit_border(decoded, chunk); seen += 1
            if any(edge): bad.setdefault(kit, []).append((part, edge))
    assert seen == 30 * len(d['kits']) and not bad, bad


def test_every_kit_was_built_with_its_present_pictures():
    """The packer drops a kit's widths, and only a build that fits brings them back: a kit without them may be too big (28A14 was, by 11 KB)."""
    d = U.document(); missing = [k for k in sorted(d["kits"]) if set(d["widths"].get(k, {})) - {"names"} != {"big", "small"} or not all(d["widths"][k].values())]
    assert not missing, f"not built since the last packing: {missing}"


def test_the_packer_refuses_a_digit_without_a_margin(tmp_path):
    art = np.zeros((64, 64, 4), np.uint8); art[:] = (0, 133, 202, 0); art[0:64, 20:44] = (0, 133, 202, 136); p = tmp_path / 'digit_arm_8.png'; Image.fromarray(art).save(p)
    with pytest.raises(ValueError, match='touches the edge of its picture'): P.load(p, 'digit_arm_8', (64, 64))
    art[[0, 63], 20:44, 3] = 17; Image.fromarray(art).save(p); got = P.load(p, 'digit_arm_8', (32, 32))[0]                       # a trace is taken away; 64 is allowed where the game has 32
    assert got.shape == (64, 64, 4) and not got[U._ring((64, 64))][:, 3].any() and (got[1:-1, 1:-1] == art[1:-1, 1:-1]).all() and (got[..., :3] == (0, 133, 202)).all()


def test_known_widths_give_the_same_bytes_in_one_try(tmp_path, small, monkeypatch):
    old = package(); torso = flat(128, 64, RED, WHITE); torso[10:30, 20:60] = np.random.default_rng(4).integers(0, 9, (20, 40, 1)) * 20; torso[..., 3] = 255
    rows, sheet, _ = pack(tmp_path, old, torso=torso); new, info = U.rebuild_kit(old, rows, sheet); widths = {'big': info['widths']}; tries = []; real = T.compress_vc_lz
    monkeypatch.setattr(T, 'compress_vc_lz', lambda data, **k: tries.append(k['offset_bits']) or real(data, **k))
    assert U.rebuild_kit(old, rows, sheet, True, widths)[0] == new and tries == [info['widths'][k] for k in ('2', '1', '1')]
    bad = next(b for b in U.WIDTHS if b not in info['widths'].values())
    monkeypatch.setattr(U, 'encode', lambda *a, bits=None, **k: (b'x' * 10 ** 6 if bits == bad else real_encode(*a, bits=bits, **k))); worst = {'big': {k: bad for k in info['widths']}}
    assert U.rebuild_kit(old, rows, sheet, True, worst)[0] == new                       # widths of other pictures: searched again, not refused


def test_a_refused_kit_is_named(monkeypatch, tmp_path):
    from mod_editor.core import nfl2k5_music_archive as A
    import zlib

    class Entry: name_id, size, table_index = zlib.crc32('99H0.IFF'.encode('utf-16le')) & 0xFFFFFFFF, 4, 0

    class Disc:
        archive_entries = [Entry]
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
    disc = tmp_path / 'disc.iso'; disc.write_bytes(b'kit!'); monkeypatch.setattr(U, 'NO_SMALL_C', {}); monkeypatch.setattr(U, '_spans', lambda *a: [(0, 0, 4)])
    monkeypatch.setattr(A, 'Disc', Disc); monkeypatch.setattr(U, 'document', lambda path=None: dict(kits={'99H0': {}}, sheets={})); monkeypatch.setattr(U, 'load_sheet', lambda *a: None)
    monkeypatch.setattr(U, 'rebuild_kit', lambda *a: kf.require(False, 'short by 6624 bytes'))
    with pytest.raises(ValueError, match='99H0.*short by 6624 bytes'): U.apply_to_image(disc)


def test_only_a_kit_the_build_may_leave_out_can_be_missing(monkeypatch, tmp_path):
    """The classic Seamen are a choice of the build; every other kit must be on the disc."""
    from mod_editor.core import nfl2k5_music_archive as A

    class Disc:
        archive_entries = []
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
    disc = tmp_path / 'disc.iso'; disc.write_bytes(b'kit!'); monkeypatch.setattr(U, 'NO_SMALL_C', {}); monkeypatch.setattr(A, 'Disc', Disc)
    assert U.document()['optional'] == ['14A14', '14H14']
    d = dict(kits={'14H14': {}}, sheets={}, optional=['14H14']); monkeypatch.setattr(U, 'document', lambda path=None: d)
    r = U.apply_to_image(disc); assert r['kits'] == {'14H14': dict(absent=True)} and not r['packages_written'] and disc.read_bytes() == b'kit!'
    d['kits']['14H0'] = {}
    with pytest.raises(ValueError, match='14H0: no such kit on this disc'): U.apply_to_image(disc)
    # the historic teams' spare kits come with the 25 more Anniversary moments: without them (the Advanced and Experimental presets, the address table) nobody wears one
    d['kits'] = {'00A9': {}, '14H14': {}}; r = U.apply_to_image(disc, historic=False); assert r['kits'] == {'00A9': dict(absent=True), '14H14': dict(absent=True)}
    with pytest.raises(ValueError, match='00A9: no such kit on this disc'): U.apply_to_image(disc)
    d['kits'] = {'00A0': {}}
    with pytest.raises(ValueError, match='00A0: no such kit on this disc'): U.apply_to_image(disc, historic=False)


@pytest.mark.skipif(not Path(os.environ.get('NFL2K5_RETAIL_ISO', '')).is_file(), reason='needs the retail disc (NFL2K5_RETAIL_ISO)')
def test_the_kits_a_retail_disc_lacks_are_exactly_the_spare_ones():
    import zlib
    from mod_editor.core import nfl2k5_music_archive as A
    with A.Disc(os.environ['NFL2K5_RETAIL_ISO'], descriptors=()) as disc: there = {e.name_id for e in disc.archive_entries}
    d = U.document(); every = {*d['kits'], *(k for ks in U.NO_SMALL_C.values() for k in ks), *(k for pair in d['relief_from'].items() for k in pair)}
    assert {k for k in every if zlib.crc32((k + '.IFF').encode('utf-16le')) not in there} == U.HISTORIC_SPARES | set(d['optional'])


def test_the_build_says_whether_it_added_the_spare_kits(monkeypatch, tmp_path):
    from mod_editor.core import mod_build as B
    got = []; monkeypatch.setattr(B.tt, 'is_disc_image', lambda p: True); monkeypatch.setattr(B, '_xbe_bytes', lambda p: b'program'); monkeypatch.setattr(B, '_uniform_digit_spacing', lambda plan: 'on')
    monkeypatch.setattr(U, 'apply_to_image', lambda *a, **k: got.append(k['historic']) or dict(state='applied', other_art={}, kits={'00A0': {}, '14A14': dict(absent=True), **({} if k['historic'] else {'00A9': dict(absent=True), '00H9': dict(absent=True)})}))
    receipts = [dict(steps=[], result={}), dict(steps=[], result={})]
    for more, receipt in zip((False, True), receipts): B._apply_uniform_art_2026(types.SimpleNamespace(season_2026=True, espn25_more_moments=more), tmp_path, receipt, lambda *a: None)
    assert got == [False, True] and 'user_notes' not in receipts[1]
    assert receipts[0]['user_notes'] == ['Finished 2026 uniforms: 2 spare uniforms of the historic teams are only used with 25 more NFL Moments, so this build leaves them out.']


def test_a_step_the_address_table_leaves_out_must_never_change_the_program(monkeypatch, tmp_path):
    from mod_editor.core import mod_build as B
    assert set(B.PICTURES_ONLY) == {'_apply_uniform_art_2026'} and all(B.PICTURES_ONLY.values())
    program = [b'program']; monkeypatch.setattr(B.tt, 'is_disc_image', lambda p: True); monkeypatch.setattr(B, '_xbe_bytes', lambda p: program[0]); monkeypatch.setattr(B, '_uniform_digit_spacing', lambda plan: 'on')
    monkeypatch.setattr(U, 'apply_to_image', lambda *a, **k: program.__setitem__(0, b'changed') or dict(state='applied', other_art={}, kits={}))
    with pytest.raises(RuntimeError, match='_apply_uniform_art_2026 is marked as writing pictures only, but it changed default.xbe'):
        B._apply_uniform_art_2026(types.SimpleNamespace(season_2026=True), tmp_path, dict(steps=[], result={}), lambda *a: None)
    text = (ROOT / 'mod_editor/core/nfl2k5_cave_manifest.py').read_text(encoding='utf-8')
    assert 'for name, why in build.PICTURES_ONLY.items():' in text and '"left_out_picture_steps": dict(build.PICTURES_ONLY)' in text


def test_other_art_is_kept_and_named(tmp_path, small):
    old = package(); rows, sheet, _ = pack(tmp_path, old, pants=flat(64, 64, NAVY), socks00=flat(64, 64, WHITE)); rows['pants']['before'] = '0' * 64
    new, info = U.rebuild_kit(old, rows, sheet); assert info['kept'] == ['pants'] and info['written'] == ['socks00']
    assert (level0(new, 'pants') == level0(old, 'pants')).all()


@pytest.mark.parametrize('name, art, words', [('glove11', flat(64, 32, RED), 'not a uniform part'), ('pants', flat(64, 32, RED), 'must be 64x64'),
                                              ('socks00', flat(64, 64, (1, 2, 3, 90)), 'transparency'), ('digit2x_arm_0', flat(128, 128, RED), 'not a uniform part')])
def test_a_wrong_file_stops_with_its_name(tmp_path, small, name, art, words):
    with pytest.raises(ValueError, match=words) as e: pack(tmp_path, package(), **{name: art})
    assert f'{name}.png' in str(e.value)


def test_sources_are_checked_and_only_new_art_counts_as_proven(tmp_path):
    folder = deliver(tmp_path / '99H0', digit_jersey_0=flat(64, 64, RED), sleeve=flat(128, 128, RED)); f = str(tmp_path / 'draw.py'); Path(f).write_text('#')
    good = dict(method='shapes', source=f, script=f, cleared=True); write = lambda **d: (folder / 'sources.json').write_text(json.dumps(d))
    write(sleeve=good, digit_jersey_0=good); d = P.load_sources(folder); assert P.proven('sleeve', d['sleeve'])
    assert not P.proven('digit_jersey_0', good) and P.proven('digit_jersey_0', dict(good, reference=f, measured='stroke 9', compare=f)) and P.proven('digit_jersey_0', dict(good, method='font'))
    assert not P.proven('sleeve', None) and not P.proven('sleeve', dict(good, cleared=False)) and not P.proven('sleeve', dict(good, method='rule'))
    for bad, words in ((dict(torso=good), 'no such picture'), (dict(sleeve=dict(good, method='traced')), 'method must be'), (dict(sleeve=dict(good, source='/no/file')), 'does not exist'), (dict(sleeve=dict(good, script='')), 'names no script')):
        write(**bad)
        with pytest.raises(ValueError, match=words): P.load_sources(folder)


def test_sleeve256_needs_the_small_one_too(tmp_path, small):
    with pytest.raises(ValueError, match='needs sleeve.png'): pack(tmp_path, package(), sleeve256=flat(256, 256, RED))


def strip(widths):
    a = np.zeros((32, 1024, 4), np.uint8); a[..., :3] = 200
    for n, w in enumerate(widths, 1): a[4:28, 32 * n:32 * n + w - 1, 3] = 255
    return a


def test_name_letters_are_checked(tmp_path):
    w = [6, 8] + [12] * 27; assert P.check_names('x', strip(w), w)[0] <= 224 and P.name_width('St. Brown', w) == 7 * 12 + 8 + 7
    with pytest.raises(ValueError, match='of 224 columns'): P.check_names('x', strip([6, 8] + [19] * 27), [6, 8] + [19] * 27)
    size, name, wide = P.check_names('x', strip([6, 8] + [16] * 27), [6, 8] + [16] * 27, ['Hurts', 'St. Brown']); assert (size, name) == (7 * 16 + 8 + 7, 'St. Brown') and 'Maddox-Williams' in wide     # another club's player is only noted
    assert 'Hurts' in P.club_surnames('21H0') and P.club_surnames('99H0') is P.LONG_NAMES
    with pytest.raises(ValueError, match='letter A is 11 columns wide'): P.check_names('x', strip(w), [6, 8, 9] + [12] * 26)
    bad = strip(w); bad[9, 3] = 255
    with pytest.raises(ValueError, match='outside the letters'): P.check_names('x', bad, w)
    (tmp_path / 'names_widths.json').write_text(json.dumps(dict(zip(P.GLYPHS, w)))); assert P.load_widths(tmp_path / 'names_widths.json') == w
    (tmp_path / 'names_widths.json').write_text(json.dumps(dict(zip(P.GLYPHS[1:], w))))
    with pytest.raises(ValueError, match='exactly the characters'): P.load_widths(tmp_path / 'names_widths.json')


def bench():
    """An atlas of one grey (no folds), and the four pictures in one colour each; the jersey has its grey collar placeholder."""
    atlas = flat(256, 128, (90, 90, 90, 255)); kit = {1: flat(512, 256, NAVY), 2: flat(512, 256, WHITE), 3: flat(128, 128, RED), 4: flat(64, 64, (0, 120, 40, 255))}
    kit[1][:70, 180:215, :3] = kf.SIDELINE_NECK_GREY; return atlas, kit


def test_letters_open_on_the_right_give_up_their_empty_columns():
    """TREMA YNE: the game has no letter pairs, so only the empty column inside A, Y, T ... can go; closed letters keep theirs."""
    a = np.zeros((32, 1024, 4), np.uint8)
    for n in range(1, 30): a[4:28, 32 * n:32 * n + 10] = 255; a[4:28, 32 * n + 10] = (255, 255, 255, 40)
    w = P.close_gaps(a, [12] * 29); assert {c for c, x in zip(P.GLYPHS, w) if x == 10} == set('AFKLPTVWXY') and set(w) == {10, 12}
    assert P.close_gaps(a, [9] * 29) == [9] * 29 and P.name_width('TREMAYNE', w) == P.name_width('TREMAYNE', [12] * 29) - 6


def test_one_picture_can_be_replaced_and_the_rest_of_the_kit_stays(tmp_path):
    """--replace: the sleeve in both sizes, the small far picture made from it, nothing else; the document's own pictures give the same document."""
    disc = Path(os.environ.get('B81_KIT_PACKAGES', 'none')); kit = '25H0'
    if not (disc / f'{kit}.IFF').is_file(): pytest.skip('needs the kit packages of the last release, folder in B81_KIT_PACKAGES')
    package, rows = (disc / f'{kit}.IFF').read_bytes(), U.document()['kits'][kit]; sheet = U.load_sheet(kit, U.document()['sheets'][kit]); cs = T.parse_chunks(package); out = tmp_path / 'art'; out.mkdir()
    for part, size in (('sleeve', 128), ('sleeve256', 256)):
        index, name = U.PARTS[part]; old = U.picture(T.decode_chunk(package, cs[index])[0], cs[index], name)
        Image.fromarray(U.unpack_picture(old, rows[part].get('recolour'), U._paint(sheet, rows[part], (size, size, 4)), size)).save(tmp_path / f'{part}.png')
    same, digest, _ = P.replace_kit(tmp_path, package, rows, sheet, out, kit); assert digest == U.document()['sheets'][kit]
    assert {p: {k: v for k, v in r.items() if k != 'recolour'} for p, r in same.items()} == {p: {k: v for k, v in r.items() if k != 'recolour'} for p, r in rows.items()}
    for part in ('sleeve', 'sleeve256'):
        a = np.asarray(Image.open(tmp_path / f'{part}.png')).copy(); a[: len(a) // 2, :, :3] = (0, 90, 40); Image.fromarray(a).save(tmp_path / f'{part}.png')
    new = P.replace_kit(tmp_path, package, rows, sheet, out, kit)[0]
    assert {p for p in rows if any(new[p].get(k) != rows[p].get(k) for k in ('before', 'after', 'small', 'big'))} == {'sleeve', 'sleeve256', 'splayer'}
    (tmp_path / 'sleeve256.png').unlink()
    with pytest.raises(ValueError, match='both sizes'): P.replace_kit(tmp_path, package, rows, sheet, out, kit)


def test_a_letter_that_is_no_small_c_becomes_the_capital(monkeypatch):
    """McMILLAN: a closed small c reads MoMILLAN. Only the letters on the list change, with every size of the picture and the width."""
    disc = Path(os.environ.get('B81_KIT_PACKAGES', 'none'))
    if not (disc / '17H3.IFF').is_file(): pytest.skip('needs the kit packages of the last release, folder in B81_KIT_PACKAGES')
    old = (disc / '17H3.IFF').read_bytes(); new = U.capital_for_small_c(old); cs = T.parse_chunks(old); span = lambda b, i: b[cs[i].offset:cs[i].end_offset]
    a, b = (U.glyphs.names_level0(span(x, 43)) for x in (old, new)); rest = np.r_[0:928, 960:1024]
    assert (b[:, 928:960] == a[:, 160:192]).all() and (b[:, rest] == a[:, rest]).all() and len(new) == len(old)
    w, v = ([int(x) for _, x in U.glyphs.name_widths(span(x, 44))] for x in (old, new)); assert v == w[:28] + [w[4]]
    assert all(span(old, i) == span(new, i) for i in range(len(cs)) if i not in (43, 44)) and U.capital_for_small_c(new) is None
    assert U.capital_for_small_c((disc / '17A0.IFF').read_bytes()) is None and U.capital_for_small_c((disc / '04H0.IFF').read_bytes()) is None


def test_the_bench_player_wears_the_finished_pictures():
    atlas, kit = bench(); new = far.compose(atlas, kit); part, u, v = far.load_map(); same = (new == atlas).all(-1)
    assert same[part == 0].all() and same[90:, :127].all() and same[:46, 128:144].all()          # hands, cap and shoes stay
    for k in (3, 4): assert (new[part == k] == kit[k][0, 0]).all(), k
    white = new[part == 2][:, :3]; assert (white == white[0]).all() and (np.abs(white[0].astype(int) - np.array((221, 225, 231))) <= 1).all()   # from 250: below the cloth, or it glows
    hole = same & (part == 1); assert 50 < hole.sum() < 1500 and (new[(part == 1) & ~hole] == np.array(NAVY)).all(-1).mean() > .95
    assert min((part == k).sum() for k in (1, 2, 3, 4)) > 150


def test_bench_cloth_keeps_its_folds():
    one = np.ones((4, 4), np.float32); cloth = lambda c, r: far.shaded(np.full((4, 4, 3), c), one * r)[0, 0].astype(int)
    for colour in (WHITE[:3], NAVY[:3], RED[:3]):
        assert cloth(colour, .9).sum() < cloth(colour, 1).sum() and cloth(colour, 9).max() <= min(255, cloth(colour, 1).max() * 1.05 + 1), colour
    assert (cloth(NAVY[:3], 1) == NAVY[:3]).all() and (cloth(RED[:3], 1) == RED[:3]).all()


def test_the_bench_picture_is_pinned(monkeypatch):
    atlas, kit = bench(); done = far.compose(atlas, kit); state = {b'old': atlas, b'new': done}; n = dict(written=['pants'], already=0, kept=[])
    monkeypatch.setattr(U, '_rebuild_field', lambda package, *a: (None, dict(n))); monkeypatch.setattr(U, 'far_picture', state.get); monkeypatch.setattr(U, 'far_sources', lambda p: kit)
    monkeypatch.setattr(U, 'rebuild_far', lambda p, sources, cap=None: (b'new', far.compose(state[p], sources)))
    row = dict(before=U.sha_rgba(atlas), sources=U.sources_sha(kit), after=U.sha_rgba(done)); rows = {'splayer': dict(big=row, small=row)}
    assert U.rebuild_kit(b'old', rows) == (b'new', dict(n, written=['pants', 'splayer'])) and U.rebuild_kit(b'new', rows) == (None, dict(n, already=1))
    for key in ('before', 'sources'):                                      # another bench picture, or a kit of the user's own: kept and named
        other = {'splayer': dict(big={**row, key: '0' * 64}, small=row)}; assert U.rebuild_kit(b'old', other) == (None, dict(n, kept=['splayer']))
    monkeypatch.setenv('NFL2K5_BUILD_STRICT', '1')                         # a release build stops (a Build page build keeps it and says so)
    with pytest.raises(ValueError, match='as pinned'): U.rebuild_kit(b'old', {'splayer': dict(big={**row, 'after': '0' * 64}, small=row)})


def test_a_filled_stream_keeps_a_spare_byte():
    """The game's unpacker reads one flag byte more when the token count is a multiple of 8 (27H0 with the 128 sleeve hit it)."""
    decoded = bytes(range(102)) + bytes(range(18))           # one match; as 120 single bytes it takes exactly 9 + 15 + 120 = 144

    class Chunk: system_bytes, kind = 64, 'TSET'
    assert len(U.encode(decoded, Info, Chunk, 144)) == 32 + 144


def test_the_step_is_the_last_kit_writer_before_the_disc_is_compacted():
    text = (ROOT / 'mod_editor/core/mod_build.py').read_text(encoding='utf-8'); at = lambda s: text.index('\n    ' + s)
    assert at('_apply_alt_fields(plan') < at('_apply_uniform_art_2026(plan') < at('_apply_captain_patches(plan') < text.index('compacted = _compact_build_disc(')


def test_the_shipped_document_is_complete():
    d = U.document()
    for kit, digest in d['sheets'].items():
        sheet = U.load_sheet(kit, digest)
        for part, row in d['kits'][kit].items():
            if 'paint' in row: x, y, w, h, *_ = row['paint']; assert sheet[y:y + h, x:x + w].shape == (h, w, 4), (kit, part)
    assert {p.stem for p in U.ART.glob('*.png')} == set(d['sheets']) | {'far_map'}


def test_a_new_menu_card_keeps_the_helmet_and_its_outline(tmp_path, monkeypatch):
    import cards_final as C
    keep = np.asarray(Image.open(C.MASK)) > 0; assert keep.shape == (256, 256) and (~keep).sum() == 45387
    rng = np.random.default_rng(6); now = np.dstack([rng.integers(0, 6, (256, 256)) * 40] * 3 + [np.full((256, 256), 255)]).astype(np.uint8); now[:40, 200:, 3] = 0
    (tmp_path / 'cards').mkdir(); (tmp_path / 'layers').mkdir(); Image.fromarray(now).save(tmp_path / 'cards/a.png'); doc = tmp_path / 'pins.json'
    doc.write_text(json.dumps(dict(cards={'unif_h27_0_256': dict(file='a.png', new_rgba_sha256=C.K.sha(now.tobytes()), new_file_sha256='old')}))); monkeypatch.setattr(C, 'PINS', doc); monkeypatch.setattr(C, 'face_mask', lambda shares, now, body: (shares[0], 1.))      # which face mask it is has its own test
    for view in ('jersey', 'pants'): Image.fromarray(flat(1024, 1024, RED)).save(tmp_path / f'layers/27H0_{view}.png')
    C.compose(tmp_path, tmp_path / 'cards', tmp_path / 'out', ['27H0']); new = np.asarray(Image.open(tmp_path / 'out/files/b81unif_unif_h27_0_256.png')); share = np.asarray(Image.open(C.CLOTH[0])); cloth = (~keep | (share == 255)) & (now[..., 3] > 0); assert not (share[~keep]).any() and 400 < (share == 255).sum() < 1100      # the fringe is jersey too
    assert (new[(share == 0) & keep] == now[(share == 0) & keep]).all() and len(np.unique(new[cloth], axis=0)) == 1 and new[cloth][0, 0] > 150 > new[cloth][0, 1]
    line = (tmp_path / 'out/LIST.txt').read_text().splitlines()[1].split(', '); assert line[:2] == ['b81unif_unif_h27_0_256.png', 'old'] and len(line[2]) == 64
    now[0, 0] = 9; Image.fromarray(now).save(tmp_path / 'cards/a.png')
    with pytest.raises(ValueError, match='not the card of the build'): C.compose(tmp_path, tmp_path / 'cards', tmp_path / 'out', ['27H0'])


def test_only_a_mesh_like_the_seahawks_is_taken_out_of_a_card():
    import cards_final as C
    y, x = np.mgrid[:256, :512]; fold = np.dstack([np.sin(x / 40) * .3, np.cos(y / 30) * .3, np.full(x.shape, .9)]); mesh = fold.copy(); mesh[..., 0] += np.where(x // 2 % 2, .3, -.3)
    pack = lambda v: np.dstack([np.round((v / np.linalg.norm(v, axis=2, keepdims=True) + 1) * 127.5), np.full(x.shape, 255)]).astype(np.uint8)
    assert C.calm(pack(fold)) is not None and (C.calm(pack(fold)) == pack(fold)).all(); soft = C.calm(pack(mesh)); fine = lambda a: np.abs(np.diff(a[80:220, 80:180, 0].astype(int), 2, axis=1)).mean()
    assert fine(soft) < .1 * fine(pack(mesh)) and np.abs(soft[80:220, 80:180, 1].astype(int) - pack(fold)[80:220, 80:180, 1]).max() < 12


def test_the_document_has_no_word_the_release_gate_takes_for_binary_data():
    assert max(map(len, U.DATA.read_text(encoding='utf-8').split())) < 4096


def test_no_kit_cuts_a_surname_the_old_letters_showed():
    """Every kit of the document with new letter widths, every surname of the roster: a traded player's name must fit as well."""
    import name_cuts as N
    names = N.every_surname(); assert len(names) > 1000
    bad = {k: w[:3] for k, r in U.document()['kits'].items() if 'names_widths' in r and (w := N.worse(r['names_widths']['before'], r['names_widths']['after'], names))}
    assert not bad
    wide = [6, 8] + [20] * 27; assert N.worse([6, 8] + [10] * 27, wide, ['Maddox-Williams', 'Hurts'])[0][0] == 'Maddox-Williams' and N.worse(wide, wide, names) == []


def test_a_card_takes_only_the_changed_part_of_a_new_helmet(tmp_path):
    import cards_final as C
    y, x = np.mgrid[:1024, :1024]; shell = np.dstack([90 + x // 32, 95 + y // 32, np.full(x.shape, 110), np.where(x < 900, 255, 0)]).astype(np.uint8); logo = shell.copy(); logo[400:520, 300:460, :3] = (200, 30, 40)
    keep = np.ones((256, 256), bool); now = np.asarray(C.K.U.box_reduce(C.K.U.saturate(Image.fromarray(shell, 'RGBA')), 256)).copy(); now[..., :3] = now[..., :3] + 5      # the card's own light is a little brighter
    for a, b, some in ((shell, shell, False), (shell, logo, True)):
        Image.fromarray(a, 'RGBA').save(tmp_path / 'K_helmet_old.png'); Image.fromarray(b, 'RGBA').save(tmp_path / 'K_helmet_new.png')
        card, area = C.new_helmet(tmp_path, 'K', now, now.copy(), keep); assert area.any() == some and (card[~area] == now[~area]).all()
    yy, xx = np.nonzero(area); assert 96 <= yy.min() and yy.max() <= 133 and 71 <= xx.min() and xx.max() <= 118 and card[115, 95, 0] > 180
    assert not C.new_helmet(tmp_path, 'none', now, now, keep)[1].any()


def test_a_letter_strip_with_too_many_soft_colours_is_rounded_only_at_its_edges(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(P.U.glyphs, '_one_txtr', lambda span: (None, None, None, SimpleNamespace(mip_levels=3)))
    rng = np.random.default_rng(1); a = np.zeros((32, 1024, 4), np.uint8); a[..., :3] = 255; a[4:28, 40:900] = (255, 182, 18, 255); a[3, 40:900] = np.c_[np.repeat(rng.integers(200, 256, (860, 1)), 3, 1), rng.integers(1, 255, 860)]
    new, moved = P.fit_names(a, b''); assert 0 < moved <= 16 and (new[4:28] == a[4:28]).all() and ((new[..., 3] > 0) == (a[..., 3] > 0)).all()
    plain = a.copy(); plain[3] = plain[0]; assert P.fit_names(plain, b'')[1] == 0


def test_the_default_kit_wears_the_relief_of_a_club_kit(monkeypatch):
    """Two pictures stand in for the bump maps (their headers are read by a stand-in too). Each is written into its old place, nothing else moves, a second run changes nothing, and another torso is left alone."""
    names = {}; monkeypatch.setattr(T, 'parse_texture', lambda decoded, chunk: types.SimpleNamespace(name=names[len(decoded)]))
    monkeypatch.setattr(U, 'RELIEF', {2: 'pants00', 3: 'sleeve00'}); base = package(); c = T.parse_chunks(base)[3]
    own, club = (base[:c.offset] + tset(['sleeve00'], 128, 128, 5, {'sleeve00': flat(128, 128, *colours)}, 4096) + base[c.end_offset:] for colours in ((NAVY, WHITE), (RED, NAVY, WHITE)))
    names.update({len(T.decode_chunk(own, T.parse_chunks(own)[i])[0]): n for i, n in U.RELIEF.items()}); torso = U.sha_rgba(level0(own, 'torso')); new = U.borrow_relief(own, club, torso); a, b = T.parse_chunks(own), T.parse_chunks(new)
    assert [(c.offset, c.end_offset) for c in a] == [(c.offset, c.end_offset) for c in b] and new[:a[3].offset] == own[:a[3].offset] and new[a[3].end_offset:] == own[a[3].end_offset:]
    assert (level0(new, 'sleeve') == level0(club, 'sleeve')).all() and not (level0(own, 'sleeve') == level0(club, 'sleeve')).all()
    assert U.borrow_relief(new, club, torso) is None and U.borrow_relief(own, club, '0' * 64) is None
    monkeypatch.setattr(U, 'RELIEF', {3: 'bump_sleeve'})
    with pytest.raises(ValueError, match='store it differently'): U.borrow_relief(own, club, torso)


@pytest.mark.parametrize('pairs', [{'36H0': '36H0'}, {'98H0': '18H0'}, {'36H0': '36A0', '36A0': '18H0'}])
def test_a_wrong_relief_list_is_refused(tmp_path, pairs):
    d = json.loads(U.DATA.read_text(encoding='utf-8'))
    for k in ('36H0', '36A0'): d['kits'].setdefault(k, {}).setdefault('torso', next(r['torso'] for r in d['kits'].values() if 'torso' in r))
    (tmp_path / 'd.json').write_text(json.dumps({**d, 'relief_from': pairs}), encoding='utf-8')
    with pytest.raises(ValueError, match='bad relief list'): U.document(tmp_path / 'd.json')


def test_approved_numbers_are_packed_as_approved_or_not_at_all(tmp_path):
    import hashlib
    folder = deliver(tmp_path / 'final' / '99H0', digit_jersey_1=flat(64, 64, RED, WHITE)); yes = tmp_path / 'APPROVED_NUMBERS.json'
    assert P.approved_numbers(yes, tmp_path / 'final', ['99H0']) == set()
    yes.write_text(json.dumps({'99H0': {'digit_jersey_1': hashlib.sha256((folder / 'digit_jersey_1.png').read_bytes()).hexdigest()}, '98H0': {}}))
    assert P.approved_numbers(yes, tmp_path / 'final', ['99H0', '97H0']) == {'99H0'}
    deliver(folder, digit_jersey_2=flat(64, 64, WHITE))
    with pytest.raises(ValueError, match='99H0: not the approved numbers: digit_jersey_2'): P.approved_numbers(yes, tmp_path / 'final', ['99H0'])
    # a later yes for the colour, kept in a list of its own, replaces the kit's older entry
    (tmp_path / 'COORDINATOR_OK.json').write_text(json.dumps({'who': 'colour only', 'kits': {'99H0': {p.stem: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.glob('digit_*.png')}}}))
    assert P.approved_numbers(yes, tmp_path / 'final', ['99H0']) == {'99H0'}


def digit_chunk(rgba, stored=None):
    """A TXTR chunk like the ones of the number digits: name, record, padding."""
    head = bytearray(128); head[0xC:0x10] = b'TXTR'; struct.pack_into('<II', head, 0x10, 0x11, 0x15); head[0x20:0x24] = '48'.encode('utf-16le')
    levels = [rgba[::1 << i, ::1 << i] for i in range(4)]; colours, _ = np.unique(rgba.reshape(-1, 4), axis=0, return_inverse=True)
    find = lambda a: (a.reshape(-1, 1, 4) == colours[None]).all(2).argmax(1).reshape(a.shape[:2]).astype(np.uint8); pixels = U.plane_bytes([find(a) for a in levels], False)
    struct.pack_into('<7I', head, 0x28, 0, 0, len(pixels), 0xB29 | 4 << 16 | 6 << 20 | 6 << 24, 0, 0x80000000, 0x1FFFF); table = np.zeros((256, 4), np.uint8); table[:len(colours)] = colours[:, [2, 1, 0, 3]]

    class Chunk: system_bytes, kind = 128, 'TXTR'
    return U.encode(bytes(head) + pixels + table.tobytes(), Info, Chunk, stored)


def test_a_digit_carries_its_own_spacing_behind_its_record():
    from mod_editor.core import nfl2k5_number_kerning as nk
    span = digit_chunk(flat(64, 64, WHITE, NAVY)); c = T.parse_chunks(span)[0]; decoded, _ = T.decode_chunk(span, c); new = U.with_shift(decoded, c, (3.25, 8))
    assert struct.unpack_from('<2f', new, 0x28 + nk.SHIFT_TENS) == (-3.25 / 64, 8 / 64) and U.with_shift(new, c, (3.25, 8)) == new and U.with_shift(new, c, (0, 0)) == decoded
    assert [i for i in range(len(new)) if new[i] != decoded[i]][0] >= 0x28 + nk.SHIFT_TENS and new[0x28 + nk.SHIFT_ONES + 4:] == decoded[0x28 + nk.SHIFT_ONES + 4:]
    assert (U.picture(new, c, '48') == U.picture(decoded, c, '48')).all()
    used = bytearray(decoded); used[0x60] = 1
    with pytest.raises(ValueError, match='in use'): U.with_shift(bytes(used), c, (1, 1))


def test_a_digit_carries_the_centre_routines_measurements_behind_its_record():
    """b82: with_fields writes the 32 bytes of nfl2k5_number_kerning.FIELDS and replaces the two floats of the spacing before b82."""
    from mod_editor.core import nfl2k5_number_kerning as nk
    span = digit_chunk(flat(64, 64, WHITE, NAVY)); c = T.parse_chunks(span)[0]; decoded, _ = T.decode_chunk(span, c)
    size = nk.FIELDS_END - nk.SHIFT_TENS; fields = bytes(range(1, size + 1))
    new = U.with_fields(decoded, c, fields); assert U.fields_of(new, c) == fields and U.fields_of(decoded, c) == bytes(size)
    assert U.with_fields(new, c, fields) == new and U.with_fields(new, c, bytes(size)) == decoded and (U.picture(new, c, '48') == U.picture(decoded, c, '48')).all()
    assert U.fields_of(U.with_fields(U.with_shift(decoded, c, (3.25, 8)), c, fields), c) == fields                             # the older spacing is replaced
    used = bytearray(decoded); used[0x28 + nk.FIELDS_END] = 1
    with pytest.raises(ValueError, match='in use'): U.with_fields(bytes(used), c, fields)
    with pytest.raises(ValueError, match='in use'): U.with_fields(decoded, c, fields[:-4])


def test_a_kit_too_full_for_the_measurements_lays_its_relief_pictures_anew(monkeypatch):
    """b82: 10A0 (Packers road) had 128 bytes to spare; its digits' measurements need more. The relief pictures behind the digits,
    written in their old places with padding, give room back; every picture, the bench picture too, comes out as pinned (strict)."""
    from mod_editor.core import nfl2k5_number_kerning as nk
    folder = Path(os.environ.get('B81_KIT_PACKAGES', 'none'))
    if not (folder / '10A0.IFF').is_file(): pytest.skip('needs the kit packages, folder in B81_KIT_PACKAGES')
    monkeypatch.setenv('NFL2K5_BUILD_STRICT', '1')
    d = U.document(); read = lambda k: (folder / f'{k}.IFF').read_bytes() if (folder / f'{k}.IFF').is_file() else None
    maps = U.mud_maps(read, d.get('mud', {}), False); muds = {U.MUDDY[n]: maps[U.MUDDY[n]] for n, w in d['wet'].get('10A0', {}).items() if w[0] in U.DISC and U.MUDDY[n] in maps}
    new, info = U.rebuild_kit(read('10A0'), d['kits']['10A0'], U.load_sheet('10A0', d['sheets'].get('10A0')), True, d['widths'].get('10A0'), nk.number_gaps()[0], d['wet'].get('10A0'), muds or None)
    assert new is not None and not info['kept'] and info.get('whole') and info['digits_centred'] == 20


def test_every_finished_kit_carries_the_measurements_of_its_own_digits():
    """b82: a kit whose pictures are the finished ones gets every jersey and shoulder digit measured (nfl2k5_number_kerning.record_fields
    of the picture it wears after this step); a second run leaves it as it is; without a gap nothing is measured."""
    from mod_editor.core import nfl2k5_number_kerning as nk
    d = U.document(); path = Path(os.environ.get('B81_KIT_PACKAGES', 'none')) / '28A0.IFF'
    if not path.is_file(): pytest.skip('needs the kit packages, folder in B81_KIT_PACKAGES')
    old = path.read_bytes(); rows = d['kits']['28A0']
    new, info = U.rebuild_kit(old, rows, U.load_sheet('28A0', d['sheets'].get('28A0')), True, d['widths'].get('28A0'), nk.number_gaps()[0])
    assert new is not None and not info['kept'] and info['digits_centred'] == 20
    cs = T.parse_chunks(new)
    for family, chunks, part in U.CENTRED:
        pictures = {n: U.picture(T.decode_chunk(new, cs[i])[0], cs[i], U.PARTS[f'{part}_{n}'][1]) for n, i in enumerate(chunks)}
        want = nk.record_fields(pictures, family)
        assert [U.fields_of(T.decode_chunk(new, cs[i])[0], cs[i]) for i in chunks] == [want[n] for n in range(10)]
    assert all(not any(U.fields_of(T.decode_chunk(new, cs[i])[0], cs[i])) for i in range(23, 33))                             # helmet digits: none
    assert U.rebuild_kit(new, rows, U.load_sheet('28A0', d['sheets'].get('28A0')), True, d['widths'].get('28A0'), nk.number_gaps()[0])[0] is None


def test_a_wrong_digit_spacing_is_refused(tmp_path):
    d = json.loads(U.DATA.read_text(encoding='utf-8')); good = [[1, 2.5]] * 10
    for kit, rows, ok in (('02H0', good, True), ('02H0', good[1:], False), ('02H0', [[-1, 0]] * 10, False), ('02H0', [[1, 17]] * 10, False), ('08H0', good, False), ('03H0', good, False)):
        (tmp_path / 'd.json').write_text(json.dumps({**d, 'digit_shift': {kit: rows}}), encoding='utf-8')
        if ok: assert U.document(tmp_path / 'd.json')['digit_shift'][kit] == rows and U.digit_shift_clubs(tmp_path / 'd.json') == 'Ravens'; continue
        with pytest.raises(ValueError, match='bad digit spacing'): U.document(tmp_path / 'd.json')


@pytest.mark.parametrize('plan, state', [
    (dict(season_2026=True), 'on'), (dict(season_2026=False), ''),
    (dict(season_2026=True, hires_pack=True, hires_families=('jerseys',)), 'on'),
    (dict(season_2026=True, hires_pack=True, hires_families=('numbers', 'jerseys')), 'hires')])
def test_centred_numbers_stand_back_when_hires_numbers_are_chosen(plan, state):
    """b82: every season 2026 build centres the finished uniforms' numbers, unless the Hi-res numbers pin the drawing code."""
    from mod_editor.core import mod_build as M
    p = M.BuildPlan(source='a.iso', target='b.iso', **plan)
    assert M._uniform_digit_spacing(p) == state; note = M.uniform_digit_spacing_note(p)
    assert ("keep the game's own placement" in note) if state == 'hires' else note == ''


def test_a_broken_kit_says_its_name_from_the_worker(tmp_path):
    disc = tmp_path / "disc.iso"; disc.write_bytes(bytes(128))
    with pytest.raises(ValueError, match="^04H0: "): U._kit_job(("04H0", str(disc), [(32, 0, 64)], {"torso": {}}, None, None, True, None, None, None))


def test_a_kit_across_two_places_is_written_and_read_back(tmp_path):
    import hashlib
    disc = tmp_path / "disc.iso"; disc.write_bytes(bytes(range(100))); spans = [(80, 0, 10), (20, 10, 25)]
    old = U._read_spans(disc, spans); assert old == bytes(range(80, 90)) + bytes(range(20, 35))
    with pytest.raises(ValueError, match="changed underneath"): U._write_spans(disc, spans, "0" * 64, bytes(25))
    with pytest.raises(ValueError, match="size"): U._write_spans(disc, spans, hashlib.sha256(old).hexdigest(), bytes(24))
    assert disc.read_bytes() == bytes(range(100))
    U._write_spans(disc, spans, hashlib.sha256(old).hexdigest(), b"n" * 25); now = disc.read_bytes()
    assert now[80:90] == b"n" * 10 and now[20:35] == b"n" * 15 and now[:20] + now[35:80] + now[90:] == bytes(range(20)) + bytes(range(35, 80)) + bytes(range(90, 100))


@pytest.mark.skipif(not os.environ.get("B81_KIT_PACKAGES"), reason="needs the kit packages of the disc (B81_KIT_PACKAGES)")
def test_kits_packed_side_by_side_are_the_same_bytes(tmp_path, monkeypatch):
    """The step packs several kits at once (a full run on one processor took 70 minutes); order and bytes on the disc may not depend on how many."""
    import types, zlib
    from mod_editor.core import nfl2k5_music_archive as A
    kits = ["04H0", "09A9", "21H0"]; raw = [(Path(os.environ["B81_KIT_PACKAGES"]) / f"{k}.IFF").read_bytes() for k in kits]
    at = [sum(map(len, raw[:i])) for i in range(len(raw))]
    entries = [types.SimpleNamespace(name_id=zlib.crc32((k + ".IFF").encode("utf-16le")) & 0xFFFFFFFF, size=len(b), table_index=i) for i, (k, b) in enumerate(zip(kits, raw))]

    class Disc:
        def __init__(self, path, descriptors=()): self.path, self.archive_entries = path, entries
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read_entry_range(self, e, lo, size): return Path(self.path).read_bytes()[at[e.table_index] + lo:at[e.table_index] + lo + size]
    monkeypatch.setattr(A, "Disc", Disc); monkeypatch.setattr(U, "NO_SMALL_C", {}); monkeypatch.setattr(U, "_spans", lambda disc, e: [(at[e.table_index], 0, e.size)])
    d = dict(U.document(), relief_from={}); d["kits"] = {k: d["kits"][k] for k in kits}; monkeypatch.setattr(U, "document", lambda path=None: d)
    done = []
    for count in (1, 3):
        f = tmp_path / f"{count}.iso"; f.write_bytes(b"".join(raw)); said = []
        r = U.apply_to_image(f, count=count, progress=lambda *a: said.append(a)); done.append((f.read_bytes(), r))
        assert r["packages_written"] == 3 and [s[1] for s in said] == [0, 1, 2, 3] and said[-1][2] == 3
        assert U.apply_to_image(f, count=count)["packages_written"] == 0
    assert done[0] == done[1] and done[0][0] != b"".join(raw)


def test_the_arm_number_moves_only_from_the_place_it_must_have(monkeypatch):
    package = bytearray(struct.pack("<4sI", b"Unif", 80) + bytes(200)); package[U.PLACE_AT] = 4; package = bytes(package)
    monkeypatch.setattr(U.T, "parse_chunks", lambda _b: [types.SimpleNamespace(kind="Unif")])
    moved = U.number_place(package, [4, 1]); assert moved[U.PLACE_AT] == 1 and len(moved) == len(package) and sum(a != b for a, b in zip(moved, package)) == 1
    assert U.number_place(moved, [4, 1]) is None
    with pytest.raises(ValueError, match="arm number place"): U.number_place(package, [0, 1])


def test_the_arm_numbers_that_stand_elsewhere_in_2026():
    """Project rule, 12/23, from dated photos: Lions 09x2 on top of the shoulder (it lay on the band), Commanders on the sleeve below the swoosh, like Colts and Raiders.
    12/25, from photos of 2009: the Saints of 2006 to 2016 on top of the shoulder (it lay on the swoosh and the lily of the sleeve)."""
    assert U.document()["number_place"] == {"09A2": [4, 1], "09H2": [4, 1], "17A6": [4, 1], "17H6": [4, 1], "29A0": [1, 3], "29A9": [1, 3], "29H0": [1, 3], "29H9": [1, 3]}


@pytest.mark.parametrize('w, h', [(256, 128), (128, 128), (64, 256), (8, 2), (1, 4), (1, 1)])
def test_pictures_are_unpacked_as_pixel_by_pixel(w, h):
    raw = np.random.default_rng(w * h).integers(0, 256, w * h, np.uint8).tobytes()
    video = raw + bytes(1024); t = dict(pixel=0, palette=len(raw), width=w, height=h, mips=1, linear=False)
    assert U.planes(video, t)[0].tobytes() == T.unswizzle_2d(raw, w, h, 1)


def test_known_tries_of_the_name_letters_are_left_out(monkeypatch):
    """12/23: 65 kits tried six times to squeeze the letters into the old place, 13 seconds each, before taking the other way."""
    source = """def compile_names_rgba(span, art):
    for p in _names_palettes(art):
        seen.append(p)
        if p == span: return p, {}
    raise ValueError('2026 glyph fixes: the nameplate strip does not fit its stored span')"""
    seen = []; monkeypatch.setattr(U.glyphs, 'seen', seen, raising=False); monkeypatch.setattr(U.glyphs, '_names_palettes', lambda levels: iter('abcd'))
    made = {}; exec(source, made); monkeypatch.setattr(U.glyphs, 'compile_names_rgba', types.FunctionType(made['compile_names_rgba'].__code__, vars(U.glyphs)))
    assert U._letters('c', None)[0] == 'c' and seen == list('abc'); seen.clear()
    assert U._letters('c', None, 2)[0] == 'c' and seen == ['c']
    with pytest.raises(ValueError, match='does not fit its stored span'): U._letters('c', None, -1)
    assert seen == ['c']
    assert vars(U.glyphs)['_names_palettes'](0).__next__() == 'a'                       # the letter module itself stays as it was


ROOM_ONLY = {'21A14', '21H14'}


def test_only_the_named_kits_keep_their_bench_picture():
    """12/23: two Ravens kits of 2012 get today's shield on collar and trousers, their bench picture is no 256 colour picture and stays. 12/24: so does the Denver home kit of 2012 to 2023 (08H9), which the NFL Moments step builds with one. 12/25: and the Saints of 2006 to 2016 (17H6, 17A6), whose bench picture never had the patch that came off the jersey. Any other kit with a new jersey has one."""
    kits = U.document()['kits']; without = {k for k, r in kits.items() if r.keys() & P.FAR.keys() and 'splayer' not in r}
    room = {k for k in without if not {p for p, r in kits[k].items() if p in P.FAR and 'paint' in r}}      # 12/25: only made room for the mud (tools/b81_uniforms/mud_room.py), a dry colour moves at most 12 of 255
    assert P.KEEP_BENCH == {'02A1', '02H1', '08H9', '17A6', '17H6'} and without - room <= P.KEEP_BENCH and room <= ROOM_ONLY


def test_what_does_not_fit_with_the_fast_packing_is_packed_tightly_by_itself():
    """12/23: the final trouser fabric, borrowed by kit 36, was 2 percent too large with the fast packing and stopped the whole build. No list of kits: any picture in any fixed place."""
    rng = np.random.default_rng(4); small = rng.integers(0, 6, (64, 64)); a = np.zeros((128, 128, 4), np.uint8); a[..., 3] = 255
    a[..., 0] = np.kron(small, np.ones((2, 2), int)) * 40; a[::7, :, 1] = 90; a[:, ::5, 2] = 200
    raw = tset(['sleeve00'], 128, 128, 5, {'sleeve00': a}); c = T.parse_chunks(raw)[0]; decoded, info = T.decode_chunk(raw, c)
    fast, tight = (len(U.encode(decoded, info, c, optimal=o)) - 32 for o in (False, True)); assert tight < fast
    made = U.encode(decoded, info, c, tight); assert len(made) - 32 == tight and T.decode_chunk(made, T.parse_chunks(made)[0])[0] == decoded
    assert U.encode(decoded, info, c, fast) == U.encode(decoded, info, c)                     # what fits keeps the bytes of the fast packing
    with pytest.raises(ValueError, match='needs'): U.encode(decoded, info, c, tight - 16)


# The fabric of the lending kits the full run below was last made with. Another fabric: run it again (B81_LAB_DISC, B81_RETAIL_DISC), then put the new values here.
PROVEN_FABRIC = {'18H0 bump_jersey': '5c849aa8cbbfef73259bf071079754045f084f1ba0bf11a6263bff1d8522f6b0',
                 '18H0 bump_sleeve': '69bd01c59adf65080323651b57e78d04f8ccc49617d6caa17482e4e53b4b3243',
                 '18H0 bump_pants': 'ea71ce49c707060bcdcca745c97ae753654f36eee79fd46d93f7a77a6a606ef4'}


def test_borrowed_fabric_is_the_one_the_full_run_was_made_with():
    from mod_editor.core import nfl2k5_relief_2026 as R
    lend = set(U.document()['relief_from'].values())
    assert {f"{r['selector']} {r['slot']}": r['after_sha256'] for r in R.relief_b81u()['slots'] if r['selector'] in lend} == PROVEN_FABRIC


@pytest.mark.skipif(not (os.environ.get('B81_LAB_DISC') and os.environ.get('B81_RETAIL_DISC')), reason='needs a finished disc (B81_LAB_DISC) and the retail disc (B81_RETAIL_DISC); 15 to 60 minutes and 6 GB')
def test_every_kit_takes_the_finished_art_after_the_final_fabric(tmp_path):
    """The two steps as in a build, on a copy: today's fabric on every kit, then the finished art. No kit may stop it, keep other art or miss its borrowed fabric; a second run writes nothing."""
    import hashlib, shutil, zlib
    from mod_editor.core import nfl2k5_relief_2026 as R, nfl2k5_music_archive as A
    disc = tmp_path / 'lab.iso'; shutil.copyfile(os.environ['B81_LAB_DISC'], disc); disc.chmod(0o644); retail = os.environ['B81_RETAIL_DISC']
    name = lambda k: zlib.crc32((k + '.IFF').encode('utf-16le')) & 0xFFFFFFFF; rows = {}
    for r in R.relief_b81u()['slots']: rows.setdefault(r['selector'], []).append(r)
    with A.Disc(disc, descriptors=()) as d, A.Disc(retail, descriptors=()) as o:                # a map the fabric step does not know (an earlier fabric) gives way to the game's own first
        here, there = ({e.name_id: e for e in x.archive_entries} for x in (d, o)); back = []
        for k, places in rows.items():
            a, b = here[name(k)], there[name(k)]; old, first = d.read_entry_range(a, 0, a.size), o.read_entry_range(b, 0, b.size); new = bytearray(old)
            for r in places:
                at, n = r['offset'], r['length']
                if R.state_of(r, old)[0] == 'other': new[at:at + n] = first[at:at + n]
            back.append((U._spans(d, a), old, bytes(new)))
    for spans, old, new in back:
        if new != old: U._write_spans(disc, spans, hashlib.sha256(old).hexdigest(), new)
    fabric = R.apply_relief_b81u(disc, lambda: retail); assert fabric['maps_on_disc'] == fabric['maps_total'] and not fabric['skipped_slots']
    first = U.apply_to_image(disc); assert first['state'] == 'applied'
    with A.Disc(disc, descriptors=()) as d:
        by = {e.name_id: e for e in d.archive_entries}; read = lambda k: d.read_entry_range(by[name(k)], 0, by[name(k)].size)
        wordless = {}        # commanders_uniforms wrote after the finished art: the 1993-1994 helmet lost REDSKINS on its bumper. These two pictures only, by checksum
        for kit in ('29H1', '29A1'):
            raw = read(kit); cs = T.parse_chunks(raw)
            for part, want in (('helmet_helmet00', '51a3de4f765d07fdc811ccf08f1283ac18177875b1c790637b2e8b330e343150'), ('helmet_helmet02', 'd0723a852a9b1db52b06a9baeb854f3cf034084afe500c175c8f7e1201a0721d')):
                i, label = U.PARTS[part]
                if U.sha_rgba(U.picture(T.decode_chunk(raw, cs[i])[0], cs[i], label)) == want: wordless.setdefault(kit, []).append(part)
        assert (first['other_art'] or {}) == wordless
        for kit, source in U.document()['relief_from'].items():
            a, b = read(kit), read(source)
            for i in U.RELIEF: assert T.decode_chunk(a, T.parse_chunks(a)[i])[0] == T.decode_chunk(b, T.parse_chunks(b)[i])[0], (kit, i)
    assert U.apply_to_image(disc)['packages_written'] == 0


def test_the_jaguars_step_leaves_the_new_menu_cards_alone():
    """It painted a second, larger head over the card drawn from the finished kit (12/23). Its list must name exactly the two pictures of the pins file."""
    from mod_editor.core import nfl2k5_jaguars_logo_2026 as J
    rows = json.loads((ROOT / 'data' / 'nfl2k5_b81_uniform_cards.json').read_text(encoding='utf-8'))['cards']
    assert J.NEW_CARDS == {rows[f'unif_{side}12_0_256']['stored_rgba_sha256'] for side in 'ah'}
    assert not J.is_new_card(np.zeros((256, 256, 4), np.uint8))


def test_the_data_file_stays_below_the_release_limit_and_names_every_colour_list_once():
    """The release check takes no text file above 8 MB (12/23: it was 11.4 MB, with most lists in it twice)."""
    import re
    limit = eval(re.search(r'^MAX_RELEASE_FILE_BYTES = ([\d* ]+)$', (U.ROOT / 'packaging/check_2k5_mod_studio_release.py').read_text(encoding='utf-8'), re.M)[1])
    raw = json.loads(U.DATA.read_text(encoding='utf-8')); lists = [json.dumps(x) for x in raw['recolours']]
    used = {r['recolour'] for parts in raw['kits'].values() for r in parts.values() if 'recolour' in r}
    assert U.DATA.stat().st_size <= limit and len(set(lists)) == len(lists) and used == set(range(len(lists)))
    done = U.document(); assert 'recolours' not in done and all(isinstance(r['recolour'], list) for parts in done['kits'].values() for r in parts.values() if 'recolour' in r)


@pytest.mark.parametrize('kit', ['17H6', '17A6'])
def test_the_older_saints_jersey_has_no_patch_of_this_season(kit):
    """12/25: the uniform of 2006 to 2016 had taken over the 60 of 2026 beside the shield. Where it was, the right half of the collar mirrors the left, and below it is plain cloth."""
    file = Path(os.environ.get('B81_KIT_PACKAGES', 'none')) / f'{kit}.IFF'
    if not file.is_file(): pytest.skip('needs the kit packages, folder in B81_KIT_PACKAGES')
    d = U.document(); raw = file.read_bytes()
    new = U._kit_job((kit, str(file), [(0, 0, len(raw))], d['kits'][kit], d['sheets'][kit], None, True, d['widths'].get(kit), d['number_place'].get(kit), None, d['wet'].get(kit)))[0] or raw
    c = T.parse_chunks(new)[1]; shirt = U.picture(T.decode_chunk(new, c)[0], c, 'jersey00')[..., :3]
    x = np.arange(168, 188); assert (shirt[73:90, x] == shirt[73:90, 323 - x]).all()
    assert len(np.unique(shirt[82:90, 172:188].reshape(-1, 3), axis=0)) == 1


@pytest.mark.parametrize('bad', [-1, 10 ** 6, True, '0'])
def test_a_wrong_colour_list_number_is_refused(tmp_path, bad):
    raw = json.loads(U.DATA.read_text(encoding='utf-8')); next(r for parts in raw['kits'].values() for r in parts.values() if 'recolour' in r)['recolour'] = bad
    p = tmp_path / 'd.json'; p.write_text(json.dumps(raw)); 
    with pytest.raises(ValueError, match='bad recolour number'): U.document(p)


@pytest.mark.skipif(not os.environ.get('NFL2K5_RETAIL_ISO'), reason='needs the retail disc (NFL2K5_RETAIL_ISO)')
def test_a_kit_with_other_pictures_and_no_room_stays_whole_and_is_named(monkeypatch):
    """12/23: the Experimental preset on the original disc stopped after 53 minutes at 23A0, "short by 24656 bytes". Its jersey and pants are not the
    ones of the SOFTDRINK project, so they stay, and the new gloves no longer fit beside them. A release build still stops.
    b82: the relief pictures behind the digits give room back (rebuild_chunks, ``whole``), so the new gloves fit now; the kit still stays
    whole because its jersey and pants are someone else's, and only those are named (the gloves there are the game's own, the ones the
    art was made for). A release build stops at the step's end on the named pictures (apply_to_image), no longer on the room."""
    import zlib
    from mod_editor.core import nfl2k5_music_archive as A
    kit, disc, d = '23A0', os.environ['NFL2K5_RETAIL_ISO'], U.document()
    with A.Disc(disc, descriptors=()) as image:
        entry = next(e for e in image.archive_entries if e.name_id == zlib.crc32((kit + '.IFF').encode('utf-16le')) & 0xFFFFFFFF); spans = U._spans(image, entry)
    job = (kit, disc, spans, d['kits'][kit], d['sheets'].get(kit), None, True, d.get('widths', {}).get(kit), d.get('number_place', {}).get(kit), None)
    monkeypatch.setenv('NFL2K5_BUILD_STRICT', '0'); new, note, _ = U._kit_job(job)
    assert new is None and note['whole_kit_kept'] and note['written'] == [] and {'torso', 'pants'} <= set(note['kept'])
    assert not {'glove01', 'glove02', 'glove03', 'glove04', 'wristband01', 'wristband02'} & set(note['kept'])
    monkeypatch.setenv('NFL2K5_BUILD_STRICT', '1'); assert U._kit_job(job)[:2] == (new, note)
    source = (ROOT / 'mod_editor/core/nfl2k5_uniform_art_2026.py').read_text(encoding='utf-8')
    assert 'kf.require(not (other and build_steps.strict()), "these pictures are not the ones the finished art was made for: "' in source


def test_all_or_nothing_per_kit(tmp_path, small, monkeypatch):
    """12/23, decision: no mixed uniforms. One picture that is not the expected one, and the whole kit stays as it was and is named."""
    old = package(); disc = tmp_path / 'kit.bin'; disc.write_bytes(old)
    def job(rows, sheet):
        monkeypatch.setattr(U, 'load_sheet', lambda *a: sheet); return U._kit_job(('04H0', str(disc), [(0, 0, len(old))], rows, None, None, True, None, None, None))
    rows, sheet, _ = pack(tmp_path, old, pants=flat(64, 64, NAVY), socks00=flat(64, 64, WHITE))
    new, note, _ = job(rows, sheet); assert (level0(new, 'socks00') == flat(64, 64, WHITE)).all() and note['written'] == ['pants', 'socks00'] and not note['kept']
    rows['pants']['before'] = '0' * 64
    new, note, _ = job(rows, sheet); assert new is None and note == dict(written=[], already=0, kept=['pants'], whole_kit_kept=True)


def test_the_build_names_the_kits_that_stay(monkeypatch, tmp_path):
    from mod_editor.core import mod_build as B
    monkeypatch.setattr(B.tt, 'is_disc_image', lambda p: True); monkeypatch.setattr(B, '_xbe_bytes', lambda p: b'program'); monkeypatch.setattr(B, '_uniform_digit_spacing', lambda plan: 'on')
    monkeypatch.setattr(U, 'apply_to_image', lambda *a, **k: dict(state='applied', kits={}, other_art={'04H0': ['pants'], '00A0': ['torso', 'socks00']}))
    receipt = dict(steps=[], result={}); B._apply_uniform_art_2026(types.SimpleNamespace(season_2026=True, espn25_more_moments=True), tmp_path, receipt, lambda *a: None)
    assert receipt['user_notes'] == ['Finished 2026 uniforms: 2 uniforms on this disc are not the ones the new art was made for (it needs the SOFTDRINK project). '
                                     'Each of them stays completely as it was: 00A0, 04H0.']


def test_packing_some_kits_again_keeps_every_other_kit_and_its_colour_lists(tmp_path, monkeypatch):
    """12/23: a partial pack read the old rows as numbers and stored the numbers as if they were lists; every other kit would have failed to build."""
    data, art = tmp_path / 'd.json', tmp_path / 'art'; data.write_bytes(U.DATA.read_bytes()); before = U.document(); kit = '15H0'

    class Same:                                    # hands back the kit's own rows: the packing itself is not the point here
        def __init__(self, *a): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def map(self, *a): return [(before['kits'][kit], before['sheets'].get(kit), [])]
    monkeypatch.setattr(P, 'ProcessPoolExecutor', Same); (tmp_path / 'final' / kit).mkdir(parents=True); (tmp_path / f'{kit}.IFF').write_bytes(b'')
    P.main(tmp_path / 'final', tmp_path, [kit], data, art); after = U.document(data)
    assert after['kits'] == before['kits'] and after['sheets'] == before['sheets'] and {**after['widths'], kit: before['widths'].get(kit)} == {**before['widths'], kit: before['widths'].get(kit)}
    assert all(isinstance(c, list) for c in json.loads(data.read_text(encoding='utf-8'))['recolours'])
    with pytest.raises(ValueError, match='a recolour is a number'): P.write_document(json.loads(U.DATA.read_text(encoding='utf-8')), data)


def muddy(noise=40):
    """The synthetic kit with white trousers and a real smudge: 40 shades under one dry colour."""
    old = package(); c = T.parse_chunks(old)[2]; dry = flat(64, 64, WHITE, RED); wet = kf.wet(dry.reshape(-1, 4).astype(int)).reshape(64, 64, 4).astype(np.uint8)
    wet[4:28, 10:50, :3] -= (np.arange(40) * 3)[None, :, None].astype(np.uint8); span = old[c.offset:c.end_offset]
    made = U.encode(*U.replace(span, {'pants00': dry, 'pants00_mud': wet})[:3]); return old[:c.offset] + made + old[c.end_offset:], wet


def wet_rows_of(old, new, name, how):
    """The row the authoring tool would write."""
    i = U.WET[name]; a, b = T.parse_chunks(old)[i], T.parse_chunks(new)[i]; made, _ = U.with_wet(T.decode_chunk(old, a)[0], a, (*T.decode_chunk(new, b), b), {name: [how, '']})
    return {name: [how, U.sha_rgba(U.picture(made[0], made[2], name + '_mud'))]}


def test_mud_keeps_its_smudges_under_a_new_drawing(tmp_path, small):
    old, wet = muddy(); art = flat(64, 64, WHITE, NAVY); rows, sheet, _ = pack(tmp_path, old, pants=art, socks00=flat(64, 64, RED)); plain, _ = U.rebuild_kit(old, rows, sheet)
    row = wet_rows_of(old, plain, 'pants00', 'mud') | wet_rows_of(old, plain, 'socks00', 83); new, info = U.rebuild_kit(old, rows, sheet, wet=row)
    assert (level0(new, 'pants') == art).all() and (level0(new, 'socks00') == flat(64, 64, RED)).all() and 'pants00_mud' in info['written'] and 'wet_left' not in info
    assert (np.abs(level0(new, 'pants', 'pants00_mud')[:28].astype(int) - wet[:28]).max() <= 2) and (np.abs(level0(new, 'pants', 'pants00_mud')[40:, :, :3].astype(int) - np.array(NAVY[:3]) * .93).max() <= 1)
    assert (level0(new, 'socks00', 'socks00_mud')[..., :3] == (np.array(RED[:3]) * 83 + 50) // 100).all()
    a, b = T.parse_chunks(plain), T.parse_chunks(new)
    for i in (1, 3, 5, 6, 7): assert plain[a[i].offset:a[i].end_offset][32:] == new[b[i].offset:b[i].end_offset][32:] or T.decode_chunk(plain, a[i])[0] == T.decode_chunk(new, b[i])[0]
    assert U.rebuild_kit(new, rows, sheet, wet=row)[0] is None                       # a second run changes nothing


def test_a_wet_picture_without_new_art_is_written_too(tmp_path, small):
    old = package(); row = wet_rows_of(old, old, 'socks00', 60); new, info = U.rebuild_kit(old, {}, wet=row)
    assert info['written'] == ['socks00_mud'] and (level0(new, 'socks00') == level0(old, 'socks00')).all() and (level0(new, 'socks00', 'socks00_mud')[..., :3] == (np.array(NAVY[:3]) * 60 + 50) // 100).all()


def test_smudges_lost_in_an_older_version_are_named_and_stop_a_release_build(tmp_path, small, monkeypatch):
    old, _ = muddy(); rows, sheet, _ = pack(tmp_path, old, pants=flat(64, 64, NAVY, WHITE)); plain, _ = U.rebuild_kit(old, rows, sheet); row = wet_rows_of(old, plain, 'pants00', 'mud')
    monkeypatch.setattr(U.build_steps, 'strict', lambda: False); again, info = U.rebuild_kit(plain, rows, sheet, wet=row); assert again is None and info['wet_left'] == ['pants00']
    monkeypatch.setattr(U.build_steps, 'strict', lambda: True)
    with pytest.raises(ValueError, match='wet picture'): U.rebuild_kit(plain, rows, sheet, wet=row)
    with pytest.raises(ValueError, match='wet picture'): U.rebuild_kit(old, rows, sheet, wet={'pants00': ['mud', '0' * 64]})


def test_a_kit_that_keeps_its_own_pictures_keeps_its_wet_ones(tmp_path, small):
    old, _ = muddy(); rows, sheet, _ = pack(tmp_path, old, pants=flat(64, 64, NAVY, WHITE)); own = package(); rows['pants']['before'] = '0' * 64
    assert U.rebuild_kit(own, rows, sheet, wet={'pants00': [93, '0' * 64], 'socks00': [83, '0' * 64]})[0] is None


@pytest.mark.parametrize('row', [{'pants00': ['mud']}, {'pants00': ['soup', '0' * 64]}, {'pants00': [20, '0' * 64]}, {'glove01': [93, '0' * 64]}, {'pants00': ['mud', '0' * 64, 256]}])
def test_a_wrong_wet_row_is_refused(tmp_path, row):
    d = json.loads(U.DATA.read_text()); d['wet'] = {'08A0': row}; f = tmp_path / 'd.json'; f.write_text(json.dumps(d))
    with pytest.raises(ValueError, match='wet pictures'): U.document(f)


def test_a_console_with_64_mb_gets_the_bench_picture_in_256_colours(monkeypatch):
    y, x = np.indices((64, 128)); art = np.dstack([x * 2, y * 3, (x + y), np.full((64, 128), 255)]).astype(np.uint8); art[:20, :30] = NAVY; levels = [art, art[::2, ::2]]
    head = bytearray(128); head[0xC:0x10] = b'TXTR'; struct.pack_into('<II', head, 0x10, 0x11, 0x1D); head[0x20:0x2E] = 'splayer'.encode('utf-16le')
    struct.pack_into('<6I', head, 0x30, 0, 0, 0, 0x29 | 6 << 8 | 2 << 16 | 7 << 20 | 6 << 24, 0, 0x80000000)
    class Chunk: system_bytes, kind = 128, 'TXTR'
    raw = b''.join(T.swizzle_2d(a[..., [2, 1, 0, 3]].tobytes(), a.shape[1], a.shape[0], 4) for a in levels); old = U.encode(bytes(head) + raw, Info, Chunk) + T.HEADER.pack(b'End ', 32, 32, 0, 0, 0, 0, 0) + bytes(32)
    monkeypatch.setattr(far, 'CHUNK', 0); new = U.bench_in_256(old); assert len(new) == len(old) and U.bench_in_256(new) is None
    c = T.parse_chunks(new)[0]; d, _ = T.decode_chunk(new, c); t = T.parse_texture(d, c); assert (t.format_name, t.width, t.height, t.mip_levels, t.palette_offset) == ('P8', 128, 64, 2, 128 * 64 + 64 * 32) and len(d) == 128 + 128 * 64 + 64 * 32 + 1024
    q = U.textures(d, c)[0]; v = d[128:]; seen = [U.palette(v, q)[p] for p in U.planes(v, q)]; assert all(np.abs(a.astype(int) - b).max() <= 16 for a, b in zip(levels, seen)) and (seen[0][:20, :30] == NAVY).all()


def test_only_the_64_mb_version_changes_its_bench_picture(tmp_path, small, monkeypatch):
    old = package(); monkeypatch.setattr(U, 'bench_in_256', lambda p: p + b'light'); rows, sheet, _ = pack(tmp_path, old, pants=flat(64, 64, NAVY, WHITE)); plain = U.rebuild_kit(old, rows, sheet)[0]; new, info = U.rebuild_kit(old, rows, sheet, big_sleeve=False)
    assert not plain.endswith(b'light') and new == plain + b'light' and info['written'] == ['pants', 'splayer in 256 colours']


def test_mud_beside_the_most_frequent_colour_is_mud():
    """A black shoe: the leather is one colour in rain and mud, the smudges lie on the sole. Taken for a flat picture it would lose them."""
    import wet_rows as R
    shoe = flat(64, 64, NAVY, NAVY, NAVY, (120, 120, 120, 255)); wet = kf.wet(shoe.reshape(-1, 4).astype(int)).reshape(64, 64, 4).astype(np.uint8); assert not R.smudged(shoe, wet)
    wet[50:62, :60, :3] = np.array([118, 116, 115]) - (np.arange(60) // 3 * 6)[None, :, None] * np.array([[[0.9, 0.95, 1]]]); assert R.smudged(shoe, wet)
    hem = flat(64, 64, WHITE, WHITE, WHITE, (249, 250, 250, 255)); wet = (hem * np.array([.93, .93, .93, 1])).astype(np.uint8); wet[48:, :, :3] = 150; assert not R.smudged(hem, wet)      # a dark hem is none

def test_the_wet_sock_goes_from_the_trousers_shade_to_the_dark_shoe():
    s = U._sock_shares(64); assert list(s[[0, 14, 32, 50, 63]]) == [930, 930, 860, 830, 620] and (np.diff(s) <= 0).all() and U._sock_shares(128)[[0, -1]].tolist() == [930, 620]
    sock = flat(64, 64, WHITE); wet = U.second_picture(sock, sock, sock, 'sock'); assert wet[0, 0].tolist() == [233, 233, 233, 255] and wet[63, 0, 0] == 155 and U.second_picture(sock, sock, sock, 93)[0, 0, 0] == wet[0, 0, 0]
    old = package(); row = wet_rows_of(old, old, 'socks00', 'sock'); new, info = U.rebuild_kit(old, {}, wet=row); assert info['written'] == ['socks00_mud'] and (level0(new, 'socks00') == level0(old, 'socks00')).all()
    top, foot = (level0(new, 'socks00', 'socks00_mud')[y, 0, 2] for y in (2, 63)); assert top > foot and U.rebuild_kit(new, {}, wet=row)[0] is None


def test_a_second_starting_state_gives_the_same_picture(tmp_path, small):
    """Trousers another step of the big version has finished before: both beginnings end in the one reviewed picture."""
    art = flat(64, 64, NAVY, RED); one = package(); first, one_sheet, _ = pack(tmp_path, one, pants=art); two, _ = U.rebuild_kit(package(), *pack(tmp_path, package(), pants=flat(64, 64, WHITE, NAVY))[:2]); rows, sheet, _ = pack(tmp_path, two, pants=art)
    rows['pants']['or'] = {k: v for k, v in first['pants'].items() if k != 'after'}; assert rows['pants']['before'] != first['pants']['before']; rows.pop('splayer', None)
    assert (level0(U.rebuild_kit(two, rows, sheet)[0], 'pants') == art).all() and (level0(U.rebuild_kit(one, rows, one_sheet)[0], 'pants') == art).all()

def smudged_kit(**pictures):
    """A kit whose wet trousers and socks are smudged the way the original's are: the cloth shines through, one brown over it."""
    old, _ = muddy(); y, x = np.indices((64, 64)); through = (1000 - (x + y) * 5).clip(400, 1000)
    for name, i in (('pants00', 2), ('socks00', 4)):
        c = T.parse_chunks(old)[i]; dry = flat(64, 64, WHITE); wet = U._muddy(dry, (through.astype(np.uint16), (68, 39, 15))); old = old[:c.offset] + U.encode(*U.replace(old[c.offset:c.end_offset], {name: dry, name + '_mud': wet})[:3]) + old[c.end_offset:]
    return old, through


def spec_of(package):
    pair = lambda i, n: [U.sha_rgba(level0(package, {2: 'pants', 4: 'socks00'}[i], n + s)) for s in ('', '_mud')]
    return {'pants00': {'colour': [68, 39, 15], 'from': {'99H0': pair(2, 'pants00')}}, 'socks00': {'colour': [68, 39, 15], 'from': {'99H0': pair(4, 'socks00')}}}


def test_the_smudges_come_from_the_original_uniforms_on_the_disc(tmp_path, small, monkeypatch):
    donor, through = smudged_kit(); maps = U.mud_maps({'99H0': donor}.get, spec_of(donor), True); assert set(maps) == {'pants00', 'socks00'} and np.abs(maps['pants00'][0].astype(int) - through).max() <= 6
    old = package(); art = flat(64, 64, NAVY, WHITE); rows, sheet, _ = pack(tmp_path, old, pants=art); plain, _ = U.rebuild_kit(old, rows, sheet); c = T.parse_chunks(plain)[2]; d = T.decode_chunk(plain, c)[0]
    made, _ = U.with_wet(d, c, (d, T.decode_chunk(plain, c)[1], c), {'pants00': ['disc', None]}, maps); row = {'pants00': ['disc', U.sha_rgba(U.picture(made[0], made[2], 'pants00_mud'))]}
    new, info = U.rebuild_kit(old, rows, sheet, wet=row, muds=maps); assert 'pants00_mud' in info['written'] and (level0(new, 'pants') == art).all()
    wet = level0(new, 'pants', 'pants00_mud'); assert np.abs(wet.astype(int) - U._muddy(art, maps['pants00'])).max() <= 6 and U.rebuild_kit(new, rows, sheet, wet=row, muds=maps)[0] is None
    monkeypatch.setattr(U.build_steps, 'strict', lambda: False); lost = U.mud_maps(lambda k: old, spec_of(donor)); assert lost == {}      # someone has painted over the original: wet cloth, named
    bare, info = U.rebuild_kit(old, rows, sheet, wet=row, muds=lost); assert info['no_mud'] == ['pants00'] and (level0(bare, 'pants', 'pants00_mud')[..., :3] == (art[..., :3].astype(int) * 93 + 50) // 100).all()
    monkeypatch.setattr(U.build_steps, 'strict', lambda: True)
    with pytest.raises(ValueError, match='smudges'): U.rebuild_kit(old, rows, sheet, wet=row, muds=lost)
    with pytest.raises(ValueError, match='smudges are not on this disc'): U.mud_maps(lambda k: old, spec_of(donor), True)


def test_smudges_on_a_picture_twice_as_large_lie_in_the_same_place():
    through = np.full((8, 8), 1000, np.uint16); through[2:4, 3:5] = 500; art = flat(16, 16, WHITE); a = U._muddy(art, (through, (60, 30, 20))).astype(int); assert (a[4:8, 6:10, 0] < 230).all() and (a[12:, :, :3] == art[12:, :, :3]).all() and (a[..., 3] == art[..., 3]).all()
    with pytest.raises(ValueError, match='do not fit'): U._muddy(flat(24, 24, WHITE), (through, (60, 30, 20)))


@pytest.mark.parametrize('bad', [{'colour': [1, 2]}, {'from': {}}, {'from': {'08A0': ['0' * 64] * 2}}, {'from': {'99H0': ['0' * 64]}}])
def test_a_wrong_list_of_smudges_is_refused(tmp_path, bad):
    d = json.loads(U.DATA.read_text()); d['mud']['pants00'].update(bad); f = tmp_path / 'd.json'; f.write_text(json.dumps(d))
    with pytest.raises(ValueError, match='smudges'): U.document(f)


def test_every_current_uniform_gets_the_smudges_and_none_that_had_some_loses_them():
    d = U.document(); disc = {k for k, v in d['wet'].items() if any(r[0] in U.DISC for r in v.values())}; assert len(disc) > 170 and not {(k, n) for n, m in d['mud'].items() for k in m['from'] if n in d['wet'].get(k, {}) or n == 'sleeve00' and 'sleeve256' in d['kits'].get(k, {})}
    for k in disc: assert ('sleeve256' in d['kits'][k]) == ('sleeve256' in d['wet'][k]), k


def test_a_dry_picture_gives_up_only_colours_nobody_misses():
    import mud_room as M
    y, x = np.indices((64, 64)); art = np.dstack([200 + x // 4, 90 + y // 2, np.full((64, 64), 40), np.full((64, 64), 255)]).astype(np.uint8); art[:8] = NAVY; out = M.merged(art, 200)
    assert len(np.unique(out.reshape(-1, 4), axis=0)) == 200 and np.abs(out.astype(int) - art).max() <= M.MOVE and (out[:8] == NAVY).all() and (M.merged(out, 200) == out).all()
    far = np.zeros((4, 4, 4), np.uint8); far[..., 0] = np.arange(16).reshape(4, 4) * 16; assert (M.merged(far, 4) == far).all()      # nothing near enough: nothing moves


def test_a_kits_own_smudges_fade_out_too_when_shades_are_few(tmp_path, small):
    """12/25: on older uniforms with their own mud and a dry picture full of colours it ended in flat steps with lines around them."""
    import wet_rows as R
    old, wet = muddy(); art = flat(64, 64, WHITE, NAVY); made = {}
    for how in ('mud', 'mud1', 'mud2'):
        rows, sheet, _ = pack(tmp_path, old, pants=art); plain, _ = U.rebuild_kit(old, rows, sheet); i = U.WET['pants00']; a, b = T.parse_chunks(old)[i], T.parse_chunks(plain)[i]
        done, other = U.with_wet(T.decode_chunk(old, a)[0], a, (*T.decode_chunk(plain, b), b), {'pants00': [how, None, 8]}); made[how] = U.picture(done[0], done[2], 'pants00_mud'); assert not other and (U.picture(done[0], done[2], 'pants00') == art).all()
    want = U.second_picture(U.picture(T.decode_chunk(old, a)[0], a, 'pants00'), wet, art, 'mud'); assert R.steps(want, want) == 0 and R.steps(want, made['mud1']) < R.steps(want, made['mud']) and R.steps(want, made['mud2']) < R.steps(want, made['mud'])


def test_two_shades_meet_in_noise_not_in_a_contour():
    y, x = np.indices((64, 64)); want = np.dstack([250 - x // 2, 250 - x // 2, 250 - x // 2]); own = np.zeros(64 * 64, np.int64); hard = U.shades(own, want.reshape(-1, 3), 4).reshape(64, 64, 3); soft = U.shades(own, want.reshape(-1, 3), 4, 64).reshape(64, 64, 3)
    off = lambda a: np.abs(a[..., 0].astype(float).reshape(8, 8, 8, 8).mean((1, 3)) - want[..., 0].reshape(8, 8, 8, 8).mean((1, 3)))[:, 1:-1].max()
    assert len(np.unique(soft)) == len(np.unique(hard)) == 4 and off(soft) < 1 < off(hard) and np.abs(soft.astype(int) - want).max() <= 9 and (U.shades(own, want.reshape(-1, 3), 4, 64).reshape(64, 64, 3) == soft).all()
