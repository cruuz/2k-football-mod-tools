"""PROVED OFFLINE: the five retail library functions the 2026 economy (revision 3) uses as code windows
("roster_a".."roster_e" in assemble.py) are unreferenced in the pinned USA retail executable.

For every window [start, end) this checks, over every byte offset of every section of the image:
- no 4-byte value (absolute pointer, immediate, table entry, unaligned or not) lies inside the window;
- no rel32 call/jmp (E8/E9) or rel32 conditional jump (0F 80..8F) outside the window targets inside it;
- no rel8 short jump (70..7F, EB) outside the window targets inside it;
- the window starts after a return and alignment padding and its bytes match the pinned digest.
Indirect transfers (b778 fa2, asked by the coordinator). A function-pointer table, a C++ vtable, a callback
argument or a `mov reg, imm`/`push imm` all hold the target as a plain 4-byte absolute value somewhere in the
image, so the value scan above (every byte offset, every section, plus the XBE headers) covers them. The other
ways an XBE can reach code are checked by name: the entry point (stored XOR-encoded in the header, both the
retail and the debug key are decoded), TLS callbacks (the TLS directory's callback list), and imports. An XBE
has no export table and no DLL imports: its only imports are kernel ordinals in the kernel thunk table
(XOR-encoded address), which the loader resolves to kernel addresses outside the image, and the XDK libraries
are linked statically and called directly. The image has a fixed base and no relocations, so code cannot form
a window address except from an encoded constant or arithmetic on one; that last case is outside any static
scan and is covered dynamically (fa2 report: execution hooks on the five windows in the unpatched executable
through a franchise offseason and season in Unicorn, and breakpoints in xemu across boot, menus, a franchise
load and a played game; no hit). Usage: dead_code.py RETAIL_XBE
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core.nfl2k5_cave_oracle import XbeImage  # noqa: E402

WINDOWS = {  # start: (size, sha256 of the retail bytes)
    0x396F50: (448, "9ef09938fc4ad15399b0f2d82b8cb69e9fb9dbb3ddccff0ddef0d8c8b06c358b"),
    0x3B9F60: (400, "e11762e6b811b005ce4599cf3e5ad83dc308d7c60c267f13522ec0276b220eb1"),
    0x3D2890: (352, "144d399994dc288d29b729f8172ecba63d4ce22a1e66427b0f4e70426dc95565"),
    0x3BA4B0: (352, "ac9713c06a3ec301ddf29ec79afdc40699b72730df3ed8e17303809076ef8f97"),
    0x3975F0: (224, "3bfc5caea3ae7fb715b36e87d20e2e45d00d8da5d244823709af655fcdadbe9a"),
    # b779 rc1 (revision 4, "roster_f"): the draft-class record supply and position mix.
    0x382200: (192, "dc79bd8fe3a5e4434acf93056e6e304d0cfd27e357e5f39f7cc8d0cb02395dfb"),
    # b779 rc1 (revision 4, "roster_g"): the preseason -> regular season gate.
    # b779 rc1 (revision 4, "roster_h" / "roster_i"): the age-based class top-up.
    0x3A5F20: (192, "932cacdaee4ff7c5eab50c13fa7b179c41e50dde4fe9a91587a09dbf1eba8956"),
    0x3E2310: (176, "13baf0ded46367e2a729f859d8138e99a03b870ec8083d8775afec21bcb29eaf"),   # b779 rc1 "roster_j": the protected floor variant's candidate tests
    0x3E9740: (160, "94bd3db8784a2160f517bbf77e925a896179d1cafe956e1b4b34a27f38553b8a"),   # b779 rc1 "roster_k": the smart cut-down's pick
    0x3E21D0: (160, "30a0fdf7c568efef21be4aeaa4461f101cca85fd9a54263e904ac053531de2c2"),   # b779 rc1 "roster_l": the smart cut-down
    0x3DBC10: (160, "6f22f98b376a8bed14faf2552886a6b5396ca8347ea08e98ad8b1813c5ad2244"),   # b779 rc1 "roster_m": the top-up's oldest-first pass
    0x3BAB20: (192, "64eede86bf0bcb5253985b1d803e8d72d59a173eb6b2067abab634eb72adcc4e"),
    # b780 econ3 (revision 7, "roster_n" / "roster_o"): the veteran cut's pick, the smart cut's tiers and the modern
    # depth steps (a vector routine and two small helpers no code, table or pointer anywhere in the image reaches).
    0x3C0920: (537, "0acdd04030bf3c49cc3377ba0638a24e3148e5b06e6641c8583206105ccc387b"),
    0x264AC0: (295, "5a6643fac404521c9f37c72989ea8b406cd04040ba31add1a83c2da6e2d5a938"),
    0x41E2A0: (192, "6380da53ed52f0ec42021477b15a441b2b0532da2189e902ea9c02225ff7aec7"),
    # b81 practice squads (revision 8, "roster_p".."roster_u"): six more retail functions no code, table or pointer reaches
    # (found by a scan of every function that starts after a return and padding, then this check; none overlaps a span of
    # data/nfl2k5_cave_reservations.json).
    0x38D3E0: (143, "56f4e445ce5f93581e0676bc3308fd7c203a05e8fddee8c76ee6a0120522daeb"),
    0x1C62E0: (156, "b062e461131d35405759a1b89f6b58e0c8390f8532a73526113350ebb480c992"),
    0x343040: (159, "cdf33bb1c95a330336a8dc9b1f8b1f324fa382da4bab96c5b20e06692cb86acc"),
    0x3E9A90: (142, "04343c196ca45460668f254456e50e0e97f8950c728aa6c52384a47339c1cb4f"),
    0x3E9CD0: (134, "5d5df93f0747d8134d1c4c2502c4350caea4f033b513626ad5d08f2325f90a84"),
    0x3220B0: (131, "91cf637d17206732620e7706abdb4f7fab2b0b4269de74921a0f05ae3eacde72"),
    # b81 team building (revision 9): one unreferenced retail function from the team-building lane's proof (also passes
    # its decode-synchronisation test, tools/team_building/dead_code.py): "roster_v", economy_room_for_signing.
    0x2D82F0: (110, "58e11dd15a15fd5c794376c38955800f8a89a1f94d53811c4f3b4aef314055a3"),
    # b81 economy revision 10 (assemble.py R10_WINDOWS): 22 more retail functions no code, table or pointer reaches, from the
    # team-building lane's decode-synchronised candidate list (its tools/team_building/dead_code.py boundary votes; clear of
    # the reservation inventory and of every built beta 81 executable at 11/25 05:10), less the 30 it took; 0x2B3F40 and
    # 0x2B3FB0 are adjacent and joined (0x2B3F40..0x2B4016). Re-checked here on the retail executable (economy lane
    # r10/find_windows.py) and listed in coord/PAGES_AND_SEEDS.md.
    0x5DE10: (84, "a416917f31c92569edf3815ddf7ca6b45072b946cb4fc26c6350573d715c6b77"),   # r10: r10_casualty
    0x87DC0: (88, "45a9bbfd6e95ec93b537a9c1e244b67a37563d649d1e5a2510bc3101874a16fc"),   # r10: r10_rank
    0x8E150: (83, "3529c20c04a95443cf43885f8996b4c98e743f642d4ef162bf01e29fdc26c4d5"),   # r10: r10_tab_a
    0x975A0: (123, "96b6ae806f961c2bf4d3e028933f2e52f0ae8fa13df76861eea06a45ea968d47"),   # r10: r10_cuttable
    0xC4930: (83, "127819bc6f1abd7c225adec557875003abed239718d54d48942591d34aecd995"),   # r10: r10_usable
    0xF3300: (85, "c3ee5ae4a10a7911e72f7d66bbe50a29f1a4cd31b765e7b7bde390abb3e5c580"),   # r10: r10_rbest
    0x10D210: (82, "3b2184a737175e41cb2d84d2cf477cc00f3c4267fb63585136ab44c319d3dae8"),   # r10: r10_tab_e
    0x118A40: (100, "d92be35b5891db2d12dff50f25dd9917e60fb56f910ce0d1bd32e5052992f5cc"),   # r10: r10_reserve
    0x12E110: (82, "3b2184a737175e41cb2d84d2cf477cc00f3c4267fb63585136ab44c319d3dae8"),   # r10: r10_tab_d
    0x1B6CB0: (93, "d35f07fdd5baddf5f04e3f4c10749daf1dbf575710e0605cd0ab16a654af3994"),   # r10: r10_age
    0x224420: (104, "7e7909c8240985deaa3d49bc783f54a950ff50c52cdf541678b9a8bb23172f27"),   # r10: r10_tab_c
    0x25DEE0: (87, "9996390e48cfdec438cba431c2d1d4e398acb6ff8e1286c558c950f385de7e65"),   # r10: r10_tier
    0x2B3F40: (214, "b26ec31dcc429c0e710a078ebaa0ace0ec593dcac4e0e67e4df2c6c756a39817"),   # r10: r10_camp, r10_overpay
    0x31EFA0: (103, "dbcf86c6d0030d21b618b3efa31718932ab0acda6e5f24407a7710c053f35fd9"),   # r10: r10_clear
    0x328CE0: (89, "204c8f57ec690b184b44a1fab8a088a3ff6ec34b0b287a35949470c76a9364f1"),   # r10: r10_best
    0x332940: (82, "3b2184a737175e41cb2d84d2cf477cc00f3c4267fb63585136ab44c319d3dae8"),   # r10: r10_tab_b
    0x347F40: (82, "3b2184a737175e41cb2d84d2cf477cc00f3c4267fb63585136ab44c319d3dae8"),   # r10: r10_resign
    0x351D60: (82, "3b2184a737175e41cb2d84d2cf477cc00f3c4267fb63585136ab44c319d3dae8"),   # r10: r10_most
    0x39C3F0: (81, "aef02c320b3b1e737e0f3faa0e0ce41f3865c77d8b33da34f467f5d46f154917"),   # r10: r10_ask
    0x3C8E00: (107, "584184aca675af2dde2bfaf929b08597ffc0baba86dcea8864daf7a8d5eceb8f"),   # r10: r10_camp_pick
    0x3C98C0: (108, "704783e70d8408dea647fbe7a4263b62990516b5aa6287e5a1297886b136f9d4"),   # r10: r10_rank_club
    0x3D3390: (81, "ef8bfbaf8b64e1013530787507f9869e3a56deabe6b8cdf9a1c7462d4cfae140"),   # r10: r10_cell
    0x121900: (84, "620b4d0a07b0b475b62112680a330be15cedca91e299e04259496609d67192e3"),   # r10: r10_bench (the prove-it hole priority)
    0x17A480: (84, "e71b40560481d14dbbcac0bef95159c3b3c82c239a10be6f5607305e3efab317"),   # r10: r10_hole (the prove-it hole priority)
    0x256230: (109, "7e3e4d4ef768950751781e7d6d63d8d5cd5575cb4c732cb4597f9aa8486f5999"),   # r10: r10_league (the prove-it hole priority)
    0x26CB60: (84, "a416917f31c92569edf3815ddf7ca6b45072b946cb4fc26c6350573d715c6b77"),   # r10: r10_each (the prove-it hole priority)
    0x2EC530: (84, "30a455cfe830fe4df653d6caa045e11678ac1110fb2e8151320a4f510b3a93ed"),   # r10: r10_weakest (the prove-it hole priority)
    0x2EE400: (85, "156528052eb0fae5ea043bb10762a9115728e51758c77004a6c981f794137247"),   # r10: r10_could (the prove-it hole priority)
    0x3D62D0: (83, "d6dfaf369d58832c4c1da8418eca627611b2fc7d39696725075a14ac9fd2b86c"),   # r10: r10_seat_in (the prove-it hole priority)
    0x3E1030: (104, "48b4ba8ad1e9a274bd48ee6a33f75102dada6b2aaea72cc1ba3724f2b80067a1"),   # r10: r10_pts (the prove-it hole priority)
    0xECCE0: (91, "092083c0c58dc5b42a6d95061454d491fc4b13a54eb5bd32a837c25ceea3f85d"),   # r10: r10_count (the prove-it hole priority)
    0x9AB90: (84, "9a80ce598a961cfcafea31f99e3c87f2450a8329f51d6c8891a33888e6e325f0"),   # r10: r10_level (the prove-it hole priority)
    0x35B2F0: (84, "041631f61249f34975cf1985aefd7f7f0ecb3b283325b0ee2ed538c2d96c5409"),   # r10: r10_pool_man + r10_seat_pts (the prove-it hole priority)
    0x65380: (86, "03b6f083b6e429bc9f815643fb668887d33154b97bc77e11c07a53ab1e451e25"),   # r10: r10_low + r10_club_seats (the prove-it hole priority)
    0x65940: (86, "20dcb7de3fb8abad5909d06f7de4b1fdccdda7087c1d0bbb6c2a0ec0e9ae2871"),   # r10: r10_prove (the prove-it club: best room, then a hole club)
    0x6F420: (95, "e5c4bd553d6342316f547b146c89c20c4877e936d6500c8d6ec4624799ae3600"),   # r10: restructure_best + economy_release (retune: the 3-a-club cap; releases prune the trade board)
    0x15E9D0: (91, "20f03f798baf9489d32685f6bc3115606680117bdb9729e6745a760bfa50b228"),   # r10: restructured: a club's restructured deals (retune)
    0xFAA20: (94, "ae55f3d068724ec9a0ec7c73e18f546c1895fa21bf9c0c0ae26e6736f4f8abbf"),   # r10: camp_ahead (review M1)
    0x25CC20: (94, "b4f18b6672a0602cc9a693e1b3b6dba1e1504117c12667d83560666f30f5fd88"),   # r10: camp_keep: the better of the two stays (review M1)
    0x28D4A0: (94, "ae55f3d068724ec9a0ec7c73e18f546c1895fa21bf9c0c0ae26e6736f4f8abbf"),   # r10: camp_one: one position's camp competition (review M1)
    0x329C50: (94, "ae55f3d068724ec9a0ec7c73e18f546c1895fa21bf9c0c0ae26e6736f4f8abbf"),   # r10: years_hash: the length draw 0..254 (review S2)
    0x31B000: (93, "584bae975e91b245a9408bc69c535c992412054a17f2dfbd0ac046bccd599a43"),   # r10: hole_room: a hole club's room less its floor fills (review N1)
    0x36F380: (93, "3c1a3a86a0640a529e9bca2792f886b899de12bf7251ef54261e2f7e0c1bd8c0"),   # r10: camp_cut: a full camp roster's cut for a missing specialist (G6)
    0x250B70: (92, "700bd9881c81e5c6a617190012d20015931fb89a07552a265abfd94b1a9ddce6"),   # r10: camp_cuttable + camp_fits (G6, M1)
    0x1646E0: (88, "82d666317a88531f6c7bf8b94d162473ed2091efe1ecc2f1386f7c035e2d700f"),   # r10: camp_cover: a CPU club with no K or P signs one in camp (G6)
    0x1D12C0: (88, "08c504bdc413e29bf4740d34454c18fa1da12af8b6434f0639846876f7030546"),   # r10: camp_one: cover, else compete (G6)
    # b81 #46 (the combined judge's RR1): the K/P cover's make-room signing, the cover itself, and the spare release
    0x28C2F0: (88, "14a0da4fcd58c1191ae3d9d6bad14469b2968e942e865dfa8f92051d3e76b4a8"),   # kp_sign
    0x2DCC10: (88, "2652df3f03643ef9692d17b3900a68c430f71c54dc22dfc0f51c229f73f52e25"),   # kp_cover: economy_cover
    0x2F7D00: (85, "15663e4f66d6ed8c00ac5ab0bda92977a0168a3fe80a7131ed904a26b7629b30"),   # kp_spare + kp_free_agent
    0x256120: (93, "c419dd535afc52556e039486fe8550086d9336f55fbbad17665311120e0e7902"),   # kp_pick (#46 review)
    0x28DC10: (91, "82fe6e8994f32d3141bc93b0123e8e900d895958e0c10a5efe6ae75c1ebb3d57"),   # kp_min (#46 review)
    0x357960: (91, "20f03f798baf9489d32685f6bc3115606680117bdb9729e6745a760bfa50b228"),   # kp_deal + kp_keep (#46 review)
    # r12_picker (#49): three small routines, two adjustor thunks and a getter, each wholly inside the window
    0x3E9340: (93, "5540b2be42df0157ef5f330777f89d4af3db1abdd01fa61c220bf132e4278b77"),
    # r12_best (#49 re-check): one function, a 3-vector cross product
    0x324730: (84, "a416917f31c92569edf3815ddf7ca6b45072b946cb4fc26c6350573d715c6b77"),
    # b81 squads (revision 13): three runs of adjacent unreferenced retail functions (no value inside, no transfer from
    # outside the run; each run starts after a return and padding): the promotion (sq_a), the squad storage test and
    # the block check (sq_b), the overflow-row reader and the block's seal (sq_c); and one function, the expiry's
    # release (sq_d)
    0x3F59D0: (339, "4aab5e9d80784923f89929283070fbd5b38256a7fd306950bdc35eb9f8a20ad2"),   # sq_a: five functions
    0x2B7D90: (319, "77a58dc1ef94603559ff40d980f1edb123687e9843c4a85ac0a5b4b0b7a84f13"),   # sq_b: four functions
    0x179070: (313, "09d8c4065034ebe646672f8b2573b0226ae31bcf76c705dc80873b95a3e69e52"),   # sq_c: five functions
    0x3B9840: (127, "4b62c06bb9e5e53f59df0b9ffef79b684cf2870f4bdcef62dbbbc5947b95db3f"),   # sq_d: one function
    # b81 economy2 (revision 14): six more unreferenced retail functions, one each (a scan of every function that starts
    # after a return and padding, 40 bytes and up, then this check, the boundary votes, the reservation inventory, every
    # other owner's windows, the claims in coord/PAGES_AND_SEEDS.md and every unmerged lane branch; unchanged in a built
    # cb688cea9-based executable). r14_d and r14_e are two copies of one routine (same bytes, both unreferenced).
    0x3DC980: (86, "60b8b7c4043f041753fa8416382ffdc892568a2e72b4dae68a8d6814f6cdd060"),    # r14_a: economy_other
    0x3CA060: (85, "c1ebc7918a1af799da022ddf7454c7a34872bcfd43f7225abf4752ed89911c7d"),    # r14_b: economy_make_room
    0x08DFE0: (80, "1326d97cafb99b03ee572eb606c2c18337cf08ff08593fdaf07f0a799941d106"),    # r14_c: economy_fill_gate14
    0x0DEA70: (79, "6433273572edc295465f354eed54fa7435e6151f14663ea38abf55a7dd5d0d54"),    # r14_d: economy_room_full
    0x156B30: (79, "6433273572edc295465f354eed54fa7435e6151f14663ea38abf55a7dd5d0d54"),    # r14_e: economy_camp_qb
    0x28F2A0: (79, "9c3a6ee230a319baa5eb39de57752eb58a347e33da201a0eb0a72e864a775c4a"),    # r14_f: economy_room_take
    # b81 integration round 3 (revision 17, 12/10): 0x386940..0x386A60, after `pop esi; ret` and five nops, ending at its
    # own ret with the next function at 0x386A60; no reference in the retail image, and free in the reservation inventory
    # at d916e8a11 (data/nfl2k5_cave_reservations.json: no span of any owner overlaps it); retail bytes in the a94518f3e
    # candidate, the 12/02 PREVIEW and released v0.9 executables.
    0x386940: (288, "a51549fc9091505c140a6e15071ab058bce8780d91e83f26504dc194a5911218"),    # r17_a: economy_fb17
    # revision 19 (12/28): 0x97930..0x979C9, seven small math functions in a row after a return and nops, a copy of the ones at
    # 0x7E9E0 and 0x9D250 that nothing calls: 0 references of any kind (tests/mod_editor/test_b82_short_clubs.py); retail bytes
    # in both 12/28 candidates.
    0x97930: (153, "454f51642006a186e2e23abe4086b769a1b97e093280f531f56bc2aa4b9881d2"),    # r19_a: economy_short's counts
}


def references(payload: bytes, windows=WINDOWS) -> dict:
    image = XbeImage(payload)
    found = {hex(start): [] for start in windows}
    spans = [(start, start + size) for start, (size, _) in windows.items()]

    def inside(target, source):
        for lo, hi in spans:
            if lo <= target < hi and not lo <= source < hi:
                found[hex(lo)].append((hex(source), hex(target)))

    headers = struct.unpack_from("<I", payload, 0x108)[0]
    blocks = [(0x10000, payload[:headers])]
    for section in image.sections:
        if section.raw_size:
            blocks.append((section.start, image.read(section.start, section.raw_size)))
    for base, data in blocks:
        # Absolute values: the top two bytes of every window address are 0x00 and 0x39/0x3B/0x3D.
        for lo, hi in spans:
            top = struct.pack("<H", lo >> 16)
            for m in re.finditer(re.escape(top), data):
                i = m.start() - 2
                if i >= 0:
                    inside(struct.unpack_from("<I", data, i)[0], base + i)
        for m in re.finditer(b"[\xe8\xe9]", data):
            i = m.start()
            if i + 5 <= len(data):
                inside((base + i + 5 + struct.unpack_from("<i", data, i + 1)[0]) & 0xFFFFFFFF, base + i)
        for m in re.finditer(b"\x0f[\x80-\x8f]", data):
            i = m.start()
            if i + 6 <= len(data):
                inside((base + i + 6 + struct.unpack_from("<i", data, i + 2)[0]) & 0xFFFFFFFF, base + i)
        for lo, hi in spans:
            if base <= lo < base + len(data):
                for i in range(max(0, lo - base - 130), min(len(data) - 1, hi - base + 130)):
                    if 0x70 <= data[i] <= 0x7F or data[i] == 0xEB:
                        inside((base + i + 2 + struct.unpack_from("<b", data, i + 1)[0]) & 0xFFFFFFFF, base + i)
    return found


def verify(payload: bytes) -> dict:
    image = XbeImage(payload)
    report = {}
    for start, (size, digest) in WINDOWS.items():
        body = image.read(start, size)
        before = image.read(start - 16, 16)
        if hashlib.sha256(body).hexdigest() != digest:
            raise ValueError(f"{start:#x}: retail bytes differ from the pin")
        tail = before
        changed = True
        while changed:
            changed = False
            for pad in (b"\x90", b"\xcc", b"\x8b\xff", b"\x8d\x49\x00", b"\x8d\x64\x24\x00",
                        b"\x8d\x9b\x00\x00\x00\x00", b"\x8d\xa4\x24\x00\x00\x00\x00"):
                if tail.endswith(pad):
                    tail, changed = tail[:-len(pad)], True
        if not tail or not (tail.endswith(b"\xc3") or tail[-3:-2] == b"\xc2"):
            raise ValueError(f"{start:#x}: not preceded by a return and padding")
        report[hex(start)] = {"size": size, "sha256": digest}
    lo_hi = [(start, start + size) for start, (size, _) in WINDOWS.items()]
    def outside(va):
        return not any(lo <= va < hi for lo, hi in lo_hi)
    entry = struct.unpack_from("<I", payload, 0x128)[0]
    for key in (0xA8FC57AB, 0x94859D4B):                      # retail and debug entry-point keys
        if not outside(entry ^ key):
            raise ValueError("the XBE entry point is inside a window")
    tls = struct.unpack_from("<I", payload, 0x12C)[0]
    callbacks = struct.unpack("<I", image.read(tls + 12, 4))[0] if tls else 0
    tls_callbacks = []
    while callbacks:
        cb = struct.unpack("<I", image.read(callbacks + 4 * len(tls_callbacks), 4))[0]
        if not cb:
            break
        if not outside(cb):
            raise ValueError("a TLS callback is inside a window")
        tls_callbacks.append(hex(cb))
    thunk = struct.unpack_from("<I", payload, 0x158)[0]
    thunks = []
    for key in (0x5B6D40B6, 0xEFB1F152):                      # retail and debug kernel-thunk keys
        try:
            raw = image.read(thunk ^ key, 4 * 400)
        except Exception:  # noqa: BLE001 - the other key does not decode to a mapped address
            continue
        for i in range(400):
            v = struct.unpack_from("<I", raw, 4 * i)[0]
            if not v:
                break
            if not (v & 0x80000000) or not outside(v):
                raise ValueError("a kernel import is not an ordinal")
            thunks.append(v)
        break
    refs = references(payload)
    bad = {k: v for k, v in refs.items() if v}
    if bad:
        raise ValueError(f"referenced windows: {bad}")
    return {"evidence": "PROVED OFFLINE", "windows": report, "references": 0,
            "entry_point": hex(entry ^ 0xA8FC57AB), "tls_callbacks": tls_callbacks,
            "kernel_imports": len(thunks), "kernel_imports_all_ordinals": True}


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1]).read_bytes()), indent=2))
