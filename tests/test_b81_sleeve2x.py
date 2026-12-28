"""A 256x256 sleeve in a kit package: same package size, readable by the retail unpacker, right size and palettes. Synthetic data only."""
import struct
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools'), str(ROOT / 'tools' / 'b81_uniforms')]
import nfl_txtr as T
import sleeve2x as S
from mod_editor.core import nfl2k5_kit_fixes_2026 as kf

RED, BLACK = (167, 21, 47), (10, 10, 12)


class Info:
    stream_tag = 1


def art(h, w, noise=0, seed=3):
    a = np.zeros((h, w, 3), np.uint8); a[:] = RED; a[-h // 8:] = BLACK
    if noise: a[:noise, :noise] = np.random.default_rng(seed).integers(0, 256, (noise, noise, 3))
    return a


def tset(names, rgb, levels, stored=None):
    """One TSET chunk: two texture records sharing a picture, laid out like a kit's."""
    s = bytearray(0x100); struct.pack_into('<I', s, 4, 2)
    for i, (name, name_at, desc_at) in enumerate(zip(names, (0x60, 0xC0), (0x80, 0xE0))):
        base = 0x18 + i * 0x24
        struct.pack_into('<ii', s, base + 4, name_at - base - 4 + 1, desc_at - base - 8 + 1)
        raw = name.encode('utf-16le'); s[name_at:name_at + len(raw)] = raw
        struct.pack_into('<6I', s, desc_at, 0, 0, 0, 0xB29, 0, 0x80000000)

    class Chunk: system_bytes, kind = 0x100, 'TSET'
    seed = S.encode(bytes(s) + bytes(64), Info, Chunk)
    decoded, info, chunk = S.build_tset(seed, rgb, levels)
    return S.encode(decoded, info, chunk, stored)


def package():
    unif = T.HEADER.pack(b'Unif', 32, 32, 0, 0, 0, 0, 0) + bytes(32)
    parts = [tset(('jersey00', 'jersey00_mud'), art(256, 512), 6, 40000), tset(('pants00', 'pants00_mud'), art(128, 128), 5),
             tset(('sleeve00', 'sleeve00_mud'), art(128, 128), 5), tset(('socks00', 'socks00_mud'), art(64, 64), 4)]
    return unif + b''.join(parts)


def test_package_keeps_its_size_and_everything_after_the_sleeve():
    old = package(); sleeve = art(256, 256, noise=90); new, info = S.rebuild(old, sleeve)
    a, b = T.parse_chunks(old), T.parse_chunks(new)
    assert len(new) == len(old) and b[4].offset == a[4].offset and new[b[4].offset:] == old[a[4].offset:]
    for i in (1, 2): assert T.decode_chunk(new, b[i])[0] == T.decode_chunk(old, a[i])[0]
    decoded = T.decode_chunk(new, b[3])[0]; clean, mud = kf._tset_textures(decoded)
    assert (clean['name'], mud['name']) == ('sleeve00', 'sleeve00_mud')
    assert [(t['width'], t['height'], t['mips'], t['palette']) for t in (clean, mud)] == [(256, 256, 6, 87360), (256, 256, 6, 88448)]
    assert b[3].video_bytes == 89472 and info['sleeve'] == b[3].stored_size


def test_a_package_without_room_is_refused():
    with pytest.raises(Exception, match='short by'):
        S.rebuild(package(), np.random.default_rng(1).integers(0, 256, (256, 256, 3)).astype(np.uint8))


def test_quantize_keeps_flat_colours_exact():
    a = art(256, 256, noise=100); a[150:180] = (12, 10, 12)
    planes, pal = S.quantize(S.mips(a, 6))
    assert [p.shape for p in planes] == [(256 >> i, 256 >> i) for i in range(6)] and pal.shape == (256, 4)
    for y, colour in ((140, RED), (255, BLACK), (160, (12, 10, 12))): assert tuple(pal[planes[0][y, 0], :3]) == colour


def test_a_flush_stream_gets_a_spare_byte():
    """The game's unpacker reads one more flag byte when the token count is a multiple of 8 (9 of 178 kits hit this)."""
    class Chunk: system_bytes, kind = 64, 'TXTR'
    flush = 0
    for n in range(80, 208):
        decoded = bytes(np.random.default_rng(n).permutation(256)[:n].astype(np.uint8))
        raw = S.encode(decoded, Info, Chunk); c = T.parse_chunks(raw)[0]
        stream = T.compress_vc_lz(decoded, stream_tag=1, offset_bits=10, max_encoded_size=1 << 16)[0]
        flush += len(stream) % 16 == 0 and n % 8 == 0
        assert c.stored_size > len(stream) - 1 and T.check_vc_lz_native(raw[32:], c.stored_size, c.overlap_scratch_bytes, decoded)
    assert flush


def test_painter_folder_prefers_the_big_sleeve_and_refuses_wrong_pictures(tmp_path):
    from PIL import Image
    Image.fromarray(art(128, 128)).save(tmp_path / 'sleeve.png')
    assert S.load_art(tmp_path)[0].shape == (128, 128, 3) and S.load_art(tmp_path)[1] is None
    Image.fromarray(art(256, 256)).save(tmp_path / 'sleeve256.png')
    assert S.load_art(tmp_path)[0].shape == (256, 256, 3)
    Image.new('RGBA', (256, 256), (1, 2, 3, 90)).save(tmp_path / 'sleeve256.png')
    with pytest.raises(Exception, match='transparency'): S.load_art(tmp_path)
    Image.new('RGB', (200, 256)).save(tmp_path / 'sleeve256.png')
    with pytest.raises(Exception, match='size'): S.load_art(tmp_path)


def test_native_sizes_tell_hires_art_apart():
    assert S.native_sizes(package()) == dict(torso=(512, 256), sleeve=(128, 128))
    assert S.native_sizes(S.rebuild(package(), art(256, 256))[0])['sleeve'] == (256, 256)


def test_pictures_the_writer_cannot_place_are_named(tmp_path):
    for n in ('sleeve256.png', 'torso.png', 'digit2x_arm_3.png', 'helmet_helmet00.png', 'digit_arm_3.png', 'glove05.png'): (tmp_path / n).write_bytes(b'')
    assert S.unread_files(tmp_path) == ['digit_arm_3.png', 'glove05.png', 'helmet_helmet00.png']
