"""Bounded optimal token selection for the existing lossless VC-LZ format.

An independent chain can miss a retail slot by a few hundred bytes. The usual
greedy encoder chooses the longest current match. This fallback minimizes the
complete token bit cost (9 per literal, 17 per match), including flag bits. It
keeps the existing distance/length format and the native backward-copy rule:
every match is at most its distance. No decoded byte or sibling changes.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
import struct
import os
import hashlib
import platform
import stat
import subprocess
import sys
import time

# The interactive import check stops a pure-Python search after this many
# seconds and reports the fit as pending. A wall clock is not a measurement:
# the same art finishes on a faster or idle CPU. Build and Refit equipment
# run inside uncapped_optimal_fit(), so they always finish the search and the
# outcome depends only on the bytes (beta 72.1).
OPTIMAL_SECONDS = 5.0
_TIME_LIMIT: ContextVar = ContextVar("equipment_optimal_time_limit", default=OPTIMAL_SECONDS)
_HEARTBEAT: ContextVar = ContextVar("equipment_optimal_heartbeat", default=None)
_CONTEXT_LIMIT = object()


@contextmanager
def uncapped_optimal_fit(heartbeat=None):
    """Finish every lossless search in this context; never stop on a wall clock.

    ``heartbeat`` (optional, called with no arguments) runs about every two
    seconds while a long search runs, so Build can show progress. Cancelling
    a Build stops its whole process group, which ends the search.
    """
    limit = _TIME_LIMIT.set(None)
    beat = _HEARTBEAT.set(heartbeat)
    try:
        yield
    finally:
        _HEARTBEAT.reset(beat)
        _TIME_LIMIT.reset(limit)


def optimal_fit_is_capped() -> bool:
    return _TIME_LIMIT.get() is not None


TOOLS = Path(__file__).resolve().parents[2] / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from nfl_txtr import TxtrError, _walk, decompress_vc_lz, longest_matches, pack_tokens
from nfl_vc_lz_fill import cheapest_costs


class EquipmentSearchTimeout(TxtrError):
    """The optional lossless search exhausted its per-item wall-clock budget."""


# Reviewed Linux x86-64 build of tools/nfl2k5_equipment_optimal.c. Other
# platforms keep the Python fallback until their helper is built and reviewed.
_NATIVE_SIZE = 16504
_NATIVE_SHA256 = "949aad6a251de3f039f83bff15d4aa033183c250dbeadd1029e7c79dee4817c4"


def _optimal_helper() -> Path | None:
    if not sys.platform.startswith("linux") or platform.machine().lower() not in {"x86_64", "amd64"}:
        return None
    path = TOOLS / "nfl2k5_equipment_optimal"
    try:
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_size != _NATIVE_SIZE or info.st_mode & 0o022
                or not info.st_mode & stat.S_IXUSR):
            return None
        if hashlib.sha256(path.read_bytes()).hexdigest() == _NATIVE_SHA256:
            return path
    except OSError:
        pass
    return None


class EquipmentSizeOverflow(TxtrError):
    """A measured size or proved lower bound; never a partial encoded stream."""

    def __init__(self, required: int, budget: int, *, exact: bool):
        self.required = required
        self.exact = exact
        super().__init__(f"VC-LZ stream is {required} bytes, exceeds {budget}-byte bound"
                         + (" (lower bound)" if not exact else ""))


def minimum_equipment_size(count: int, offset_bits: int = 10) -> int:
    """Optimistic format-only bound valid for every possible palette/index byte.

    Literals cost 9 bits for one byte; matches cost 17 for at most L bytes.
    Even granting matches at byte zero, each decoded byte costs at least 17/L.
    Changing palette values cannot change this bound; reducing dimensions can.
    """
    length = (1 << (16 - offset_bits)) + 2
    return 9 + (17 * count + 8 * length - 1) // (8 * length)


def _charged_comparisons(source, longest, distances, maximum_distance, maximum_length):
    """Candidates the nearest-first search visits per offset: all in the window, or those up to a full match."""
    import numpy as np
    count = len(source)
    charged = np.zeros(count, dtype=np.int64)
    if count < 4:
        return charged
    wide = np.frombuffer(source, dtype=np.uint8).astype(np.int64)
    bits = count.bit_length()
    keys = ((wide[:-2] << 16 | wide[1:-1] << 8 | wide[2:]) << bits) | np.arange(count - 2, dtype=np.int64)
    keys.sort()
    position = keys & ((1 << bits) - 1)
    rank = np.empty(count, dtype=np.int64)
    rank[position] = np.arange(count - 2)
    first = np.searchsorted(keys, keys - np.minimum(position, maximum_distance), side="left")
    charged[position] = np.arange(count - 2) - first
    full = np.flatnonzero((longest >= 3) & (longest == np.minimum(maximum_length, count - np.arange(count))))
    charged[full] = rank[full] - rank[full - distances[full]]
    return charged


def compress_equipment_optimal(source: bytes, *, stream_tag: int, offset_bits: int,
                               max_encoded_size: int,
                               max_candidate_comparisons: int = 50_000_000,
                               timeout=_CONTEXT_LIMIT) -> bytes:
    if timeout is _CONTEXT_LIMIT:
        timeout = _TIME_LIMIT.get()
    started = time.monotonic()
    deadline = None if timeout is None else started + timeout
    heartbeat = _HEARTBEAT.get()
    beat = [started]
    def check_time():
        now = time.monotonic()
        if heartbeat is not None and now - beat[0] >= 2.0:
            beat[0] = now
            heartbeat()
        if deadline is not None and now >= deadline:
            raise EquipmentSearchTimeout(
                f'Equipment optimal fit reached its {timeout:g}-second limit. '
                'Use Refit equipment to reduce colours or size, or revert this item.')
    check_time()
    if not 0 < len(source) <= 2 * 1024 * 1024 or not 10 <= offset_bits <= 13:
        raise TxtrError("Equipment optimal compression exceeds its size/geometry bounds")
    if not 0 <= stream_tag <= 0xFFFFFFFF or max_encoded_size < 10 or max_candidate_comparisons < 1:
        raise TxtrError("Equipment optimal compression has invalid bounds")
    # Optional reviewed native implementation of this exact parse. Never build
    # a compiler command at runtime. Other platforms and missing/broken helpers
    # retain the Python implementation and its same errors and safety gates.
    helper = _optimal_helper()
    if (os.environ.get("NFL2K5_DISABLE_NATIVE_LZ") != "1"
            and helper is not None and max_encoded_size <= 4 * 1024 * 1024):
        try:
            completed = subprocess.run(
                [str(helper), str(len(source)), str(stream_tag), str(offset_bits),
                 str(4 * 1024 * 1024), str(max_candidate_comparisons)],
                input=source, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                timeout=None if deadline is None else max(0.001, deadline - time.monotonic()),
                check=False,
                **({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}))
            result = completed.stdout
            if completed.returncode == 0 and 9 <= len(result) <= 4 * 1024 * 1024:
                decoded, info = decompress_vc_lz(result, len(source))
                if (decoded == source and info.consumed_bytes == len(result)
                        and result[:9] == struct.pack("<IIB", len(source), stream_tag, offset_bits)):
                    check_time()
                    if len(result) > max_encoded_size:
                        raise EquipmentSizeOverflow(len(result), max_encoded_size, exact=True)
                    return result
            raise EquipmentSearchTimeout('Equipment optimal fit reached its search limit or returned invalid bytes. '
                                         'Use Refit equipment to reduce colours or size, or revert this item.')
        except subprocess.TimeoutExpired as exc:
            raise EquipmentSearchTimeout(
                f'Equipment optimal fit reached its {timeout:g}-second limit. '
                'Use Refit equipment to reduce colours or size, or revert this item.') from exc
        except (EquipmentSizeOverflow, EquipmentSearchTimeout):
            raise
        except (OSError, subprocess.SubprocessError):
            pass
    check_time()
    count = len(source)
    maximum_distance = (1 << offset_bits) - 1
    maximum_length = (1 << (16 - offset_bits)) + 2
    import numpy as np
    # Whole-array search (nfl_txtr): longest earlier match of every offset, nearest among equals. The comparisons
    # charged are those of beta 69's nearest-first traversal from the last offset to the first.
    longest, distances = longest_matches(source, maximum_distance, maximum_length, heartbeat=check_time)
    check_time()
    comparisons = np.cumsum(_charged_comparisons(source, longest, distances, maximum_distance, maximum_length)[::-1])[::-1]
    choices, costs = cheapest_costs(longest, check_time)
    check_time()
    # Where the backward search would have stopped first: at the comparison bound, or at a 256-byte boundary whose
    # lower bound is too long already.
    stop = int(np.searchsorted(-comparisons, -max_candidate_comparisons, side="left")) - 1
    # A token crossing a boundary ends before position + max_length. Relax the preceding bytes to unlimited
    # maximum-length matches; allow ANY such crossing end. This is a lower bound, not a guess based on entropy or
    # on a previous palette's compressed size.
    for position in range((count - 1) // 256 * 256, 0, -256):
        if position <= stop:
            break
        lower_bits = (17 * position // maximum_length
                      + min(costs[position:min(count + 1, position + maximum_length)]))
        lower_bytes = 9 + (lower_bits + 7) // 8
        if lower_bytes > max_encoded_size:
            raise EquipmentSizeOverflow(lower_bytes, max_encoded_size, exact=False)
    if stop >= 0:
        raise TxtrError("Equipment compression search limit exceeded; simplify the image")
    required = 9 + (costs[0] + 7) // 8
    if required > max_encoded_size:
        raise EquipmentSizeOverflow(required, max_encoded_size, exact=True)
    visited = np.array(_walk(choices), dtype=np.int64)
    lengths = np.array(choices, dtype=np.int64)[visited]
    lengths[lengths == 1] = 0
    encoded = pack_tokens(count, stream_tag, offset_bits, np.frombuffer(source, dtype=np.uint8), visited, lengths,
                          distances[visited])
    result = bytes(encoded)
    decoded, info = decompress_vc_lz(result, count)
    check_time()
    if len(result) != required or decoded != source or info.consumed_bytes != len(result):
        raise TxtrError("Equipment optimal stream failed independent decode")
    return result
