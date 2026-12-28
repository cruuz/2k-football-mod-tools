#!/usr/bin/env python3
"""Inspect and decompress NFL 2K5 Xbox resource collections containing TXTR.

This is an evidence-driven parser for the outer 0x20-byte resource header and
the LZ stream consumed by default.xbe at virtual address 0x004DC00.  It does
not yet interpret the decompressed Xbox texture descriptors or untile pixels.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import re
import struct
import zlib
from dataclasses import asdict, dataclass
from pathlib import Path


COMPRESSED_SENTINEL = 0xFEEDBEEF
HEADER = struct.Struct("<4s7I")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
TXTR_MAGIC = b"TXTR"

XBOX_FORMAT_NAMES = {
    0x00: "L8",
    0x01: "AL8",
    0x02: "A1R5G5B5",
    0x03: "X1R5G5B5",
    0x04: "A4R4G4B4",
    0x05: "R5G6B5",
    0x06: "A8R8G8B8",
    0x07: "X8R8G8B8",
    0x0B: "P8",
    0x0C: "DXT1",
    0x0E: "DXT3",
    0x0F: "DXT5",
    # VC-specific explicit-size palettized atlas. This is not a retail Xbox
    # D3DFORMAT enum value; 635 uniform `names` textures establish its layout.
    0x7F: "VC_P8_LINEAR",
}


class TxtrError(ValueError):
    """Raised when bounded TXTR parsing or decompression fails."""


@dataclass(frozen=True)
class Chunk:
    index: int
    offset: int
    kind: str
    stored_size: int
    system_bytes: int
    video_bytes: int
    compression_magic: int
    overlap_scratch_bytes: int
    reserved0: int
    reserved1: int

    @property
    def body_offset(self) -> int:
        return self.offset + HEADER.size

    @property
    def end_offset(self) -> int:
        return self.body_offset + self.stored_size

    @property
    def output_size(self) -> int:
        return self.system_bytes + self.video_bytes

    @property
    def compressed(self) -> bool:
        return self.compression_magic == COMPRESSED_SENTINEL


@dataclass(frozen=True)
class DecodeInfo:
    declared_output_size: int
    stream_tag: int
    offset_bits: int
    length_bits: int
    consumed_bytes: int
    literal_count: int
    match_count: int


@dataclass(frozen=True)
class CompressInfo:
    """Auditable statistics for a deterministic VC-LZ encoding."""

    declared_output_size: int
    stream_tag: int
    offset_bits: int
    length_bits: int
    encoded_bytes: int
    token_count: int
    flag_bytes: int
    literal_count: int
    match_count: int
    maximum_distance_used: int
    maximum_length_used: int
    candidate_comparisons: int
    verified_roundtrip: bool


@dataclass(frozen=True)
class FixedSpanRebuildInfo:
    """Result metadata for a size-preserving compressed resource rebuild."""

    kind: str
    stored_size: int
    system_bytes: int
    video_bytes: int
    stream_tag: int
    offset_bits: int
    original_consumed_bytes: int
    original_unused_bytes: int
    recompressed_bytes: int
    zero_padding_bytes: int
    original_overlap_scratch_bytes: int
    exact_minimum_overlap_scratch_bytes: int
    required_overlap_scratch_bytes: int
    rebuilt_overlap_scratch_bytes: int
    overlap_scratch_changed: bool
    loader_in_place_end_guard: bool
    loader_in_place_alias_guard: bool
    template_decoded_matches_input: bool
    compressed_stream_matches_template: bool
    complete_span_matches_template: bool
    decoded_sha256: str
    rebuilt_span_sha256: str


@dataclass(frozen=True)
class TextureInfo:
    name: str
    name_offset: int
    descriptor_offset: int
    pixel_offset: int
    palette_offset: int
    packed_format: int
    packed_size: int
    descriptor_flags: int
    dimensions: int
    format_code: int
    format_name: str
    mip_levels: int
    width: int
    height: int
    depth: int


def parse_chunks(data: bytes, allow_trailing: bool = False) -> list[Chunk]:
    chunks: list[Chunk] = []
    offset = 0
    while offset < len(data):
        if len(data) - offset < HEADER.size:
            if allow_trailing and chunks:
                break
            raise TxtrError(
                f"trailing {len(data) - offset} bytes at 0x{offset:x}; "
                "a TXTR header requires 0x20 bytes"
            )
        fields = HEADER.unpack_from(data, offset)
        if any(byte < 0x20 or byte > 0x7E for byte in fields[0]):
            if allow_trailing and chunks:
                break
            raise TxtrError(
                f"chunk {len(chunks)} at 0x{offset:x}: invalid resource FourCC "
                f"{fields[0]!r}"
            )
        chunk = Chunk(
            index=len(chunks),
            offset=offset,
            kind=fields[0].decode("ascii"),
            stored_size=fields[1],
            system_bytes=fields[2],
            video_bytes=fields[3],
            compression_magic=fields[4],
            overlap_scratch_bytes=fields[5],
            reserved0=fields[6],
            reserved1=fields[7],
        )
        if chunk.stored_size == 0:
            if allow_trailing and chunks:
                break
            raise TxtrError(f"chunk {chunk.index} at 0x{offset:x}: zero stored size")
        if chunk.end_offset > len(data):
            if allow_trailing and chunks:
                break
            raise TxtrError(
                f"chunk {chunk.index} at 0x{offset:x}: end 0x{chunk.end_offset:x} "
                f"exceeds file size 0x{len(data):x}"
            )
        chunks.append(chunk)
        offset = chunk.end_offset
    return chunks


# -- VC-LZ on whole arrays (beta 81 build speed) -----------------------------------------------------------------
#
# A build packs and checks thousands of these streams. The functions below read and write all tokens of a stream at
# once with numpy; every choice (longest match, nearest tie, no overlap) is the one the byte loops made, so the
# bytes are the same. Anything they do not recognize goes to the original loops, which report the exact fault.

_FLAG_STEP = tuple(9 + bin(value).count("1") for value in range(256))


def _token_layout(stream, output_size: int, offset_bits: int):
    """Arrays of the tokens that fill ``output_size`` bytes, or None when the stream is not plainly well formed.

    (is_match, code, end, after): the flag, the literal byte or match word, the output offset behind the token, and
    the stream offset behind it. Match distances are not judged here.
    """
    import numpy as np
    total = len(stream)
    if output_size <= 0 or total < 10:
        return None
    step, at, starts = _FLAG_STEP, 9, []
    append = starts.append
    while at < total:
        append(at)
        at += step[stream[at]]
    raw = np.frombuffer(bytes(stream) + bytes(24), dtype=np.uint8)
    groups = np.array(starts, dtype=np.int64)
    is_match = np.unpackbits(raw[groups], bitorder="little").reshape(-1, 8)
    sizes = is_match.astype(np.int64) + 1
    after = (np.cumsum(sizes, axis=1) + (groups + 1)[:, None]).ravel()
    is_match = is_match.ravel().astype(bool)
    first = after - sizes.ravel()
    code = raw[first].astype(np.int64)
    code[is_match] |= raw[first[is_match] + 1].astype(np.int64) << 8
    end = np.cumsum(np.where(is_match, (code >> offset_bits) + 3, 1))
    last = int(np.searchsorted(end, output_size))
    if last >= len(end) or int(end[last]) != output_size or int(after[last]) > total:
        return None
    last += 1
    return is_match[:last], code[:last], end[:last], after[:last]


def _match_columns(layout, offset_bits: int):
    """(token numbers, destination, distance, length) of the matches, or None when a distance is not usable."""
    import numpy as np
    is_match, code, end, _after = layout
    where = np.flatnonzero(is_match)
    words = code[where]
    distance = words & ((1 << offset_bits) - 1)
    length = (words >> offset_bits) + 3
    start = end[where] - length
    if len(where) and (int(distance.min()) == 0 or bool((distance > start).any())):
        return None
    return where, start, distance, length


def _expand_layout(layout, columns, output_size: int) -> bytearray:
    """The output of a token layout. A slice copy equals the title's high-to-low copy: neither reads a new byte."""
    import numpy as np
    is_match, code, end, _after = layout
    literal = ~is_match
    base = np.zeros(output_size, dtype=np.uint8)
    base[end[literal] - 1] = code[literal]
    out = bytearray(base.tobytes())
    _where, start, distance, length = columns
    source = start - distance
    for at, stop, begin, finish in zip(start.tolist(), (start + length).tolist(), source.tolist(),
                                       (source + length).tolist()):
        out[at:stop] = out[begin:finish]
    return out


def longest_matches(source: bytes, maximum_distance: int, maximum_length: int, chain_limit: int | None = None,
                    heartbeat=None):
    """(length, distance) arrays: the longest earlier match of every position, the nearest one among equals.

    A match never reaches past its own start (distance >= length), has at least three bytes and lies within
    ``maximum_distance``. ``chain_limit`` admits only that many nearest earlier positions with the same three bytes.
    Positions are grouped by their first 3, 4, 5 ... bytes; the last fit found for a position is its longest.
    ``heartbeat`` runs before every one of these rounds (a caller's time limit).
    """
    import numpy as np
    count = len(source)
    best_length = np.zeros(count, dtype=np.int64)
    best_distance = np.zeros(count, dtype=np.int64)
    if count < 4:
        return best_length, best_distance
    raw = np.frombuffer(source, dtype=np.uint8)
    bits = max(1, count.bit_length())
    low = (1 << bits) - 1
    wide = raw.astype(np.int64)
    keys = ((wide[:-2] << 16 | wide[1:-1] << 8 | wide[2:]) << bits) | np.arange(count - 2, dtype=np.int64)
    rank = None
    length = 3
    while True:
        if heartbeat is not None:
            heartbeat()
        keys.sort()
        position = keys & low
        group = keys >> bits
        fresh = np.ones(len(keys), dtype=bool)
        np.not_equal(group[1:], group[:-1], out=fresh[1:])
        if chain_limit is not None and rank is None:
            rank = np.zeros(count, dtype=np.int64)
            rank[position] = np.arange(len(position))
        # A gap wider than the window parts a group: nothing behind it is reachable from the front.
        fresh[1:] |= position[1:] - position[:-1] > maximum_distance
        chained = np.flatnonzero(~fresh)
        if not len(chained):
            break
        number = np.cumsum(fresh, dtype=np.int64)
        at = position[chained]
        earlier = position[chained - 1]
        near = at - earlier < length
        if near.any():
            # Too close to be free of overlap: the nearest position of the group that is far enough.
            index = np.flatnonzero(near)
            packed = (number << bits) | position
            own = number[chained[index]]
            found = np.searchsorted(packed, (own << bits) | np.maximum(at[index] - length, 0), side="right") - 1
            good = (found >= 0) & (at[index] >= length)
            good &= number[np.maximum(found, 0)] == own
            earlier[index] = np.where(good, position[np.maximum(found, 0)], -1 - maximum_distance)
        distance = at - earlier
        valid = distance <= maximum_distance
        if chain_limit is not None:
            valid &= rank[at] - rank[np.maximum(earlier, 0)] <= chain_limit
        best_length[at[valid]] = length
        best_distance[at[valid]] = distance[valid]
        if length >= maximum_length:
            break
        keep = ~fresh
        keep[:-1] |= ~fresh[1:]         # a source stays while a later position of its group can still use it
        keep &= position + length < count
        position = position[keep]
        if len(position) < 2:
            break
        keys = ((number[keep] << 8 | raw[position + length]) << bits) | position
        length += 1
    return best_length, best_distance


def _greedy_search(source: bytes, maximum_distance: int, maximum_length: int):
    """(offsets, lengths, distances) of a greedy parse, the same choices as ``longest_matches``.

    One search from behind per question. This is the faster way when the window is small and matches may be long.
    A match found from behind is the nearest one; every longer match lies at the same place or further back, and a
    search that ends at the offset itself never overlaps it.
    """
    count, at, search = len(source), 0, source.rfind
    offsets, lengths, distances = [], [], []
    while at < count:
        offsets.append(at)
        oldest = max(at - maximum_distance, 0)
        full = min(maximum_length, count - at)
        found = search(source[at:at + 3], oldest, at) if full >= 3 else -1
        if found < 0:
            lengths.append(0)
            distances.append(0)
            at += 1
            continue
        length = 3
        if full > 3:
            further = search(source[at:at + full], oldest, min(found + full, at))
            if further >= 0:
                length, found = full, further
            while length < full - 1:
                longer = length
                while longer < full - 1 and found + longer < at and source[found + longer] == source[at + longer]:
                    longer += 1
                if longer > length:
                    length = longer
                    continue
                longer += 1
                further = search(source[at:at + longer], oldest, min(found + longer, at))
                if further < 0:
                    break
                length, found = longer, further
        lengths.append(length)
        distances.append(at - found)
        at += length
    return offsets, lengths, distances


def pack_tokens(output_size: int, tag: int, offset_bits: int, literal, start, length, distance) -> bytes:
    """The VC-LZ stream of a token list: ``length`` 0 is a literal, taken from ``literal[start]``."""
    import numpy as np
    prefix = struct.pack("<IIB", output_size, tag, offset_bits)
    count = len(start)
    if not count:
        return prefix
    is_match = length > 0
    sizes = is_match.astype(np.int64) + 1
    first = 9 + np.arange(count) // 8 + 1 + np.cumsum(sizes) - sizes
    out = np.zeros(int(first[-1] + sizes[-1]), dtype=np.uint8)
    out[:9] = np.frombuffer(prefix, dtype=np.uint8)
    out[first[::8] - 1] = np.packbits(is_match, bitorder="little")
    plain = ~is_match
    out[first[plain]] = literal[start[plain]]
    words = distance[is_match] | ((length[is_match] - 3) << offset_bits)
    at = first[is_match]
    out[at] = words & 255
    out[at + 1] = words >> 8
    return out.tobytes()


def _walk(steps) -> list[int]:
    """The offsets a parse visits: 0, then each time ``steps[offset]`` further."""
    count, at, visited = len(steps), 0, []
    append = visited.append
    while at < count:
        append(at)
        at += steps[at]
    return visited


def _greedy_comparisons(source, visited, length, distance, maximum_distance, maximum_length):
    """What the nearest-first search charges per visited offset: every candidate up to the first full match."""
    import numpy as np
    count = len(source)
    charged = np.zeros(len(visited), dtype=np.int64)
    if count < 4:
        return charged
    wide = np.frombuffer(source, dtype=np.uint8).astype(np.int64)
    bits = count.bit_length()
    key = wide[:-2] << 16 | wide[1:-1] << 8 | wide[2:]
    keys = (key << bits) | np.arange(count - 2, dtype=np.int64)
    keys.sort()
    use = np.flatnonzero((visited + 2 < count) & (visited >= 3))
    at = visited[use]
    own = key[at] << bits
    oldest = np.where(length[use] == maximum_length, at - distance[use], np.maximum(at - maximum_distance, 0))
    charged[use] = np.maximum(np.searchsorted(keys, own | (at - 3), side="right")
                              - np.searchsorted(keys, own | oldest, side="left"), 0)
    return charged


def decompress_vc_lz(stream: bytes, expected_size: int | None = None) -> tuple[bytes, DecodeInfo]:
    """Port the x86 decoder at default.xbe:0x004DC00.

    Token flags are consumed least-significant bit first.  A zero flag emits a
    literal; a one flag emits a two-byte (distance, length) match.  The game
    copies matches backwards, so this implementation deliberately preserves
    that behavior rather than silently substituting conventional LZSS overlap
    semantics.
    """

    if len(stream) < 10:
        raise TxtrError("compressed stream is shorter than its 10-byte prefix")
    output_size, stream_tag = struct.unpack_from("<II", stream, 0)
    if expected_size is not None and output_size != expected_size:
        raise TxtrError(
            f"stream declares 0x{output_size:x} output bytes, "
            f"header declares 0x{expected_size:x}"
        )
    offset_bits = stream[8]
    if not 1 <= offset_bits <= 15:
        raise TxtrError(f"invalid offset bit count {offset_bits}")
    length_bits = 16 - offset_bits
    distance_mask = (1 << offset_bits) - 1
    length_mask = (1 << length_bits) - 1

    layout = _token_layout(stream, output_size, offset_bits)
    columns = None if layout is None else _match_columns(layout, offset_bits)
    if columns is not None:
        matches = len(columns[0])
        return bytes(_expand_layout(layout, columns, output_size)), DecodeInfo(
            declared_output_size=output_size,
            stream_tag=stream_tag,
            offset_bits=offset_bits,
            length_bits=length_bits,
            consumed_bytes=int(layout[3][-1]),
            literal_count=len(layout[0]) - matches,
            match_count=matches,
        )

    out = bytearray(output_size)
    src = 9
    flags = stream[src]
    src += 1
    flag_mask = 1
    dst = 0
    literal_count = 0
    match_count = 0

    while dst < output_size:
        if flags & flag_mask:
            if src + 2 > len(stream):
                raise TxtrError(f"truncated match token at stream offset 0x{src:x}")
            code = struct.unpack_from("<H", stream, src)[0]
            src += 2
            distance = code & distance_mask
            length = ((code >> offset_bits) & length_mask) + 3
            if distance == 0 or distance > dst:
                raise TxtrError(
                    f"invalid match distance {distance} at output offset 0x{dst:x}"
                )
            if dst + length > output_size:
                raise TxtrError(
                    f"match length {length} at output offset 0x{dst:x} "
                    "exceeds declared output size"
                )
            for index in range(length - 1, -1, -1):
                out[dst + index] = out[dst - distance + index]
            dst += length
            match_count += 1
        else:
            if src >= len(stream):
                raise TxtrError(f"truncated literal at stream offset 0x{src:x}")
            out[dst] = stream[src]
            src += 1
            dst += 1
            literal_count += 1

        flag_mask = (flag_mask << 1) & 0xFF
        if flag_mask == 0 and dst < output_size:
            if src >= len(stream):
                raise TxtrError(f"missing flag byte at stream offset 0x{src:x}")
            flags = stream[src]
            src += 1
            flag_mask = 1

    return bytes(out), DecodeInfo(
        declared_output_size=output_size,
        stream_tag=stream_tag,
        offset_bits=offset_bits,
        length_bits=length_bits,
        consumed_bytes=src,
        literal_count=literal_count,
        match_count=match_count,
    )


def minimum_vc_lz_overlap_scratch(
    stream: bytes,
    stored_size: int,
    expected_size: int | None = None,
) -> int:
    """Return the exact minimum ``wrapper[+0x14]`` for in-place decode.

    NFL 2K5 reads the complete fixed-size stored body at
    ``base + decoded_size + scratch - stored_size`` and decompresses forward
    into ``base``.  At each non-final token boundary, the output endpoint must
    remain below the next unread compressed byte.  This routine evaluates that
    constraint over the complete token stream rather than assuming that a
    separate-buffer round trip is sufficient.
    """

    if len(stream) < 10:
        raise TxtrError("compressed stream is shorter than its 10-byte prefix")
    output_size, _stream_tag = struct.unpack_from("<II", stream, 0)
    if expected_size is not None and output_size != expected_size:
        raise TxtrError(
            f"stream declares 0x{output_size:x} output bytes, "
            f"header declares 0x{expected_size:x}"
        )
    if stored_size < len(stream):
        raise TxtrError("stored body is shorter than the consumed VC-LZ stream")
    offset_bits = stream[8]
    if not 1 <= offset_bits <= 15:
        raise TxtrError(f"invalid offset bit count {offset_bits}")
    distance_mask = (1 << offset_bits) - 1
    length_mask = (1 << (16 - offset_bits)) - 1
    layout = _token_layout(stream, output_size, offset_bits)
    if layout is not None and _match_columns(layout, offset_bits) is not None:
        ahead = layout[2][:-1] - layout[3][:-1]
        return max(0, stored_size - output_size + int(ahead.max())) if len(ahead) else 0
    source = 10
    flags = stream[9]
    flag_mask = 1
    destination = 0
    maximum = 0

    while destination < output_size:
        token_start = destination
        if flags & flag_mask:
            if source + 2 > len(stream):
                raise TxtrError(f"truncated match token at stream offset 0x{source:x}")
            code = struct.unpack_from("<H", stream, source)[0]
            source += 2
            distance = code & distance_mask
            length = ((code >> offset_bits) & length_mask) + 3
            if distance == 0 or distance > token_start:
                raise TxtrError(
                    f"invalid match distance {distance} at output offset 0x{token_start:x}"
                )
        else:
            if source >= len(stream):
                raise TxtrError(f"truncated literal at stream offset 0x{source:x}")
            source += 1
            length = 1
        destination += length
        if destination > output_size:
            raise TxtrError("VC-LZ token exceeds declared output size")
        if destination < output_size:
            maximum = max(
                maximum,
                stored_size - output_size + destination - source,
            )

        flag_mask = (flag_mask << 1) & 0xFF
        if flag_mask == 0 and destination < output_size:
            if source >= len(stream):
                raise TxtrError(f"missing flag byte at stream offset 0x{source:x}")
            flags = stream[source]
            source += 1
            flag_mask = 1

    return maximum


def check_vc_lz_native(stream: bytes, stored_size: int, scratch: int, expected: bytes) -> dict:
    """Check the retail 0x4dc00 decoder's reads and writes in its actual allocation.

    This dependency-free execution model preserves instruction order, backwards
    match copies, and the flag fetch at 0x4dcb4 BEFORE the final output test at
    0x4dcc0. Unlike minimum_vc_lz_overlap_scratch, it also checks that last read.
    Offline tests compare this model with the recognized XBE under Unicorn.
    No executable bytes or retail assets are needed by the Studio.
    """
    size = len(expected)
    if len(stream) != stored_size or stored_size < 10 or scratch < 0:
        raise TxtrError("native decoder: invalid stored allocation")
    allocation = size + scratch
    start = allocation - stored_size
    if start < 0 or struct.unpack_from("<I", stream)[0] != size or not 1 <= stream[8] <= 15:
        raise TxtrError("native decoder: invalid prefix or allocation")
    layout = _token_layout(stream, size, stream[8])
    columns = None if layout is None else _match_columns(layout, stream[8])
    if columns is not None and not bool((columns[2] < columns[3]).any()):
        # No written byte passes the next unread one before the last token, so decoding in place equals decoding
        # apart; the flag byte behind a full last group is still fetched and has to lie inside the allocation.
        _where, at, distance, length = columns
        written, consumed = layout[2], layout[3]
        final = start + int(consumed[-1]) + (len(written) % 8 == 0)
        if final <= allocation and not bool((written[:-1] > start + consumed[:-1]).any()):
            if _expand_layout(layout, columns, size) != expected:
                raise TxtrError("native decoder: in-place output differs")
            reach = int((at - distance + length).max()) if len(at) else 0
            return dict(exact_native_model_output=True, max_read=max(final, reach),
                        max_write=size, allocation=allocation)
    memory = bytearray(b"\xcc") * allocation
    memory[start:] = stream
    source, destination = start + 10, 0
    flags, mask, bits = memory[start + 9], 1, memory[start + 8]
    distance_mask = (1 << bits) - 1
    max_read = start + 10

    def read(at):
        if at < 0 or at >= allocation:
            raise TxtrError("native decoder: read outside allocation")
        return memory[at]

    while destination < size:
        if flags & mask:
            # Native reads the high byte first, then the low byte.
            high = read(source + 1)
            code = read(source) | (high << 8)
            source += 2
            distance, length = code & distance_mask, (code >> bits) + 3
            if distance == 0 or distance > destination or destination + length > size:
                raise TxtrError("native decoder: invalid in-place match")
            max_read = max(max_read, destination - distance + length)
            if distance >= length:
                memory[destination:destination + length] = memory[destination - distance:destination - distance + length]
            else:
                for i in range(length - 1, -1, -1):
                    memory[destination + i] = read(destination - distance + i)
            destination += length
        else:
            memory[destination] = read(source)
            source += 1
            destination += 1
        max_read = max(max_read, source)
        mask = (mask << 1) & 255
        if mask == 0:
            flags = read(source)
            source += 1
            max_read = max(max_read, source)
            mask = 1
    if memory[:size] != expected:
        raise TxtrError("native decoder: in-place output differs")
    return dict(exact_native_model_output=True, max_read=max_read,
                max_write=destination, allocation=allocation)


def compress_vc_lz(
    source: bytes,
    *,
    stream_tag: int = 3,
    offset_bits: int = 12,
    max_encoded_size: int | None = None,
    max_candidate_comparisons: int = 50_000_000,
    verify_roundtrip: bool = True,
) -> tuple[bytes, CompressInfo]:
    """Deterministically encode bytes for :func:`decompress_vc_lz`.

    The sampled retail streams are reproduced by an exhaustive, nearest-first
    search over the preceding ``(1 << offset_bits) - 1`` bytes.  Ties retain
    the nearest candidate.  Matches are limited to their backward distance
    because the title's decoder copies each match from high index to low index;
    unlike a conventional forward LZSS copy, an overlapping match would read
    target bytes before they have been written.

    ``max_encoded_size`` bounds the complete stream including its nine-byte
    prefix.  ``max_candidate_comparisons`` bounds adversarial search time.
    Both limits fail closed rather than emitting a partial stream.
    """

    if not source:
        raise TxtrError("VC-LZ cannot encode an empty output buffer")
    if len(source) > 0xFFFFFFFF:
        raise TxtrError("VC-LZ output exceeds its u32 size field")
    if not 0 <= stream_tag <= 0xFFFFFFFF:
        raise TxtrError(f"VC-LZ stream tag {stream_tag} is outside u32")
    if not 1 <= offset_bits <= 15:
        raise TxtrError(f"invalid offset bit count {offset_bits}")
    if max_encoded_size is not None and max_encoded_size < 10:
        raise TxtrError("VC-LZ encoded-size bound is shorter than a usable stream")
    if max_candidate_comparisons <= 0:
        raise TxtrError("VC-LZ candidate-comparison bound must be positive")

    import numpy as np
    length_bits = 16 - offset_bits
    maximum_distance = (1 << offset_bits) - 1
    maximum_length = ((1 << length_bits) - 1) + 3
    if offset_bits <= 11:
        visited, length, distance = (np.array(values, dtype=np.int64) for values in _greedy_search(
            bytes(source), maximum_distance, maximum_length))
    else:
        longest, nearest = longest_matches(source, maximum_distance, maximum_length)
        visited = np.array(_walk(np.maximum(longest, 1).tolist()), dtype=np.int64)
        length, distance = longest[visited], nearest[visited]
    encoded = pack_tokens(len(source), stream_tag, offset_bits, np.frombuffer(source, dtype=np.uint8),
                          visited, length, distance)
    # The two bounds stop at the token, or at the group of eight, where the search itself would have stopped.
    compared = np.cumsum(_greedy_comparisons(source, visited, length, distance, maximum_distance, maximum_length))
    candidate_comparisons = int(compared[-1])
    over = (int(np.searchsorted(compared, max_candidate_comparisons, side="right"))
            if candidate_comparisons > max_candidate_comparisons else None)
    if max_encoded_size is not None and len(encoded) > max_encoded_size:
        written = 9 + np.cumsum((length > 0).astype(np.int64) + 1) + np.arange(len(visited)) // 8 + 1
        full = int(np.flatnonzero(written[np.minimum(np.arange(7, len(visited) + 7, 8), len(visited) - 1)]
                                  > max_encoded_size)[0])
        if over is None or over // 8 > full:
            raise TxtrError(
                f"VC-LZ stream needs more than the {max_encoded_size}-byte bound"
            )
    if over is not None:
        raise TxtrError("VC-LZ candidate-comparison bound exceeded")
    match_count = int(np.count_nonzero(length))
    literal_count = len(visited) - match_count
    flag_bytes = (len(visited) + 7) // 8
    maximum_distance_used = int(distance.max())
    maximum_length_used = int(length.max())

    verified = False
    if verify_roundtrip:
        decoded, decode_info = decompress_vc_lz(encoded, len(source))
        if decoded != source:
            raise TxtrError("VC-LZ encoder failed its internal round-trip check")
        if decode_info.consumed_bytes != len(encoded):
            raise TxtrError("VC-LZ decoder did not consume the complete encoded stream")
        verified = True

    info = CompressInfo(
        declared_output_size=len(source),
        stream_tag=stream_tag,
        offset_bits=offset_bits,
        length_bits=length_bits,
        encoded_bytes=len(encoded),
        token_count=literal_count + match_count,
        flag_bytes=flag_bytes,
        literal_count=literal_count,
        match_count=match_count,
        maximum_distance_used=maximum_distance_used,
        maximum_length_used=maximum_length_used,
        candidate_comparisons=candidate_comparisons,
        verified_roundtrip=verified,
    )
    return encoded, info


def rebuild_compressed_chunk_fixed_span(
    template_span: bytes,
    decoded: bytes,
    *,
    max_candidate_comparisons: int = 50_000_000,
) -> tuple[bytes, FixedSpanRebuildInfo]:
    """Recompress ``decoded`` into an existing compressed resource span.

    The stored-body size and complete resource span are preserved.  The newly
    consumed stream is followed by zero bytes to fill the fixed body.  The
    title decodes that fixed body forward in-place, so wrapper word ``+0x14``
    is raised, when necessary, to the next 16-byte boundary at or above the
    unused tail size.  This keeps the meaningful compressed stream ending at
    or beyond the decoded destination while leaving resource traversal and all
    descriptor bytes unchanged.

    The function independently decodes the template and rebuilt span and
    returns only after the rebuilt bytes reproduce ``decoded`` exactly.
    """

    if len(template_span) < HEADER.size + 10:
        raise TxtrError("compressed template span is too short")
    fields = HEADER.unpack_from(template_span)
    raw_kind, stored_size, system_bytes, video_bytes, compression_magic, \
        overlap_scratch_bytes, reserved0, reserved1 = fields
    if len(template_span) != HEADER.size + stored_size:
        raise TxtrError("compressed template span size disagrees with wrapper")
    if compression_magic != COMPRESSED_SENTINEL:
        raise TxtrError("fixed-span rebuild requires a compressed template")
    if reserved0 != 0 or reserved1 != 0:
        raise TxtrError("compressed template reserved wrapper words are nonzero")
    if len(decoded) != system_bytes + video_bytes:
        raise TxtrError(
            f"decoded input has {len(decoded)} bytes; wrapper requires "
            f"{system_bytes + video_bytes}"
        )
    try:
        kind = raw_kind.decode("ascii")
    except UnicodeDecodeError as exc:
        raise TxtrError("compressed template FourCC is not ASCII") from exc
    if any(character < " " or character > "~" for character in kind):
        raise TxtrError("compressed template FourCC is not printable")

    chunk = Chunk(
        index=0,
        offset=0,
        kind=kind,
        stored_size=stored_size,
        system_bytes=system_bytes,
        video_bytes=video_bytes,
        compression_magic=compression_magic,
        overlap_scratch_bytes=overlap_scratch_bytes,
        reserved0=reserved0,
        reserved1=reserved1,
    )
    template_decoded, template_decode_info = decode_chunk(template_span, chunk)
    if template_decode_info is None:
        raise TxtrError("compressed template unexpectedly decoded as raw")
    template_stream = template_span[
        HEADER.size:HEADER.size + template_decode_info.consumed_bytes
    ]
    if len(template_stream) < 9:
        raise TxtrError("compressed template stream prefix is truncated")
    template_output_size, stream_tag = struct.unpack_from("<II", template_stream, 0)
    offset_bits = template_stream[8]
    if template_output_size != len(decoded):
        raise TxtrError("compressed template stream/output size mismatch")

    recompressed, _ = compress_vc_lz(
        decoded,
        stream_tag=stream_tag,
        offset_bits=offset_bits,
        max_encoded_size=stored_size,
        max_candidate_comparisons=max_candidate_comparisons,
        verify_roundtrip=True,
    )
    padding_size = stored_size - len(recompressed)
    exact_minimum_overlap_scratch_bytes = minimum_vc_lz_overlap_scratch(
        recompressed, stored_size, len(decoded)
    )
    required_overlap_scratch_bytes = (
        max(padding_size, exact_minimum_overlap_scratch_bytes, stored_size - len(decoded)) + 15
    ) & ~15
    rebuilt_overlap_scratch_bytes = max(
        overlap_scratch_bytes, required_overlap_scratch_bytes
    )
    rebuilt_header = HEADER.pack(
        raw_kind, stored_size, system_bytes, video_bytes, compression_magic,
        rebuilt_overlap_scratch_bytes, reserved0, reserved1,
    )
    rebuilt = rebuilt_header + recompressed + bytes(padding_size)
    check_vc_lz_native(rebuilt[HEADER.size:], stored_size, rebuilt_overlap_scratch_bytes, decoded)
    if len(rebuilt) != len(template_span):
        raise TxtrError("fixed-span rebuild changed the complete span size")
    rebuilt_decoded, rebuilt_decode_info = decode_chunk(rebuilt, chunk)
    if rebuilt_decode_info is None or rebuilt_decoded != decoded:
        raise TxtrError("fixed-span rebuilt chunk failed independent decode verification")
    if rebuilt_decode_info.consumed_bytes != len(recompressed):
        raise TxtrError("fixed-span rebuilt stream consumption mismatch")
    if rebuilt[HEADER.size + len(recompressed):] != bytes(padding_size):
        raise TxtrError("fixed-span rebuilt tail is not zero padded")

    info = FixedSpanRebuildInfo(
        kind=kind,
        stored_size=stored_size,
        system_bytes=system_bytes,
        video_bytes=video_bytes,
        stream_tag=stream_tag,
        offset_bits=offset_bits,
        original_consumed_bytes=template_decode_info.consumed_bytes,
        original_unused_bytes=stored_size - template_decode_info.consumed_bytes,
        recompressed_bytes=len(recompressed),
        zero_padding_bytes=padding_size,
        original_overlap_scratch_bytes=overlap_scratch_bytes,
        exact_minimum_overlap_scratch_bytes=
            exact_minimum_overlap_scratch_bytes,
        required_overlap_scratch_bytes=required_overlap_scratch_bytes,
        rebuilt_overlap_scratch_bytes=rebuilt_overlap_scratch_bytes,
        overlap_scratch_changed=(
            rebuilt_overlap_scratch_bytes != overlap_scratch_bytes
        ),
        loader_in_place_end_guard=(
            rebuilt_overlap_scratch_bytes >= padding_size
        ),
        loader_in_place_alias_guard=(
            rebuilt_overlap_scratch_bytes >=
            exact_minimum_overlap_scratch_bytes
        ),
        template_decoded_matches_input=template_decoded == decoded,
        compressed_stream_matches_template=recompressed == template_stream,
        complete_span_matches_template=rebuilt == template_span,
        decoded_sha256=hashlib.sha256(decoded).hexdigest(),
        rebuilt_span_sha256=hashlib.sha256(rebuilt).hexdigest(),
    )
    return rebuilt, info


def decode_chunk(data: bytes, chunk: Chunk) -> tuple[bytes, DecodeInfo | None]:
    body = data[chunk.body_offset : chunk.end_offset]
    if not chunk.compressed:
        # Raw resource types such as LAYT and CRED reuse the 0x20-byte span
        # header but give words 0x08/0x0c type-specific meanings.  Return the
        # bounded body verbatim; do not pretend those words are an output size.
        return body, None
    return decompress_vc_lz(body, chunk.output_size)


def parse_texture(output: bytes, chunk: Chunk) -> TextureInfo:
    if chunk.kind != "TXTR":
        raise TxtrError(f"chunk {chunk.index} is {chunk.kind}, not TXTR")
    if len(output) < chunk.system_bytes or chunk.system_bytes < 0x20:
        raise TxtrError(f"TXTR chunk {chunk.index} has a truncated system buffer")
    if output[0x0C:0x10] != TXTR_MAGIC:
        raise TxtrError(
            f"TXTR chunk {chunk.index}: decoded object lacks TXTR at offset 0x0c"
        )

    name_offset = struct.unpack_from("<I", output, 0x10)[0] + 0x0F
    descriptor_offset = struct.unpack_from("<I", output, 0x14)[0] + 0x13
    if not 0x18 <= name_offset < descriptor_offset:
        raise TxtrError(
            f"TXTR chunk {chunk.index}: invalid name/descriptor offsets "
            f"0x{name_offset:x}/0x{descriptor_offset:x}"
        )
    if descriptor_offset + 0x18 > chunk.system_bytes:
        raise TxtrError(
            f"TXTR chunk {chunk.index}: descriptor at 0x{descriptor_offset:x} "
            f"exceeds 0x{chunk.system_bytes:x}-byte system buffer"
        )

    name_end = None
    for offset in range(name_offset, descriptor_offset - 1, 2):
        if output[offset : offset + 2] == b"\0\0":
            name_end = offset
            break
    if name_end is None:
        raise TxtrError(f"TXTR chunk {chunk.index}: unterminated UTF-16LE name")
    try:
        name = output[name_offset:name_end].decode("utf-16le")
    except UnicodeDecodeError as exc:
        raise TxtrError(f"TXTR chunk {chunk.index}: invalid UTF-16LE name") from exc

    pixel_offset, palette_offset, packed_format, packed_size, flags = struct.unpack_from(
        "<5I", output, descriptor_offset + 4
    )
    dimensions = (packed_format >> 4) & 0xF
    format_code = (packed_format >> 8) & 0xFF
    mip_levels = (packed_format >> 16) & 0xF
    if packed_size == 0:
        width = 1 << ((packed_format >> 20) & 0xF)
        height = 1 << ((packed_format >> 24) & 0xF)
    else:
        # VC's descriptor stores explicit texel dimensions as two u16 values,
        # not the retail D3D PixelContainer Size bitfield.  Loader helpers at
        # 0x0034E60 read these halfwords directly when descriptor +0x14 marks
        # an explicit-size resource.
        #
        # The linear P8 format puts them the other way round, and reading them
        # in the swizzled order transposed every one of those textures.  It is
        # what made the Team Kit's Nameplate Atlas export as confetti: `names`
        # carries 0x04000020 and is a 1024x32 character strip -- rendering it
        # 32x1024 shreds the letterforms.  The only other texture in this
        # format, `ticker_src`, carries the identical word and is a scrolling
        # news ticker, which is wide and short for the same reason.  Decoded
        # the right way round the first atlas reads "` - A B C D E F G H ...".
        if format_code == 0x7F:
            width = (packed_size >> 16) & 0xFFFF
            height = packed_size & 0xFFFF
        else:
            width = packed_size & 0xFFFF
            height = (packed_size >> 16) & 0xFFFF
    depth = 1 << ((packed_format >> 28) & 0xF)
    return TextureInfo(
        name=name,
        name_offset=name_offset,
        descriptor_offset=descriptor_offset,
        pixel_offset=pixel_offset,
        palette_offset=palette_offset,
        packed_format=packed_format,
        packed_size=packed_size,
        descriptor_flags=flags,
        dimensions=dimensions,
        format_code=format_code,
        format_name=XBOX_FORMAT_NAMES.get(format_code, f"UNKNOWN_0x{format_code:02X}"),
        mip_levels=mip_levels,
        width=width,
        height=height,
        depth=depth,
    )


@functools.lru_cache(maxsize=48)
def _swizzle_index(width: int, height: int):
    """Swizzled pixel number of every linear pixel, or None when the layout leaves the ``width * height`` pixels or
    numpy is not installed: the callers then go pixel by pixel."""
    try:
        import numpy as np
    except ImportError:
        return None
    mask_x = 0
    mask_y = 0
    interleaved_bit = 1
    dimension_bit = 1
    while dimension_bit < width or dimension_bit < height:
        if dimension_bit < width:
            mask_x |= interleaved_bit
            interleaved_bit <<= 1
        if dimension_bit < height:
            mask_y |= interleaved_bit
            interleaved_bit <<= 1
        dimension_bit <<= 1
    if width * height >= 1 << 28 or (mask_x | mask_y) >= width * height:
        return None

    def ramp(count, mask):
        values, value = [], 0
        for _ in range(count):
            values.append(value)
            value = (value - mask) & mask
        return np.array(values, dtype=np.int32)

    return (ramp(height, mask_y)[:, None] | ramp(width, mask_x)[None, :]).ravel()


def unswizzle_2d(source: bytes, width: int, height: int, bytes_per_pixel: int) -> bytes:
    if width <= 0 or height <= 0 or bytes_per_pixel <= 0:
        raise TxtrError("unswizzle dimensions and bytes-per-pixel must be positive")
    required = width * height * bytes_per_pixel
    if len(source) < required:
        raise TxtrError(
            f"swizzled buffer has 0x{len(source):x} bytes; needs 0x{required:x}"
        )

    order = _swizzle_index(width, height)
    if order is not None:
        import numpy as np
        pixels = np.frombuffer(source, dtype=np.uint8, count=required)
        if bytes_per_pixel == 1:
            return pixels[order].tobytes()
        return pixels.reshape(-1, bytes_per_pixel)[order].tobytes()

    mask_x = 0
    mask_y = 0
    interleaved_bit = 1
    dimension_bit = 1
    while dimension_bit < width or dimension_bit < height:
        if dimension_bit < width:
            mask_x |= interleaved_bit
            interleaved_bit <<= 1
        if dimension_bit < height:
            mask_y |= interleaved_bit
            interleaved_bit <<= 1
        dimension_bit <<= 1

    result = bytearray(required)
    swizzled_y = 0
    for y in range(height):
        swizzled_x = 0
        for x in range(width):
            source_pixel = (swizzled_x | swizzled_y) * bytes_per_pixel
            target_pixel = (y * width + x) * bytes_per_pixel
            result[target_pixel : target_pixel + bytes_per_pixel] = source[
                source_pixel : source_pixel + bytes_per_pixel
            ]
            swizzled_x = (swizzled_x - mask_x) & mask_x
        swizzled_y = (swizzled_y - mask_y) & mask_y
    return bytes(result)


def swizzle_2d(source: bytes, width: int, height: int, bytes_per_pixel: int) -> bytes:
    """Inverse of :func:`unswizzle_2d` for the proved NV2A Morton layout."""

    if width <= 0 or height <= 0 or bytes_per_pixel <= 0:
        raise TxtrError("swizzle dimensions and bytes-per-pixel must be positive")
    required = width * height * bytes_per_pixel
    if len(source) != required:
        raise TxtrError(
            f"linear buffer has 0x{len(source):x} bytes; requires exactly 0x{required:x}"
        )

    order = _swizzle_index(width, height)
    if order is not None:
        import numpy as np
        pixels = np.frombuffer(source, dtype=np.uint8).reshape(-1, bytes_per_pixel)
        swizzled = np.empty_like(pixels)
        swizzled[order] = pixels
        return swizzled.tobytes()

    mask_x = 0
    mask_y = 0
    interleaved_bit = 1
    dimension_bit = 1
    while dimension_bit < width or dimension_bit < height:
        if dimension_bit < width:
            mask_x |= interleaved_bit
            interleaved_bit <<= 1
        if dimension_bit < height:
            mask_y |= interleaved_bit
            interleaved_bit <<= 1
        dimension_bit <<= 1

    result = bytearray(required)
    swizzled_y = 0
    for y in range(height):
        swizzled_x = 0
        for x in range(width):
            target_pixel = (swizzled_x | swizzled_y) * bytes_per_pixel
            source_pixel = (y * width + x) * bytes_per_pixel
            result[target_pixel:target_pixel + bytes_per_pixel] = source[
                source_pixel:source_pixel + bytes_per_pixel
            ]
            swizzled_x = (swizzled_x - mask_x) & mask_x
        swizzled_y = (swizzled_y - mask_y) & mask_y
    return bytes(result)


def texture_to_rgba(output: bytes, chunk: Chunk, texture: TextureInfo) -> bytes:
    if texture.dimensions != 2 or texture.depth != 1:
        raise TxtrError(
            f"PORTME: TXTR chunk {chunk.index} {texture.name!r} uses "
            f"{texture.dimensions} dimensions/depth {texture.depth}"
        )
    if texture.format_code not in (0x02, 0x06, 0x0B, 0x0C, 0x7F):
        raise TxtrError(
            f"PORTME: TXTR chunk {chunk.index} {texture.name!r} uses Xbox "
            f"format {texture.format_name}; the verified converter currently supports "
            "A1R5G5B5/A8R8G8B8/P8/DXT1/VC_P8_LINEAR"
        )

    video = output[chunk.system_bytes : chunk.system_bytes + chunk.video_bytes]
    if texture.format_code == 0x0C:
        block_width = (texture.width + 3) // 4
        block_height = (texture.height + 3) // 4
        encoded_size = block_width * block_height * 8
        encoded_end = texture.pixel_offset + encoded_size
        if encoded_end > len(video):
            raise TxtrError(
                f"TXTR chunk {chunk.index}: DXT1 range exceeds video buffer"
            )
        return decode_dxt1(
            video[texture.pixel_offset:encoded_end], texture.width, texture.height
        )

    if texture.format_code in (0x02, 0x06):
        bytes_per_pixel = 2 if texture.format_code == 0x02 else 4
        byte_count = texture.width * texture.height * bytes_per_pixel
        pixel_end = texture.pixel_offset + byte_count
        if pixel_end > len(video):
            raise TxtrError(
                f"TXTR chunk {chunk.index}: {texture.format_name} range exceeds video buffer"
            )
        pixels = video[texture.pixel_offset:pixel_end]
        if texture.packed_size == 0:
            pixels = unswizzle_2d(
                pixels, texture.width, texture.height, bytes_per_pixel
            )
        import numpy as np
        if texture.format_code == 0x02:
            value = np.frombuffer(pixels, dtype="<u2", count=texture.width * texture.height)
            rgba = np.empty((len(value), 4), dtype=np.uint8)
            for channel, shift in enumerate((10, 5, 0)):
                five = (value >> shift) & 0x1F
                rgba[:, channel] = (five << 3) | (five >> 2)
            rgba[:, 3] = np.where(value & 0x8000, 255, 0)
        else:
            rgba = np.frombuffer(pixels, dtype=np.uint8, count=byte_count).reshape(-1, 4)[:, [2, 1, 0, 3]]
        return rgba.tobytes()

    if texture.format_code == 0x7F:
        if texture.packed_size == 0 or texture.palette_offset == 0:
            raise TxtrError(
                f"PORTME: TXTR chunk {chunk.index} {texture.name!r} has an "
                "unverified VC_P8_LINEAR descriptor"
            )

    pixel_count = texture.width * texture.height
    pixel_end = texture.pixel_offset + pixel_count
    palette_end = texture.palette_offset + 256 * 4
    if pixel_end > len(video) or palette_end > len(video):
        raise TxtrError(
            f"TXTR chunk {chunk.index}: pixel/palette range exceeds video buffer"
        )
    indices = video[texture.pixel_offset:pixel_end]
    if texture.format_code == 0x0B:
        indices = unswizzle_2d(indices, texture.width, texture.height, 1)
    palette = video[texture.palette_offset:palette_end]
    import numpy as np
    colours = np.frombuffer(palette, dtype=np.uint8).reshape(256, 4)[:, [2, 1, 0, 3]].copy().view(np.uint32).ravel()
    return colours[np.frombuffer(indices, dtype=np.uint8)].tobytes().ljust(pixel_count * 4, b"\0")


def rgb565(value: int) -> tuple[int, int, int, int]:
    red5 = (value >> 11) & 0x1F
    green6 = (value >> 5) & 0x3F
    blue5 = value & 0x1F
    return (
        (red5 << 3) | (red5 >> 2),
        (green6 << 2) | (green6 >> 4),
        (blue5 << 3) | (blue5 >> 2),
        255,
    )


def decode_dxt1(source: bytes, width: int, height: int) -> bytes:
    block_width = (width + 3) // 4
    block_height = (height + 3) // 4
    required = block_width * block_height * 8
    if len(source) < required:
        raise TxtrError(
            f"DXT1 buffer has 0x{len(source):x} bytes; needs 0x{required:x}"
        )
    import numpy as np
    blocks = np.frombuffer(source, dtype=np.dtype([("ends", "<u2", (2,)), ("selectors", "<u4")]),
                           count=block_width * block_height)
    ends = blocks["ends"].astype(np.int64)
    colours = np.zeros((len(blocks), 4, 4), dtype=np.int64)
    red5, green6, blue5 = (ends >> 11) & 0x1F, (ends >> 5) & 0x3F, ends & 0x1F
    colours[:, :2, 0] = (red5 << 3) | (red5 >> 2)
    colours[:, :2, 1] = (green6 << 2) | (green6 >> 4)
    colours[:, :2, 2] = (blue5 << 3) | (blue5 >> 2)
    colours[:, :3, 3] = 255
    first, second = colours[:, 0, :3], colours[:, 1, :3]
    four = (ends[:, 0] > ends[:, 1])[:, None]
    colours[:, 2, :3] = np.where(four, (2 * first + second) // 3, (first + second) // 2)
    colours[:, 3, :3] = np.where(four, (first + 2 * second) // 3, 0)
    colours[:, 3, 3] = np.where(four[:, 0], 255, 0)
    choice = (blocks["selectors"][:, None] >> (2 * np.arange(16, dtype=np.uint32))) & 3
    texels = colours.astype(np.uint8)[np.arange(len(blocks))[:, None], choice]
    rgba = texels.reshape(block_height, block_width, 4, 4, 4).transpose(0, 2, 1, 3, 4)
    return rgba.reshape(block_height * 4, block_width * 4, 4)[:height, :width].tobytes()


def png_chunk(kind: bytes, payload: bytes) -> bytes:
    return (
        struct.pack(">I", len(payload))
        + kind
        + payload
        + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)
    )


def encode_rgba_png(width: int, height: int, rgba: bytes) -> bytes:
    """Return a deterministic non-interlaced RGBA8 PNG payload."""

    if len(rgba) != width * height * 4:
        raise TxtrError("RGBA buffer size does not match PNG dimensions")
    scanlines = b"".join(
        b"\0" + rgba[row * width * 4 : (row + 1) * width * 4]
        for row in range(height)
    )
    return (
        PNG_SIGNATURE
        + png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + png_chunk(b"IDAT", zlib.compress(scanlines, level=9))
        + png_chunk(b"IEND", b"")
    )


def write_png(path: Path, width: int, height: int, rgba: bytes) -> None:
    payload = encode_rgba_png(width, height, rgba)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def safe_texture_name(name: str, fallback: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    return safe or fallback


def chunk_record(data: bytes, chunk: Chunk, decode: bool) -> dict[str, object]:
    record: dict[str, object] = asdict(chunk)
    record["compressed"] = chunk.compressed
    record["end_offset"] = chunk.end_offset
    record["output_size"] = chunk.output_size
    if decode:
        output, info = decode_chunk(data, chunk)
        record["decoded_sha256"] = hashlib.sha256(output).hexdigest()
        record["system_head_hex"] = output[:32].hex()
        record["video_head_hex"] = output[chunk.system_bytes : chunk.system_bytes + 32].hex()
        if info is not None:
            record["decode"] = asdict(info)
            record["unused_stored_bytes"] = chunk.stored_size - info.consumed_bytes
        if chunk.kind == "TXTR":
            record["texture"] = asdict(parse_texture(output, chunk))
    return record


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Inspect/decompress NFL 2K5 Xbox resource chunks, including TXTR."
    )
    parser.add_argument("input", type=Path)
    parser.add_argument("--decode", action="store_true", help="validate and summarize every LZ stream")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    parser.add_argument("--extract-chunk", type=int, metavar="INDEX")
    parser.add_argument("--png-chunk", type=int, metavar="INDEX")
    parser.add_argument(
        "--png-dir",
        type=Path,
        help="convert every supported TXTR in this resource entry; print PORTME for others",
    )
    parser.add_argument("--output", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    data = args.input.read_bytes()
    chunks = parse_chunks(data)

    if args.extract_chunk is not None and args.png_chunk is not None:
        raise SystemExit("--extract-chunk and --png-chunk are mutually exclusive")
    if args.extract_chunk is not None:
        if args.output is None:
            raise SystemExit("--extract-chunk requires --output")
        if not 0 <= args.extract_chunk < len(chunks):
            raise SystemExit(f"chunk index must be between 0 and {len(chunks) - 1}")
        output, _ = decode_chunk(data, chunks[args.extract_chunk])
        args.output.write_bytes(output)
        print(f"wrote {len(output)} decoded bytes to {args.output}")
        return 0


    if args.png_chunk is not None:
        if args.output is None:
            raise SystemExit("--png-chunk requires --output")
        if not 0 <= args.png_chunk < len(chunks):
            raise SystemExit(f"chunk index must be between 0 and {len(chunks) - 1}")
        chunk = chunks[args.png_chunk]
        output, _ = decode_chunk(data, chunk)
        texture = parse_texture(output, chunk)
        rgba = texture_to_rgba(output, chunk, texture)
        write_png(args.output, texture.width, texture.height, rgba)
        print(
            f"wrote {texture.width}x{texture.height} {texture.format_name} "
            f"texture {texture.name!r} to {args.output}"
        )
        return 0


    if args.png_dir is not None:
        converted = 0
        blocked = 0
        for chunk in chunks:
            if chunk.kind != "TXTR":
                continue
            output, _ = decode_chunk(data, chunk)
            texture = parse_texture(output, chunk)
            try:
                rgba = texture_to_rgba(output, chunk, texture)
            except TxtrError as exc:
                blocked += 1
                print(str(exc))
                continue
            filename = safe_texture_name(texture.name, f"txtr_{chunk.index:04}") + ".png"
            target = args.png_dir / filename
            write_png(target, texture.width, texture.height, rgba)
            print(f"converted TXTR chunk {chunk.index} {texture.name!r} -> {target}")
            converted += 1
        print(f"converted {converted} texture(s); PORTME blockers {blocked}")
        return 0

    records = [chunk_record(data, chunk, args.decode) for chunk in chunks]
    if args.json:
        print(json.dumps({"input": str(args.input), "size": len(data), "chunks": records}, indent=2))
        return 0

    texture_count = sum(chunk.kind == "TXTR" for chunk in chunks)
    print(
        f"{args.input}: {len(chunks)} resource chunk(s), {texture_count} TXTR, "
        f"0x{len(data):x} bytes"
    )
    for record in records:
        line = (
            f"[{record['index']:4}] {record['kind']} off=0x{record['offset']:08x} "
            f"stored=0x{record['stored_size']:x} sys=0x{record['system_bytes']:x} "
            f"video=0x{record['video_bytes']:x} scratch=0x{record['overlap_scratch_bytes']:x}"
        )
        if args.decode:
            decode_info = record.get("decode")
            if isinstance(decode_info, dict):
                line += (
                    f" bits={decode_info['offset_bits']}/{decode_info['length_bits']} "
                    f"used=0x{decode_info['consumed_bytes']:x} "
                    f"tail=0x{record['unused_stored_bytes']:x}"
                )
        print(line)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, TxtrError) as exc:
        raise SystemExit(f"error: {exc}") from exc
