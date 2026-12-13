"""Test fixture: the six practice-squad windows of the franchise economy as revisions 10 to 12 installed them (roster_s;
roster_p, q, r, t and u as revisions 8 to 12 did), from the code template at cb688cea9 (b81 squads, revision 13).
as_revision_12() turns a current image into a revision-12 one: these windows back, revision 13's new windows and its
promotion hook back to retail."""

WINDOWS = {
    0x38d3e0: bytes.fromhex(   # roster_p
        "5589e55783cfff565383ec108b1d1829b7008955e48b43382b4b1c894de831c98945ec31c08945f0394dec744f8b433c8b04"
        "888a503580fa10773e8b75e40fa3d67336f640251c75308a500883e21c80fa047525807828ee741f8078230078198b75e889"
        "c22b530431f269d2b179379e39d772058945f089d741ebac8b45f083c4105b5e5f5dc3cccccccccccccccc"
    ),
    0x1c62e0: bytes.fromhex(   # roster_q
        "0800000010000000004000000000010080000000000c00000030000000800000000200006000000008000000007000000800"
        "000010000000004000000000010080000000000c00000030000000800000000200006000000008000000007000000e010000"
        "16010000064100000601010086010000060d0000063100000681000006030000660100000e01000006710000cccccccccccc"
        "cccccccccccc"
    ),
    0x343040: bytes.fromhex(   # roster_r
        "5589e5575689ce53e893a3040085c0746289c289f18b3d1829b70089c3e87e0ed8ff85c0746a83c73889da89f9e84ef5efff"
        "89da89f1e86d9b090085c0743b6a00e8d6a5f7ff5ab90a00000031d283c009c6432602f7f16689430a8a432483e0f083c801"
        "8843248a432783e0f083c801884327b801000000eb1889da89f9e83922f5ff85c0740989da89f1e8e00dd8ff31c08d65f45b"
        "5e5f5dc3cccccccccc"
    ),
    0x3e9a90: bytes.fromhex(   # roster_s
        "5589e5575631f65353e8e401f4ff39c6736e89f1e8a7b1cdff89c189c3e8fe85f3ff85c074578a83f201000084c0744d0fb6"
        "931c0100004831c98883f20100000fb6c001d08d3c838b17890fa11829b7008955f08d4838e8748ae5ff8b55f085c0750a89"
        "17fe83f2010000eb10806224f0806227f066c7420a0000eba946eb89585b5e5f5de976d4e5ffcccccccc"
    ),
    0x3e9cd0: bytes.fromhex(   # roster_t
        "5589e5575631f653526b3db876e5000731db8d0c1f83e11fe863afcdff80b8f20100000b89c176084383fb2075e4eb218945"
        "f0e8a883f3ff8b4df085c074e98b14b5e0621c00e82593f5ff85c075d9eb094683c70b83fe2475b6585b5e5f5de97c5bedff"
        "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"
    ),
    0x3220b0: bytes.fromhex(   # roster_u
        "5589e55689ce53538a91f20100000fb6991c0100008855f7e863cbe1ff85c07554803de03e0c00e9754d813de13e0c002369"
        "2f00754180bef3010000a58a55f775120fb6ca80fa0c772d8d140b83fa41760ceb230a969b010000751b31c98d149e83e901"
        "7208833c8a0075f5eb09b801000000eb0231c05a5b5e5dc3cccccccccccccc"
    ),
}


def as_revision_12(after: bytes, retail: bytes) -> bytes:
    """A revision-13 image as revision 12 left it: the rewritten squad windows back to their revision-12 bytes, revision
    13's new windows and the promotion hook back to the retail bytes (section digests repinned)."""
    from mod_editor.core import nfl2k5_franchise_economy as economy
    from mod_editor.core.nfl2k5_bump_strength import _sections, _section_for_offset, section_digest
    from mod_editor.core.nfl2k5_cave_oracle import XbeImage
    image, source, out = XbeImage(after), XbeImage(retail), bytearray(after)
    sections, touched = _sections(after), set()
    edits = [(va, WINDOWS[va]) for va in economy.PREVIOUS_REVISION_12]
    edits += [(site.va, source.read(site.va, len(site.patched))) for site in economy.sites()
              if site.va in economy.REVISION_13_NEW]
    for va, data in edits:
        at = image.offset(va, len(data))
        out[at:at + len(data)] = data
        touched.add(_section_for_offset(sections, at).index)
    for section in sections:
        if section.index in touched:
            out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    return bytes(out)
