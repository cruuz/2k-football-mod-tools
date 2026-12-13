"""beta-81 stream-ui-text I13: SportsCenter re-signing speech reads the economy's real dollars.

The franchise economy (``nfl2k5_franchise_economy``) keeps contracts in the game's $1,000 units and multiplies by four
only in the visual money formatter (0x31E580, ``tools/franchise_economy/runtime.c`` economy_money): the re-signing
graphic says "$146.80M" while Wingo still reads the raw 36,700 ("36.7 million"). The four retail getters that feed his
speech keys read those units directly:

* 0x073B60 total whole millions   (key 0xC771, "thirty-six million")
* 0x073B90 total tenths           (key 0xC772, "point seven")
* 0x073BD0 bonus whole millions   (key 0xC773)
* 0x073C20 bonus tenths           (key 0xC774)

Their only caller is the script at 0x073C80 (calls at 0x073CB0/0x073CCE/0x073CDF/0x073D2B/0x073D49/0x073D5A), so the
patch replaces each getter in its own span with the same arithmetic and a ``shl 2`` on the numerator before the
divide. Scaling before the divide keeps the tenths exact (36.7 -> 146.8 rather than 144 + 0.28).

The replacement is hand-written assembly in ``tools/resign_speech/rescale.S`` (reproduce with
``as --32`` + ``ld -Ttext=0x73B60`` and read the four spans). No allocation, no new site, 0 bytes of growth.

The retail script skips the tenths line when the whole millions exceed 100 (0x073CD3 ``cmp eax,0x64; jg``): a
$146.8M contract speaks "146 million" without the tenths, which is the recorded bank's own ceiling and is left alone.
"""
from __future__ import annotations

import hashlib
import struct

from .nfl2k5_cave_oracle import XbeImage
from .nfl2k5_bump_strength import _section_for_offset, _sections, section_digest

OWNER = "nfl2k5_resign_speech"
LABEL = "Re-signing speech reads the scaled contract"
SCHEMA = "nfl2k5_resign_speech_receipt/v1"
#: (VA, span bytes, replacement bytes, SHA-256 of the retail span)
SITES = (
    (0x073B60, bytes.fromhex(
        "8b0db4c1b30085c9741be8712407008bc8b8d34d6210f7e98bc2c1f8068bc8c1e91f03c1c3b801000000c39090909090"),
     bytes.fromhex(
         "8b0db4c1b30085c97417e871240700c1e00289c1b8d34d6210f7e989d0c1f806c3b801000000c3909090909090909090"),
     "24dec0214559265b4b6187f16c44ba28dab0d681fb5a9f2757ee7bf9c0f201fd"),
    (0x073B90, bytes.fromhex(
        "8b0db4c1b30085c97428e84124070099b9e8030000f7f9b81f85eb51f7eac1fa058bc2c1e81f03d0b80a00000074088bc2c3"
        "b801000000c39090909090909090"),
     bytes.fromhex(
         "8b0db4c1b30085c97425e841240700c1e00299b9e8030000f7f9b81f85eb51f7eac1fa05b80a00000085d2740289d0c3"
         "90909090909090909090909090909090"),
     "885ba1e9445b2f01c4f78da41080d742a8549d95355f5306e2404bc5e178ddf3"),
    (0x073BD0, bytes.fromhex(
        "a1b4c1b30085c074368b50240fb7480a568bf2c1ee18c1ea1483e60f5683e20fe82b2407008bc80fafceb8d34d6210f7e9"
        "8bc2c1f8068bc8c1e91f03c15ec3b801000000c39090909090909090909090"),
     bytes.fromhex(
         "a1b4c1b30085c074328b50240fb7480a5689d6c1ee18c1ea1483e60f5683e20fe82b24070089c10fafcec1e102b8d34d6210"
         "f7e989d0c1f8065ec3b801000000c3909090909090909090909090909090"),
     "747c2c46e9c2d8650169ba292175ea8f18e96b76df53d6c4c7205b2e493f766e"),
    (0x073C20, bytes.fromhex(
        "a1b4c1b30085c074438b50240fb7480a568bf2c1ee18c1ea1483e60f5683e20fe8db2307000fafc699b9e8030000f7f9"
        "b81f85eb515ef7eac1fa058bc2c1e81f03d0b80a00000074088bc2c3b801000000c3"),
     bytes.fromhex(
         "a1b4c1b30085c074408b50240fb7480a5689d6c1ee18c1ea1483e60f5683e20fe8db2307000fafc6c1e00299b9e8030000"
         "f7f9b81f85eb515ef7eac1fa05b80a00000085d2740289d0c39090909090909090"),
     "c11f145a6b6ee8948f0356da724eddc0c99a027a82380606f91f66112b555307"),
)
PATCHED_SHA256 = hashlib.sha256(b"".join(new for _va, _old, new, _sha in SITES)).hexdigest()


class ResignSpeechError(ValueError):
    pass


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ResignSpeechError(message)


def _span(payload: bytes, va: int, size: int) -> bytes:
    return XbeImage(payload).read(va, size)


def status(payload: bytes) -> str:
    """'retail', 'applied' or 'foreign' (any span holds neither the retail bytes nor this patch)."""
    image = XbeImage(payload)
    states = set()
    for va, old, new, _sha in SITES:
        blob = image.read(va, len(old))
        states.add("applied" if blob == new else "retail" if blob == old else "foreign")
    if "foreign" in states or len(states) != 1:
        return "foreign"
    return states.pop()


def apply(payload: bytes, *, progress=None) -> tuple[bytes, dict]:
    state = status(payload)
    require(state != "foreign", "the re-signing speech getters are foreign; refusing to patch")
    result = bytearray(payload)
    image = XbeImage(payload)
    changed = 0
    if state == "retail":
        sections = _sections(payload)
        touched: set[int] = set()
        for va, old, new, sha in SITES:
            at = image.offset(va, len(old))
            require(hashlib.sha256(result[at:at + len(old)]).hexdigest() == sha,
                    f"retail getter at {va:#x} does not match its pin")
            result[at:at + len(new)] = new
            touched.add(_section_for_offset(sections, at).index)
            changed += len(new)
        # integrator round 3 (sim-int-tail battery, cave manifest): refresh the digest of every section written, as the
        # edge badge and the draft class do. Without it the next owner in throw_tuning._apply_all that reads the
        # allocator layout (practice squad -> roster arena growth -> nfl2k5_xbe_space.layout) saw "stale section
        # digest" and read foreign, and the full build refused: "practice-reserves sites are foreign".
        for section in sections:
            if section.index in touched:
                d = section.header_offset + 36
                result[d:d + 20] = section_digest(bytes(result), section)
        require(status(bytes(result)) == "applied", "the re-signing speech patch did not install")
        if progress:
            progress("Re-signing speech reads the scaled contract")
    return bytes(result), {"owner": OWNER, "schema": SCHEMA, "label": LABEL, "state": state,
                           "changed_bytes": changed, "sites": [hex(va) for va, *_ in SITES],
                           "patched_sha256": PATCHED_SHA256, "file_growth": 0,
                           "runtime_witnessed": False}


def check_image(payload: bytes) -> None:
    require(status(payload) == "applied", "the re-signing speech getters are not patched")
