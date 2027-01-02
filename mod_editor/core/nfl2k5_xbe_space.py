"""EXPERIMENTAL/UNWITNESSED, bounded grown XBE allocator (USA beta 62).

Legacy one/two-page outputs remain byte compatible. Scale-out groups N pages
into three additional sections: 96 KiB RX, 80 KiB RW and 20 KiB RO (including
one directory page). Existing owner VAs and raw offsets stay fixed. Requests
are immutable and never grow an installed request set in place.
Loader and gameplay behavior remain experimental and unwitnessed.

The named tap-burst, draft-pick, H-back and display-rating slots occupy fixed
parts of the allocator directory page, using at most 2992 bytes. The remaining metadata
prefix has a strict size limit; inactive slots stay zero and allocator-owned.
The existing read-only section becomes executable, never writable. Old owner
names retain their original permissions, bytes and allocations.

Scale-out v4 (b778-xs1, "SP04"): when a request set no longer fits the three v3
runs or the v3 directory page, ONE more preloaded writable+executable section, the
pool, follows the v3 image (VA 0x150B000, end of file). Every v3 owner keeps its
address; only what the v3 runs cannot hold goes to the pool, whole, in placement
order, after a directory document page. Appending a late owner grows the pool a
page at a time and moves nothing. v3 images stay valid and are still produced for
sets that fit them. See the constants block above SCALE4_TAG.
"""
from __future__ import annotations

from collections import OrderedDict
from functools import lru_cache, wraps
import hashlib
import json
import re
import struct
import threading
import zlib

from . import nfl2k5_depth_chart_storage as special
from . import nfl2k5_boot_logo as logo
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_xbe_space"
PAGE = 0x1000
CODE_VA, DATA_VA = 0x14BA000, 0x14BB000
CODE_RAW = special.FILE_SIZE
DATA_RAW = CODE_RAW + PAGE
FILE_SIZE = DATA_RAW + PAGE
IMAGE_SIZE = DATA_VA + PAGE - 0x10000
TABLE = 0x370
COUNT = 22
META_START, META_END, META_COPY = 0x840, 0x904, 0xCC4
META_DELTA = META_COPY - META_START
NAMES = META_COPY + META_END - META_START  # 0xd88
REFS = NAMES + 16  # four distinct 16-bit shared-page counters
DIRECTORY = REFS + 8
MAGIC = b"XSPACE1\0"
EXT_MAGIC = b"XSPACE2\0"
METADATA_SHA256 = "155d094c9592c93f1fd7ce1eb635667d8b88e92cfd46d6e77659e7ae7dd4a252"
GEOMETRY_SHA256 = "904d5748e0650b7627e1d9d77d926088f4cd43749b481455b1803fdc53acd243"
# Keep legacy extents and music VA/raw stable. The intervening music file range
# is zero and unmapped until its separate read-only owner installs it.
CODE2_VA = 0x14D9000  # first post-music page with no byte-granular retail reference encodings
CODE2_RAW = FILE_SIZE + 0x10000
EXT_FILE_SIZE = CODE2_RAW + PAGE
EXT_IMAGE_SIZE = CODE2_VA + PAGE - 0x10000
LIB_START, LIB_END, LIB_COPY = 0x904, 0x9A4, 0xF60
LIB_SHA256 = "2491e839d648e5fd86c2b1ac8332addeac0d3cd38632d82de61f142b3f470070"
LIB_POINTERS = ((0x164, 0x10904), (0x168, 0x10924), (0x16C, 0x10904))
CODE2_NAME, CODE2_REFS = 0x940, 0x948
MUSIC2_NAME, MUSIC2_REFS = 0x950, 0x958
LOGO_REQUEST = ("nfl2k5_boot_logo", "code", logo.LOGO_SIZE, 16)
# The Xbox kernel's XBE loader copies the boot logo (LogoBitmapAddr / LogoBitmapSize) while the
# boot animation still runs, and it does so BEFORE it loads any section: in the 4627 kernel the
# call at 0x8002F0BB precedes the PRELOAD section loop at 0x8002F0C0. Only the header pages are
# mapped then, so a logo inside a grown section faults (bugcheck 0x1E, cr2 = 0x14BA000) whenever the
# animation is still running at load time. Grown layouts therefore keep the retail bitmap in its
# owned code allocation (addresses unchanged) and point the header at a blank logo in the last
# four bytes before LIB_COPY, inside the header page in every grown layout.
HEADER_LOGO_OFFSET = LIB_COPY - len(logo.BLANK_LOGO)
HEADER_LOGO = (0x10000 + HEADER_LOGO_OFFSET, len(logo.BLANK_LOGO))


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _legacy_requests(requests):
    out = []
    for request in requests:
        _require(isinstance(request, (tuple, list)) and len(request) == 4, "request must be (owner, kind, size, align)")
        owner, kind, size, align = request
        _require(isinstance(owner, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,63}", owner), "invalid allocation owner")
        _require(kind in ("code", "data"), "kind must be code or data")
        _require(type(size) is int and 0 < size <= PAGE, "size must be 1..4096")
        _require(type(align) is int and 0 < align <= PAGE and align & (align - 1) == 0, "align must be a power of two <=4096")
        out.append((owner, kind, size, align))
    out.sort()
    _require(len({(o, k) for o, k, _, _ in out}) == len(out), "duplicate owner/kind allocation")
    declared_logo = [r for r in out if r[0] == LOGO_REQUEST[0]]
    _require(not declared_logo or declared_logo == [LOGO_REQUEST], "boot logo has a fixed immutable allocation")
    if not declared_logo:
        out.append(LOGO_REQUEST)
        out.sort()
    return out


# Owners first allocated in beta 62. The v3 scale-out places every non-legacy owner
# on the new page pools, so shipped beta-61 owners keep their addresses.
R62_OWNERS = frozenset({"nfl2k5_roster_storage", "nfl2k5_coverage_slider", "nfl2k5_scramble_tuning"})


def _compact_extra(requests):
    """Only standalone play selection can expand RX before the data page.
    No legacy client or music section may depend on the displaced address.
    Full builds always use the ordinary scale-out plan.
    """
    rows = [tuple(r) for r in requests if tuple(r) != LOGO_REQUEST]
    if not rows:
        return 0
    code = rows[0]
    if (code[:2] != ("playcall_look", "code") or code[3] != 16
            or rows[1:] not in ([], [("playcall_look", "data", 96, 16)])
            or not PAGE < code[2] <= 24 * 1024):
        return 0
    return (((logo.LOGO_SIZE + 15) & -16) + code[2] - 1) & -PAGE


# Standalone field art uses one or two explicit RX companions to CODE2.
# Studio uses its existing pool. Keep the original one-page layout readable.
FIELD_PLAN = "nfl2k5_field_route_plan"
FIELD_TIPS = "nfl2k5_field_route_tips"
COMPACT_EXTENTS = (EXT_FILE_SIZE, EXT_FILE_SIZE + PAGE, EXT_FILE_SIZE + 2 * PAGE)


def _plan_extent(requests):
    pages = {o for o, k, _, a in requests if k == "code" and a == PAGE}
    return PAGE * (1 + (FIELD_TIPS in pages)) if FIELD_PLAN in pages else 0


def _legacy_allocations(requests):
    extra = _compact_extra(requests)
    if extra:
        result = _legacy_allocations(())
        for owner, kind, size, align in requests:
            if owner == LOGO_REQUEST[0]:
                continue
            offset = ((logo.LOGO_SIZE + 15) & -16) if kind == "code" else PAGE + extra
            result.append(dict(owner=owner, kind=kind, size=size, align=align,
                               va=CODE_VA + offset, raw=CODE_RAW + offset))
        return result
    cursors = {"code": 0, "data": 0}
    out = []
    # Preserve the already-shipped logo/kickoff/runtime layout when adding the
    # three new owners. Directory order remains canonical and immutable.
    new_owners = {"nfl2k5_defensive_try", "nfl2k5_momentum", "nfl2k5_zone_drop"}
    ordered = sorted(_legacy_requests(requests), key=lambda r: (r[0] in new_owners, r))
    for owner, kind, size, align in ordered:
        offset = (cursors[kind] + align - 1) & -align
        if offset // PAGE != (offset + size - 1) // PAGE:
            offset = (offset + PAGE - 1) & -PAGE
        _require(offset + size <= (2 * PAGE + _plan_extent(requests) if kind == "code" else PAGE),
                 f"{kind} page capacity exceeded; no unreserved page may be used")
        if kind == "data":
            va, raw = DATA_VA, DATA_RAW
        elif offset < PAGE:
            va, raw = CODE_VA, CODE_RAW
        else:
            va, raw = CODE2_VA - PAGE, CODE2_RAW - PAGE
        out.append(dict(owner=owner, kind=kind, size=size, align=align, va=va + offset, raw=raw + offset))
        cursors[kind] = offset + size
    return out


def _extended(requests):
    return any(a["va"] >= CODE2_VA for a in _allocations(requests))


def _regions(requests):
    result = [dict(kind=k, va=va, raw=raw, size=PAGE, flags=flags)
              for k, va, raw, flags in (("code", CODE_VA, CODE_RAW, 0x36), ("data", DATA_VA, DATA_RAW, 3))]
    extra = _compact_extra(requests)
    result[0]["size"] += extra
    result[1]["va"] += extra
    result[1]["raw"] += extra
    if _extended(requests):
        result.append(dict(kind="code", va=CODE2_VA, raw=CODE2_RAW, size=PAGE + _plan_extent(requests), flags=0x36))
    return result


def _code_bytes(payload, requests):
    return b"".join(payload[r["raw"]:r["raw"] + r["size"]] for r in _regions(requests) if r["kind"] == "code")


# ui1 (Career Home): the scale-out image's one optional extra section slot (the music
# section's descriptor, name and file gap) can instead hold the MyCareer Career Home
# extension (nfl2k5_my_career_home), told apart by its block magic. The two are mutually
# exclusive. An image with neither keeps exactly the same bytes and 28 sections.
HOME_SECTION_MAGIC = b"MCHOMEX1"
EXTRA_SECTION_OWNERS = ("nfl2k5_music_metadata", "nfl2k5_my_career_home")


def has_home_section(payload):
    return (is_scaleout(payload) and struct.unpack_from("<I", payload, 0x11C)[0] == scale_base_count(payload) + 1
            and payload[FILE_SIZE:FILE_SIZE + 8] == HOME_SECTION_MAGIC)


def has_music(payload):
    if is_scaleout(payload):
        return (struct.unpack_from("<I", payload, 0x11C)[0] == scale_base_count(payload) + 1
                and not has_home_section(payload))
    count = struct.unpack_from("<I", payload, 0x11C)[0]
    return count in (COUNT + 3, COUNT + 4) and any(
        struct.unpack_from("<I", payload, TABLE + i * 56 + 4)[0] == DATA_VA + PAGE
        for i in range(COUNT + 2, count))


def _library(payload, extended):
    start = LIB_COPY if extended else LIB_START
    _require(_sha(payload[start:start + LIB_END - LIB_START]) == LIB_SHA256, "foreign library metadata")
    for off, va in LIB_POINTERS:
        _require(struct.unpack_from("<I", payload, off)[0] == va + (LIB_COPY - LIB_START if extended else 0),
                 "foreign library metadata pointer")


def _extra_header_tail():
    tail = bytearray(LIB_END - (META_START + 168))
    off = CODE2_NAME - (META_START + 168)
    tail[off:off + 8] = b".ASTRc2\0"
    return bytes(tail)


def _directory_end(requests):
    return LIB_COPY if _extended(requests) else PAGE


def _directory(requests, code):
    document = {"requests": _requests(requests), "code_sha256": _sha(code)}
    raw = json.dumps(document, sort_keys=True, separators=(",", ":")).encode("ascii")
    extended = _extended(requests)
    # b81: a long request list whose code still fits one page is stored compressed too. Such a set was refused before, so no
    # executable that exists reads differently; a plain document starts with "{", a compressed one never does.
    if extended or 12 + len(raw) > HEADER_LOGO_OFFSET - DIRECTORY:
        raw = zlib.compress(raw, level=9)
    result = (EXT_MAGIC if extended else MAGIC) + struct.pack("<I", len(raw)) + raw
    capacity = _directory_end(requests) - DIRECTORY
    _require(len(result) <= HEADER_LOGO_OFFSET - DIRECTORY, "allocation directory capacity exceeded")
    out = bytearray(result.ljust(capacity, b"\0"))
    out[HEADER_LOGO_OFFSET - DIRECTORY:HEADER_LOGO_OFFSET - DIRECTORY + len(logo.BLANK_LOGO)] = logo.BLANK_LOGO
    return bytes(out)


def _read_directory(payload):
    extended = len(payload) in COMPACT_EXTENTS
    magic = EXT_MAGIC if extended else MAGIC
    end = LIB_COPY if extended else PAGE
    _require(payload[DIRECTORY:DIRECTORY + 8] == magic, "missing allocation directory")
    size = struct.unpack_from("<I", payload, DIRECTORY + 8)[0]
    _require(0 < size <= HEADER_LOGO_OFFSET - DIRECTORY - 12, "invalid allocation directory size")
    raw = payload[DIRECTORY + 12:DIRECTORY + 12 + size]
    if extended or raw[:1] != b"{":
        decoder = zlib.decompressobj()
        try:
            raw = decoder.decompress(raw, 4096)
        except zlib.error as exc:
            raise ValueError("foreign compressed allocation directory") from exc
        _require(decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail,
                 "foreign compressed allocation directory")
    doc = json.loads(raw)
    requests = _requests(doc["requests"])
    _require(payload[DIRECTORY:end] == _directory(requests, _code_bytes(payload, requests)),
             "foreign allocation directory or code bytes")
    return requests


def _geometry(payload, grown):
    chunks = []
    for i in range(COUNT):
        h = TABLE + i * 56
        chunk = bytearray(payload[h:h + 36])
        if grown:
            for field in (20, 28, 32):
                ptr = struct.unpack_from("<I", chunk, field)[0]
                _require(0x10000 + META_COPY <= ptr < 0x10000 + NAMES, "foreign relocated header pointer")
                struct.pack_into("<I", chunk, field, ptr - META_DELTA)
        if i == COUNT - 1:
            # SPECIAL owns just these three descriptor fields and its digest.
            for off, value in ((0, special.RETAIL_FLAGS), (8, special.RETAIL_SIZE), (16, special.RETAIL_SIZE)):
                struct.pack_into("<I", chunk, off, value)
        chunks.append(chunk)
    _require(_sha(b"".join(chunks)) == GEOMETRY_SHA256, "foreign retail section geometry")


def _special_state(payload, grown):
    h = TABLE + (COUNT - 1) * 56
    fields = struct.unpack_from("<5I", payload, h)
    retail = (special.RETAIL_FLAGS, special.SECTION_VA, special.RETAIL_SIZE, special.RETAIL_RAW, special.RETAIL_SIZE)
    applied = (special.FLAGS, special.SECTION_VA, special.SIZE, special.RETAIL_RAW, special.SIZE)
    _require(fields in (retail, applied), "foreign SPECIAL section")
    _require(_sha(payload[special.RETAIL_RAW:special.RETAIL_RAW + special.RETAIL_SIZE]) == special.RETAIL_CONTENT_SHA256,
             "foreign pinned .XTLID content")
    state = "retail" if fields == retail else "applied"
    table_end = special.TABLE_RAW + special.TABLE_SIZE
    if grown or state == "applied":
        _require(not any(payload[special.RETAIL_RAW + special.RETAIL_SIZE:special.TABLE_RAW]), "foreign SPECIAL gap")
        _require(not any(payload[table_end:CODE_RAW]), "foreign SPECIAL padding")
        if state == "retail":
            _require(not any(payload[special.TABLE_RAW:table_end]), "partial SPECIAL table")
    else:
        _require(not any(payload[special.RETAIL_RAW + special.RETAIL_SIZE:]), "foreign retail padding")
    return state


def _descriptor(kind, digest, size=PAGE, extra=0):
    if kind == "code2":
        return struct.pack("<9I20s", 0x36, CODE2_VA, size, CODE2_RAW, size,
                           0x10000 + CODE2_NAME, 0, 0x10000 + CODE2_REFS,
                           0x10000 + CODE2_REFS, digest)
    code = kind == "code"
    return struct.pack("<9I20s", 0x36 if code else 0x03,
                       CODE_VA if code else DATA_VA + extra, PAGE + extra if code else PAGE,
                       CODE_RAW if code else DATA_RAW + extra, PAGE + extra if code else PAGE,
                       0x10000 + NAMES + (0 if code else 8), 0,
                       0x10000 + REFS + (0 if code else 4),
                       0x10000 + REFS + (0 if code else 4), digest)


def _digest(data):
    # Same length-prefixed SHA1 scheme as nfl2k5_bump_strength.section_digest.
    return hashlib.sha1(struct.pack("<I", len(data)) + data).digest()  # nosec B324


def count_differing_bytes(before, after):
    """Exact mismatch count over the common prefix, like comparing zip pairs.

    XBE writers change only a few small spans. Compare 64 KiB blocks in C and
    count individual bytes only where a block differs, retaining every change.
    No hashes, timestamps or cached identities participate in this count.
    """
    count = 0
    end = min(len(before), len(after))
    for offset in range(0, end, 64 * 1024):
        limit = min(end, offset + 64 * 1024)
        left, right = before[offset:limit], after[offset:limit]
        if left != right:
            count += sum(a != b for a, b in zip(left, right))
    return count


def _once_per_image(check):
    """A build asks for the same executable dozens of times between two changes. The complete bytes are the key, so one
    changed byte is a new check, and a refusal is never remembered."""
    passed: OrderedDict = OrderedDict()
    lock = threading.Lock()

    @wraps(check)
    def checked(payload):
        key = bytes(payload)
        with lock:
            if key in passed:
                passed.move_to_end(key)
                return passed[key]
        result = check(payload)
        with lock:
            passed[key] = result
            while len(passed) > 3:
                passed.popitem(last=False)
        return result
    return checked


def _validate(payload):
    grown, state, requests = _validate_bytes(payload)
    return grown, state, list(requests)


@_once_per_image
def _validate_bytes(payload):
    if is_scaleout(payload):
        return _validate_scaleout(payload)
    _require(payload[:4] == b"XBEH", "missing XBE header")
    if has_music(payload):
        from . import nfl2k5_music_storage as music_storage
        original, _ = music_storage.unwrap(payload)
        return _validate(original)
    base, headers, image_size = struct.unpack_from("<3I", payload, 0x104)
    count, table = struct.unpack_from("<II", payload, 0x11C)
    grown = count in (COUNT + 2, COUNT + 3)
    extended = count == COUNT + 3
    _require(base == 0x10000 and table == base + TABLE and count in (COUNT, COUNT + 2, COUNT + 3), "foreign XBE section table")
    _require(headers == PAGE if grown else headers in (META_COPY, logo.NEW_SIZE_OF_HEADERS), "foreign header size")
    _geometry(payload, grown)
    if extended:
        _library(payload, True)
    state = _special_state(payload, grown)
    requests = _read_directory(payload) if grown else []
    extra = _compact_extra(requests) + (_plan_extent(requests) if extended else 0)      # never both: play selection alone, or field art
    expected_size = EXT_FILE_SIZE if extended else FILE_SIZE if grown else special.FILE_SIZE if state == "applied" else special.RETAIL_FILE_SIZE
    expected_image = EXT_IMAGE_SIZE if extended else IMAGE_SIZE if grown else special.TABLE_VA + special.TABLE_SIZE - base if state == "applied" else special.RETAIL_IMAGE_SIZE
    _require(len(payload) == expected_size + extra and image_size == expected_image + extra, "foreign grown XBE extent")
    if grown:
        _require(_sha(payload[META_COPY:NAMES]) == METADATA_SHA256, "foreign relocated names/counters")
        _require(payload[NAMES:REFS] == b".ASTRAc\0.ASTRAd\0" and not any(payload[REFS:DIRECTORY]), "foreign new names/counters")
        # The unoverwritten suffix of the original metadata remains pinned too.
        if extended:
            _require(payload[META_START + 168:LIB_END] == _extra_header_tail(), "foreign extended header metadata")
            _require(not any(payload[FILE_SIZE:CODE2_RAW]), "foreign reserved music gap")
        else:
            _require(payload[META_START + 112:META_END] == payload[META_COPY + 112:NAMES], "foreign retired header metadata")
        _require(extended == _extended(requests), "foreign allocation page count")
        allocations = _allocations(requests)
        logo_site = next(a for a in allocations if a["owner"] == LOGO_REQUEST[0])
        _require(struct.unpack_from("<II", payload, 0x170) == HEADER_LOGO, "foreign grown logo pointer")
        _require(payload[HEADER_LOGO_OFFSET:HEADER_LOGO_OFFSET + HEADER_LOGO[1]] == logo.BLANK_LOGO, "foreign header logo")
        _require(payload[logo_site["raw"]:logo_site["raw"] + logo.LOGO_SIZE] == logo.RETAIL_LOGO, "foreign grown logo bitmap")
        for i, region in enumerate(_regions(requests)):
            raw = region["raw"]
            size = region["size"]
            content = payload[raw:raw + size]
            if region["kind"] == "data":
                _require(not any(content), "data page must be zero initialised")
            else:
                mask = bytearray(size)
                for a in allocations:
                    if a["kind"] == "code" and raw <= a["raw"] < raw + size:
                        start = a["raw"] - raw
                        mask[start:start + a["size"]] = b"\1" * a["size"]
                _require(all(owned or value == 0xCC for owned, value in zip(mask, content)), "foreign unallocated code padding")
            kind = "code2" if i == 2 else region["kind"]
            h = META_START + i * 56
            _require(payload[h:h + 56] == _descriptor(kind, _digest(content), size, _compact_extra(requests)), "foreign grown section header/digest")
    else:
        _require(_sha(payload[META_START:META_END]) == METADATA_SHA256, "foreign header names/counters")
        _require(logo.status(payload) in ("retail", "applied"), "foreign existing boot logo")
        padding = bytearray(payload[META_COPY:PAGE])
        if logo.status(payload) == "applied":
            start = logo.NEW_LOGO_VA - 0x10000 - META_COPY
            padding[start:start + logo.LOGO_SIZE] = bytes(logo.LOGO_SIZE)
        _require(not any(padding), "foreign header slack")
        requests = []
    image = XbeImage(payload)
    # Verify every section digest, including pre-existing owners, before writing.
    for s in image.sections:
        _require(payload[s.header + 36:s.header + 56] == _digest(payload[s.raw:s.raw + s.raw_size]), "stale section digest")
    return grown, state, requests


def status(payload: bytes) -> str:
    try:
        return "applied" if _validate(payload)[0] else "retail"
    except (ValueError, TypeError, KeyError, IndexError, struct.error, UnicodeError, zlib.error):
        return "foreign"


def special_state(payload: bytes) -> str:
    """Validated projection used by SPECIAL, without recursion through its state()."""
    return _validate(payload)[1]


def layout(payload: bytes) -> dict:
    if is_scaleout(payload):
        return _scaleout_layout(payload)
    grown, special_status, requests = _validate(payload)
    result = {"status": "applied" if grown else "retail", "special": special_status,
            "file_size": EXT_FILE_SIZE + _plan_extent(requests) if _extended(requests) else FILE_SIZE + _compact_extra(requests),
            "image_size": EXT_IMAGE_SIZE + _plan_extent(requests) if _extended(requests) else IMAGE_SIZE + _compact_extra(requests), "headers_size": PAGE,
            "regions": _regions(requests),
            "allocations": _allocations(requests) if grown else []}
    if has_music(payload):
        from . import nfl2k5_music_storage as music_storage
        result['file_size'] = len(payload)
        result['image_size'] = max(result['image_size'], music_storage.VA + music_storage.CAPACITY - 0x10000)
        result['regions'].append(dict(kind='read_only', va=music_storage.VA, raw=music_storage.RAW,
                                      size=music_storage.CAPACITY, flags=0x3A, music=True))
        result['allocations'].append(dict(owner=music_storage.OWNER, kind='read_only',
            va=music_storage.VA, raw=music_storage.RAW, size=music_storage.CAPACITY, align=PAGE))
    result["pages"] = _page_map(result["regions"], result["allocations"])
    result["capacity"] = _capacity(result["regions"], result["allocations"], scaleout=False)
    return result


def reservations(payload: bytes | None = None) -> list[dict]:
    """Owned parent pages and named children; parent overlap is intentional."""
    regions = layout(payload)["regions"] if payload is not None else _regions(())
    regions = [dict(r, va=r["va"] + offset, raw=r["raw"] + offset, size=min(PAGE, r["size"] - offset))
               for r in regions for offset in range(0, r["size"], PAGE)]
    result = [dict(start=hex(r["va"]), end=hex(r["va"] + r["size"]), size=r["size"], owner=OWNER,
                   basis="owned grown " + r["kind"] + " page; all unused bytes reserved")
              for r in regions if not r.get("music")]
    if payload is not None:
        for a in layout(payload)["allocations"]:
            result.append(dict(start=hex(a["va"]), end=hex(a["va"] + a["size"]), size=a["size"],
                               owner=a["owner"], basis="named " + a["kind"] + " allocation",
                               **({"parent_owner": OWNER} if a["owner"] not in EXTRA_SECTION_OWNERS else {})))
    return result


def _same_installed_requests(wanted, previous) -> bool:
    """An installed image matches a build's request set. b81 awards: the season award vote's fixed page is appended by
    its own owner after the build's allocation (honors.apply installs it), so an installed set may also hold exactly that
    one request; the page sits at its absolute address and every other owner steps over it, so nothing else moves."""

    if wanted == previous or wanted == [LOGO_REQUEST]:
        return True
    return (AWARDS_REQUEST in previous and AWARDS_REQUEST not in wanted
            and [r for r in previous if r != AWARDS_REQUEST] == wanted)


def apply(payload: bytes, requests=(), *, scaleout=False) -> tuple[bytes, dict]:
    _require(type(scaleout) is bool, "scaleout must be a boolean")
    grown, _, previous = _validate(payload)
    wanted = _requests(requests)
    if is_scaleout(payload):
        _require(_same_installed_requests(wanted, previous), "allocation requests differ; rebuild from base")
        return payload, {"status": "already_applied", "changed_bytes": 0, "allocations": _scale_allocations(previous)}
    if not grown and (scaleout or _needs_scaleout(wanted)):
        return _apply_scaleout(payload, wanted)
    _allocations(wanted)
    if grown:
        _require(not scaleout, "scale-out needs a rebuild from base")
        _require(_same_installed_requests(wanted, previous), "allocation requests differ; rebuild from base")
        return payload, {"status": "already_applied", "changed_bytes": 0, "allocations": _allocations(previous)}
    extra = _compact_extra(wanted)
    extended = _extended(wanted)
    if extended:
        _library(payload, False)
    logo_site = next(a for a in _allocations(wanted) if a["owner"] == LOGO_REQUEST[0])
    buf = bytearray(payload)
    plan = _plan_extent(wanted)
    buf.extend(bytes((EXT_FILE_SIZE + plan if extended else FILE_SIZE + extra) - len(buf)))
    buf[META_COPY:NAMES] = payload[META_START:META_END]
    for i in range(COUNT):
        for field in (20, 28, 32):
            off = TABLE + i * 56 + field
            struct.pack_into("<I", buf, off, struct.unpack_from("<I", buf, off)[0] + META_DELTA)
    buf[NAMES:REFS] = b".ASTRAc\0.ASTRAd\0"
    buf[REFS:DIRECTORY] = bytes(DIRECTORY - REFS)
    buf[CODE_RAW:DATA_RAW + extra] = b"\xcc" * (PAGE + extra)
    if extended:
        buf[LIB_COPY:LIB_COPY + LIB_END - LIB_START] = payload[LIB_START:LIB_END]
        for off, va in LIB_POINTERS:
            struct.pack_into("<I", buf, off, va + LIB_COPY - LIB_START)
        buf[META_START + 168:LIB_END] = _extra_header_tail()
        buf[CODE2_RAW:CODE2_RAW + PAGE + plan] = b"\xcc" * (PAGE + plan)
    buf[logo_site["raw"]:logo_site["raw"] + logo.LOGO_SIZE] = logo.RETAIL_LOGO
    buf[DIRECTORY:_directory_end(wanted)] = _directory(wanted, _code_bytes(buf, wanted))
    for i, region in enumerate(_regions(wanted)):
        raw = region["raw"]
        kind = "code2" if i == 2 else region["kind"]
        buf[META_START + i * 56:META_START + (i + 1) * 56] = _descriptor(kind, _digest(buf[raw:raw + region["size"]]), region["size"], extra)
    struct.pack_into("<II", buf, 0x108, PAGE, EXT_IMAGE_SIZE + plan if extended else IMAGE_SIZE + extra)
    struct.pack_into("<I", buf, 0x11C, COUNT + 3 if extended else COUNT + 2)
    struct.pack_into("<II", buf, 0x170, *HEADER_LOGO)
    result = bytes(buf)
    _require(status(result) == "applied", "grown XBE postcondition failed")
    return result, {"status": "applied", "experimental": True, "runtime_witnessed": False,
                    "changed_bytes": count_differing_bytes(payload, result) + len(result) - len(payload),
                    "file_growth": len(result) - len(payload), "allocations": _allocations(wanted),
                    "reservations": reservations(result)}


def install_code(payload: bytes, owner: str, code: bytes, *, previous: bytes | None = None) -> tuple[bytes, dict]:
    """Fill only an established code allocation, then seal its bytes and digest.

    A filled allocation can only be replayed with identical bytes. Reconfiguration
    requires a clean rebuild, so mixed owner payloads cannot be silently repaired.
    b780 n6: ``previous`` names the exact body an earlier release of this owner installed (same size); an allocation
    holding exactly those bytes is upgraded in place to ``code``. Same allocation and address; nothing else moves.
    """
    _require(previous is None or len(previous) == len(code), "an in-place upgrade keeps the owner's size")
    if is_scaleout(payload):
        return _install_scaleout(payload, owner, code, "code", previous=previous)
    grown, _, requests = _validate(payload)
    _require(grown, "code requires an established allocation")
    matches = [a for a in _allocations(requests) if a["owner"] == owner and a["kind"] == "code"]
    _require(len(matches) == 1, "owner has no code allocation")
    a = matches[0]
    _require(len(code) == a["size"], "code must fill its exact named allocation")
    old = payload[a["raw"]:a["raw"] + a["size"]]
    _require(old in (b"\xcc" * a["size"], code) or (previous is not None and old == previous),
             "foreign or differently configured owner code")
    buf = bytearray(payload)
    buf[a["raw"]:a["raw"] + a["size"]] = code
    buf[DIRECTORY:_directory_end(requests)] = _directory(requests, _code_bytes(buf, requests))
    # Reuse the production section digest helper for executable writes.
    from .nfl2k5_bump_strength import _sections, section_digest
    s = next(s for s in _sections(buf) if s.virtual_address <= a["va"] < s.virtual_address + s.raw_size)
    buf[s.header_offset + 36:s.header_offset + 56] = section_digest(buf, s)
    result = bytes(buf)
    _require(status(result) == "applied", "code install postcondition failed")
    return result, {"status": "applied", "edits": [{"label": owner, "va": hex(a["va"]), "size": a["size"]}],
                    **({"upgraded_from_previous": True} if previous is not None and old == previous != code else {})}


def extend_scaleout(payload: bytes, extra) -> tuple[bytes, dict]:
    """Append late-placed owners to an installed, sealed v3 image (b77-f4: the native repair path).

    ``apply`` treats an installed request set as immutable. A *late* owner (``LATE_OWNERS``) is placed after every
    other owner, so adding one cannot move an existing feature allocation; this function proves that (every old feature allocation
    must be byte-for-byte the same row), checks the new rows sit in unreserved padding, and reseals the directory,
    the section descriptors and their digests. Anything else (an owner that is not late, a duplicate, a legacy-format
    image, no room) refuses and leaves the payload untouched. The named
    directory spills may shorten the allocator's own metadata reservation by
    only their exact named slots of verified zero bytes. This exception never moves a feature.
    """

    _require(is_scaleout(payload), "a late owner can only be appended to a sealed scale-out image")
    _, _, current = _validate(payload)
    new = _requests(extra)
    new = [r for r in new if r != LOGO_REQUEST]
    _require(new and all(r[0] in LATE_OWNERS for r in new), "only late owners can be appended to an installed image")
    taken = {(o, k) for o, k, _s, _a in current}
    _require(not any((o, k) in taken for o, k, _s, _a in new), "owner already allocated in this image")
    wanted = _requests(list(current) + new)
    before, after = _scale_allocations(current), _scale_allocations(wanted)
    directory_tail = _directory_code_size(wanted) - _directory_code_size(current)
    stable = before
    if directory_tail:
        # A v3 -> v4 conversion adds the pool's directory document page at POOL_VA. That page is new pool
        # storage, not a reassignment of the directory page's tail, so the tail arithmetic covers only the
        # directory page's own metadata rows (b778 bd3, from bf1).
        old_directory = [r for r in before if r["owner"] == DIRECTORY_OWNER and r["va"] < POOL_VA]
        new_directory = [r for r in after if r["owner"] == DIRECTORY_OWNER and r["va"] < POOL_VA]
        _require(directory_tail > 0
                 and sum(r["size"] for r in old_directory)-sum(r["size"] for r in new_directory) == directory_tail,
                 "foreign directory tail reassignment")
        stable = [r for r in before if r["owner"] != DIRECTORY_OWNER]
    _require(all(row in after for row in stable), "appending the owner would move an existing allocation")
    added = [row for row in after if row not in before and row["owner"] != DIRECTORY_OWNER]
    _require(added and all(row["owner"] in LATE_OWNERS for row in added), "unexpected allocation change")
    buf = bytearray(payload)
    # b778-xs1: a late owner that no v3 run holds is appended to the pool, growing it (and converting a v3 image to
    # v4) without moving any byte that is already placed.
    buf.extend(bytes(max(0, SCALE3_FILE_SIZE + _pool_size(wanted) - len(buf))))
    # b778 bd3: a named directory slot is carved out of the allocator's own metadata page. Before the append that
    # page held the sealed directory block, whose document can reach past the new slot's start (the v3 document
    # grows with the request set; when it no longer fits above the slots, the append converts the image to v4 and
    # the document moves to the pool page). Those bytes are the allocator's own metadata, never another owner's: a
    # slot may only cover the old metadata rows, and any non-zero byte in it must lie inside the old document.
    metadata = [r for r in before if r["owner"] == DIRECTORY_OWNER and r["va"] < POOL_VA]
    document_end = SCALE_DIRECTORY + _directory_document_size(payload)
    for row in added:
        content = buf[row["raw"]:row["raw"] + row["size"]]
        pooled = row["va"] >= POOL_VA
        if row["owner"] in DIRECTORY_CODE_OWNERS and not pooled:
            _require(any(m["raw"] <= row["raw"] and row["raw"] + row["size"] <= m["raw"] + m["size"] for m in metadata),
                     "the new owner's span is not the allocator's own metadata")
            _require(not any(content[max(0, document_end - row["raw"]):]),
                     "the new owner's span is not unreserved padding")
            buf[row["raw"]:row["raw"] + row["size"]] = (b"\xcc" if row["kind"] == "code" else b"\0") * row["size"]
            continue
        pad = b"\xcc" if row["kind"] == "code" and row["owner"] not in DIRECTORY_CODE_OWNERS and not pooled else b"\0"
        _require(content == pad * row["size"], "the new owner's span is not unreserved padding")
        if row["kind"] == "code" and (row["owner"] in DIRECTORY_CODE_OWNERS or pooled):
            buf[row["raw"]:row["raw"] + row["size"]] = b"\xcc" * row["size"]
    _seal_scaleout(buf, wanted)
    result = bytes(buf)
    _require(status(result) == "applied", "appended allocation postcondition failed")
    _require(_read_scale_directory(result) == wanted, "appended allocation directory differs")
    if any(o == "nfl2k5_module_loader" for o, _k, _s, _a in current):
        from . import nfl2k5_module_loader as module_loader   # its gate names a section header, which v4 moves
        result = module_loader.follow_header(payload, result)
    return result, {"status": "applied", "changed_bytes": count_differing_bytes(payload, result),
                    "allocations": added, "existing_allocations_unchanged": not directory_tail,
                    "existing_feature_allocations_unchanged": True,
                    "directory_tail_reassigned_bytes": directory_tail}


def allocation_evidence(retail: bytes, manifest, *, allocated: bytes | None = None) -> dict:
    """Pinned mapping/ownership proof and byte-granular reference inventory.

    Legacy pages require zero encodings. Large v3 mappings use the same fresh
    section policy as music: all pointer-shaped candidates remain in the receipt,
    without treating them as rooted references or declaring a retail cave free.
    Register-synthesised addresses, kernel acceptance and gameplay are unproved.
    """
    from .nfl2k5_cave_oracle import RETAIL_SHA256
    image = XbeImage(retail)
    _require(image.sha256 == RETAIL_SHA256 == manifest.document.get("retail_sha256"), "allocation proof needs pinned retail and matching manifest")
    _validate(retail)
    _require(image.base + image.image_size <= CODE_VA and all(s.end <= CODE_VA for s in image.sections), "new pages overlap retail")
    _require(special.TABLE_VA + special.TABLE_SIZE <= CODE_VA, "new pages overlap SPECIAL")
    # Match the manifest builder's complete dormant-owner request set. This is
    # an ownership proof only; apply() still allocates exactly its caller's set.
    dormant = dormant_union()
    if allocated is not None:
        children = layout(allocated)["allocations"]
        proof_regions = [r for r in layout(allocated)["regions"] if not r.get("music")]
    elif _needs_scaleout(dormant):
        # Beta-62 owners put the dormant union on the v3 page pools.
        children = _scale_allocations(dormant)
        proof_regions = [r for r in _scale_regions(dormant)
                         if r["kind"] != "read_only" or r["flags"] & 4]
    else:
        children = _allocations(dormant)
        proof_regions = _regions([(a["owner"], a["kind"], a["size"], a["align"]) for a in children if a["kind"] != "read_only"])
    for region in proof_regions:
        r = dict(start=hex(region["va"]), end=hex(region["va"] + region["size"]))
        overlaps = manifest.overlaps(int(r["start"], 0), int(r["end"], 0), exclude_owner=OWNER)
        for overlap in overlaps:
            start, end = overlap.start, overlap.end
            _require(any(a["owner"] == overlap.detail.split(":", 1)[0] and a["va"] <= start < end <= a["va"] + a["size"]
                         for a in children), "new pages overlap another manifest owner")
    page_numbers = {va // PAGE for r in proof_regions for va in range(r["va"], r["va"] + r["size"], PAGE)}
    def in_pages(va):
        return va // PAGE in page_numbers
    hits = []
    legacy_hits = []
    spans = [(image.base, retail[:image.headers_size], False)]
    spans += [(s.start, retail[s.raw:s.raw + s.raw_size], s.executable) for s in image.sections]
    for base, data, executable in spans:
        for off in range(len(data)):
            if off + 4 <= len(data) and in_pages(struct.unpack_from("<I", data, off)[0]):
                target = struct.unpack_from("<I", data, off)[0]
                hits.append((base + off, "absolute", target))
                if target < EXT_IMAGE_SIZE + image.base:
                    legacy_hits.append(hits[-1])
            if not executable:
                continue
            op, prefix, width = data[off], 0, 0
            if op in (0xE8, 0xE9):
                prefix, width = 1, 4
            elif op == 15 and off + 1 < len(data) and 0x80 <= data[off + 1] <= 0x8F:
                prefix, width = 2, 4
            elif op == 0xEB or 0x70 <= op <= 0x7F or 0xE0 <= op <= 0xE3:
                prefix, width = 1, 1
            if width and off + prefix + width <= len(data):
                delta = int.from_bytes(data[off + prefix:off + prefix + width], "little", signed=True)
                target = (base + off + prefix + width + delta) & 0xFFFFFFFF
                if in_pages(target):
                    hits.append((base + off, "relative", target))
                    if target < EXT_IMAGE_SIZE + image.base:
                        legacy_hits.append(hits[-1])
            # Operand-size-overridden near transfers truncate EIP to 16 bits;
            # they cannot encode either page above 16 MiB.
    scaled = is_scaleout(allocated) if allocated is not None else _needs_scaleout(dormant)
    _require(not (legacy_hits if scaled else hits), f"retail reference encodings into legacy owned pages: {hits[:8]}")
    return {"allocation": "new_preloaded_sections", "start": hex(CODE_VA), "end": hex(max(r["va"] + r["size"] for r in proof_regions)),
            "regions": proof_regions,
            "encoded_references": hits, "legacy_encoded_references": legacy_hits,
            "pages": _page_map(proof_regions, children), "allocations": children,
            "retail_mapping_overlaps": [], "manifest_overlaps": [], "retail_sha256": image.sha256,
            "reference_policy": ("v3 adds loader mappings, never overwrites a retail cave; all raw encoding candidates retained; legacy pages retain zero-encoding gate"
                                 if scaled else "all allocated pages have zero byte-granular retail reference encodings"),
            "cave_verdict": "unmapped; owned loader allocation, not a free retail cave",
            "proof_boundary": "structural mapping and complete raw encoding inventory; candidates are not proved runtime references or freedom; loader/gameplay unwitnessed"}


# Scale-out v3 retains every existing owner VA and raw offset. Three larger
# sections provide page-granular RX, RW and general RO service. The fixed music
# slot remains independent. No descriptor touches the live header caves at A10.
LEGACY_OWNERS = frozenset((LOGO_REQUEST[0], "nfl2k5_dynamic_kickoff_relocated",
    "nfl2k5_scorebug_runtime", "nfl2k5_defensive_try", "nfl2k5_momentum", "nfl2k5_zone_drop"))
SCALE_RUNS = (
    ("code", 0x14DA000, 24),
    ("data", 0x14F2000, 20),
    ("read_only", 0x1506000, 5),
)
SCALE_COUNT = COUNT + 3 + len(SCALE_RUNS)
SCALE_HEADER_END = 0xA10
SCALE_NAMES = DIRECTORY + 64
SCALE_NAMES_END = SCALE_NAMES + (SCALE_COUNT + 1 - COUNT) * 12
SCALE3_FILE_SIZE = EXT_FILE_SIZE + sum(n * PAGE for _, _, n in SCALE_RUNS)
SCALE_IMAGE_SIZE = max(va + n * PAGE for _, va, n in SCALE_RUNS) - 0x10000
SCALE_DIRECTORY = SCALE3_FILE_SIZE - 5 * PAGE
# b778-xs1: scale-out v4 ("SP04"), the second scale-out. The v3 runs above are full (16 RX bytes, 0 RW, 16 RO in the
# complete union), the v3 directory page had 19 compressed bytes left and the request list 1 slot. The header page has
# room for exactly one more section descriptor (index 7 at 0x9C8, the last whole descriptor before the live header
# caves at 0xA10), so v4 adds ONE section: the growable pool, preloaded writable+executable (flags 0x07, like retail
# .data and Career Home's section), at the first page above the v3 image (0x150B000) and at the end of the file.
# * Every v3 allocation keeps its VA and raw offset: the pool is only used for what no longer fits the v3 runs
#   (a whole owner, never split), and late owners still go first-fit into the v3 runs before the pool.
# * The pool's first page holds the allocation directory document (the v3 page keeps its seals and directory code
#   slots), so the request list is bounded by MAX_REQUESTS, not by 1,104 bytes.
# * The pool grows a page at a time as owners are appended (extend_scaleout): the section is last in VA and in the
#   file, so growing it moves nothing. Its resident cost is exactly its pages (owners + one directory page).
# * The pool takes descriptor index 6 and the v3 name slot 6 (".AS0006"); the optional music/Career Home section
#   moves to index 7 with its name and page counters in the free 12 bytes after the header directory digest (0xDD4).
# * A request set that fits v3 still produces exactly the v3 bytes; a v4 image always uses its pool (canonical).
SCALE4_TAG = EXT_MAGIC + b"SP04"
POOL_VA = SCALE_IMAGE_SIZE + 0x10000      # 0x150B000, the end of the v3 read-only run
POOL_RAW = SCALE3_FILE_SIZE
POOL_FLAGS = 0x07
POOL_DOC = PAGE                           # the directory document page at the start of the pool
MAX_POOL_PAGES = 1024                     # 4 MiB of address space; resident cost is only the pages in use
POOL_INDEX = SCALE_COUNT - COUNT          # descriptor/name slot 6
EXTRA4_NAME = DIRECTORY + 52              # 0xDD4: 8-byte name + two 16-bit page counters of the index-7 extra section
SCALE_FILE_SIZE = POOL_RAW + MAX_POOL_PAGES * PAGE   # upper bound of any scale-out image (bounded reads)
SCALE_DIRECTORY_VA = SCALE_RUNS[-1][1]
DEBUG_START, DEBUG_END = LIB_END, 0xA10
DEBUG_COPY = SCALE_NAMES_END
DEBUG_SHA256 = 'f0b03ce7d5f3562f7d91f4de5f6a8a5fe1f8d6d13de53bd5d98a53de92e2f424'
DEBUG_POINTERS = ((332, 68040), (336, 68093), (340, 68004))
DIRECTORY_OWNER = "nfl2k5_xbe_space_directory"
# The named spill owns the last 512 bytes of the allocator's own metadata
# page. Its presence reduces the compressed-directory budget and makes the
# existing general RO section executable, still without write permission.
# No feature address, section extent or executable file size changes.
DIRECTORY_CODE_OWNER = "nfl2k5_human_tap_burst_spill"
DIRECTORY_CODE_REQUEST = (DIRECTORY_CODE_OWNER, "code", 512, 16)
# Fixed slots are counted backward from the page end. A missing slot stays
# zero and belongs to the allocator directory, so any insertion order preserves
# every existing feature address. Old ordinary-pool owner names stay valid.
DIRECTORY_CODE_REQUESTS = (
    DIRECTORY_CODE_REQUEST,
    ("nfl2k5_draft_picks_spill", "code", 544, 16),
    ("nfl2k5_hback_spill", "code", 1024, 16),
    ("nfl2k5_team_ratings_spill", "code", 448, 16),
    ("nfl2k5_team_ratings_spill", "read_only", 464, 16),
)
DIRECTORY_CODE_OWNERS = tuple(r[0] for r in DIRECTORY_CODE_REQUESTS)
MAX_REQUESTS = 320  # b778-xs1: v3 directories still hold what fits their page; larger sets use the v4 pool page
MAX_REQUEST_BYTES = 96 * PAGE
# M3 keeps the original MyCareer RW block and explicitly requests the final
# scale-out RW page. Its code moves behind the old packing, leaving every
# other owner's address unchanged, including in partial request unions.
MYCAREER_M3_STATE_OWNER = "nfl2k5_my_career_m3"
# b76-k1: placed after every other scale-out owner (see _scale_allocations).
LATE_OWNER = "nfl2k5_k128"
# b77-f4: more late owners, placed in this order after every other owner (K128 first, so its address never moves).
# A late owner can also be appended to an installed, sealed image with extend_scaleout() without moving anything.
# b77-v1b: the period goalposts owner is placed after them the same way (i1: after F4 and F4b, the order the native
# repairs append them to the v0.5 directory), so adding it moves no other owner's address.
# b77-f5: the Player Card honors page last (its native repair runs after F4, F4b and V1b).
# b779-ce1: owners whose "read_only" bytes are x86 helpers the game calls. The read-only run must then be executable even
# when no directory-code owner makes it so (Coach Edwards' old settings: Classic teams without On-demand Career Home:
# "the classic helper page is not executable", hours into a build). Plans that already had an executable run keep
# the same section flags, so no shipped layout changes.
EXECUTABLE_READ_ONLY_OWNERS = ("nfl2k5_classic_teams",)
LATE_OWNERS = (LATE_OWNER, "nfl2k5_letter_grades", "nfl2k5_letter_grades_progress",  # b77-f4b: progression after F4
               "nfl2k5_period_goalposts", "nfl2k5_honors",
               "nfl2k5_champions",  # b779-hn1: Super Bowl pop-up, champions history, award voting (installed with the honors owner)
               "nfl2k5_coach_ai",
               "nfl2k5_draft_picks", "nfl2k5_hback",
               "nfl2k5_moment_coaches", "nfl2k5_moment_context", "nfl2k5_human_tap_burst", *DIRECTORY_CODE_OWNERS, "nfl2k5_team_ratings", "nfl2k5_team_ratings_display",
               "nfl2k5_classic_teams",  # b775-ct1: the classic teams' helpers, the last read-only bytes
               "nfl2k5_hair_styles",  # b775-hs1: last, so it never moves another owner
               "nfl2k5_cpu_qb_reads", "nfl2k5_db_ball_play",  # b776-ai2: CPU QB reads, then defender ball play, after every b775 owner
               "nfl2k5_play_art_routes",  # b776-pa2 (int2: after the two CPU AI owners; it never moves another owner)
               "nfl2k5_team_number_scale",  # b776-ns1 (int2: after play art routes)
               "nfl2k5_run_blocking",  # b777-ol1 (int7: after the jersey number sizes)
               "nfl2k5_qb_accuracy",  # b777-qb3/qb4 (int7: after run blocking)
               "nfl2k5_formation_art_spacing",  # b777-tp1: after QB accuracy
               "nfl2k5_force_out",  # b778-fo1: after the formation art spacing
               "nfl2k5_front_office_delegation",  # b81 I18: after force-out
               "nfl2k5_practice_injuries",  # b778-pi1: after force-out
               "nfl2k5_ball_carrier_ai",  # b778-ai5: after practice injuries
               "nfl2k5_star_retention",  # b778-fa1: after modern sideline catches
               "nfl2k5_star_career",  # b778-st2: after star retention
               "nfl2k5_cpu_money_downs_late",  # b778-ai6: after every other b778 late owner
               "nfl2k5_cpu_money_downs_late_state",  # b778-ai6: the helper's runtime state
               "nfl2k5_draft_clock",  # b778-dr1: after the ai6 pair
               "nfl2k5_weekly_progression",  # b778-pg1: after the draft clock
               "nfl2k5_player_progress_screen",  # b778-pg2: after weekly progression
               "nfl2k5_contract_college_guard",  # b778-cr1: after the Player Progress screen
               "nfl2k5_sim_cb_tackles",  # b778-cb1: after the Contracts guard
               "nfl2k5_clock_led",  # b778-sd4: after the cornerback tackle owner
               "nfl2k5_cpu_third_down",  # b778-ai8: third-down run preference, after the clock LED
               "nfl2k5_return_coverage",  # b778-kr1: return coverage pursuit angles, before the module loader (int3)
               "nfl2k5_pass_protection",  # b778-pr1: after every other b778 owner, before the module loader
               "nfl2k5_pass_rush_stats",  # b779-st1: pressures / QB hits / allowed stats, before the module loader
               "nfl2k5_module_loader",  # b778-xs1: last (it needs Career Home and gates screens; integration: after this round's owners)
               "nfl2k5_preseason_warning",  # b779-rc1: 16-byte RW "already warned" byte, after the module loader
               "nfl2k5_sim_rb_injuries",  # b779-sim2: weekly RB injury roll and simulated-game carrier guard (int1: after rc1)
               "nfl2k5_sim_realism",  # b779-sim2 r4: scheduled-sim season realism
               "nfl2k5_sim_realism_state",  # b779-sim2 r4: its 16-byte hand-off state
               "nfl2k5_coach_carousel",  # b780-c6: the coaching carousel at Advance to offseason (code + parameters)
               "nfl2k5_franchise_footer",  # b780 j23: the franchise extension footer host (after Player Progress)
               "nfl2k5_history",  # b780 j23: the franchise history capture (after the footer host it reads)
               "nfl2k5_history_screen",  # b780-j4: the History screen, box scores, game log (after every b779 owner)
               "nfl2k5_standings_records",  # b780-j1: Team Standings records (2,304 code + 16 RW bytes), last
               "nfl2k5_cpu_passer_iq",  # b780 a-passer: the CPU passer's checkdown factor and its per-play state
               "nfl2k5_cpu_clock2",  # b780 b-clock: modern CPU clock management, after every b779 owner
               "nfl2k5_runner_vision",  # b780 cv2-runner: CPU carriers read where defenders go (after ball_carrier_ai)
               "nfl2k5_dive_window",  # b780-cv3: defenders leap only for balls they can reach (after every b779 owner)
               "nfl2k5_catch_snap_limit")  # b780-cv4: defender catch snap limit, last (it never moves another owner)
# b780-cv5: the speed separation slider's 1,024-byte code owner goes after every other late owner (it hooks the speed
# mapper epilogue and nothing else), so it never moves another owner's address. It is appended as its own statement.
LATE_OWNERS += ("nfl2k5_speed_threshold",)
LATE_OWNERS += ("nfl2k5_scramble_blocking",)  # b780-cv7: receivers block for a scrambling QB (after every other late owner)
LATE_OWNERS += ("nfl2k5_protection_calls",)  # b780 p1-slide: the user's slide call at the line (code + 16-byte RW state)
LATE_OWNERS += ("nfl2k5_audible_legend",)  # b780-p3: audible panel lift + on-screen button legend (code only)
LATE_OWNERS += ("nfl2k5_lineup_roles",)  # b780 sub1: third-down back on passing downs + the FB fallback (code only)  (reserved by the first space pass)
LATE_OWNERS += ("nfl2k5_intro_autoskip",)  # b780-mem1: the pregame intro skips itself when its director could not load (64 B code)  (reserved by the first space pass)
LATE_OWNERS += ("nfl2k5_injured_reserve",)  # b780 IR1: modern franchise injured reserve (code + its 5,312-byte store)  (reserved by the first space pass)
LATE_OWNERS += ("nfl2k5_rookie_faces_hair",)  # b780 GEN1 Q81: rookie hair styles from the faces, appended at the
# rookie faces image step only when Hair styles is on (so 64 MB builds never take it); last, so it moves nothing
# b780-int: the hair owner stays after lineup_roles, intro_autoskip and injured_reserve: all are reserved by the first space pass, the hair owner
# is appended at the rookie faces image step, so an earlier place would move them and extend_scaleout refuses.
LATE_OWNERS += ("nfl2k5_offset_toss",)  # Installed after every other owner, including the rookie hair pass.
# These standard-edition slots were witnessed together in the Xbox. Keeping the vacant gadget
# slots ahead of Coach Matchup also permits a later in-place install on an existing disc.
GADGET_OWNER = "nfl2k5_gadget_proof"
GADGET_REQUESTS = ((GADGET_OWNER, "code", 2048, 16), (GADGET_OWNER, "read_only", 12800, 16))
BACKFIELD_REQUEST = ("nfl2k5_backfield_cards", "code", 176, 16)
GADGET_CODE_VA = 0x151F680
BACKFIELD_VA = 0x1523080
FRANCHISE_OWNERSHIP = "nfl2k5_franchise_ownership"
# Keep this optional page independent of the shipped gadget/cards slots and the
# reviewed standard simulator page (0x1524000 through 0x1527FFF).
FRANCHISE_OWNERSHIP_VA = 0x1528000
FRANCHISE_OWNERSHIP_SIZE = PAGE
LINEUP_SLOT_VA = {GADGET_REQUESTS[0][:2]: GADGET_CODE_VA,
                  GADGET_REQUESTS[1][:2]: GADGET_CODE_VA + GADGET_REQUESTS[0][2],
                  BACKFIELD_REQUEST[:2]: BACKFIELD_VA}
LATE_OWNERS += (GADGET_OWNER, BACKFIELD_REQUEST[0])
QB_INJURY_OWNER = "nfl2k5_sim_qb_injuries"
QB_INJURY_REQUEST = (QB_INJURY_OWNER, "code", 4 * PAGE, PAGE)
LATE_OWNERS += (QB_INJURY_OWNER,)
LATE_OWNERS += (FRANCHISE_OWNERSHIP,)
# b81 qb34: the quarterback room (who starts, emergency moves) has three fixed pages right after the ownership page. Like
# that page it is placed at an absolute address and never advances the pool cursor. Every other pool owner steps over
# this range whether or not the room is requested, so the room can be added later, in any install order, and an owner
# installed before it can never take its address. No shipped or tested layout reaches 0x1529000 (qb34 evidence/owner).
QB_ROOM_OWNER = "nfl2k5_qb_room"
QB_ROOM_VA = 0x1529000
QB_ROOM_SIZE = 3 * PAGE
QB_ROOM_REQUEST = (QB_ROOM_OWNER, "code", QB_ROOM_SIZE, PAGE)
LATE_OWNERS += (QB_ROOM_OWNER,)
# b81 qb34 4b (DESIGN_CHANGES C20): the quarterback trades page, fixed right after the room's three pages and placed
# like them: at its absolute address, never advancing the pool cursor. Every other pool owner steps over the whole span
# 0x1529000..0x152CFFF whether or not either is requested, so the room keeps its address with or without trades, trades
# can be added later in any order, and no other owner can take either address.
QB_TRADES_OWNER = "nfl2k5_qb_trades"
QB_TRADES_VA = QB_ROOM_VA + QB_ROOM_SIZE
QB_TRADES_SIZE = PAGE
QB_TRADES_REQUEST = (QB_TRADES_OWNER, "code", QB_TRADES_SIZE, PAGE)
LATE_OWNERS += (QB_TRADES_OWNER,)
QB_FIXED_OWNERS = (QB_ROOM_OWNER, QB_TRADES_OWNER)
QB_FIXED_SPAN = (QB_ROOM_VA, QB_TRADES_VA + QB_TRADES_SIZE)
# b81 helmet sides (b): helmet-number route 5 binds set E. One fixed page right after the quarterback trades page (its
# cave, route table, name and its row record, which the game writes: the pool is RWX), placed like the quarterback pages:
# at its absolute address, never advancing the pool cursor. Every other pool owner steps over the whole span
# 0x1529000..0x152DFFF whether or not it is requested, so an owner a disc lacks (the injury bank of a disc built with
# Simulated injuries Retail) can still be added in place after it (review 11/22). No layout but this owner's reaches
# 0x1529000 (see the quarterback room above).
HELMET_SIDES_OWNER = "nfl2k5_helmet_side_numbers"
HELMET_SIDES_VA = QB_TRADES_VA + QB_TRADES_SIZE
HELMET_SIDES_SIZE = PAGE
HELMET_SIDES_REQUEST = (HELMET_SIDES_OWNER, "code", HELMET_SIDES_SIZE, PAGE)
LATE_OWNERS += (HELMET_SIDES_OWNER,)
# b81 CPU trades at every position (trades-all, RULINGS R1): two fixed pages right after the helmet-sides page (code,
# settings record, counters and event ring), placed like the pages above: at their absolute address, never advancing the
# pool cursor. Every other pool owner steps over 0x1529000..0x152FFFF whether or not they are requested, so the owner can
# be added in place to a disc that lacks it, in any order. No layout but these owners' reaches 0x1529000.
CPU_TRADES_OWNER = "nfl2k5_cpu_trades"
CPU_TRADES_VA = HELMET_SIDES_VA + HELMET_SIDES_SIZE
CPU_TRADES_SIZE = 2 * PAGE
CPU_TRADES_REQUEST = (CPU_TRADES_OWNER, "code", CPU_TRADES_SIZE, PAGE)
LATE_OWNERS += (CPU_TRADES_OWNER,)
FIXED_PAGE_OWNERS = (FRANCHISE_OWNERSHIP, QB_ROOM_OWNER, QB_TRADES_OWNER, HELMET_SIDES_OWNER, CPU_TRADES_OWNER)
FIXED_SPAN_END = CPU_TRADES_VA + CPU_TRADES_SIZE     # every pool owner steps over QB_ROOM_VA..FIXED_SPAN_END
# b81 game outcomes: one fixed page at 0x1534000 for the simulated-game outcomes owner (home field, game-day form, the
# simulator's two-point chart and tie roll, the regulation end, goal-line runs; code, constants and its per-fixture state:
# the pool is RWX). Placed like the quarterback and helmet pages: at its absolute address, never advancing the pool cursor,
# with its own step-over (to_pool, after the fixed-span chain), so every other pool owner steps over 0x1534000..0x1534FFF
# whether or not it is requested and the owner can be added in place after every other owner. 0x152E000..0x1533FFF are
# claimed by other beta 81 lanes (CPU trades, modern jersey numbers, awards, classic crowd, SportsCenter news;
# coord/PAGES_AND_SEEDS.md), so this page sits after them.
SIM_OUTCOMES_OWNER = "nfl2k5_sim_outcomes"
SIM_OUTCOMES_VA = 0x1534000
SIM_OUTCOMES_SIZE = PAGE
SIM_OUTCOMES_REQUEST = (SIM_OUTCOMES_OWNER, "code", SIM_OUTCOMES_SIZE, PAGE)
LATE_OWNERS += (SIM_OUTCOMES_OWNER,)
FIXED_PAGE_OWNERS += (SIM_OUTCOMES_OWNER,)


# b81 #45 (sim speed): seven fixed pages at 0x1535000 for the team-building owner's pace page (tools/team_building/pace.c:
# the free-agency day's rating memo and rank lists): the code page (with one writable word, the day pointer: the pool is
# RWX) and, since the review (L1), the six pages of the day state 0x1536000..0x153BFFF, so the day needs no stack. Placed
# like the pages above: at its absolute address, never advancing the pool cursor, so every other pool owner steps over
# 0x1535000..0x153BFFF whether or not it is requested, and the owner can be added in place after every other owner (team
# building's Studio step runs after the late owners). 0x152E000..0x1534FFF are other beta 81 lanes' pages
# (coord/PAGES_AND_SEEDS.md). The economy's economy_rank_any and the day calls (0x24849A and the free-agency screen's
# 0x36260D, 0x3631E8, 0x36324D) name its address.
TEAM_BUILDING_PACE_OWNER = "nfl2k5_team_building_pace"
TEAM_BUILDING_PACE_VA = 0x1535000
TEAM_BUILDING_PACE_SIZE = 7 * PAGE
TEAM_BUILDING_PACE_REQUEST = (TEAM_BUILDING_PACE_OWNER, "code", TEAM_BUILDING_PACE_SIZE, PAGE)
LATE_OWNERS += (TEAM_BUILDING_PACE_OWNER,)
FIXED_PAGE_OWNERS += (TEAM_BUILDING_PACE_OWNER,)
# b81 sim kickoff: the CPU kicker range helper (nfl2k5_cpu_kick_range: the launch
# power and the fourth-down range for CPU kickers of CPU teams), a 192-byte pool request, the last late owner (it moves
# nobody); installed with the kicking fixes after every other allocator owner.
CPU_KICK_RANGE_OWNER = "nfl2k5_cpu_kick_range"
CPU_KICK_RANGE_REQUEST = (CPU_KICK_RANGE_OWNER, "code", 192, 16)
LATE_OWNERS += (CPU_KICK_RANGE_OWNER,)
# b81 sim kickoff: CPU fourth-down long field goal decision helper
# (nfl2k5_cpu_long_fg, takes over FUN_0018B120's range store 0x18B1EE by caller return address 0x20AF9F / 0x20B2A6),
# a 320-byte pool request, appended last after SC3 (it moves nobody).
CPU_LONG_FG_OWNER = "nfl2k5_cpu_long_fg"
CPU_LONG_FG_REQUEST = (CPU_LONG_FG_OWNER, "code", 320, 16)
LATE_OWNERS += (CPU_LONG_FG_OWNER,)
# b81 sim kickoff R3-1..R3-3 (stacked after scoring2 rev 4 freeze): 288-byte RX helper riding with nfl2k5_sim_outcomes
# (PAT-from-2 try guard, touchback net record, onside state sync, ko_map floor clamp); appended last (it moves nobody
# and adds zero pool pages).
SIM_OUTCOMES_R3_OWNER = "nfl2k5_sim_outcomes_r3"
SIM_OUTCOMES_R3_REQUEST = (SIM_OUTCOMES_R3_OWNER, "code", 288, 16)
LATE_OWNERS += (SIM_OUTCOMES_R3_OWNER,)
# b81 stream-yards (W^X data/code separation for xemu TCG 4 KiB SMC safety):
# Mutable runtime state must never share a 4 KiB page with executing code (writing to a translated code page triggers
# QEMU/xemu TCG notdirty_write + tb_invalidate_phys_page_fast + cpu_loop_exit_restore, which corrupts lazy x87 fpstt).
# Four fixed zero-initialized data-only pages (0x153D000..0x1540000) hold mutable state for sim_outcomes, cpu_trades,
# helmet_side_numbers, and gadget_proof; one fixed code page (0x1541000) holds qb_room's .text.mid/.text.tail so
# 0x152B000 is pure data. All sit above 0x153C000 (moving no earlier allocation and leaving 0x153C320..0x153CFFF open).
SIM_OUTCOMES_STATE_OWNER = "nfl2k5_sim_outcomes_state"
SIM_OUTCOMES_STATE_VA = 0x153D000
SIM_OUTCOMES_STATE_SIZE = PAGE
SIM_OUTCOMES_STATE_REQUEST = (SIM_OUTCOMES_STATE_OWNER, "data", SIM_OUTCOMES_STATE_SIZE, PAGE)
CPU_TRADES_STATE_OWNER = "nfl2k5_cpu_trades_state"
CPU_TRADES_STATE_VA = 0x153E000
CPU_TRADES_STATE_SIZE = PAGE
CPU_TRADES_STATE_REQUEST = (CPU_TRADES_STATE_OWNER, "data", CPU_TRADES_STATE_SIZE, PAGE)
HELMET_SIDES_STATE_OWNER = "nfl2k5_helmet_side_numbers_state"
HELMET_SIDES_STATE_VA = 0x153F000
HELMET_SIDES_STATE_SIZE = PAGE
HELMET_SIDES_STATE_REQUEST = (HELMET_SIDES_STATE_OWNER, "data", HELMET_SIDES_STATE_SIZE, PAGE)
GADGET_STATE_OWNER = "nfl2k5_gadget_proof_state"
GADGET_STATE_VA = 0x1540000
GADGET_STATE_SIZE = PAGE
GADGET_STATE_REQUEST = (GADGET_STATE_OWNER, "data", GADGET_STATE_SIZE, PAGE)
QB_ROOM_TAIL_OWNER = "nfl2k5_qb_room_tail"
QB_ROOM_TAIL_VA = 0x1541000
QB_ROOM_TAIL_SIZE = PAGE
QB_ROOM_TAIL_REQUEST = (QB_ROOM_TAIL_OWNER, "code", QB_ROOM_TAIL_SIZE, PAGE)
LATE_OWNERS += (SIM_OUTCOMES_STATE_OWNER, CPU_TRADES_STATE_OWNER, HELMET_SIDES_STATE_OWNER,
                GADGET_STATE_OWNER, QB_ROOM_TAIL_OWNER)
FIXED_PAGE_OWNERS += (SIM_OUTCOMES_STATE_OWNER, CPU_TRADES_STATE_OWNER, HELMET_SIDES_STATE_OWNER,
                      GADGET_STATE_OWNER, QB_ROOM_TAIL_OWNER)


def _sim_outcomes_at(owner, at, size, align):
    """b81 game outcomes: the fixed page's pool offset for its owner; any other owner overlapping it steps past it."""
    page = SIM_OUTCOMES_VA - POOL_VA
    if owner == SIM_OUTCOMES_OWNER:
        return page
    if at < page + SIM_OUTCOMES_SIZE and at + size > page:
        return (page + SIM_OUTCOMES_SIZE + align - 1) & -align
    return at
# b77-i1 (coordinator-approved fix of the all-owner union overflow): late owners whose code is placed top-down in the
# reserved legacy RX page tails (0x14D9000 first, then 0x14BA000) instead of the full scale-out run. Static, so the
# placement does not depend on which other owners are present.
# Entries are (owner, kind); a data entry uses the legacy RW page 0x14BB000.
TAIL_OWNERS = (("nfl2k5_period_goalposts", "code"), ("nfl2k5_honors", "data"), ("nfl2k5_coach_ai", "data"), ("nfl2k5_moment_coaches", "data"),
               ("nfl2k5_moment_context", "data"))  # b775 mo2: 16 bytes under the coach records
# b77-i1 (coordinator-approved, f5): late code owners placed from the start of the promoted MyCareer footprint (the 8,192
# bytes the old my_career request still reserves in the run once M3 promotes it; 0xCC padding, unreferenced: static scan
# + cave-reference + memory-write gates). Without a promoted MyCareer there is no such gap: they take the run as usual.
GAP_OWNERS = (("nfl2k5_honors", "code"), ("nfl2k5_coach_ai", "code"), ("nfl2k5_moment_coaches", "code"),
              ("nfl2k5_human_tap_burst", "code"))
MYCAREER_M3_STATE_VA = 0x1505000
# b81 modern numbers: one fixed page at 0x1530000 for the jersey-number owner (code and tables; the pool is RWX), placed
# like the quarterback and helmet pages: at its absolute address, never advancing the pool cursor. 0x152E000..0x152FFFF
# is reserved for the CPU trades owner's two pages (job/b81-cpu-trades), so this page sits right after them. It has its
# own step-over (to_pool, after the fixed-span chain), so FIXED_SPAN_END and the span's tests are not edited here: every
# other pool owner steps over 0x1530000..0x1530FFF whether or not it is requested, and the owner can be added in place
# after every other owner. No layout but this owner's reaches 0x1529000 (see the quarterback room above).
MODERN_NUMBERS_OWNER = "nfl2k5_modern_numbers"
MODERN_NUMBERS_VA = 0x1530000
MODERN_NUMBERS_SIZE = PAGE
MODERN_NUMBERS_REQUEST = (MODERN_NUMBERS_OWNER, "code", MODERN_NUMBERS_SIZE, PAGE)
# A fixed page never advances the pool cursor, so its place in LATE_OWNERS moves nobody; it sits before the quarterback
# room so the fixed quarterback, helmet (and, after their merge, CPU trades) owners stay the last late owners.
LATE_OWNERS = (LATE_OWNERS[:LATE_OWNERS.index(QB_ROOM_OWNER)] + (MODERN_NUMBERS_OWNER,)
               + LATE_OWNERS[LATE_OWNERS.index(QB_ROOM_OWNER):])
FIXED_PAGE_OWNERS += (MODERN_NUMBERS_OWNER,)


def _modern_numbers_at(owner, at, size, align):
    """b81 modern numbers: the fixed page's pool offset for its owner; any other owner overlapping it steps past it."""
    page = MODERN_NUMBERS_VA - POOL_VA
    if owner == MODERN_NUMBERS_OWNER:
        return page
    if at < page + MODERN_NUMBERS_SIZE and at + size > page:
        return (page + MODERN_NUMBERS_SIZE + align - 1) & -align
    return at


# b81-seamen: one fixed page at 0x1532000 for the classic Seamen's crowd helpers (nfl2k5_classic_crowd: 119 bytes of
# code and the "SM" text; claimed in the project's page register; the awards lane released it, right after its own page).
# Placed like the other fixed pages: at its absolute address, never advancing the pool cursor, with its own step-over in
# to_pool (FIXED_SPAN_END untouched), so every other pool owner skips 0x1532000..0x1532FFF whether or not it is
# requested. Outside the shared owner unions' v3 runs, so no v3 address moves; installed at the classic teams step.
CLASSIC_CROWD_OWNER = "nfl2k5_classic_crowd"
CLASSIC_CROWD_VA = 0x1532000
CLASSIC_CROWD_SIZE = PAGE
CLASSIC_CROWD_REQUEST = (CLASSIC_CROWD_OWNER, "code", CLASSIC_CROWD_SIZE, PAGE)
LATE_OWNERS += (CLASSIC_CROWD_OWNER,)
FIXED_PAGE_OWNERS += (CLASSIC_CROWD_OWNER,)


def _classic_crowd_at(owner, at, size, align):
    """b81-seamen: the crowd page's pool offset for its owner; any other owner overlapping it steps past it."""
    page = CLASSIC_CROWD_VA - POOL_VA
    if owner == CLASSIC_CROWD_OWNER:
        return page
    if at < page + CLASSIC_CROWD_SIZE and at + size > page:
        return (page + CLASSIC_CROWD_SIZE + align - 1) & -align
    return at

# b81 sportscenter: one fixed page at 0x1533000 for SportsCenter news (nfl2k5_sportscenter_news: modern injured reserve on
# the injury report, the news windows across a save and load). Claimed in the lanes' page register (the first free page of
# 0x1533000..0x1534FFF, which the economy released; 0x152E000..0x152FFFF is the CPU trades owner's, 0x1530000 modern
# numbers', 0x1531000 awards', 0x1532000 the classic crowd's). Placed like those pages: at its absolute address, never
# advancing the pool cursor, with its own step-over in to_pool (FIXED_SPAN_END untouched), so every other pool owner skips
# 0x1533000..0x1533FFF whether or not it is requested and the owner can be added in place after every other owner.
SPORTSCENTER_NEWS_OWNER = "nfl2k5_sportscenter_news"
SPORTSCENTER_NEWS_VA = 0x1533000
SPORTSCENTER_NEWS_SIZE = PAGE
SPORTSCENTER_NEWS_REQUEST = (SPORTSCENTER_NEWS_OWNER, "code", SPORTSCENTER_NEWS_SIZE, PAGE)
# A fixed page never advances the pool cursor, so its place in LATE_OWNERS moves nobody; it sits before the quarterback
# room so the fixed quarterback, helmet (and, after their merge, CPU trades) owners stay the last late owners.
LATE_OWNERS = (LATE_OWNERS[:LATE_OWNERS.index(QB_ROOM_OWNER)] + (SPORTSCENTER_NEWS_OWNER,)
               + LATE_OWNERS[LATE_OWNERS.index(QB_ROOM_OWNER):])
FIXED_PAGE_OWNERS += (SPORTSCENTER_NEWS_OWNER,)


def _sportscenter_news_at(owner, at, size, align):
    """b81 sportscenter: the fixed page's pool offset for its owner; any other owner overlapping it steps past it."""
    page = SPORTSCENTER_NEWS_VA - POOL_VA
    if owner == SPORTSCENTER_NEWS_OWNER:
        return page
    if at < page + SPORTSCENTER_NEWS_SIZE and at + size > page:
        return (page + SPORTSCENTER_NEWS_SIZE + align - 1) & -align
    return at


# b81 awards: one fixed page at 0x1531000 for the season award vote and the All-Pro team (nfl2k5_awards; claimed in
# the lane's page register after the CPU trades pages 0x152E000-0x152FFFF and the modern jersey numbers page 0x1530000).
# Placed like those pages: at its absolute address, never advancing the pool cursor, with its own step-over in to_pool
# (FIXED_SPAN_END untouched), so every other pool owner skips
# 0x1531000..0x1531FFF whether or not it is requested and the owner can be added in place after every other owner.
AWARDS_OWNER = "nfl2k5_awards"
AWARDS_VA = 0x1531000
AWARDS_SIZE = PAGE
AWARDS_REQUEST = (AWARDS_OWNER, "code", AWARDS_SIZE, PAGE)
LATE_OWNERS += (AWARDS_OWNER,)
FIXED_PAGE_OWNERS += (AWARDS_OWNER,)


def _awards_at(owner, at, size, align):
    """b81 awards: the fixed page's pool offset for its owner; any other owner overlapping it steps past it."""
    page = AWARDS_VA - POOL_VA
    if owner == AWARDS_OWNER:
        return page
    if at < page + AWARDS_SIZE and at + size > page:
        return (page + AWARDS_SIZE + align - 1) & -align
    return at


# b81 stream-comp-picks (WISH W1): two fixed pages with strict W^X separation: 0x1546000 holds pure RX code +
# read-only format strings (zero writes), and 0x1547000 holds zero-initialized RW runtime state (zero code). Claimed
# in coord/PAGES_AND_SEEDS.md after 0x1544000-0x1545FFF (stream-art); every other pool owner steps over both pages
# whether or not W1 is requested, so install order never moves any allocation.
COMP_PICKS_OWNER = "s47comp_picks"
COMP_PICKS_VA = 0x1546000
COMP_PICKS_SIZE = PAGE
COMP_PICKS_REQUEST = (COMP_PICKS_OWNER, "code", COMP_PICKS_SIZE, PAGE)
COMP_PICKS_STATE_OWNER = "s47comp_picks_state"
COMP_PICKS_STATE_VA = 0x1547000
COMP_PICKS_STATE_SIZE = PAGE
COMP_PICKS_STATE_REQUEST = (COMP_PICKS_STATE_OWNER, "data", COMP_PICKS_STATE_SIZE, PAGE)
LATE_OWNERS += (COMP_PICKS_OWNER, COMP_PICKS_STATE_OWNER)
FIXED_PAGE_OWNERS += (COMP_PICKS_OWNER, COMP_PICKS_STATE_OWNER)
# b81 stream-art (W3 alternate field art per selected uniform): one fixed page at 0x1544000 (s47art_alt_field),
# claimed in PAGES_AND_SEEDS.md. Placed in POST_SPAN_PAGES so it never moves any existing owner and works in any
# install order.
ALT_FIELD_OWNER = "s47art_alt_field"
ALT_FIELD_VA = 0x1544000
ALT_FIELD_SIZE = PAGE
ALT_FIELD_REQUEST = (ALT_FIELD_OWNER, "code", ALT_FIELD_SIZE, PAGE)
LATE_OWNERS += (ALT_FIELD_OWNER,)
FIXED_PAGE_OWNERS += (ALT_FIELD_OWNER,)

# b81 stream-art (W2 per-player NFL captain patches): one fixed page at 0x1545000 (s47art_captain_patch),
# claimed in PAGES_AND_SEEDS.md. Read-only at runtime (zero self-writes), placed in POST_SPAN_PAGES.
CAPTAIN_PATCH_OWNER = "s47art_captain_patch"
CAPTAIN_PATCH_VA = 0x1545000
CAPTAIN_PATCH_SIZE = PAGE
CAPTAIN_PATCH_REQUEST = (CAPTAIN_PATCH_OWNER, "code", CAPTAIN_PATCH_SIZE, PAGE)
LATE_OWNERS += (CAPTAIN_PATCH_OWNER,)
FIXED_PAGE_OWNERS += (CAPTAIN_PATCH_OWNER,)

# b81 MyNFL captains (nfl2k5_mynfl_captains): one fixed page at 0x154D000, claimed in PAGES_AND_SEEDS.md. Code and
# read-only tables, no writes into the page.
MYNFL_CAPTAINS_OWNER = "s47mynfl_captains"
MYNFL_CAPTAINS_VA = 0x154D000
MYNFL_CAPTAINS_SIZE = PAGE
MYNFL_CAPTAINS_REQUEST = (MYNFL_CAPTAINS_OWNER, "code", MYNFL_CAPTAINS_SIZE, PAGE)
LATE_OWNERS += (MYNFL_CAPTAINS_OWNER,)
FIXED_PAGE_OWNERS += (MYNFL_CAPTAINS_OWNER,)

# b81 sim-int-tail (I40, stream items I40/I41c): one fixed page at 0x1550000 (s47int_tail) for the simulated interception
# roll's scale and season-line feedback (nfl2k5_sim_int_tail). Claimed in PAGES_AND_SEEDS.md above the standard recipe's
# 16 KiB QB injury bank (0x1548000-0x154BFFF) and every late pool owner after it, so it moves no existing allocation and
# works in any install order. Code and read-only constants only (no writes into the page).
SIM_INT_TAIL_OWNER = "s47int_tail"
SIM_INT_TAIL_VA = 0x1550000
SIM_INT_TAIL_SIZE = PAGE
SIM_INT_TAIL_REQUEST = (SIM_INT_TAIL_OWNER, "code", SIM_INT_TAIL_SIZE, PAGE)
LATE_OWNERS += (SIM_INT_TAIL_OWNER,)
FIXED_PAGE_OWNERS += (SIM_INT_TAIL_OWNER,)

# b81 ir-screen: two fixed pages at 0x1542000 (nfl2k5_injured_reserve_screen, the Injured Reserve screen of MyNFL), claimed in
# PAGES_AND_SEEDS.md. Code and read-only tables only; the screen's 64 state bytes are a separate data request of the pool.
IR_SCREEN_OWNER = "nfl2k5_injured_reserve_screen"
IR_SCREEN_VA = 0x1542000
IR_SCREEN_SIZE = 2 * PAGE
IR_SCREEN_REQUEST = (IR_SCREEN_OWNER, "code", IR_SCREEN_SIZE, PAGE)
IR_SCREEN_STATE_SIZE = 64
IR_SCREEN_STATE_OWNER = "nfl2k5_injured_reserve_screen_state"
IR_SCREEN_STATE_REQUEST = (IR_SCREEN_STATE_OWNER, "data", IR_SCREEN_STATE_SIZE, 16)
# Its companion, one fixed page at 0x154E000 (PAGES_AND_SEEDS.md): the Practice Squad screen, which shares the first screen's
# list, drawing and buttons, and the Front Office menu's rows. Code and read-only tables only.
PRACTICE_SQUAD_PAGE_OWNER = "nfl2k5_practice_squad_page"
PRACTICE_SQUAD_PAGE_VA = 0x154E000
PRACTICE_SQUAD_PAGE_SIZE = PAGE
PRACTICE_SQUAD_PAGE_REQUEST = (PRACTICE_SQUAD_PAGE_OWNER, "code", PRACTICE_SQUAD_PAGE_SIZE, PAGE)
LATE_OWNERS += (IR_SCREEN_OWNER, PRACTICE_SQUAD_PAGE_OWNER, IR_SCREEN_STATE_OWNER)
FIXED_PAGE_OWNERS += (IR_SCREEN_OWNER, PRACTICE_SQUAD_PAGE_OWNER)

# b81 stadium sound: one fixed page at 0x154F000 (nfl2k5_stadium_sound: code and the read-only clip table, never written)
# and 160 bytes of state as a plain late data request, so no written byte shares a page with code. Claimed in
# PAGES_AND_SEEDS.md; the page is in POST_SPAN_PAGES, so it moves no allocation. The step runs after every other owner.
STADIUM_SOUND_OWNER = "nfl2k5_stadium_sound"
STADIUM_SOUND_VA = 0x154F000
STADIUM_SOUND_SIZE = PAGE
STADIUM_SOUND_REQUEST = (STADIUM_SOUND_OWNER, "code", STADIUM_SOUND_SIZE, PAGE)
STADIUM_SOUND_STATE_OWNER = "nfl2k5_stadium_sound_state"
STADIUM_SOUND_STATE_REQUEST = (STADIUM_SOUND_STATE_OWNER, "data", 160, 16)
LATE_OWNERS += (STADIUM_SOUND_OWNER, STADIUM_SOUND_STATE_OWNER)
FIXED_PAGE_OWNERS += (STADIUM_SOUND_OWNER,)
# b81 practice places: practice outdoors or in the indoor hall, with rain now and then. Two plain late owners (code; 160
# bytes of state), installed right after the stadium sounds and before the pool owners below.
LATE_OWNERS += ("nfl2k5_practice_places", "nfl2k5_practice_places_state")
LATE_OWNERS += ("nfl2k5_practice_club_lock",)   # b81: practice is your club against your club
LATE_OWNERS += ("nfl2k5_two_minute_drill", "nfl2k5_two_minute_drill_state")   # b81: the 2-Minute Drill (code; 64 bytes of state)
# b81: CPU quarterbacks 2026 (nfl2k5_cpu_passer_rules, 1,600 code + 16 RW bytes), appended by extend_scaleout behind every
# owner an earlier disc can carry, so it moves nothing. Never at 64 MB.
LATE_OWNERS += ("nfl2k5_cpu_passer_rules",)
# b81: the computer's ball carrier cannot sprint without a pause (nfl2k5_carrier_burst, 144 code bytes). Never at 64 MB.
LATE_OWNERS += ("nfl2k5_carrier_burst",)
# b81: a person's called runs (nfl2k5_person_runs, code only). Never at 64 MB.
LATE_OWNERS += ("nfl2k5_person_runs",)
# b81 line play (testers, 12/22): the charged rusher's contact roll and the tackles' reach (nfl2k5_line_play), a
# 320-byte pool request. Its step runs after every other executable step except Majestic 13's light rig, which nothing may
# follow; it moves no owner of an earlier disc.
LINE_PLAY_OWNER = "nfl2k5_line_play"
LINE_PLAY_REQUEST = (LINE_PLAY_OWNER, "code", 320, 16)
LATE_OWNERS += (LINE_PLAY_OWNER,)
# b81 helmets: the code of the added player pieces (nfl2k5_player_scenes), a pool owner each, installed in this order by
# one step behind every other executable step but Majestic 13's light rig, which nothing may follow.
LATE_OWNERS += ("nfl2k5_guardian_cap_nxt",)
LATE_OWNERS += ("nfl2k5_equipment_pieces",)  # b81 equipment: sleeves on one arm
LATE_OWNERS += ("nfl2k5_hair_pieces",)  # b81 hair: draws the new hair models and headbands
LATE_OWNERS += ("nfl2k5_helmet_types",)  # b81 helmets: the SpeedFlex as the modern helmet
LATE_OWNERS += ("nfl2k5_super_bowl_patch",)  # b81: the Super Bowl logo on the jerseys, installed with the player pieces
# b81-playbooks: one fixed page at 0x154C000 (nfl2k5_play_calling: the repeat brake, Ask Coach, the pistol exchange),
# claimed in PAGES_AND_SEEDS.md. Code only; its 256 state bytes are a separate data request of the pool, placed last.
PLAY_CALLING_OWNER = "nfl2k5_play_calling"
PLAY_CALLING_VA = 0x154C000
PLAY_CALLING_SIZE = PAGE
PLAY_CALLING_REQUEST = (PLAY_CALLING_OWNER, "code", PLAY_CALLING_SIZE, PAGE)
PLAY_CALLING_STATE_OWNER = "nfl2k5_play_calling_state"
PLAY_CALLING_STATE_SIZE = 256
PLAY_CALLING_STATE_REQUEST = (PLAY_CALLING_STATE_OWNER, "data", PLAY_CALLING_STATE_SIZE, 16)
LATE_OWNERS += (PLAY_CALLING_OWNER, PLAY_CALLING_STATE_OWNER)
FIXED_PAGE_OWNERS += (PLAY_CALLING_OWNER,)

# b81-playbooks: Coach's Pick for a person (nfl2k5_coach_pick): two ordinary requests placed after every other owner, so
# they move no earlier allocation of a released disc (the rookie caps, the Super Bowl stadiums and the light rig follow). No fixed address: code and tests read both from the build's own layout.
COACH_PICK_OWNER = "nfl2k5_coach_pick"
COACH_PICK_SIZE = 4224
COACH_PICK_REQUEST = (COACH_PICK_OWNER, "code", COACH_PICK_SIZE, 16)
COACH_PICK_STATE_OWNER = "nfl2k5_coach_pick_state"
COACH_PICK_STATE_SIZE = 128
COACH_PICK_STATE_REQUEST = (COACH_PICK_STATE_OWNER, "data", COACH_PICK_STATE_SIZE, 16)
LATE_OWNERS += (COACH_PICK_OWNER, COACH_PICK_STATE_OWNER)

# b81 rookie caps: the class generator's last step and its caps table (nfl2k5_rookie_caps), a 1,088-byte
# pool request, installed after every other pool owner and before the Super Bowl stadiums and Majestic 13's light tables.
# Never at 64 MB.
ROOKIE_CAPS_OWNER = "nfl2k5_rookie_caps"
ROOKIE_CAPS_REQUEST = (ROOKIE_CAPS_OWNER, "code", 1088, 16)
LATE_OWNERS += (ROOKIE_CAPS_OWNER,)

# b81: franchise Super Bowls LXVI to LXX in their own stadiums (nfl2k5_super_bowl_sites, 1,824 bytes of code and table). Never
# at 64 MB; installed directly before the light rig, which stays the last late owner.
LATE_OWNERS += ("nfl2k5_super_bowl_sites",)
# b81 rain and snow (nfl2k5_rain_snow): code, tables and, on a page of its own kind, the state the game writes. Pool and
# data requests without fixed addresses, after the Super Bowl stadiums. Only Majestic 13's light rig and the broadcast look follow them.
LATE_OWNERS += ("nfl2k5_rain_snow", "nfl2k5_rain_snow_tables", "nfl2k5_rain_snow_state")
LATE_OWNERS += ("nfl2k5_snow_ground",)   # b81 snow on the field: code only
# b82 Majestic 13 (HANDOFF_B82 7c): the venue's own light rig (nfl2k5_majestic13_rig), 1,120 bytes of code and its three
# light tables. Not a fixed page: a plain late owner appended by extend_scaleout after every other owner (mod_build
# installs it last, _apply_majestic13_rig_in_place), so it moves nothing, and a build without Majestic 13 never requests it.
LATE_OWNERS += ("nfl2k5_majestic13_rig",)
# b81: the broadcast look's own code: play call screen, last play card, pause menu and field art, each a build switch of its own. Appended last,
# in this order, so nothing before them moves; a build without a piece never requests it.
LATE_OWNERS += ("playcall_look", "nfl2k5_last_play_look", "pause_look", "nfl2k5_field_route_look")
# b82: the menus outside a game, one switch for every area, always in this order and always behind everything else. A new
# owner goes directly before nfl2k5_new_league, never further up: whoever stands behind it would move.
LATE_OWNERS += ("nfl2k5_menu_look",         # the common program: core, lists, tables, questions, statistics, film page
                "nfl2k5_gamecast_live",     # GameCast Live and Play By Play
                "nfl2k5_roster_table",      # player tables
                "nfl2k5_mynfl_pages",       # MyNFL's own pages
                "nfl2k5_create_pages",      # creator pages, Create Team, keyboard
                "nfl2k5_player_card",       # player card over the full screen
                "nfl2k5_moments_look", "nfl2k5_moments_look_state",
                "nfl2k5_game_ticker",       # scores of the other games under the scorebar
                "nfl2k5_loading_show",      # studio wall and the pages of buttons while a game loads
                "nfl2k5_rest_pages",        # the rest of the plain pages (5B1)
                "nfl2k5_profile_pages",     # profile and online pages (5B2)
                "nfl2k5_controller_assign", # who plays for which team
                "nfl2k5_fantasy_leaders",   # ESPN.com's fantasy points
                "nfl2k5_team_select",       # both teams: helmets, uniforms, ratings
                "audible_look",             # the audible panel at the line of scrimmage (nfl2k5_audible_look)
                "nfl2k5_new_league", "nfl2k5_new_league_state")   # a new MyNFL's settings: behind the menus
# b81 (12/28): the catch roll for a ball that reaches an open receiver (nfl2k5_open_catch, 352 code bytes), at 64 MB too. It
# moves nobody.
LATE_OWNERS += ("nfl2k5_open_catch",)
# b81 (12/28): a person's quarterback can break one tackle past the line (nfl2k5_qb_break, 224 code bytes and 16 of state), at 64 MB
# too. Always last, the build installs it last, so it moves nobody.
LATE_OWNERS += ("nfl2k5_qb_break",)
# hotfix 81.1 (12/31): an overturned ruling is booked to the play that was reviewed (nfl2k5_overturn_log, 112 code bytes and 16 of state), at
# 64 MB too. Behind the quarterback's broken tackle: a v0.10 executable gets it appended in place, so it moves nobody.
LATE_OWNERS += ("nfl2k5_overturn_log",)
# hotfix 81.2 (1/2): the coach's suggested defense on its own page, an empty page stays empty (nfl2k5_suggested_call, 128 code bytes),
# at 64 MB too. Behind the overturned ruling: a v0.10 or v0.10.1 executable gets it appended in place, so it moves nobody.
LATE_OWNERS += ("nfl2k5_suggested_call",)
# hotfix 81.2 (1/2): a healthy MyPlayer who is first on the chart starts (nfl2k5_career_starter, 160 code bytes), only together with
# MyCareer. Behind every other owner, so it moves nobody.
LATE_OWNERS += ("nfl2k5_career_starter",)
# hotfix 81.2 (1/2): a fantasy draft keeps every man of the league (nfl2k5_fantasy_pool, 288 code bytes and 528 of state), at 64 MB
# too. Behind every other owner: a v0.10 or v0.10.1 executable gets it appended in place, so it moves nobody.
LATE_OWNERS += ("nfl2k5_fantasy_pool",)

# b81 integration task 1 (SportsCenter review S2): the fixed pages above the quarterback span in one table, by address.
# Each lane added its page with its own one-shot step-over; to_pool now places a page owner on its page and steps every
# other owner past each page it would overlap, rescanning from the lowest page after every step until it overlaps none, so
# a step past one page that lands on another is caught whatever order the pages were added in. The per-page helpers
# above stay (their own tests call them); to_pool uses only this loop.
POST_SPAN_PAGES = tuple(sorted(((MODERN_NUMBERS_OWNER, MODERN_NUMBERS_VA, MODERN_NUMBERS_SIZE),
                                (AWARDS_OWNER, AWARDS_VA, AWARDS_SIZE),
                                (CLASSIC_CROWD_OWNER, CLASSIC_CROWD_VA, CLASSIC_CROWD_SIZE),
                                (SPORTSCENTER_NEWS_OWNER, SPORTSCENTER_NEWS_VA, SPORTSCENTER_NEWS_SIZE),
                                (SIM_OUTCOMES_OWNER, SIM_OUTCOMES_VA, SIM_OUTCOMES_SIZE),
                                (TEAM_BUILDING_PACE_OWNER, TEAM_BUILDING_PACE_VA, TEAM_BUILDING_PACE_SIZE),  # b81 #45
                                (SIM_OUTCOMES_STATE_OWNER, SIM_OUTCOMES_STATE_VA, SIM_OUTCOMES_STATE_SIZE),
                                (CPU_TRADES_STATE_OWNER, CPU_TRADES_STATE_VA, CPU_TRADES_STATE_SIZE),
                                (HELMET_SIDES_STATE_OWNER, HELMET_SIDES_STATE_VA, HELMET_SIDES_STATE_SIZE),
                                (GADGET_STATE_OWNER, GADGET_STATE_VA, GADGET_STATE_SIZE),
                                (QB_ROOM_TAIL_OWNER, QB_ROOM_TAIL_VA, QB_ROOM_TAIL_SIZE),
                                (ALT_FIELD_OWNER, ALT_FIELD_VA, ALT_FIELD_SIZE),
                                (CAPTAIN_PATCH_OWNER, CAPTAIN_PATCH_VA, CAPTAIN_PATCH_SIZE),
                                (COMP_PICKS_OWNER, COMP_PICKS_VA, COMP_PICKS_SIZE),                          # W1 comp picks (RX)
                                (COMP_PICKS_STATE_OWNER, COMP_PICKS_STATE_VA, COMP_PICKS_STATE_SIZE),        # W1 comp picks (RW data)
                                (PLAY_CALLING_OWNER, PLAY_CALLING_VA, PLAY_CALLING_SIZE),                    # b81 play calling (RX)
                                (IR_SCREEN_OWNER, IR_SCREEN_VA, IR_SCREEN_SIZE),                             # b81 ir-screen
                                (PRACTICE_SQUAD_PAGE_OWNER, PRACTICE_SQUAD_PAGE_VA, PRACTICE_SQUAD_PAGE_SIZE),   # b81 ir-screen
                                (MYNFL_CAPTAINS_OWNER, MYNFL_CAPTAINS_VA, MYNFL_CAPTAINS_SIZE),              # b81 MyNFL captains
                                (SIM_INT_TAIL_OWNER, SIM_INT_TAIL_VA, SIM_INT_TAIL_SIZE),                    # I40 interception roll
                                (STADIUM_SOUND_OWNER, STADIUM_SOUND_VA, STADIUM_SOUND_SIZE)),                # stadium sound
                               key=lambda page: page[1]))
_require(all(a[1] + a[2] <= b[1] for a, b in zip(POST_SPAN_PAGES, POST_SPAN_PAGES[1:]))
         and POST_SPAN_PAGES[0][1] >= FIXED_SPAN_END
         and all(page[0] in FIXED_PAGE_OWNERS for page in POST_SPAN_PAGES),
         "the fixed pages above the quarterback span overlap, sit inside it or are not fixed owners")


def _post_span_pages_at(owner, at, size, align, pages=None):
    """b81 integration task 1: a page owner's own page; any other owner past every fixed page it would overlap."""
    pages = POST_SPAN_PAGES if pages is None else pages
    for page_owner, va, _size in pages:
        if owner == page_owner:
            return va - POOL_VA
    while True:
        for _owner, va, page_size in pages:
            page = va - POOL_VA
            if at < page + page_size and at + size > page:
                at = (page + page_size + align - 1) & -align
                break
        else:
            return at

# XSPACE2 is retained as the header envelope for the shipped boot-logo reader.
# SP03 and the sealed external directory distinguish the v3 interpretation.
SCALE_TAG = EXT_MAGIC + b"SP03"


def dormant_union():
    """The requests shared by the manifest generator and its default allocator proof."""
    from . import nfl2k5_rain_snow as rain_snow, nfl2k5_snow_ground as snow_ground
    from . import nfl2k5_dynamic_kickoff_relocated as relocated
    from . import nfl2k5_momentum as momentum, nfl2k5_defensive_try as defensive_try
    from . import nfl2k5_scorebug_runtime as runtime, nfl2k5_zone_drop as zone_drop
    from . import nfl2k5_roster_storage as roster_storage
    from . import nfl2k5_coverage_slider as coverage, nfl2k5_scramble_tuning as scramble
    from . import nfl2k5_music_playlist as playlist, nfl2k5_practice_squad_screen as practice_screen
    from . import nfl2k5_abilities_runtime as abilities, nfl2k5_qb_spy_runtime as qb_spy
    from . import nfl2k5_calendar_engine as calendar
    from . import nfl2k5_guardian_overlay as guardian
    from . import nfl2k5_read_option_runtime as read_option, nfl2k5_franchise_2026 as franchise_2026
    from . import nfl2k5_senior_bowl as senior_bowl, nfl2k5_roster_arena_growth as arena_growth
    from . import nfl2k5_animation_xbe as animation_xbe, nfl2k5_my_career_mode as my_career
    from . import nfl2k5_screen_hooks as screen_hooks, nfl2k5_camera as camera
    from . import nfl2k5_franchise_autosave as autosave, nfl2k5_espn25_rosters as espn25
    from . import nfl2k5_coverage_trail as coverage_trail
    from . import nfl2k5_franchise_edit_player as edit_player
    from . import nfl2k5_cpu_money_downs as money_downs, nfl2k5_weekly_prep as weekly_prep
    from . import nfl2k5_playbook_pair as playbook_pair
    from . import nfl2k5_deep_zone as deep_zone
    from . import nfl2k5_accelerated_clock as accelerated_clock
    from . import nfl2k5_coin_defer as coin_defer, nfl2k5_decided_clock as decided_clock
    from . import nfl2k5_cpu_scrambles as cpu_scrambles
    from . import nfl2k5_historic_teams_quick_game as historic_quick_game
    from . import nfl2k5_era_rules as era_rules
    from . import nfl2k5_stock_books as stock_books
    from . import nfl2k5_moment_venues as moment_venues
    from . import nfl2k5_espn25_more_moments as more_moments
    from . import nfl2k5_anniversary_kickoff as anniversary_kickoff
    from . import nfl2k5_widescreen_menus as widescreen_menus
    from . import nfl2k5_team_logo_swap as team_logo_swap
    from . import nfl2k5_k128 as k128
    from . import nfl2k5_letter_grades as letter_grades  # b77-f4
    from . import nfl2k5_period_goalposts as period  # b77-v1b
    from . import nfl2k5_coach_ai as coach_ai
    from . import nfl2k5_cpu_third_down as third_down  # b778-ai8: third-down run preference
    from . import nfl2k5_moment_coaches as moment_coaches
    from . import nfl2k5_moment_context as moment_context  # b775 mo2
    from . import nfl2k5_draft_picks as draft_picks, nfl2k5_hback as hback
    from . import nfl2k5_team_ratings as team_ratings
    from . import nfl2k5_honors as honors  # b77-f5 (i1: code in the MyCareer footprint, data in the legacy RW tail)
    from . import nfl2k5_star_career as star_career  # b778-st2: late owner
    from . import nfl2k5_classic_teams as classic_teams  # b775-ct1: late, last read-only owner
    from . import nfl2k5_return_coverage as return_coverage  # b778-kr1: in build_manifest's all_requests (verification tooling)
    from . import nfl2k5_module_loader as module_loader  # b778-xs1: the last late owner
    from . import nfl2k5_franchise_ownership as ownership  # b81 integration task 7: its fixed page 0x1528000
    from . import (nfl2k5_equipment_pieces as equipment_pieces, nfl2k5_guardian_cap_nxt as guardian_cap_nxt,  # b81: player pieces
                   nfl2k5_hair_styles as hair_styles, nfl2k5_helmet_types as helmet_types,
                   nfl2k5_super_bowl_patch as super_bowl_patch)
    from . import nfl2k5_super_bowl_sites as super_bowl_sites  # b81: directly in front of it
    from . import nfl2k5_majestic13_rig as majestic13_rig  # b82 7c: the last late owner
    from . import nfl2k5_practice_places as practice_places  # b81: two late owners
    from . import nfl2k5_practice_club_lock as practice_club_lock  # b81: one late owner
    from . import nfl2k5_two_minute_drill as two_minute_drill  # b81: two late owners
    from . import nfl2k5_broadcast_look as broadcast_look  # b81: four late owners
    from . import nfl2k5_menu_areas as menu_areas  # b82: the areas of the menus
    from . import nfl2k5_new_league as new_league  # b82: two late owners
    from . import nfl2k5_open_catch as open_catch  # b81: behind the new league
    from . import nfl2k5_qb_break as qb_break  # b81: the last late owner of beta 81
    from . import nfl2k5_overturn_log as overturn_log  # hotfix 81.1: behind it
    from . import nfl2k5_suggested_call as suggested_call  # hotfix 81.2: behind that
    from . import nfl2k5_career_starter as career_starter  # hotfix 81.2: behind every other owner, with MyCareer
    from . import nfl2k5_fantasy_pool as fantasy_pool  # hotfix 81.2: behind every other owner
    from . import nfl2k5_seven_on_seven as seven
    from . import nfl2k5_cpu_passer_rules as passer_rules, nfl2k5_carrier_burst as carrier_burst, nfl2k5_person_runs as person_runs  # b81: late owners
    # keep this in step with tests/nfl2k5_allocator_stack.REQUESTS and the manifest builder's all_requests
    return (camera.REQUESTS + relocated.REQUESTS + momentum.REQUESTS + defensive_try.REQUESTS + runtime.REQUESTS
            + zone_drop.REQUESTS + roster_storage.REQUESTS + coverage.REQUESTS + scramble.REQUESTS + playlist.REQUESTS
            + practice_screen.REQUESTS + abilities.REQUESTS + qb_spy.REQUESTS + calendar.REQUESTS + guardian.REQUESTS
            + read_option.REQUESTS + franchise_2026.REQUESTS + senior_bowl.REQUESTS + animation_xbe.REQUESTS
            + my_career.REQUESTS + screen_hooks.REQUESTS + arena_growth.REQUESTS + autosave.REQUESTS
            + espn25.REQUESTS + coverage_trail.REQUESTS + edit_player.REQUESTS + money_downs.REQUESTS
            + money_downs.LATE_REQUESTS
            + weekly_prep.REQUESTS + playbook_pair.REQUESTS + deep_zone.REQUESTS
            + accelerated_clock.REQUESTS
            + coin_defer.REQUESTS + decided_clock.REQUESTS + cpu_scrambles.REQUESTS
            + historic_quick_game.REQUESTS + more_moments.REQUESTS + stock_books.REQUESTS + moment_venues.REQUESTS + era_rules.REQUESTS + anniversary_kickoff.REQUESTS
            + widescreen_menus.REQUESTS
            + team_logo_swap.REQUESTS
            + k128.REQUESTS
            + letter_grades.REQUESTS
            + period.REQUESTS
            # Historical coaches remain last so installed owners retain their addresses.
            # Fixed directory slots do not move any earlier owner.
            + honors.REQUESTS + coach_ai.REQUESTS + moment_coaches.REQUESTS
            + draft_picks.REQUESTS + hback.REQUESTS + team_ratings.REQUESTS + moment_context.REQUESTS
            + star_career.REQUESTS  # b778-st2
            + third_down.REQUESTS  # b778-ai8
            + classic_teams.REQUESTS  # b775-ct1 after b775-mo2
            + return_coverage.REQUESTS  # b779-fixD: matches build_manifest's all_requests so allocation_evidence() needs no allocated=
            + module_loader.REQUESTS + seven.REQUESTS + GADGET_REQUESTS + (BACKFIELD_REQUEST, QB_INJURY_REQUEST)
            + (QB_ROOM_REQUEST, QB_TRADES_REQUEST)  # b81 qb34: the fixed quarterback room pages, then trades (C20)
            + (HELMET_SIDES_REQUEST,)  # b81 helmet sides: its fixed page after the trades page
            + (CPU_TRADES_REQUEST,)  # b81 CPU trades: its two fixed pages after the helmet-sides page
            + (AWARDS_REQUEST,)  # b81 awards (review S3): the award vote's fixed page at 0x1531000
            + (CLASSIC_CROWD_REQUEST,)  # b81-seamen: the classic crowd's fixed page
            + (SPORTSCENTER_NEWS_REQUEST,)  # b81 sportscenter: its fixed page at 0x1533000 (review S1)
            # b81 integration task 7: the three fixed pages the union lacked. The manifest builder's probe lays out this
            # union, so without them its directory named no owner for modern numbers' page 0x1530000, the simulated
            # outcomes' page 0x1534000 or the franchise ownership page 0x1528000 (all three were reserved only as the
            # allocator's grown pool pages). Appended last, so no earlier directory slot moves.
            + (MODERN_NUMBERS_REQUEST, SIM_OUTCOMES_REQUEST) + ownership.REQUESTS
            + (TEAM_BUILDING_PACE_REQUEST,)   # b81 #45: team building's pace page, appended last (no earlier slot moves)
            + (CPU_KICK_RANGE_REQUEST,)       # b81 sim kickoff (SC3): the CPU kicker range helper, appended last
            + (CPU_LONG_FG_REQUEST,)          # b81 sim kickoff (SC3b): CPU long field goals decision helper, appended last
            + (SIM_OUTCOMES_R3_REQUEST,)      # b81 sim kickoff R3-1..R3-3: 256-byte RX helper, appended last
            + (SIM_OUTCOMES_STATE_REQUEST, CPU_TRADES_STATE_REQUEST, HELMET_SIDES_STATE_REQUEST,
               GADGET_STATE_REQUEST, QB_ROOM_TAIL_REQUEST)
            + (ALT_FIELD_REQUEST, CAPTAIN_PATCH_REQUEST)   # b81 stream-art W3/W2 fixed pages (merge r3: union owns them)
            + (COMP_PICKS_REQUEST, COMP_PICKS_STATE_REQUEST)   # b81 W1: compensatory draft picks (RX + RW data pages)
            + (SIM_INT_TAIL_REQUEST,)   # b81 sim-int-tail: the interception roll's fixed page, appended last
            + (MYNFL_CAPTAINS_REQUEST,)   # b81 MyNFL captains: one fixed page
            + (IR_SCREEN_REQUEST, PRACTICE_SQUAD_PAGE_REQUEST, IR_SCREEN_STATE_REQUEST)   # b81 ir-screen: three fixed pages, 64 state bytes
            + (STADIUM_SOUND_REQUEST, STADIUM_SOUND_STATE_REQUEST)   # b81: real stadium sounds, appended last
            + practice_places.REQUESTS   # b81: practice places, right after the stadium sounds as in the build
            + practice_club_lock.REQUESTS + two_minute_drill.REQUESTS   # b81: right behind them
            + passer_rules.REQUESTS + carrier_burst.REQUESTS + person_runs.REQUESTS   # b81: CPU quarterbacks 2026, the sprint limit, easier running
            + (LINE_PLAY_REQUEST,)   # b81 line play: a 320-byte pool helper
            + guardian_cap_nxt.REQUESTS + equipment_pieces.REQUESTS + hair_styles.PIECES_REQUESTS   # b81: the added player pieces
            + helmet_types.REQUESTS       # b81: the SpeedFlex as the modern helmet
            + super_bowl_patch.REQUESTS   # b81: the Super Bowl logo on the jerseys
            + (PLAY_CALLING_REQUEST, PLAY_CALLING_STATE_REQUEST)   # b81-playbooks: its fixed page and 256 state bytes
            + (COACH_PICK_REQUEST, COACH_PICK_STATE_REQUEST)   # b81-playbooks: Coach's Pick
            + (ROOKIE_CAPS_REQUEST,)   # b81: the rookie caps, 1,088 bytes in the pool
            # Majestic 13's light rig: the manifest's observed build installs it, so the ownership proof has to know it.
            + super_bowl_sites.REQUESTS
            + rain_snow.REQUESTS + snow_ground.REQUESTS   # b81 rain and snow: code, tables and state, then the snow on the field
            + majestic13_rig.REQUESTS
            + tuple(row for piece in broadcast_look.PIECES if piece not in broadcast_look.LATE_PIECES
                    for row in broadcast_look.requests(piece))   # b81: the broadcast look, behind the rig (no earlier address moves)
            + menu_areas.REQUESTS   # b82: the areas of the menus, in their one order
            + tuple(row for piece in broadcast_look.LATE_PIECES for row in broadcast_look.requests(piece))   # b82: the audible panel
            + new_league.REQUESTS   # b82: the new league settings
            + open_catch.REQUESTS   # b81: the open receiver's catch roll
            + qb_break.REQUESTS   # b81: the quarterback's broken tackle
            + overturn_log.REQUESTS   # hotfix 81.1: an overturned ruling booked to the reviewed play
            + suggested_call.REQUESTS   # hotfix 81.2: the coach's suggested defense on its own page
            + career_starter.REQUESTS   # hotfix 81.2: a healthy first MyPlayer starts
            + fantasy_pool.REQUESTS)   # hotfix 81.2: a fantasy draft keeps every man of the league, the last one


def is_scaleout(payload):
    return len(payload) >= DIRECTORY + 12 and payload[DIRECTORY:DIRECTORY + 12] in (SCALE_TAG, SCALE4_TAG)


def scale_version(payload):
    """3 for a v3 scale-out image, 4 for a v4 (pool) image; recognition only, validation is separate."""
    _require(is_scaleout(payload), "not a scale-out image")
    return 4 if payload[DIRECTORY:DIRECTORY + 12] == SCALE4_TAG else 3


def scale_base_count(payload):
    """Section count of a scale-out image without its optional music/Career Home section."""
    return SCALE_COUNT + (1 if scale_version(payload) == 4 else 0)


def accepted_file_sizes():
    """Bounded pre-read policy; recognition still validates every byte/descriptor."""
    return (FILE_SIZE, *(FILE_SIZE + i * PAGE for i in range(1, 7)), FILE_SIZE + 0x10000, *COMPACT_EXTENTS, SCALE3_FILE_SIZE,
            *(POOL_RAW + pages * PAGE for pages in range(1, MAX_POOL_PAGES + 1)))


def _requests(requests):
    out = []
    for request in requests:
        _require(len(out) < MAX_REQUESTS, f"allocation request count exceeds {MAX_REQUESTS}")
        _require(isinstance(request, (tuple, list)) and len(request) == 4,
                 "request must be (owner, kind, size, align)")
        owner, kind, size, align = request
        _require(isinstance(owner, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,63}", owner), "invalid allocation owner")
        _require(owner not in (OWNER, DIRECTORY_OWNER, *EXTRA_SECTION_OWNERS), "reserved allocation owner")
        _require(kind in ("code", "data", "read_only"), "kind must be code, data or read_only")
        _require(type(size) is int and 0 < size <= MAX_REQUEST_BYTES, "size exceeds allocation capacity")
        _require(type(align) is int and 0 < align <= PAGE and align & (align - 1) == 0,
                 "align must be a power of two <=4096")
        out.append((owner, kind, size, align))
    out.sort()
    _require(len({(o, k) for o, k, _, _ in out}) == len(out), "duplicate owner/kind allocation")
    declared = [r for r in out if r[0] == LOGO_REQUEST[0]]
    _require(not declared or declared == [LOGO_REQUEST], "boot logo has a fixed immutable allocation")
    if not declared:
        out.append(LOGO_REQUEST)
        out.sort()
    return out


def _needs_scaleout(requests):
    normalized = _requests(requests)
    if any(r[0] in FIXED_PAGE_OWNERS for r in normalized):
        return True
    # Unknown beta-62 owners never sort ahead of a shipped owner in its pages.
    if any(r[0] not in LEGACY_OWNERS for r in normalized) and any(
            r[0] in LEGACY_OWNERS - {LOGO_REQUEST[0]} for r in normalized):
        return True
    try:
        _legacy_allocations(normalized)
    except ValueError:
        return True
    return False


def _allocations(requests):
    # Legacy directories describe their original packing even when the same
    # request set would now select v3 on a fresh build. Decode by format.
    return _legacy_allocations(requests)


def _directory_code_rows(requests):
    requests = tuple(requests)
    rows, offset = [], PAGE
    for expected in DIRECTORY_CODE_REQUESTS:
        owner, kind, size, align = expected
        offset -= size
        _require(all(tuple(r) in DIRECTORY_CODE_REQUESTS for r in requests if r[0] == owner),
                 "foreign directory code reservation")
        found = [tuple(r) for r in requests if tuple(r[:2]) == expected[:2]]
        _require(not found or found == [expected], "foreign directory code reservation")
        if found:
            rows.append(dict(owner=owner, kind=kind, size=size, align=align,
                             va=SCALE_DIRECTORY_VA+offset, raw=SCALE_DIRECTORY+offset,
                             owner_offset=0))
    return sorted(rows, key=lambda r: r["raw"])


def _directory_code_size(requests):
    return sum(r["size"] for r in _directory_code_rows(requests))


def _directory_budget(requests):
    return min((r["raw"]-SCALE_DIRECTORY for r in _directory_code_rows(requests)), default=PAGE)


def _directory_metadata_rows(requests):
    rows, cursor = [], 0
    for code in _directory_code_rows(requests) + [dict(raw=SCALE_DIRECTORY+PAGE, size=0)]:
        offset = code["raw"]-SCALE_DIRECTORY
        if cursor < offset:
            row = dict(owner=DIRECTORY_OWNER, kind="read_only", size=offset-cursor,
                       align=16 if cursor else PAGE, va=SCALE_DIRECTORY_VA+cursor,
                       raw=SCALE_DIRECTORY+cursor)
            if cursor:
                row["owner_offset"] = cursor
            rows.append(row)
        cursor = offset+code["size"]
    return rows


def _scale_regions(requests=()):
    result = [dict(kind=k, va=va, raw=raw, size=PAGE, flags=flags)
              for k, va, raw, flags in (("code", CODE_VA, CODE_RAW, 0x36),
                  ("data", DATA_VA, DATA_RAW, 3), ("code", CODE2_VA, CODE2_RAW, 0x36))]
    raw = EXT_FILE_SIZE
    for kind, va, pages in SCALE_RUNS:
        result.append(dict(kind=kind, va=va, raw=raw, size=pages * PAGE,
                           flags={"code": 0x36, "data": 3, "read_only": 0x32}[kind]))
        raw += pages * PAGE
    if _directory_code_size(requests) or any(row[0] in EXECUTABLE_READ_ONLY_OWNERS for row in requests):
        result[5]["flags"] = 0x36  # read-only executable, never writable
    if requests:
        size = _pool_size(requests)
        if size:
            result.append(dict(kind="pool", va=POOL_VA, raw=POOL_RAW, size=size, flags=POOL_FLAGS))
    return result


def _pool_rows(rows):
    return [r for r in rows if r["va"] >= POOL_VA]


def _v3_directory_fits(requests):
    raw = json.dumps(dict(version=3, requests=_requests(requests)), sort_keys=True, separators=(",", ":")).encode("ascii")
    return len(raw) <= 32768 and 76 + len(zlib.compress(raw, level=9)) <= _directory_budget(requests)


def _pool_size(requests):
    """0 for a request set the v3 runs and v3 directory page hold (a v3 image), else the pool's bytes (v4)."""
    rows = _pool_rows(_scale_allocations(requests))
    if not rows:
        return 0
    end = max(r["va"] + r["size"] for r in rows)
    size = (end - POOL_VA + PAGE - 1) & -PAGE
    _require(size <= MAX_POOL_PAGES * PAGE, f"the scale-out pool would exceed {MAX_POOL_PAGES} pages")
    return size


def _scale_allocations(requests):
    # This late arena owner must not displace shipped beta-62 allocations or
    # their protected manifest extents. Existing request sets pack identically.
    requests = sorted(_requests(requests), key=lambda r: (r[0] == 'nfl2k5_roster_arena_growth', r))
    original_requests = tuple(requests)
    ownership = tuple(r for r in requests if r[0] == FRANCHISE_OWNERSHIP)
    if ownership:
        _require(ownership == ((FRANCHISE_OWNERSHIP, "code", FRANCHISE_OWNERSHIP_SIZE, 16),),
                 "the standard franchise ownership code has a fixed page")
    _require(all(r == QB_ROOM_REQUEST for r in requests if r[0] == QB_ROOM_OWNER),
             "the quarterback room has three fixed pages")
    _require(all(r == QB_TRADES_REQUEST for r in requests if r[0] == QB_TRADES_OWNER),
             "the quarterback trades page has one fixed page")
    _require(all(r == HELMET_SIDES_REQUEST for r in requests if r[0] == HELMET_SIDES_OWNER),
             "the helmet side numbers have one fixed page")
    _require(all(r == CPU_TRADES_REQUEST for r in requests if r[0] == CPU_TRADES_OWNER),
             "the CPU trades have two fixed pages")
    _require(all(r == SPORTSCENTER_NEWS_REQUEST for r in requests if r[0] == SPORTSCENTER_NEWS_OWNER),
             "SportsCenter news has one fixed page")
    _require(all(r == SIM_OUTCOMES_REQUEST for r in requests if r[0] == SIM_OUTCOMES_OWNER),
             "the simulated game outcomes have one fixed page")  # b81 game outcomes
    _require(all(r == SIM_OUTCOMES_STATE_REQUEST for r in requests if r[0] == SIM_OUTCOMES_STATE_OWNER),
             "the simulated game outcomes state has one fixed data page")
    _require(all(r == CPU_TRADES_STATE_REQUEST for r in requests if r[0] == CPU_TRADES_STATE_OWNER),
             "the CPU trades state has one fixed data page")
    _require(all(r == HELMET_SIDES_STATE_REQUEST for r in requests if r[0] == HELMET_SIDES_STATE_OWNER),
             "the helmet side numbers state has one fixed data page")
    _require(all(r == GADGET_STATE_REQUEST for r in requests if r[0] == GADGET_STATE_OWNER),
             "the gadget play state has one fixed data page")
    _require(all(r == QB_ROOM_TAIL_REQUEST for r in requests if r[0] == QB_ROOM_TAIL_OWNER),
             "the quarterback room tail has one fixed code page")
    _require(all(r == TEAM_BUILDING_PACE_REQUEST for r in requests if r[0] == TEAM_BUILDING_PACE_OWNER),
             "team building's pace pages are one fixed request")  # b81 #45
    gadget = tuple(r for r in requests if r[0] == GADGET_OWNER)
    if gadget:
        _require(gadget == GADGET_REQUESTS, "incomplete or foreign gadget allocation")
        _require(all(r == BACKFIELD_REQUEST for r in requests if r[0] == BACKFIELD_REQUEST[0]),
                 "foreign Backfield card allocation")
    _require(all(r == MODERN_NUMBERS_REQUEST for r in requests if r[0] == MODERN_NUMBERS_OWNER),
             "the modern jersey numbers have one fixed page")  # b81 modern numbers
    _require(all(r == CLASSIC_CROWD_REQUEST for r in requests if r[0] == CLASSIC_CROWD_OWNER),
             "the classic crowd owner has one fixed page")  # b81-seamen
    _require(all(r == AWARDS_REQUEST for r in requests if r[0] == AWARDS_OWNER),
             "the season awards owner has one fixed page")  # b81 awards
    _directory_code_size(requests)  # Validate every named slot before placement.
    requests = [r for r in requests if r[0] not in DIRECTORY_CODE_OWNERS]
    # b76-k1: the K128 owner is placed after every other owner, the promoted MyCareer code and the grown
    # sprite scorebug included, so adding it to a union moves no other owner's address.
    late = sorted((r for r in requests if r[0] in LATE_OWNERS), key=lambda r: (LATE_OWNERS.index(r[0]), r))
    requests = [r for r in requests if r[0] not in LATE_OWNERS]
    extra = [r for r in requests if r[0] == MYCAREER_M3_STATE_OWNER]
    _require(not extra or extra == [(MYCAREER_M3_STATE_OWNER, "data", PAGE, 16)],
             "MyCareer M3 state has a fixed 4096-byte reservation")
    requests = [r for r in requests if r[0] != MYCAREER_M3_STATE_OWNER]
    sprite = next((r for r in requests if r[:2] == ("nfl2k5_scorebug_runtime", "code") and r[2] > 1408), None)
    if sprite:
        # Keep the old footprint in legacy packing. The larger sprite owner
        # moves after the established RX owners, preserving their addresses.
        requests = [(o, k, 1408 if (o, k) == sprite[:2] else s, a) for o, k, s, a in requests]
    promoted = next((r for r in requests if r[0:2] == ("nfl2k5_my_career", "code") and r[2] > 8192), None)
    tail = [r for r in late if (r[0], r[1]) in TAIL_OWNERS]
    gap_reqs = [r for r in late if (r[0], r[1]) in GAP_OWNERS] if promoted else []
    late = [r for r in late if r not in tail and r not in gap_reqs]
    if promoted:
        requests = [(o, k, 8192 if (o, k) == promoted[:2] else s, a) for o, k, s, a in requests]
    out = _legacy_allocations([r for r in requests if r[0] in LEGACY_OWNERS])
    venue = [r for r in requests if r[0] == "nfl2k5_moment_venues"]
    requests = [r for r in requests if r[0] != "nfl2k5_moment_venues"]
    regions = _scale_regions()[3:]
    if extra:
        regions = [dict(r, size=r["size"] - PAGE) if r["kind"] == "data" else r for r in regions]
    cursors = {r["va"]: PAGE if r["kind"] == "read_only" else 0 for r in regions}
    pool = [POOL_DOC]  # b778-xs1: the v4 pool cursor (after its directory page), shared by every kind
    _BEFORE_GADGET = frozenset(LATE_OWNERS[:LATE_OWNERS.index(GADGET_OWNER)])
    _KINDS_APART = frozenset(LATE_OWNERS[LATE_OWNERS.index(IR_SCREEN_STATE_OWNER):]) - frozenset(FIXED_PAGE_OWNERS)

    def to_pool(owner, kind, size, align):
        at = (pool[0] + align - 1) & -align
        fixed = LINEUP_SLOT_VA.get((owner, kind)) if gadget else None
        if fixed is not None:
            at = fixed - POOL_VA
        elif (gadget or owner in _BEFORE_GADGET) and (
                POOL_VA + at < BACKFIELD_VA + BACKFIELD_REQUEST[2] and POOL_VA + at + size > GADGET_CODE_VA):
            # merge round 3: a late owner that LATE_OWNERS places before the gadget rule steps over the gadget/
            # Backfield card slots (0x151F680..0x1523130) whether or not the gadget rule is requested yet, so appending
            # the gadget/cards later never moves it (stream-history I08/W8 grew the standard recipe's first pass into the
            # slots and extend_scaleout refused the gadget/cards append). Plans whose late owners never reached the
            # slots (every image built before that merge) and every non-late owner lay out exactly as before.
            at = (BACKFIELD_VA + BACKFIELD_REQUEST[2] - POOL_VA + align - 1) & -align
        protected = FRANCHISE_OWNERSHIP_VA - POOL_VA
        if owner == FRANCHISE_OWNERSHIP:
            at = protected
        elif ownership and at < protected + FRANCHISE_OWNERSHIP_SIZE and at + size > protected:
            at = (protected + FRANCHISE_OWNERSHIP_SIZE + align - 1) & -align
        # b81 qb34: unconditional, after the ownership step-over (an owner bumped over that page lands here next).
        room = QB_ROOM_VA - POOL_VA
        span = FIXED_SPAN_END - QB_ROOM_VA                  # C20: the room's pages, the trades page, (b81) side numbers, CPU trades
        if owner == QB_ROOM_OWNER:
            at = room
        elif owner == QB_TRADES_OWNER:
            at = QB_TRADES_VA - POOL_VA
        elif owner == HELMET_SIDES_OWNER:
            at = HELMET_SIDES_VA - POOL_VA
        elif owner == CPU_TRADES_OWNER:
            at = CPU_TRADES_VA - POOL_VA
        elif at < room + span and at + size > room:
            at = (room + span + align - 1) & -align
        # b81 integration task 1: every fixed page above the span (numbers, awards, classic crowd, SportsCenter news,
        # game outcomes) in one loop, until the owner overlaps none
        at = _post_span_pages_at(owner, at, size, align)
        # Code and data that is written while the game runs never share a page (test_b81_no_code_page_writes says why). It holds
        # for the owners added from the Injured Reserve screen's state on: an earlier owner's address stays where it was.
        while owner in _KINDS_APART and any(
                {kind, r["kind"]} == {"code", "data"} and r["va"] < POOL_VA + (at + size + PAGE - 1 & -PAGE)
                and r["va"] + r["size"] > POOL_VA + (at & -PAGE) for r in out):
            at = _post_span_pages_at(owner, (at & -PAGE) + PAGE, size, align)
        _require(at + size <= MAX_POOL_PAGES * PAGE, f"{kind} capacity exceeded for {owner}; the scale-out pool is full")
        out.append(dict(owner=owner, kind=kind, size=size, align=align,
                        va=POOL_VA + at, raw=POOL_RAW + at, owner_offset=0))
        if owner not in FIXED_PAGE_OWNERS:
            pool[0] = max(pool[0], at + size)

    for owner, kind, size, align in requests:
        if owner in LEGACY_OWNERS:
            continue
        remaining, owner_offset = size, 0
        for r in regions:
            if r["kind"] != kind:
                continue
            at = (cursors[r["va"]] + align - 1) & -align
            if at >= r["size"]:
                continue
            if owner_offset == 0 and at + size > r["size"]:
                continue  # b778-xs1: an owner the v3 run cannot hold whole goes whole to the pool (v3 refused it)
            take = min(remaining, r["size"] - at)
            out.append(dict(owner=owner, kind=kind, size=take, align=align,
                            va=r["va"] + at, raw=r["raw"] + at, owner_offset=owner_offset))
            cursors[r["va"]] = at + take
            remaining -= take
            owner_offset += take
            if not remaining:
                break
        if remaining:
            _require(remaining == size, f"{kind} page capacity exceeded for {owner}; no unreserved page may be used")
            to_pool(owner, kind, size, align)
    if promoted:
        # The old footprint participates in packing but is not an allocation.
        # Old directories still decode with the unmodified 8192-byte request.
        footprint = next(a for a in out if (a["owner"], a["kind"]) == promoted[:2])
        out = [a for a in out if (a["owner"], a["kind"]) != promoted[:2]]
        cursor = footprint["va"]
        for owner, kind, size, align in sorted(gap_reqs, key=lambda r: GAP_OWNERS.index((r[0], r[1]))):
            at = (cursor + align - 1) & -align
            _require(at + size <= footprint["va"] + footprint["size"], f"no room for {owner} in the MyCareer footprint")
            out.append(dict(owner=owner, kind=kind, size=size, align=align, va=at,
                            raw=footprint["raw"] + at - footprint["va"], owner_offset=0))
            cursor = at + size
        r = next(r for r in regions if r["kind"] == "code")
        owner, kind, size, align = promoted
        at = (cursors[r["va"]] + align - 1) & -align
        _require(at + size <= r["size"], "MyCareer M3 exceeds remaining RX capacity")
        out.append(dict(owner=owner, kind=kind, size=size, align=align,
                        va=r["va"] + at, raw=r["raw"] + at, owner_offset=0))
        cursors[r["va"]] = at + size
    if sprite:
        out = [a for a in out if (a["owner"], a["kind"]) != sprite[:2]]
        r = next(r for r in regions if r["kind"] == "code")
        owner, kind, size, align = sprite
        at = (cursors[r["va"]] + align - 1) & -align
        if at + size <= r["size"]:
            out.append(dict(owner=owner, kind=kind, size=size, align=align,
                            va=r["va"] + at, raw=r["raw"] + at, owner_offset=0))
            cursors[r["va"]] = at + size
        else:
            # b780 pres2: grown past the room the v3 run has left (revision 17: 5,920 -> 6,336 bytes), the sprite scorebug
            # goes whole to the pool, after every owner placed so far, like any owner the v3 run cannot hold whole. A plan
            # it fit in packs exactly as before; only a plan that used to be refused here changes.
            to_pool(owner, kind, size, align)
    for owner, kind, size, align in late:
        if owner == QB_INJURY_OWNER:
            _require((owner, kind, size, align) == QB_INJURY_REQUEST, "foreign simulated quarterback injury allocation")
            # Fixture state and code share this bank. The legacy code pages are read-only.
            # Keep the released gadget and card slots available on sparse custom builds.
            pool[0] = max(pool[0], BACKFIELD_VA + BACKFIELD_REQUEST[2] - POOL_VA)
            to_pool(owner, kind, size, align)
            continue
        if owner in FIXED_PAGE_OWNERS or (gadget and (owner, kind) in LINEUP_SLOT_VA):
            to_pool(owner, kind, size, align)
            continue
        for r in regions:
            if r["kind"] != kind:
                continue
            at = (cursors[r["va"]] + align - 1) & -align
            if at + size <= r["size"]:
                out.append(dict(owner=owner, kind=kind, size=size, align=align,
                                va=r["va"] + at, raw=r["raw"] + at, owner_offset=0))
                cursors[r["va"]] = at + size
                break
        else:
            to_pool(owner, kind, size, align)  # b778-xs1: after every earlier owner, so nothing moves
    # b77-i1: the tail owners' code sits at the top of the reserved legacy RX pages, top-down in TAIL_OWNERS order. The
    # place depends only on the region end, so adding or removing any other owner (the venue table, a late owner) moves
    # none of them, and adding them moves nobody; the venue table below stays under them.
    tail_rows, tops = [], {}
    legacy = {"code": (_scale_regions()[2], _scale_regions()[0]), "data": (_scale_regions()[1],)}
    for owner, kind, size, align in sorted(tail, key=lambda r: TAIL_OWNERS.index((r[0], r[1]))):
        for r in legacy[kind]:
            top = tops.get(r["va"], r["va"] + r["size"])
            at = (top - size) & -align
            floor = max((a["va"] + a["size"] for a in out if r["va"] <= a["va"] < r["va"] + r["size"]), default=r["va"])
            if at >= floor:
                tail_rows.append(dict(owner=owner, kind=kind, size=size, align=align,
                                      va=at, raw=r["raw"] + at - r["va"], owner_offset=0))
                tops[r["va"]] = at
                break
        else:
            _require(False, f"no legacy RX tail room for {owner}")
    # E2P3's small text owner can use the already reserved legacy RX tails.
    # Keep every established owner at its original address. Its serializer
    # explicitly handles split spans and never splits a UTF-16 string.
    if venue:
        _require(venue == [("nfl2k5_moment_venues", "code", 2304, 16)], "fixed venue allocation")
        remaining, owner_offset = 2304, 0
        for r in _scale_regions()[:3]:
            if r["kind"] != "code":
                continue
            end = max((a["va"] + a["size"] for a in out
                       if r["va"] <= a["va"] < r["va"] + r["size"]), default=r["va"])
            at = (end + 15) & -16
            take = min(remaining, tops.get(r["va"], r["va"] + r["size"]) - at)
            if take > 0:
                out.append(dict(owner=venue[0][0], kind="code", size=take, align=16,
                                va=at, raw=r["raw"] + at - r["va"], owner_offset=owner_offset))
                remaining -= take
                owner_offset += take
            if not remaining:
                break
        _require(not remaining, "venue table exceeds reserved legacy RX tails")
    if extra:
        r = next(r for r in _scale_regions() if r["kind"] == "data" and r["va"] <= MYCAREER_M3_STATE_VA < r["va"] + r["size"])
        out.append(dict(owner=MYCAREER_M3_STATE_OWNER, kind="data", size=PAGE, align=16,
                        va=MYCAREER_M3_STATE_VA, raw=r["raw"] + MYCAREER_M3_STATE_VA - r["va"], owner_offset=0))
    for row in tail_rows:
        _require(all(not (a["va"] < row["va"] + row["size"] and row["va"] < a["va"] + a["size"]) for a in out),
                 f"legacy RX tail owner {row['owner']} overlaps another owner")
    out.extend(tail_rows)
    # Reconstruct the fixed directory slots from the original normalized set.
    directory_requests = [r for r in original_requests if r[0] in DIRECTORY_CODE_OWNERS]
    out.extend(_directory_metadata_rows(directory_requests))
    out.extend(_directory_code_rows(directory_requests))
    if pool[0] > POOL_DOC or not _v3_directory_fits(original_requests):
        # b778-xs1: a v4 image's directory document page, the first page of the pool.
        out.append(dict(owner=DIRECTORY_OWNER, kind="read_only", size=POOL_DOC, align=PAGE,
                        va=POOL_VA, raw=POOL_RAW, owner_offset=PAGE))
    # Check full reservations, including unused code padding and zero-filled
    # runtime state. Checking emitted bytes alone cannot protect M3's buffers.
    # Gap and tail placement must obey the same rule as sequential placement.
    for coordinate in ("va", "raw"):
        ordered = sorted(out, key=lambda row: row[coordinate])
        for left, right in zip(ordered, ordered[1:]):
            _require(left[coordinate] + left["size"] <= right[coordinate],
                     f"{coordinate} reservation overlap: {left['owner']} {left['kind']} "
                     f"and {right['owner']} {right['kind']}")
    return out


def _scale_descriptor(index, region, digest):
    name = SCALE_NAMES + index * 12
    refs = name + 8
    return struct.pack("<9I20s", region["flags"], region["va"], region["size"], region["raw"], region["size"],
                       0x10000 + name, 0, 0x10000 + refs,
                       0x10000 + refs + (2 if region["size"] > PAGE else 0), digest)


def _scale_header_tail():
    return bytearray(SCALE_HEADER_END - META_START)


def _scale_names(*, music=False):
    names = bytearray()
    for index in range(SCALE_COUNT + 1 - COUNT):
        names.extend(f".AS{index:04d}\0".encode("ascii") + bytes(4))
    if music:
        names[-12:] = b".ASTRAr\0" + bytes(4)
    return bytes(names)


def _debug(payload, *, relocated):
    start = DEBUG_COPY if relocated else DEBUG_START
    _require(_sha(payload[start:start + DEBUG_END - DEBUG_START]) == DEBUG_SHA256, "foreign debug metadata")
    for at, va in DEBUG_POINTERS:
        _require(struct.unpack_from("<I", payload, at)[0] == va + (DEBUG_COPY - DEBUG_START if relocated else 0),
                 "foreign debug metadata pointer")


_EXTRA_NAMES = {"music": b".ASTRAr\0", "home": b".AS0007\0"}
_UNSET = object()


def _extra_kind(payload):
    """The optional extra section of a scale-out image: "music", "home" or None."""
    if not is_scaleout(payload):
        return None
    return "home" if has_home_section(payload) else "music" if has_music(payload) else None


def _scale_header_directory(block, payload, extra=_UNSET):
    v4 = block[:8] == POOL_BLOCK_MAGIC
    extra = _extra_kind(payload) if extra is _UNSET else extra
    tag = SCALE4_TAG if v4 else SCALE_TAG
    header = tag + struct.pack("<II", SCALE_DIRECTORY_VA, SCALE_DIRECTORY) + hashlib.sha256(block).digest()
    result = bytearray(header.ljust(LIB_COPY - DIRECTORY, b"\0"))
    result[SCALE_NAMES - DIRECTORY:SCALE_NAMES_END - DIRECTORY] = _scale_names(music=extra == "music" and not v4)
    if v4 and extra:
        result[EXTRA4_NAME - DIRECTORY:EXTRA4_NAME - DIRECTORY + 12] = _EXTRA_NAMES[extra] + bytes(4)
    result[DEBUG_COPY - DIRECTORY:DEBUG_COPY - DIRECTORY + DEBUG_END - DEBUG_START] = payload[DEBUG_COPY:DEBUG_COPY + DEBUG_END - DEBUG_START]
    result[HEADER_LOGO_OFFSET - DIRECTORY:HEADER_LOGO_OFFSET - DIRECTORY + HEADER_LOGO[1]] = logo.BLANK_LOGO
    return result


def _scale_seals(payload, requests=None):
    if requests is None:
        requests = _scale_directory_requests(payload) if is_scaleout(payload) else ()
    code = b"".join(payload[r["raw"]:r["raw"] + r["size"]] for r in _scale_regions() if r["kind"] == "code")
    size = PAGE-_directory_budget(requests)
    if size:
        code += payload[SCALE_DIRECTORY+PAGE-size:SCALE_DIRECTORY+PAGE]
    ro = payload[SCALE_DIRECTORY + PAGE:SCALE3_FILE_SIZE]
    seals = {"code_sha256": _sha(code), "read_only_sha256": _sha(ro)}
    pool = _pool_size(requests)
    if pool:
        seals["pool_sha256"] = _sha(payload[POOL_RAW + POOL_DOC:POOL_RAW + pool])
    return seals


POOL_BLOCK_MAGIC = b"XSDIR4\0\0"
POOL_DOC_MAGIC = b"XSDOC4\0\0"


def _pool_document(requests):
    """b778-xs1: the v4 directory document (the complete request list), the pool's first page."""
    raw = json.dumps(dict(version=4, requests=_requests(requests)), sort_keys=True, separators=(",", ":")).encode("ascii")
    _require(len(raw) <= 65536, "allocation directory document capacity exceeded")
    compressed = zlib.compress(raw, level=9)
    doc = POOL_DOC_MAGIC + struct.pack("<I", len(compressed)) + compressed
    _require(len(doc) <= POOL_DOC, "allocation directory document capacity exceeded")
    return doc.ljust(POOL_DOC, b"\0")


def _scale_directory(requests, seals, directory_code=None):
    requests = _requests(requests)
    pool = _pool_size(requests)
    budget = _directory_budget(requests)
    code_size = PAGE-budget
    if directory_code is None:
        tail = bytearray(code_size)
        for row in _directory_code_rows(requests):
            at = row["raw"]-SCALE_DIRECTORY-budget
            tail[at:at+row["size"]] = (b"\xcc" if row["kind"] == "code" else b"\0") * row["size"]
        directory_code = bytes(tail)
    _require(len(directory_code) == code_size, "directory code size differs")
    for row in _directory_metadata_rows(requests)[1:]:
        at = row["raw"]-SCALE_DIRECTORY-budget
        _require(directory_code[at:at+row["size"]] == bytes(row["size"]),
                 "foreign inactive directory slot")
    if pool:
        # v4: the page keeps the seals (plus the pool's) and its directory code slots; the document is in the pool.
        _pool_document(requests)
        block = (POOL_BLOCK_MAGIC + struct.pack("<I", pool // PAGE) + bytes.fromhex(seals["code_sha256"])
                 + bytes.fromhex(seals["read_only_sha256"]) + bytes.fromhex(seals.get("pool_sha256", "0" * 64)))
        _require(len(block) <= PAGE-code_size, "allocation directory capacity exceeded")
        return block.ljust(PAGE-code_size, b"\0") + directory_code
    raw = json.dumps(dict(version=3, requests=_requests(requests)),
                     sort_keys=True, separators=(",", ":")).encode("ascii")
    _require(len(raw) <= 32768, "allocation directory document capacity exceeded")
    compressed = zlib.compress(raw, level=9)
    # Fixed-width content seals keep planner capacity independent of the
    # eventual machine-code hash's compressibility.
    block = (b"XSDIR3\0\0" + struct.pack("<I", len(compressed))
             + bytes.fromhex(seals["code_sha256"]) + bytes.fromhex(seals["read_only_sha256"]) + compressed)
    _require(len(block) <= PAGE-code_size, "allocation directory capacity exceeded")
    return block.ljust(PAGE-code_size, b"\0") + directory_code


def _seal_scaleout(buf, requests):
    extra = _extra_kind(buf)
    pool = _pool_size(requests)
    if pool:
        # b778-xs1: v4. Grow the file to the pool (never shrink it), write the document page, and on a v3 -> v4
        # conversion move an installed music/Career Home descriptor from index 6 to index 7 (its bytes and digest
        # unchanged; only its name/counter pointers now name the 0xDD4 slot).
        _require(len(buf) <= POOL_RAW + pool, "the scale-out pool cannot shrink")
        buf.extend(bytes(POOL_RAW + pool - len(buf)))
        buf[POOL_RAW:POOL_RAW + POOL_DOC] = _pool_document(requests)
        if extra and is_scaleout(buf) and scale_version(buf) == 3:
            old, new = META_START + POOL_INDEX * 56, META_START + (POOL_INDEX + 1) * 56
            descriptor = bytearray(buf[old:old + 56])
            struct.pack_into("<I", descriptor, 20, 0x10000 + EXTRA4_NAME)
            struct.pack_into("<II", descriptor, 28, 0x10000 + EXTRA4_NAME + 8, 0x10000 + EXTRA4_NAME + 10)
            buf[new:new + 56] = descriptor
        struct.pack_into("<I", buf, 0x10C, POOL_VA + pool - 0x10000)
        struct.pack_into("<I", buf, 0x11C, SCALE_COUNT + 1 + (1 if extra else 0))
    size = PAGE-_directory_budget(requests)
    code = bytes(buf[SCALE_DIRECTORY+PAGE-size:SCALE_DIRECTORY+PAGE]) if size else b""
    block = _scale_directory(requests, _scale_seals(buf, requests), code)
    buf[SCALE_DIRECTORY:SCALE_DIRECTORY + PAGE] = block
    buf[DIRECTORY:LIB_COPY] = _scale_header_directory(block, buf, extra)
    for index, region in enumerate(_scale_regions(requests)):
        raw = region["raw"]
        at = META_START + index * 56
        buf[at:at + 56] = _scale_descriptor(index, region, _digest(buf[raw:raw + region["size"]]))


def _directory_document_size(payload):
    """Bytes the sealed directory block uses at the start of the directory page (v3: header, seals and the
    compressed document; v4: header and seals, the document being in the pool)."""
    block = payload[SCALE_DIRECTORY:SCALE_DIRECTORY + PAGE]
    if block[:8] == POOL_BLOCK_MAGIC:
        return 8 + 4 + 3 * 32
    _require(block[:8] == b"XSDIR3\0\0", "foreign scale-out allocation directory")
    return 76 + struct.unpack_from("<I", block, 8)[0]


def _scale_directory_requests(payload):
    block = bytes(payload[SCALE_DIRECTORY:SCALE_DIRECTORY + PAGE])
    if block[:8] == POOL_BLOCK_MAGIC:
        _require(len(payload) >= POOL_RAW + POOL_DOC, "foreign scale-out pool extent")
        return list(_pool_directory_requests(bytes(payload[POOL_RAW:POOL_RAW + POOL_DOC])))
    return list(_block_directory_requests(block))


# The directories are read hundreds of times in one build. The complete directory bytes are the key and an unreadable
# directory is never remembered.
@lru_cache(maxsize=8)
def _pool_directory_requests(doc):
    _require(doc[:8] == POOL_DOC_MAGIC, "foreign scale-out pool directory")
    size = struct.unpack_from("<I", doc, 8)[0]
    _require(0 < size <= POOL_DOC - 12, "foreign pool directory size")
    decoder = zlib.decompressobj()
    raw = decoder.decompress(doc[12:12 + size], 65537)
    _require(len(raw) <= 65536 and decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail,
             "foreign compressed pool directory")
    document = json.loads(raw)
    _require(isinstance(document, dict) and document.get("version") == 4, "foreign pool directory document")
    return tuple(_requests(document["requests"]))


@lru_cache(maxsize=8)
def _block_directory_requests(block):
    _require(block[:8] == b"XSDIR3\0\0", "foreign scale-out allocation directory")
    size = struct.unpack_from("<I", block, 8)[0]
    _require(0 < size <= PAGE - 76, "foreign allocation directory size")
    decoder = zlib.decompressobj()
    raw = decoder.decompress(block[76:76 + size], 32769)
    _require(len(raw) <= 32768 and decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail,
             "foreign compressed allocation directory")
    doc = json.loads(raw)
    _require(isinstance(doc, dict), "foreign allocation document")
    return tuple(_requests(doc["requests"]))


def _read_scale_directory(payload):
    block = payload[SCALE_DIRECTORY:SCALE_DIRECTORY + PAGE]
    requests = _scale_directory_requests(payload)
    size = PAGE-_directory_budget(requests)
    code = block[PAGE-size:] if size else b""
    _require(block == _scale_directory(requests, _scale_seals(payload, requests), code), "foreign owner bytes/directory seal")
    if _pool_size(requests):
        _require(payload[POOL_RAW:POOL_RAW + POOL_DOC] == _pool_document(requests), "foreign pool directory document")
    _require(payload[DIRECTORY:LIB_COPY] == _scale_header_directory(block, payload), "foreign directory header seal/names/counters")
    return requests


def scale_music_slots(payload=None):
    """(descriptor, name, page counters) offsets of the optional music/Career Home section. In a v4 image the pool
    holds index 6, so the extra section is index 7 with its name and counters at 0xDD4."""
    if payload is not None and is_scaleout(payload) and scale_version(payload) == 4:
        return META_START + (POOL_INDEX + 1) * 56, EXTRA4_NAME, EXTRA4_NAME + 8
    index = SCALE_COUNT - COUNT
    return META_START + index * 56, SCALE_NAMES + index * 12, SCALE_NAMES + index * 12 + 8


@_once_per_image
def validate_scale_structure(payload):
    version = scale_version(payload)
    _require(payload[:4] == b"XBEH" and len(payload) >= SCALE3_FILE_SIZE, "foreign scale-out XBE extent")
    pool = _pool_size(_scale_directory_requests(payload))
    _require((version == 4) == bool(pool), "foreign scale-out version")
    _require(len(payload) == SCALE3_FILE_SIZE + pool, "foreign scale-out XBE extent")
    image = POOL_VA + pool - 0x10000 if pool else SCALE_IMAGE_SIZE
    _require(struct.unpack_from("<3I", payload, 0x104) == (0x10000, PAGE, image), "foreign scale-out image geometry")
    count, table = struct.unpack_from("<II", payload, 0x11C)
    base = scale_base_count(payload)
    _require(count in (base, base + 1) and table == 0x10000 + TABLE, "foreign scale-out section table")
    _geometry(payload, True)
    state = _special_state(payload, True)
    _library(payload, True)
    _debug(payload, relocated=True)
    _require(struct.unpack_from("<II", payload, 0x178) == (0x10000 + LIB_COPY + 0x90, 1), "foreign feature library pointer/count")
    _require(_sha(payload[META_COPY:NAMES]) == METADATA_SHA256, "foreign relocated names/counters")
    _require(payload[NAMES:DIRECTORY] == b".ASTRAc\0.ASTRAd\0" + bytes(8), "foreign retired allocator names/counters")
    _require(payload[SCALE_NAMES:SCALE_NAMES_END] == _scale_names(music=has_music(payload) and version == 3),
             "foreign section names/counters")
    requests = _scale_directory_requests(payload)
    for index, region in enumerate(_scale_regions(requests)):
        at = META_START + index * 56
        _require(payload[at:at + 56] == _scale_descriptor(index, region, payload[at + 36:at + 56]),
                 "foreign scale-out section geometry")
    return state


def _unowned_is(content, owned, pad):
    """True when every byte outside the ``(offset, size)`` spans is ``pad``."""
    rest = bytearray(content)
    for at, size in owned:
        rest[at:at + size] = bytes([pad]) * size
    return rest[:len(content)] == bytes([pad]) * len(content)


def _validate_scaleout(payload):
    state = validate_scale_structure(payload)
    count = struct.unpack_from("<I", payload, 0x11C)[0]
    requests = _read_scale_directory(payload)
    allocations = _scale_allocations(requests)
    expected = _scale_header_tail()
    for index, region in enumerate(_scale_regions(requests)):
        raw, size = region["raw"], region["size"]
        content = payload[raw:raw + size]
        if region["kind"] == "data":
            _require(not any(content), "data pages must be zero initialised")
        elif region["kind"] == "pool":
            # b778-xs1: the directory page is checked by _read_scale_directory; data owners are zero, code and
            # read-only owners are sealed by the pool SHA-256 and the digest, and every byte between owners is zero.
            owned = [(0, POOL_DOC)]
            for a in _pool_rows(allocations):
                at = a["raw"] - raw
                if a["kind"] == "data":
                    _require(not any(content[at:at + a["size"]]), "pool data owners must be zero initialised")
                owned.append((at, a["size"]))
            _require(_unowned_is(content, owned, 0), "foreign unallocated pool padding")
        else:
            owned = [(a["raw"] - raw, a["size"]) for a in allocations if raw <= a["raw"] < raw + size]
            _require(_unowned_is(content, owned, 0xCC if region["kind"] == "code" else 0), "foreign unallocated page padding")
        expected[index * 56:(index + 1) * 56] = _scale_descriptor(index, region, _digest(content))
    from . import nfl2k5_music_storage as music
    if count == scale_base_count(payload) + 1 and has_home_section(payload):
        from . import nfl2k5_my_career_home as home
        block = payload[music.RAW:music.RAW + music.CAPACITY]
        home._block_content(block)
        header, name, refs = scale_music_slots(payload)
        expected[header - META_START:header - META_START + 56] = home._descriptor(block, payload)
    elif count == scale_base_count(payload) + 1:
        block = payload[music.RAW:music.RAW + music.CAPACITY]
        music._block_data(block)
        header, name, refs = scale_music_slots(payload)
        expected[header - META_START:header - META_START + 56] = music._descriptor(block, scaleout=True, payload=payload)
    else:
        _require(not any(payload[FILE_SIZE:CODE2_RAW]), "foreign reserved music gap")
    _require(payload[META_START:SCALE_HEADER_END] == expected, "foreign scale-out descriptors/names/counters/padding")
    logo_site = next(a for a in allocations if a["owner"] == LOGO_REQUEST[0])
    _require(struct.unpack_from("<II", payload, 0x170) == HEADER_LOGO, "foreign grown logo pointer")
    _require(payload[HEADER_LOGO_OFFSET:HEADER_LOGO_OFFSET + HEADER_LOGO[1]] == logo.BLANK_LOGO, "foreign header logo")
    _require(payload[logo_site["raw"]:logo_site["raw"] + logo.LOGO_SIZE] == logo.RETAIL_LOGO, "foreign grown logo bitmap")
    for section in XbeImage(payload).sections:
        _require(payload[section.header + 36:section.header + 56] == _digest(payload[section.raw:section.raw + section.raw_size]), "stale section digest")
    return True, state, requests


def _apply_scaleout(payload, requests):
    # Called only after complete retail/base validation and before any mutation.
    _library(payload, False)
    _debug(payload, relocated=False)
    _require(struct.unpack_from("<II", payload, 0x178) == (0x10994, 1), "foreign feature library pointer/count")
    allocations = _scale_allocations(requests)
    _scale_directory(requests, dict(code_sha256="0" * 64, read_only_sha256="0" * 64))
    _require(DEBUG_COPY + DEBUG_END - DEBUG_START <= LIB_COPY and TABLE + (SCALE_COUNT + 2) * 56 <= SCALE_HEADER_END, "section descriptor/name budget exceeded")
    buf = bytearray(payload)
    buf.extend(bytes(SCALE3_FILE_SIZE + _pool_size(requests) - len(buf)))
    buf[META_COPY:NAMES] = payload[META_START:META_END]
    buf[META_START:SCALE_HEADER_END] = _scale_header_tail()
    for index in range(COUNT):
        for field in (20, 28, 32):
            at = TABLE + index * 56 + field
            struct.pack_into("<I", buf, at, struct.unpack_from("<I", payload, at)[0] + META_DELTA)
    buf[NAMES:DIRECTORY] = b".ASTRAc\0.ASTRAd\0" + bytes(8)
    buf[LIB_COPY:PAGE] = payload[LIB_START:LIB_END]
    struct.pack_into("<I", buf, 0x178, 0x10000 + LIB_COPY + 0x90)
    buf[DEBUG_COPY:DEBUG_COPY + DEBUG_END - DEBUG_START] = payload[DEBUG_START:DEBUG_END]
    for at, va in DEBUG_POINTERS:
        struct.pack_into("<I", buf, at, va + DEBUG_COPY - DEBUG_START)
    for at, va in LIB_POINTERS:
        struct.pack_into("<I", buf, at, va + LIB_COPY - LIB_START)
    for region in _scale_regions():
        if region["kind"] == "code":
            buf[region["raw"]:region["raw"] + region["size"]] = b"\xcc" * region["size"]
    for row in _directory_code_rows(requests) + _pool_rows(allocations):
        if row["kind"] == "code":
            buf[row["raw"]:row["raw"]+row["size"]] = b"\xcc" * row["size"]
    logo_site = next(a for a in allocations if a["owner"] == LOGO_REQUEST[0])
    buf[logo_site["raw"]:logo_site["raw"] + logo.LOGO_SIZE] = logo.RETAIL_LOGO
    struct.pack_into("<3I", buf, 0x104, 0x10000, PAGE, SCALE_IMAGE_SIZE)
    struct.pack_into("<I", buf, 0x11C, SCALE_COUNT)
    struct.pack_into("<II", buf, 0x170, *HEADER_LOGO)
    _seal_scaleout(buf, requests)
    result = bytes(buf)
    _require(status(result) == "applied", "scale-out postcondition failed")
    return result, dict(status="applied", experimental=True, runtime_witnessed=False,
        changed_bytes=sum(a != b for a, b in zip(payload, result)) + len(result) - len(payload),
        file_growth=len(result) - len(payload), allocations=allocations, reservations=reservations(result))


def _install_scaleout(payload, owner, content, kind, *, previous=None):
    _, _, requests = _validate(payload)
    allocations = [a for a in _scale_allocations(requests) if a["owner"] == owner and a["kind"] == kind]
    _require(allocations and owner not in (LOGO_REQUEST[0], DIRECTORY_OWNER), "owner has no installable allocation")
    _require(len(content) == sum(a["size"] for a in allocations), "content must fill its exact named allocation")
    old = b"".join(payload[a["raw"]:a["raw"] + a["size"]] for a in allocations)
    padding = b"\xcc" if kind == "code" else b"\0"
    _require(old in (padding * len(content), content) or (previous is not None and old == previous),
             "foreign or differently configured owner content")
    buf, at, edits = bytearray(payload), 0, []
    for a in allocations:
        buf[a["raw"]:a["raw"] + a["size"]] = content[at:at + a["size"]]
        at += a["size"]
        edits.append(dict(label=owner, va=hex(a["va"]), size=a["size"]))
    _seal_scaleout(buf, requests)
    # The same production length-prefixed section digest scheme is used above.
    result = bytes(buf)
    _require(status(result) == "applied", "owner install postcondition failed")
    return result, dict(status="already_applied" if old == content else "applied", edits=edits,
                        **({"upgraded_from_previous": True} if previous is not None and old == previous != content else {}))


def install_read_only(payload: bytes, owner: str, content: bytes, *, previous: bytes | None = None) -> tuple[bytes, dict]:
    """Install an exact immutable general RO request, including all its spans."""
    _require(previous is None or len(previous) == len(content), "an in-place upgrade keeps the owner's size")
    _require(is_scaleout(payload), "read-only requests require scale-out")
    return _install_scaleout(payload, owner, content, "read_only", previous=previous)


def uninstall_read_only(payload: bytes, owner: str) -> tuple[bytes, dict]:
    """b76-pf: the exact inverse of ``install_read_only``: the owner's read-only allocation back to zeros (reserved,
    not installed) and the scale-out seals recomputed, so an install followed by this returns the same bytes. Every
    other owner's bytes stay."""
    _require(is_scaleout(payload), "read-only requests require scale-out")
    _, _, requests = _validate(payload)
    allocations = [a for a in _scale_allocations(requests) if a["owner"] == owner and a["kind"] == "read_only"]
    _require(allocations and owner not in (LOGO_REQUEST[0], DIRECTORY_OWNER), "owner has no installable allocation")
    buf = bytearray(payload)
    edits = []
    for a in allocations:
        buf[a["raw"]:a["raw"] + a["size"]] = bytes(a["size"])
        edits.append(dict(label=owner, va=hex(a["va"]), size=a["size"]))
    _seal_scaleout(buf, requests)
    result = bytes(buf)
    _require(status(result) == "applied", "owner uninstall postcondition failed")
    return result, dict(status="uninstalled", edits=edits)


def _capacity(regions, allocations, *, scaleout):
    result = {}
    directory_code = sum(a["size"] for a in allocations
                         if a["owner"] in DIRECTORY_CODE_OWNERS and a["kind"] == "code")
    for kind in ("code", "data", "read_only"):
        matching = [r for r in regions if r["kind"] == kind and not r.get("music")]
        capacity = sum(r["size"] for r in matching)
        capacity += directory_code if kind == "code" else -directory_code if kind == "read_only" else 0
        used = sum(a["size"] for a in allocations if a["kind"] == kind and a["owner"] not in EXTRA_SECTION_OWNERS
                   and not (scaleout and a["va"] >= POOL_VA))
        free = capacity - used
        # Existing beta-61 tails remain owned, but are not offered to new owners.
        available = 0
        for r in matching:
            if scaleout and r["raw"] < EXT_FILE_SIZE:
                continue
            high = max([a["raw"] + a["size"] for a in allocations if r["raw"] <= a["raw"] < r["raw"] + r["size"]] or [r["raw"]])
            available += r["raw"] + r["size"] - high
        result[kind] = dict(pages=sum(r["size"] for r in matching) // PAGE, capacity_bytes=capacity, requested_bytes=used,
                            free_bytes=free, available_bytes=available)
        if directory_code and kind in ("code", "read_only"):
            result[kind]["shared_directory_code_bytes"] = directory_code
    if scaleout:
        # b778-xs1: the v4 pool takes code, data and read-only owners alike and grows a page at a time.
        pool = next((r for r in regions if r["kind"] == "pool"), None)
        rows = [a for a in allocations if a["va"] >= POOL_VA and a["owner"] != DIRECTORY_OWNER]
        end = max([a["va"] + a["size"] - POOL_VA for a in rows] or [POOL_DOC])
        size = pool["size"] if pool else 0
        result["pool"] = dict(pages=size // PAGE, capacity_bytes=max(0, size - POOL_DOC),
                              requested_bytes=sum(a["size"] for a in rows),
                              by_kind={k: sum(a["size"] for a in rows if a["kind"] == k) for k in ("code", "data", "read_only")},
                              free_bytes=(size - end) if pool else 0, directory_bytes=POOL_DOC if pool else 0,
                              max_pages=MAX_POOL_PAGES, available_bytes=MAX_POOL_PAGES * PAGE - end)
    return result


def _page_map(regions, allocations):
    pages = []
    indices = {"code": 0, "data": 0, "read_only": 0, "pool": 0}
    for region in regions:
        for offset in range(0, region["size"], PAGE):
            va, raw = region["va"] + offset, region["raw"] + offset
            indices[region["kind"]] += 1
            children = [dict(owner=a["owner"], start=max(va, a["va"]),
                end=min(va + PAGE, a["va"] + a["size"])) for a in allocations
                if a["va"] < va + PAGE and va < a["va"] + a["size"]]
            used = sum(c["end"] - c["start"] for c in children)
            pages.append(dict(kind=region["kind"], page=indices[region["kind"]], va=va, raw=raw,
                              flags=region["flags"], size=PAGE, free_bytes=PAGE - used, children=children))
    return pages


def _scaleout_layout(payload):
    _, special_status, requests = _validate(payload)
    regions, allocations = _scale_regions(requests), _scale_allocations(requests)
    if has_music(payload):
        from . import nfl2k5_music_storage as music
        regions.append(dict(kind="read_only", va=music.VA, raw=music.RAW,
                            size=music.CAPACITY, flags=0x3A, music=True))
        allocations.append(dict(owner=music.OWNER, kind="read_only", va=music.VA, raw=music.RAW,
                                size=music.CAPACITY, align=PAGE))
    elif has_home_section(payload):
        from . import nfl2k5_my_career_home as home
        size = home.installed_size(payload)
        regions.append(dict(kind="code", va=home.VA, raw=home.RAW, size=size, flags=home.FLAGS,
                            music=True, home=True))
        allocations.append(dict(owner=home.OWNER, kind="code", va=home.VA, raw=home.RAW, size=size,
                                align=PAGE))
    return dict(status="applied", version=scale_version(payload), special=special_status, file_size=len(payload),
                image_size=struct.unpack_from("<I", payload, 0x10C)[0], headers_size=PAGE, regions=regions, allocations=allocations,
                pages=_page_map(regions, allocations), capacity=_capacity(regions, allocations, scaleout=True))


def plan(requests=(), *, scaleout=True):
    """Pure capacity preflight. No input XBE, disc reads or writes are needed.

    The default exposes the beta-62 budget. Each allocation row is a contiguous
    span. Repeated owner/kind rows carry owner_offset into its logical content;
    callers MUST assemble for each VA instead of assuming adjacent virtual pages.
    Unused legacy tails and all alignment gaps remain reserved, never recycled.
    """
    normalized = _requests(requests)
    use_scaleout = scaleout or _needs_scaleout(normalized)
    allocations = _scale_allocations(normalized) if use_scaleout else _legacy_allocations(normalized)
    regions = _scale_regions(normalized) if use_scaleout else _regions(normalized)
    if use_scaleout:
        _scale_directory(normalized, dict(code_sha256="f" * 64, read_only_sha256="e" * 64))
    else:
        _directory(normalized, b"")
    pool = _pool_size(normalized) if use_scaleout else 0
    return dict(version=(4 if pool else 3) if use_scaleout else 2 if _extended(normalized) else 1,
                requests=normalized, file_size=SCALE3_FILE_SIZE + pool if use_scaleout else EXT_FILE_SIZE + _plan_extent(normalized) if _extended(normalized) else FILE_SIZE + _compact_extra(normalized),
                image_size=(POOL_VA + pool if pool else SCALE_IMAGE_SIZE + 0x10000) - 0x10000 if use_scaleout else None,
                regions=regions, allocations=allocations, pages=_page_map(regions, allocations),
                capacity=_capacity(regions, allocations, scaleout=use_scaleout),
                experimental=True, runtime_witnessed=False)
