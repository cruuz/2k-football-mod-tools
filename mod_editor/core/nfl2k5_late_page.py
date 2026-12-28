"""One late owner's code page and the calls that lead into it, for small executable changes of beta 81.

A change is a page of code from the scale-out allocator plus a few pinned sites in the game's program. ``LatePage`` does
what every such owner needs in the same way: recognise it (retail, applied or foreign), install it, take it off again and
name its bytes for the address table. The page's code is built from its own address, so the whole page is compared.

Code that keeps words of its own while the game runs names a second owner, ``state`` = (owner, bytes): a data row, which the
allocator keeps off every page with code (tests/mod_editor/test_b81_no_code_page_writes.py says why). ``code_for`` finds its
address in ``state_va``.
"""
from __future__ import annotations

import hashlib
import struct

from . import nfl2k5_xbe_space as space
from .nfl2k5_bump_strength import _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, AttributeError)


STATE_ELSEWHERE = 0x1510000            # stands in for the state's address while nothing is allocated


class LatePageError(ValueError):
    """The change cannot be installed on this executable."""


def _require(ok, message):
    if not ok:
        raise LatePageError(message)


def branch(at: int, target: int, opcode: str = "e8") -> bytes:
    return bytes.fromhex(opcode) + struct.pack("<i", target - at - len(bytes.fromhex(opcode)) - 4)


class LatePage:
    """``code_for(va)`` returns (code, labels); ``sites(labels)`` returns (name, address, retail bytes, new bytes)."""

    state_va = None

    def __init__(self, owner, size, code_for, sites, guards=(), label="this change", state=None):
        self.owner, self.size, self.code_for, self.sites, self.label = owner, size, code_for, sites, label
        self.guards = tuple(guards)
        self.request, self.state = (owner, "code", size, 16), state
        self.requests = (self.request, (state[0], "data", state[1], 16)) if state else (self.request,)

    def page(self, va):
        code, labels = self.code_for(va)
        _require(len(code) <= self.size, f"the code of {self.label} is {len(code)} bytes, its page has {self.size}")
        return code.ljust(self.size, b"\xcc"), labels

    def allocation(self, payload):
        wanted = {owner: (kind, size) for owner, kind, size, _align in self.requests}
        rows = [r for r in space.layout(payload)["allocations"] if r["owner"] in wanted]
        if not rows:
            return None
        _require(len(rows) == len(wanted) and {r["owner"]: (r["kind"], r["size"]) for r in rows} == wanted,
                 f"the disc carries {self.label} of another build; start from your original disc")
        found = {r["owner"]: r["va"] for r in rows}
        self.state_va = found[self.state[0]] if self.state else None
        return found[self.owner]

    def recognize(self, payload):
        """(state, page address or None), or an error for anything else."""
        _require(space.status(payload) != "foreign", "foreign XBE geometry, owner seal or section digest")
        image = XbeImage(payload)
        self.state_va = STATE_ELSEWHERE if self.state else None
        found = self.allocation(payload) if space.status(payload) == "applied" else None
        _require(found is None or not self.state or image.read(self.state_va, self.state[1]) == bytes(self.state[1]),
                 f"foreign state of {self.label}")
        page, labels = self.page(found if found is not None else 0x1500000)
        sites = self.sites(labels)
        for name, va, size, digest in self.guards:
            blob = bytearray(image.read(va, size))
            for _n, at, retail, _new in sites:
                if va <= at < va + size:
                    blob[at - va:at - va + len(retail)] = retail
            _require(hashlib.sha256(blob).hexdigest() == digest, f"the {name} at {va:#x} is not the game's own")
        now = [image.read(at, len(retail)) for _n, at, retail, _new in sites]
        if now == [retail for _n, _a, retail, _new in sites]:
            _require(found is None or image.read(found, self.size) == b"\xcc" * self.size, "a filled page without its calls")
            return "retail", found
        _require(found is not None and now == [new for *_x, new in sites] and image.read(found, self.size) == page,
                 f"foreign bytes at the sites of {self.label}")
        return "applied", found

    def status(self, payload):
        try:
            return self.recognize(payload)[0]
        except _ERRORS:
            return "foreign"

    def can_install(self, payload):
        try:
            return space.status(payload) == "applied" and space.is_scaleout(payload) and self.status(payload) != "foreign"
        except _ERRORS:
            return False

    def verify(self, payload, *, enabled=True):
        state, found = self.recognize(payload)
        _require(state == ("applied" if enabled else "retail"), f"{self.label}: {state}")
        return dict(owner=self.owner, state=state, code_va=hex(found) if enabled else None)

    def site_spans(self):
        self.state_va = self.state_va or (STATE_ELSEWHERE if self.state else None)
        return [(name, at, len(retail)) for name, at, retail, _new in self.sites(self.page(0x1500000)[1])]

    def _write(self, payload, edits):
        image, buf, headers = XbeImage(payload), bytearray(payload), set()
        for at, data in edits:
            offset = image.offset(at, len(data))
            buf[offset:offset + len(data)] = data
            headers.add(image.section(at, len(data)).header)
        for section in _sections(bytes(buf)):
            if section.header_offset in headers:
                buf[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(buf), section)
        return bytes(buf)

    def apply(self, payload):
        """The page first, then the sites. Idempotent."""
        state, found = self.recognize(payload)
        receipt = dict(owner=self.owner, runtime_witnessed=False)
        if state == "applied":
            return payload, dict(receipt, state=state, already_applied=True, changed_bytes=0, code_va=hex(found))
        _require(self.can_install(payload), f"{self.label} needs the scale-out allocator")
        before = payload
        if found is None:
            payload, _ = space.extend_scaleout(payload, self.requests)
            found = self.allocation(payload)
        page, labels = self.page(found)
        payload, _ = space.install_code(payload, self.owner, page)
        payload = self._write(payload, [(at, new) for _n, at, _r, new in self.sites(labels)])
        _require(self.recognize(payload) == ("applied", found) and space.status(payload) == "applied",
                 f"{self.label} did not read back")
        return payload, dict(receipt, state="applied", already_applied=False, code_va=hex(found),
                             changed_bytes=space.count_differing_bytes(before, payload))

    def revert(self, payload):
        """The sites back first, then the page emptied (the allocation stays, as for every late owner)."""
        state, found = self.recognize(payload)
        if state == "retail":
            return payload, dict(owner=self.owner, state=state, changed_bytes=0)
        result = self._write(payload, [(at, retail) for _n, at, retail, _new in self.sites(self.page(found)[1])])
        result, _ = space.install_code(result, self.owner, b"\xcc" * self.size, previous=self.page(found)[0])
        _require(self.status(result) == "retail", f"{self.label} did not come off")
        return result, dict(owner=self.owner, state="retail", changed_bytes=space.count_differing_bytes(payload, result))


__all__ = ["LatePage", "LatePageError", "branch"]
