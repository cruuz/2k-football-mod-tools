#!/usr/bin/env python3
"""Refit a decoded NFL 2K5 resource into its fixed compressed span WITHOUT touching the wrapper.

``nfl_txtr.rebuild_compressed_chunk_fixed_span`` recompresses and, when the new stream is shorter
than the stored body, zero-pads it and raises wrapper word +0x14 (the in-place decode scratch)
to cover the padding.  The retail loader reads the stored body at
``base + decoded_size + scratch - stored_size`` and decodes forward, so a scratch word far above
retail moves the body outside anything the retail game ever loaded; on 2026-09-03 the attract
demo hung on a resource load with scratch words raised from 0x10 to 0xB0 and 0x60 to 0x7B0.

This module keeps the wrapper byte-identical: after compressing, trailing match tokens are
expanded back into literals until the stream fills the stored body (padding <= the retail scratch
allowance), and the in-place constraint is re-checked against the retail scratch value.
"""
from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import nfl_txtr as t  # noqa: E402


@dataclass(frozen=True)
class FillInfo:
    stored_size: int
    compressed_bytes: int
    filled_bytes: int
    padding_bytes: int
    matches_expanded: int
    scratch_bytes: int
    exact_minimum_scratch: int
    wrapper_identical: bool


def parse_tokens(stream: bytes) -> tuple[int, int, int, list]:
    """-> (output_size, tag, offset_bits, tokens) with tokens ('L', byte) or ('M', distance, length)."""

    output_size, tag = struct.unpack_from("<II", stream, 0)
    offset_bits = stream[8]
    dmask = (1 << offset_bits) - 1
    lmask = (1 << (16 - offset_bits)) - 1
    src, flags, mask, dst, tokens = 10, stream[9], 1, 0, []
    while dst < output_size:
        if flags & mask:
            code = struct.unpack_from("<H", stream, src)[0]
            src += 2
            d, ln = code & dmask, ((code >> offset_bits) & lmask) + 3
            tokens.append(("M", d, ln))
            dst += ln
        else:
            tokens.append(("L", stream[src]))
            src += 1
            dst += 1
        mask = (mask << 1) & 0xFF
        if mask == 0 and dst < output_size:
            flags = stream[src]
            src += 1
            mask = 1
    return output_size, tag, offset_bits, tokens


def serialize(output_size: int, tag: int, offset_bits: int, tokens: list) -> bytes:
    out = bytearray(struct.pack("<II", output_size, tag) + bytes([offset_bits]))
    i = 0
    while i < len(tokens):
        group = tokens[i: i + 8]
        flags = 0
        body = bytearray()
        for k, tok in enumerate(group):
            if tok[0] == "M":
                flags |= 1 << k
                body += struct.pack("<H", tok[1] | ((tok[2] - 3) << offset_bits))
            else:
                body.append(tok[1])
        out.append(flags)
        out += body
        i += 8
    return bytes(out)


def expand_tokens(tokens: list, decoded: bytes) -> list:
    """Attach output offsets so a match can be expanded into its literal bytes."""

    pos = 0
    out = []
    for tok in tokens:
        if tok[0] == "M":
            out.append(("M", tok[1], tok[2], pos))
            pos += tok[2]
        else:
            out.append(("L", tok[1], pos))
            pos += 1
    return out


def fill_stream(stream: bytes, decoded: bytes, stored_size: int, *, slack: int) -> tuple[bytes, int]:
    """Expand the same earliest fitting matches, calculating token sizes once.

    Each literal costs one payload byte, each match two, and every eight
    tokens share a flag byte. Expanding a match of length L adds L-1 tokens
    and L-2 payload bytes. This reproduces the old trial-serialization choice
    exactly without repeatedly serializing the entire shoe span.
    """
    import numpy as np
    output_size, tag = struct.unpack_from("<II", stream, 0)
    offset_bits = stream[8]
    layout = t._token_layout(stream, output_size, offset_bits)
    if layout is None:
        raise t.TxtrError('compressed stream is not a complete VC-LZ stream')
    is_match, code, end, _after = layout
    length = np.where(is_match, (code >> offset_bits) + 3, 0)
    distance = np.where(is_match, code & ((1 << offset_bits) - 1), 0)
    start = end - np.maximum(length, 1)
    literal = np.frombuffer(decoded, dtype=np.uint8).copy()
    literal[start[~is_match]] = code[~is_match]
    token_count = len(length)
    payload_size = token_count + int(np.count_nonzero(is_match))
    current_size = 9 + (token_count + 7) // 8 + payload_size
    if current_size > stored_size:
        raise t.TxtrError('compressed stream already exceeds the stored body')
    kept = length.copy()                                    # what is left of every match; 0 is all literals
    where = np.flatnonzero(is_match)
    lengths = length[where].tolist()
    where = where.tolist()
    expanded = 0
    for token, size in zip(where, lengths):
        if current_size >= stored_size - slack:
            break
        trial_count = token_count + size - 1
        trial_payload = payload_size + size - 2
        trial_size = 9 + (trial_count + 7) // 8 + trial_payload
        if trial_size <= stored_size:
            kept[token] = 0
            token_count, payload_size, current_size = trial_count, trial_payload, trial_size
            expanded += 1
    # Whole matches expand in jumps of up to the maximum match length, so the pass
    # above can stop short of the window when every remaining match would overshoot
    # it: a very flat texture beside retail neighbours in one chunk left the stream
    # more than ``slack`` bytes short and the equipment writer refused the art as
    # "cannot fit with the retail loader scratch allowance", even though the refit
    # ladder only makes such art smaller (beta 74, found by the retail workflow
    # gate on shoes01 in package 3653). Splitting one match into a shorter match
    # plus its trailing literals moves the size a byte at a time, so the window is
    # always reachable while a match of four or more bytes remains.
    for token, size in zip(reversed(where), reversed(lengths)):
        if current_size >= stored_size - slack:
            break
        if size < 4 or not kept[token]:
            continue
        chosen = None
        for split in range(1, size - 2):
            trial_count = token_count + split
            trial_payload = payload_size + split
            trial_size = 9 + (trial_count + 7) // 8 + trial_payload
            if trial_size > stored_size:
                break
            chosen = (split, trial_count, trial_payload, trial_size)
            if trial_size >= stored_size - slack:
                break
        if chosen is None:
            continue
        split, token_count, payload_size, current_size = chosen
        kept[token] = size - split
        expanded += 1
    if not expanded:
        return t.pack_tokens(output_size, tag, offset_bits, literal, start, length, distance), 0
    # One row per output token: a match keeps its first ``kept`` bytes, everything behind them becomes literals.
    whole = np.maximum(length, 1)
    rows = (kept > 0) + whole - kept
    owner = np.repeat(np.arange(len(rows)), rows)
    inside = np.arange(len(owner)) - np.repeat(np.cumsum(rows) - rows, rows)
    head = (inside == 0) & (kept[owner] > 0)
    behind = start[owner] + inside + np.where(kept[owner] > 0, kept[owner] - 1, 0)
    return t.pack_tokens(output_size, tag, offset_bits, literal, np.where(head, start[owner], behind),
                         np.where(head, kept[owner], 0), np.where(head, distance[owner], 0)), expanded


def cheapest_costs(longest, heartbeat=None) -> tuple[list[int], list[int]]:
    """(bytes consumed, cost) at every offset by the cheapest parse, given the longest match of every offset.

    Backward dynamic programme in eighth-bytes: a literal (consumes 1) costs 9, a match 17. A literal wins a tie,
    then the shortest match does. ``heartbeat`` runs now and then during a long search.
    """
    n = len(longest)
    cost = [0] * (n + 1)
    choice = [1] * n
    after = 0
    for stop in range(n, 0, -65536):
        start = max(0, stop - 65536)
        i = stop
        for m in longest[start:stop][::-1].tolist():
            i -= 1
            after += 9
            if m > 3:
                following = cost[i + 3:i + m + 1]
                best = min(following)
                if best + 17 < after:
                    after = best + 17
                    choice[i] = 3 + following.index(best)
            elif m == 3 and cost[i + 3] + 17 < after:
                after = cost[i + 3] + 17
                choice[i] = 3
            cost[i] = after
        if heartbeat is not None:
            heartbeat()
    return choice, cost


def compress_optimal(decoded: bytes, *, stream_tag: int, offset_bits: int, chain_limit: int = 256) -> bytes:
    """Optimal-parse VC-LZ encoder: the same token format as the retail packer, fewer bytes.

    The game's packer (and ``nfl_txtr.compress_vc_lz``, which reproduces it to the byte) is
    greedy: at every position it takes the longest match it can see.  That is not the cheapest
    parse.  A flag bit costs 1/8 byte, a literal one byte, a match two bytes, so a short match
    followed by a long one often beats a long match followed by literals.  This encoder scores
    every parse with exact token costs and keeps the cheapest, which on the shipped scenes saves
    roughly one to three percent -- the headroom an edited model needs to fit back into its
    retail span, since the retail streams were packed to within a few bytes of it.

    Match candidates come from a hash chain over three-byte keys, most recent first, capped at
    ``chain_limit`` per position; a longer chain finds slightly better matches more slowly.
    Matches never overlap their source (the title's decoder copies backwards), exactly like the
    greedy encoder, and the result is verified by the ported retail decoder before use.
    """

    import numpy as np
    n = len(decoded)
    if n == 0:
        raise t.TxtrError("VC-LZ cannot encode an empty output buffer")
    longest, nearest = t.longest_matches(decoded, (1 << offset_bits) - 1, ((1 << (16 - offset_bits)) - 1) + 3, chain_limit)
    choice, _cost = cheapest_costs(longest)
    visited = np.array(t._walk(choice), dtype=np.int64)
    length = np.array(choice, dtype=np.int64)[visited]
    length[length == 1] = 0
    stream = t.pack_tokens(n, stream_tag, offset_bits, np.frombuffer(decoded, dtype=np.uint8), visited, length,
                           nearest[visited])
    back, info = t.decompress_vc_lz(stream, n)
    if back != decoded or info.consumed_bytes != len(stream):
        raise t.TxtrError("optimal VC-LZ encoder failed its round-trip check")
    return stream


def rebuild_fixed_span_filled(template_span: bytes, decoded: bytes, *, max_candidate_comparisons: int = 50_000_000,
                              encoder: str = "greedy") -> tuple[bytes, FillInfo]:
    """Like nfl_txtr.rebuild_compressed_chunk_fixed_span, but the wrapper (incl. +0x14) stays retail.

    ``encoder="greedy"`` reproduces the retail packer; ``"optimal"`` uses :func:`compress_optimal`,
    which packs tighter and is what lets an edited resource fit its retail span; ``"auto"`` tries
    greedy first and falls back to optimal only when greedy does not fit.
    """

    fields = t.HEADER.unpack_from(template_span)
    raw_kind, stored_size, system_bytes, video_bytes, magic, scratch, r0, r1 = fields
    if magic != t.COMPRESSED_SENTINEL:
        raise t.TxtrError("template is not a compressed span")
    if len(decoded) != system_bytes + video_bytes:
        raise t.TxtrError("decoded size does not match the wrapper")
    chunk = t.parse_chunks(template_span, allow_trailing=True)[0]
    _tdec, tinfo = t.decode_chunk(template_span, chunk)
    tstream = template_span[t.HEADER.size: t.HEADER.size + tinfo.consumed_bytes]
    _osz, tag = struct.unpack_from("<II", tstream, 0)
    offset_bits = tstream[8]
    if encoder not in ("greedy", "optimal", "auto"):
        raise t.TxtrError(f"unknown VC-LZ encoder {encoder!r}")
    compressed = None
    if encoder in ("greedy", "auto"):
        try:
            compressed, _ = t.compress_vc_lz(decoded, stream_tag=tag, offset_bits=offset_bits, max_encoded_size=stored_size,
                                             max_candidate_comparisons=max_candidate_comparisons, verify_roundtrip=True)
        except t.TxtrError:
            if encoder == "greedy":
                raise
    if compressed is None:
        compressed = compress_optimal(decoded, stream_tag=tag, offset_bits=offset_bits)
        if len(compressed) > stored_size:
            raise t.TxtrError(f"VC-LZ stream needs {len(compressed)} bytes, more than the {stored_size}-byte stored body "
                              "even with optimal parsing")
    filled, expanded = fill_stream(compressed, decoded, stored_size, slack=min(scratch, 16))
    padding = stored_size - len(filled)
    exact_min = t.minimum_vc_lz_overlap_scratch(filled, stored_size, len(decoded))
    if padding > scratch or exact_min > scratch:
        raise t.TxtrError(f"cannot keep the retail scratch word: padding {padding}, needs {exact_min}, retail {scratch}")
    rebuilt = template_span[: t.HEADER.size] + filled + bytes(padding)
    try:
        t.check_vc_lz_native(rebuilt[t.HEADER.size:], stored_size, scratch, decoded)
    except t.TxtrError:
        # Only an unsafe original candidate may select a different fill.
        # Leave a real readable byte, not just extra destination scratch.
        if scratch == 0:
            raise
        filled, expanded = fill_stream(compressed, decoded, stored_size - 1, slack=0)
        padding = stored_size - len(filled)
        exact_min = t.minimum_vc_lz_overlap_scratch(filled, stored_size, len(decoded))
        if padding > scratch or exact_min > scratch:
            raise t.TxtrError("native-safe fill cannot keep the retail scratch word")
        rebuilt = template_span[:t.HEADER.size] + filled + bytes(padding)
        t.check_vc_lz_native(rebuilt[t.HEADER.size:], stored_size, scratch, decoded)
    back, binfo = t.decode_chunk(rebuilt, chunk)
    if back != decoded or len(rebuilt) != len(template_span) or binfo.consumed_bytes != len(filled):
        raise t.TxtrError("filled span failed independent decode verification")
    info = FillInfo(stored_size=stored_size, compressed_bytes=len(compressed), filled_bytes=len(filled),
                    padding_bytes=padding, matches_expanded=expanded, scratch_bytes=scratch,
                    exact_minimum_scratch=exact_min, wrapper_identical=rebuilt[: t.HEADER.size] == template_span[: t.HEADER.size])
    return rebuilt, info


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("template_span")
    ap.add_argument("decoded")
    ap.add_argument("out_span")
    args = ap.parse_args()
    span, info = rebuild_fixed_span_filled(Path(args.template_span).read_bytes(), Path(args.decoded).read_bytes())
    Path(args.out_span).write_bytes(span)
    print(info, hashlib.sha256(span).hexdigest()[:16])
