"""b780 mc1: boot save-list guard (EMU1 crash_boot: a save whose name does not match its folder id faults the title
list builder 0x16AC40, at the type compare 0x30C40 or the name length 0x30A60).

Static: the four in-place sites (the 0x16A600 prologue redirect + its 15-byte routine at 0x160771, and the 0x16AD0D
name-length call redirect + its 12-byte routine at 0x160354), idempotent apply, a non-retail padding refused, no
allocation. Native (Unicorn, pinned USA retail executable): the type matcher 0x16A600 returns the same index for every
one of the 14 real type strings with and without the guard, and a NULL type string faults at 0x30C40 on retail and
returns 0 with the guard; the name-length guard at 0x160354 returns the real length for a real name and 0 for a NULL
name (where retail's 0x30A60 faults). Composes with MyCareer and Career Home in either order.
"""
import os
from pathlib import Path
import struct
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from mod_editor.core import nfl2k5_save_list_type_guard as guard  # noqa: E402
from mod_editor.core import build_choices, nfl2k5_rdata_sites as rdata  # noqa: E402
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC, XBE  # noqa: E402

TYPE_TABLE = 0xAA3398
MATCH, MATCH_BODY, COMPARE = 0x16A600, 0x16A610, 0x30C40
NAME_CALL, NAME_FN = 0x16AD0D, 0x30A60


class StaticTests(unittest.TestCase):
    def test_sites_and_routines(self):
        import capstone
        (_, site, before, after), (_, cave_va, cave_old, cave), \
            (_, name_site, name_before, name_after), (_, cave2_va, cave2_old, cave2) = guard.BETA80_SITES
        self.assertEqual((site, before, cave_va, cave_old), (MATCH, bytes.fromhex("5633f6eb0b"), 0x160771, b"\x90" * 15))
        self.assertEqual(site + 5 + struct.unpack_from('<i', after, 1)[0], cave_va)
        self.assertEqual((name_site, cave2_va, cave2_old), (NAME_CALL, 0x160354, b"\x90" * 12))
        self.assertEqual(name_before, bytes.fromhex("e84e5decff"))
        self.assertEqual(name_site + 5 + struct.unpack_from('<i', name_before, 1)[0], NAME_FN)
        self.assertEqual(name_site + 5 + struct.unpack_from('<i', name_after, 1)[0], cave2_va)
        md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
        code = [(i.address, i.mnemonic, i.op_str) for i in md.disasm(cave, cave_va)]
        self.assertEqual(code, [(0x160771, 'test', 'edi, edi'), (0x160773, 'je', '0x16077d'),
                                (0x160775, 'push', 'esi'), (0x160776, 'xor', 'esi, esi'),
                                (0x160778, 'jmp', '0x16a610'), (0x16077d, 'xor', 'eax, eax'), (0x16077f, 'ret', '')])
        code2 = [(i.address, i.mnemonic, i.op_str) for i in md.disasm(cave2, cave2_va)]
        self.assertEqual(code2, [(0x160354, 'test', 'ecx, ecx'), (0x160356, 'je', '0x16035d'),
                                 (0x160358, 'jmp', '0x30a60'), (0x16035d, 'xor', 'eax, eax'), (0x16035f, 'ret', '')])

    def test_in_place_on_in_every_preset_and_at_64_mb(self):
        from mod_editor.core import mod_build, nfl2k5_memory_budget as mb, nfl2k5_xbe_space as space
        self.assertNotIn(guard.OWNER, space.LATE_OWNERS)
        self.assertFalse(hasattr(guard, "REQUESTS"))
        for name in ("softdrink_basic", "softdrink_advanced", "softdrink_experimental"):
            self.assertIs(mod_build.PRESETS[name]["save_list_type_guard"], True, name)
        self.assertIn("save_list_type_guard", mb.PROFILE_64_ON)
        self.assertIs(mb.profile_64_plan(None).get("save_list_type_guard"), True)

    @unittest.skipUnless(XBE.is_file(), 'pinned USA retail XBE required')
    def test_apply_status_and_replay(self):
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        retail = retail_bytes()
        self.assertEqual(guard.status(retail), 'retail')
        patched, _ = guard.apply(retail)
        self.assertEqual(guard.status(patched), 'applied')
        self.assertEqual(len(patched), len(retail))
        self.assertEqual(guard.apply(patched)[0], patched)
        moved = bytearray(retail)
        moved[rdata.offset_of(retail, guard.CAVE_VA + 2)] ^= 0xFF
        self.assertEqual(guard.status(bytes(moved)), 'foreign')
        with self.assertRaises(ValueError):
            guard.apply(bytes(moved))

    @unittest.skipUnless(XBE.is_file(), 'pinned USA retail XBE required')
    def test_composes_with_mycareer_either_order(self):
        from mod_editor.core import nfl2k5_my_career_mode as mode, nfl2k5_my_career_home as home
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        retail = retail_bytes()
        after = guard.apply(home.apply(mode.apply(retail)[0])[0])[0]
        before = home.apply(mode.apply(guard.apply(retail)[0])[0])[0]
        self.assertEqual(after, before)
        self.assertEqual((guard.status(after), mode.status(after), home.status(after)), ('applied',) * 3)


@unittest.skipUnless(HAVE_UC and XBE.is_file(), 'pinned USA XBE and Unicorn required')
class NativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        cls.retail = retail_bytes()
        cls.guarded = guard.apply(cls.retail)[0]

    @staticmethod
    def _connect_page_query(uc):
        import unicorn
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ESP
        address = 0x5000010
        uc.mem_write(guard.PROTECT_IMPORT, struct.pack("<I", address))
        uc.mem_write(address, b"\xc2\x04\x00")

        def query(machine, _address, _size, _data):
            pointer = struct.unpack("<I", machine.mem_read(machine.reg_read(UC_X86_REG_ESP) + 4, 4))[0]
            readable = any(lo <= pointer <= hi and access & unicorn.UC_PROT_READ
                           for lo, hi, access in machine.mem_regions())
            machine.reg_write(UC_X86_REG_EAX, 4 if readable else 0)
        uc.hook_add(unicorn.UC_HOOK_CODE, query, begin=address, end=address)

    @staticmethod
    def _write_live_save_page(uc):
        # Xbox returns this high pool address and PAGE_READWRITE for a valid
        # profile's name and type. Use synthetic names of the measured lengths.
        uc.mem_map(0x80932000, 0x1000)
        uc.mem_write(0x80932800, 'Alex\0USR\0Settings1\0STG\0'.encode('utf-16-le'))
        uc.mem_write(0x80932FFE, 'X'.encode('utf-16-le'))  # the next page is unmapped

    def _matcher(self, payload, edi):
        import unicorn as u
        from unicorn.x86_const import UC_X86_REG_ESP, UC_X86_REG_EAX, UC_X86_REG_EDI, UC_X86_REG_EIP
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        img = XbeImage(payload)
        uc = u.Uc(u.UC_ARCH_X86, u.UC_MODE_32)
        lo = min(s.start for s in img.sections)
        top = max(s.start + s.size for s in img.sections)
        uc.mem_map(lo & ~0xFFF, (top - lo + 0x1FFF) & ~0xFFF)
        for s in img.sections:
            uc.mem_write(s.start, img.read(s.start, min(s.size, s.raw_size)))
        uc.mem_map(0x1FF0000, 0x20000)
        uc.mem_map(0x5000000, 0x1000)
        uc.mem_write(0x5000000, b"\xc3")
        uc.reg_write(UC_X86_REG_ESP, 0x2000000 - 0x400)
        uc.mem_write(0x2000000 - 0x400, struct.pack('<I', 0x5000000))
        uc.reg_write(UC_X86_REG_EDI, edi)
        self._write_live_save_page(uc)
        self._connect_page_query(uc)
        uc.reg_write(UC_X86_REG_EAX, 0)
        try:
            uc.emu_start(MATCH, 0x5000000, count=200000)
            return uc.reg_read(UC_X86_REG_EAX)
        except u.UcError:
            return ('fault', hex(uc.reg_read(UC_X86_REG_EIP)))

    def _typeptr(self, payload, i):
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        return struct.unpack('<I', XbeImage(payload).read(TYPE_TABLE + 4 * i, 4))[0]

    def test_every_real_type_string_matches_identically(self):
        for i in range(14):
            self.assertEqual(self._matcher(self.retail, self._typeptr(self.retail, i)), i)
            self.assertEqual(self._matcher(self.guarded, self._typeptr(self.guarded, i)), i)

    def test_a_null_type_string_faults_on_retail_and_is_guarded(self):
        self.assertEqual(self._matcher(self.retail, 0), ('fault', hex(COMPARE)))
        self.assertEqual(self._matcher(self.guarded, 0), 0)

    def _name_guard(self, ecx):
        """The name-length routine the builder now calls at 0x16AD0D (0x160354 on the guarded exe)."""
        import unicorn as u
        from unicorn.x86_const import UC_X86_REG_ESP, UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EIP
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        img = XbeImage(self.guarded)
        uc = u.Uc(u.UC_ARCH_X86, u.UC_MODE_32)
        lo = min(s.start for s in img.sections)
        top = max(s.start + s.size for s in img.sections)
        uc.mem_map(lo & ~0xFFF, (top - lo + 0x1FFF) & ~0xFFF)
        for s in img.sections:
            uc.mem_write(s.start, img.read(s.start, min(s.size, s.raw_size)))
        uc.mem_map(0x1FF0000, 0x20000)
        uc.mem_map(0x5000000, 0x1000)
        uc.mem_write(0x5000000, b"\xc3")
        uc.mem_write(0x1FF8000, "Mycareer\x00".encode('utf-16-le'))
        uc.reg_write(UC_X86_REG_ESP, 0x2000000 - 0x400)
        uc.mem_write(0x2000000 - 0x400, struct.pack('<I', 0x5000000))
        uc.reg_write(UC_X86_REG_ECX, ecx)
        self._write_live_save_page(uc)
        self._connect_page_query(uc)
        uc.reg_write(UC_X86_REG_EAX, 0)
        try:
            uc.emu_start(guard.CAVE2_VA, 0x5000000, count=200000)
            return uc.reg_read(UC_X86_REG_EAX)
        except u.UcError:
            return ('fault', hex(uc.reg_read(UC_X86_REG_EIP)))

    def test_name_length_guard_returns_length_or_zero(self):
        # retail's 0x30A60 faults on a NULL name; the guarded builder calls 0x160354 instead
        import unicorn as u
        from unicorn.x86_const import UC_X86_REG_ESP, UC_X86_REG_ECX, UC_X86_REG_EIP
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        img = XbeImage(self.retail)
        uc = u.Uc(u.UC_ARCH_X86, u.UC_MODE_32)
        lo = min(s.start for s in img.sections)
        uc.mem_map(lo & ~0xFFF, (max(s.start + s.size for s in img.sections) - lo + 0x1FFF) & ~0xFFF)
        for s in img.sections:
            uc.mem_write(s.start, img.read(s.start, min(s.size, s.raw_size)))
        uc.mem_map(0x1FF0000, 0x20000)
        uc.mem_map(0x5000000, 0x1000)
        uc.mem_write(0x5000000, b"\xc3")
        uc.reg_write(UC_X86_REG_ESP, 0x2000000 - 0x400)
        uc.mem_write(0x2000000 - 0x400, struct.pack('<I', 0x5000000))
        uc.reg_write(UC_X86_REG_ECX, 0)
        try:
            uc.emu_start(NAME_FN, 0x5000000, count=200000)
            retail_null = 'no fault'
        except u.UcError:
            retail_null = ('fault', hex(uc.reg_read(UC_X86_REG_EIP)))
        self.assertEqual(retail_null, ('fault', hex(NAME_FN)))
        self.assertEqual(self._name_guard(0x1FF8000), 8)   # len("Mycareer")
        self.assertEqual(self._name_guard(0), 0)
        for unusable in (0xe9ef, 0x428c0000):
            self.assertEqual(self._name_guard(unusable), 0)
            self.assertEqual(self._matcher(self.guarded, unusable), 0)

    def test_beta_80_upgrades_to_the_same_verified_reader(self):
        legacy, _ = rdata.apply(self.retail, guard.BETA80_SITES, "beta 80")
        self.assertEqual(guard.status(legacy), "previous")
        self.assertEqual(guard.apply(legacy)[0], self.guarded)

    def test_readable_xbox_kernel_pool_names_and_types_match_retail(self):
        self.assertEqual(self._name_guard(0x80932800), 4)
        self.assertEqual(self._name_guard(0x80932812), 9)
        for address in (0x8093280A, 0x80932826):
            expected = self._matcher(self.retail, address)
            self.assertIsInstance(expected, int)
            self.assertGreater(expected, 0)
            self.assertEqual(self._matcher(self.guarded, address), expected)
        for address in (0x80932FFE, 0x8FF00000):
            self.assertEqual(self._name_guard(address), 0)
            self.assertEqual(self._matcher(self.guarded, address), 0)

    def test_signed_address_reader_upgrades_only_from_a_complete_install(self):
        previous, _ = rdata.apply(self.retail, guard.REVISION2_SITES, "signed-address reader")
        self.assertEqual(guard.status(previous), "previous")
        self.assertEqual(guard.apply(previous)[0], self.guarded)
        damaged = bytearray(previous)
        damaged[rdata.offset_of(previous, guard.PAD_BASE + 0x21)] ^= 1
        self.assertEqual(guard.status(bytes(damaged)), "foreign")

    def test_failed_lookups_initialize_the_row_and_advance_the_native_search(self):
        import unicorn as uc
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_ESP
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage

        def run(payload, start, lookup_result, destinations):
            machine = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
            machine.mem_map(0x4C000, 0x1000)
            machine.mem_write(0x4C000, XbeImage(payload).read(0x4C000, 0x1000))
            machine.mem_map(0x370000, 0x10000)
            machine.mem_map(0x2000000, 0x10000)
            machine.reg_write(UC_X86_REG_ESP, 0x2008000)
            machine.reg_write(UC_X86_REG_EAX, lookup_result)
            machine.reg_write(UC_X86_REG_EBX, 0x2000100)
            machine.reg_write(UC_X86_REG_ECX, 0x12345678)
            visited = []

            def stop_at(current, address, _size, _data):
                visited.append(address)
                current.emu_stop()

            for address in destinations:
                machine.hook_add(uc.UC_HOOK_CODE, stop_at, begin=address, end=address)
            machine.emu_start(start, 0, count=64)
            self.assertEqual(len(visited), 1)
            return visited[0], machine

        # The first failed lookup used to close the handle and publish the
        # original directory count, including all the uninitialized rows.
        first = (0x4CA72, 0x4CAC3, 0x4CB7E)
        self.assertEqual(run(self.retail, 0x4CA6A, 0, first)[0], 0x4CB7E)
        self.assertEqual(run(self.guarded, 0x4CA6A, 1, first)[0], 0x4CA72)
        where, machine = run(self.guarded, 0x4CA6A, 0, first)
        self.assertEqual((where, machine.reg_read(UC_X86_REG_EAX), machine.reg_read(UC_X86_REG_ECX)),
                         (0x4CAC3, 0, 0))

        # A failed companion lookup flags exactly this row. The iterator
        # advances its 48-byte record and calls XFindNextSaveGame.
        second = (0x4CB25, 0x4CB7A, 0x379536)
        self.assertEqual(run(self.retail, 0x4CB21, 0, second)[0], 0x4CB7A)
        self.assertEqual(run(self.guarded, 0x4CB21, 1, second)[0], 0x4CB25)
        where, machine = run(self.guarded, 0x4CB21, 0, second)
        self.assertEqual((where, machine.reg_read(UC_X86_REG_EBX)), (0x379536, 0x2000130))
        self.assertEqual(bytes(machine.mem_read(0x2000100, 4)), b'\x01\x00\x00\x00')
        self.assertEqual(bytes(machine.mem_read(0x2000130, 4)), bytes(4))

    def test_page_checked_reader_upgrades_the_enumerator(self):
        previous, _ = rdata.apply(self.retail, guard.READER_SITES, "page-checked reader")
        self.assertEqual(guard.status(previous), "previous")
        self.assertEqual(guard.apply(previous)[0], self.guarded)

    def test_beta_81_1_upgrades_to_the_leftover_save_fix(self):
        previous, _ = rdata.apply(self.retail, guard.REVISION4_SITES, "beta 81.1")
        self.assertEqual(guard.status(previous), "previous" if build_choices.SAVE_NAME_AGAIN else "applied")
        self.assertEqual(guard.apply(previous)[0], self.guarded)
        half = rdata.apply(previous, guard.LEFTOVER_SITES[:1], "half an install")[0]
        self.assertEqual(guard.status(half), "foreign")


class SaveFolders:
    """The game's own XCreateSaveGame and XDeleteSaveGame on a hard disk made of Python values."""
    CREATE, DELETE, LIST, MOVE, ROOT = 0x3790F9, 0x37935C, 0x378F1C, 0x20225, "U:\\"
    EXISTS, DENIED, NOT_FOUND, SHARING, DEVICE, FULL = 0xB7, 5, 3, 32, 1117, 112

    def __init__(self, payload):
        import unicorn as u
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        img = XbeImage(payload)
        self.uc = uc = u.Uc(u.UC_ARCH_X86, u.UC_MODE_32)
        lo = min(s.start for s in img.sections)
        uc.mem_map(lo & ~0xFFF, (max(s.start + s.size for s in img.sections) - lo + 0x1FFF) & ~0xFFF)
        for s in img.sections:
            uc.mem_write(s.start, img.read(s.start, min(s.size, s.raw_size)))
        uc.mem_map(0, 0x1000)                          # fs:[0], the library's exception frames
        uc.mem_map(0x1FF0000, 0x20000)
        uc.mem_map(0x5000000, 0x1000)
        self.files, self.folders, self.handles, self.error, self.locked, self.unreadable = {}, set(), {}, 0, False, 0
        self.stack = b"\0\0"                            # what earlier calls left on the stack
        self.full = self.kept = False                  # no room for another byte; a folder that cannot be removed or renamed
        calls = {0x1E336: (7, self._open), 0x1D8D2: (5, self._read), 0x1D9BF: (5, self._write), 0x1DB19: (4, self._seek),
                 0x1A69F: (1, lambda h: 1), 0x1A712: (0, lambda: self.error), 0x37A225: (2, self._make_folder),
                 0x37A291: (1, self._remove_folder), 0x20043: (2, self._remove_all), 0x37909D: (1, lambda path: 1),
                 0x1A768: (1, self._nt_error)}
        imports = {0x4E3B7C: (2, self._ansi), 0x4E3B78: (9, self._nt_create), 0x4E3B54: (1, lambda status: status and self.DENIED),
                   0x4E3B6C: (6, self._nt_open), 0x4E3B58: (5, self._nt_rename), 0x4E3B4C: (1, lambda handle: 0)}
        for k, (slot, row) in enumerate(imports.items()):
            uc.mem_write(slot, struct.pack("<I", 0x5000100 + 16 * k))
            calls[0x5000100 + 16 * k] = row
        for address, (count, work) in calls.items():
            uc.mem_write(address, b"\xc2" + struct.pack("<H", 4 * count))
            uc.hook_add(u.UC_HOOK_CODE, self._stub, (count, work), address, address)

    def _stub(self, uc, _address, _size, row):
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ESP
        count, work = row
        at = uc.reg_read(UC_X86_REG_ESP) + 4
        uc.reg_write(UC_X86_REG_EAX, work(*struct.unpack(f"<{count}I", uc.mem_read(at, 4 * count))) & 0xFFFFFFFF)

    def _text(self, at):
        raw = bytes(self.uc.mem_read(at, 300))
        return raw[:raw.index(0)].decode("ascii")

    def _word(self, at, value):
        self.uc.mem_write(at, struct.pack("<I", value))

    def _handle(self, path):
        self.handles[len(self.handles) + 64] = [path, 0]
        return len(self.handles) + 63

    def _open(self, path, _access, _share, _sa, disposition, _flags, _template):
        path = self._text(path)
        if self.locked:
            self.error = self.SHARING
        elif path.rpartition("\\")[0] not in self.folders or (path not in self.files and disposition == 3):
            self.error = self.NOT_FOUND
        else:
            self.error = self.EXISTS if path in self.files and disposition == 4 else 0      # as the library's CreateFile
            self.files.setdefault(path, b"")
            return self._handle(path)
        return 0xFFFFFFFF

    def _nt_create(self, handle, _access, attributes, _status, _size, _flags, _share, disposition, _options):
        name = struct.unpack("<I", self.uc.mem_read(attributes + 4, 4))[0]
        path = self._text(struct.unpack("<I", self.uc.mem_read(name + 4, 4))[0])
        assert disposition == 3, "FILE_OPEN_IF"
        self.files.setdefault(path, b"")
        self._word(handle, self._handle(path))
        return 0

    def _nt_open(self, handle, _access, attributes, _status, _share, _options):
        name = struct.unpack("<I", self.uc.mem_read(attributes + 4, 4))[0]
        path = self._text(struct.unpack("<I", self.uc.mem_read(name + 4, 4))[0])
        if path not in self.folders:
            return 0xC0000034
        self._word(handle, self._handle(path))
        return 0

    def _nt_rename(self, handle, _status, info, size, kind):
        """FileRenameInformation as the Xbox kernel has it: never onto a name that exists when the first byte is 0."""
        replace, root, _lengths, name = struct.unpack("<IIII", self.uc.mem_read(info, 16))
        assert (kind, size, replace & 0xFF, root) == (10, 16, 0, 0xFFFFFFFD), (kind, size, replace, root)
        old, new = self.handles[handle][0], self._text(name)
        if self.kept:
            return 0xC0000022
        if new in self.folders:
            return 0xC0000035
        self.folders = {new if f == old else f for f in self.folders}
        self.files = {new + k[len(old):] if k.startswith(old + "\\") else k: v for k, v in self.files.items()}
        return 0

    def _nt_error(self, status):
        self.error = {0xC0000022: self.DENIED, 0xC0000034: self.NOT_FOUND, 0xC0000035: self.EXISTS}[status]
        return self.error

    def _ansi(self, out, text):
        size = len(self._text(text))
        self.uc.mem_write(out, struct.pack("<HHI", size, size + 1, text))
        return 0

    def _read(self, handle, out, size, got, _overlapped):
        path, at = self.handles[handle]
        if self.unreadable:
            self.unreadable -= 1
            self.error = self.DEVICE
            self._word(got, 0)
            return 0
        data = self.files[path][at:at + size]
        self.uc.mem_write(out, data)
        self.handles[handle][1] += len(data)
        self._word(got, len(data))
        return 1

    def _write(self, handle, data, size, got, _overlapped):
        path, at = self.handles[handle]
        if self.full:
            self.error = self.FULL
            self._word(got, 0)
            return 0
        old = self.files[path]
        self.files[path] = old[:at] + bytes(self.uc.mem_read(data, size)) + old[at + size:]
        self.handles[handle][1] += size
        self._word(got, size)
        return 1

    def _seek(self, handle, at, _high, _how):
        self.handles[handle][1] = at
        return at

    def _make_folder(self, path, _sa):
        path = self._text(path)
        if path in self.folders:
            self.error = self.EXISTS
            return 0
        self.folders.add(path)
        return 1

    def _remove_folder(self, path):
        path = self._text(path)
        if any(k.startswith(path + "\\") for k in self.files):
            self.error = 145                            # the folder is not empty
            return 0
        self.folders.discard(path)
        return 1

    def _remove_all(self, path, root):
        assert root == 0, root
        path = self._text(path).removeprefix("\\??\\").rstrip("\\")
        self.files = {k: v for k, v in self.files.items() if not k.startswith(path + "\\")}
        if self.kept:
            return 0xC0000022                           # what xbased wrote in its log: the files went, the folder stayed
        self.folders.discard(path)
        return 0

    def _run(self, start, *values):
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ESP
        esp = 0x2008000
        self.uc.mem_write(esp - 0x2000, (self.stack * 0x2000)[:0x2000])
        self.uc.mem_write(esp, struct.pack(f"<{len(values) + 1}I", 0x5000000, *values))
        self.uc.reg_write(UC_X86_REG_ESP, esp)
        self.uc.emu_start(start, 0x5000000, count=2000000)
        assert self.uc.reg_read(UC_X86_REG_ESP) == esp + 4 + 4 * len(values)
        value = self.uc.reg_read(UC_X86_REG_EAX)
        return value - (1 << 32) if value >> 31 else value

    def _names(self, name, root=ROOT):
        self.uc.mem_write(0x200A000, root.encode() + b"\0")
        self.uc.mem_write(0x200A100, name.encode("utf-16-le") + b"\0\0")
        return 0x200A000, 0x200A100

    def create(self, name, root=ROOT):
        root, text = self._names(name, root)
        result = self._run(self.CREATE, root, text, 4, 0, 0x200A200, 0x3F)
        return result, self._text(0x200A200).rstrip("\\") if not result else None

    def delete(self, name):
        return self._run(self.DELETE, *self._names(name))

    def listed(self, folder):
        """What the game's own save list makes of this folder: None (not shown) or the name it shows."""
        root, _, leaf = folder.rpartition("\\")
        self.uc.mem_write(0x200B000, bytes(0x400))
        self._word(0x200B000, 0x10)                                            # a folder
        self.uc.mem_write(0x200B02C, leaf.encode() + b"\0")
        self.uc.mem_write(0x200A000, root.encode() + b"\\\0")
        if not self._run(self.LIST, 0x200B000, 0x200A000, len(root) + 1):
            return None
        return bytes(self.uc.mem_read(0x200B244, 0x100)).decode("utf-16-le", "replace").partition("\0")[0]


@unittest.skipUnless(HAVE_UC and XBE.is_file(), 'pinned USA XBE and Unicorn required')
class LeftoverSaveTests(unittest.TestCase):
    """hotfix 81.2: CANNOT CREATE SAVE ON XBOX HARD DISK. A save that was cut off keeps its folder, without a readable
    SaveMeta.xbx; the 2004 library then refused that name for good."""
    LEFTOVERS = {"no name file": None, "an empty name file": b"", "one byte": b"\xff", "no Name line": b"\xff\xfeN\0o\0",
                 "zeros": bytes(24)}

    @staticmethod
    def NEW(path, name="VIP1"):
        return {path: f"\ufeffName={name}\r\n".encode("utf-16-le")}

    @classmethod
    def setUpClass(cls):
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        cls.retail = retail_bytes()
        cls.before = rdata.apply(cls.retail, guard.REVISION4_SITES, "beta 81.1")[0]
        with mock.patch.object(build_choices, "SAVE_NAME_AGAIN", True):        # whatever the release's setting is
            cls.fixed = guard.apply(cls.retail)[0]

    def test_the_change_can_be_taken_out_with_one_line(self):
        older = {"beta 80": guard.BETA80_SITES, "signed reader": guard.REVISION2_SITES, "page reader": guard.READER_SITES}
        older = {name: rdata.apply(self.retail, sites, name)[0] for name, sites in older.items()}
        for choice, done, other in ((True, self.fixed, self.before), (False, self.before, self.fixed)):
            with mock.patch.object(build_choices, "SAVE_NAME_AGAIN", choice):
                self.assertEqual(guard.apply(self.retail)[0], done)            # False: beta 81.1's bytes
                self.assertEqual((guard.status(self.retail), guard.status(done)), ("retail", "applied"))
                self.assertEqual(guard.apply(done)[0], done)
                self.assertEqual(guard.status(other), "previous" if choice else "foreign")
                for name, payload in older.items():
                    self.assertEqual((guard.status(payload), guard.apply(payload)[0] == done), ("previous", True), name)
        with mock.patch.object(build_choices, "SAVE_NAME_AGAIN", True):
            self.assertEqual(guard.apply(self.before)[0], self.fixed)

    def disk(self, payload, name="VIP1", meta=...):
        """(disk, folder, its name file's path); meta: what the save's name file holds now (None: it is gone)."""
        disk = SaveFolders(payload)
        result, folder = disk.create(name)
        self.assertEqual(result, 0)
        path = folder + "\\SaveMeta.xbx"
        self.assertEqual(disk.files[path], f"\ufeffName={name}\r\n".encode("utf-16-le"))
        disk.files[folder + "\\SAVEGAME.DAT"] = b"old"
        if meta is None:
            del disk.files[path]
        elif meta is not ...:
            disk.files[path] = meta
        return disk, folder, path

    @staticmethod
    def inside(disk, folder):
        return {k[len(folder):]: v for k, v in disk.files.items() if k.startswith(folder + "\\")}

    def test_the_name_of_a_cut_off_save_can_be_used_again(self):
        for label, meta in self.LEFTOVERS.items():
            with self.subTest(label):
                for payload in (self.retail, self.before):
                    disk, _folder, _path = self.disk(payload, meta=meta)
                    self.assertEqual(disk.create("VIP1")[0], 0x52)            # the player's message, every time
                    self.assertEqual(disk.create("VIP1")[0], 0x52)
                disk, folder, path = self.disk(self.fixed, meta=meta)
                disk.files[folder + "\\SAVEGAME.DAT"] = b"ten seasons, whole, and longer than the new file"
                disk.files[folder + "\\OLD"] = b"x"
                old = {"\\SaveMeta.xbx": b"", **self.inside(disk, folder)}
                self.assertEqual(disk.create("VIP1"), (0, folder))
                self.assertEqual({folder + k: v for k, v in self.inside(disk, folder).items()}, self.NEW(path))   # a new save
                self.assertEqual(self.inside(disk, folder[:-1] + "G"), old)    # and nothing of the old one is gone
                before = dict(disk.files)
                self.assertEqual(disk.create("VIP1"), (0, folder))             # an ordinary save from now on
                self.assertEqual(disk.files, before)
                self.assertEqual(disk.delete("VIP1"), 0)
                self.assertEqual(disk.files, {folder[:-1] + "G" + k: v for k, v in old.items()})

    def test_every_cut_off_save_of_one_name_is_kept(self):
        disk, folder, path = self.disk(self.fixed)
        for n in range(20):
            disk.files[folder + "\\SAVEGAME.DAT"] = b"season %d" % n
            disk.files[path] = b""
            self.assertEqual(disk.create("VIP1"), (0, folder))
        self.assertEqual([self.inside(disk, folder[:-1] + c)["\\SAVEGAME.DAT"] for c in "GHIJKLMNOPQRSTUVWXYZ"],
                         [b"season %d" % n for n in range(20)])
        disk.files[path] = b""                                                 # no letter is left: refused as before
        before = dict(disk.files)
        self.assertEqual(disk.create("VIP1")[0], 0x52)
        self.assertEqual(disk.files, before)
        self.assertEqual(disk.create("VIP2")[0], 0)

    def test_a_cut_off_save_that_cannot_be_renamed_is_refused_and_left_alone(self):
        for meta in self.LEFTOVERS.values():
            disk, folder, _path = self.disk(self.fixed, meta=meta)
            old = {"\\SaveMeta.xbx": b"", **self.inside(disk, folder)}
            disk.kept = True
            self.assertEqual(disk.create("VIP1")[0], 0x52)
            self.assertEqual((self.inside(disk, folder), disk.folders), (old, {folder}))

    def test_the_new_save_is_cut_off_again(self):
        """The disk is full, or the power goes: the old folder stays whole under its other name."""
        for meta in self.LEFTOVERS.values():
            disk, folder, path = self.disk(self.fixed, meta=meta)
            good = disk.create("Settings1")[1]
            disk.files[good + "\\SAVEGAME.DAT"] = b"good"
            disk.files[folder + "\\SAVEGAME.DAT"] = b"ten seasons"
            keep = {good + k: v for k, v in self.inside(disk, good).items()}
            keep |= {folder[:-1] + "G" + k: v for k, v in {"\\SaveMeta.xbx": b"", **self.inside(disk, folder)}.items()}
            disk.full = True
            self.assertEqual(disk.create("VIP1")[0], disk.FULL)                # the game's "no room", not 0x52 for good
            self.assertEqual({k: disk.files.get(k) for k in keep}, keep)
            disk.full = False
            self.assertEqual(disk.create("VIP1"), (0, folder))
            self.assertEqual({k: disk.files.get(k) for k in keep}, keep)
            self.assertEqual({folder + k: v for k, v in self.inside(disk, folder).items()}, self.NEW(path))

    def test_the_same_name_on_another_device_is_the_same_byte_for_byte(self):
        for meta in self.LEFTOVERS.values():
            disk, folder, _path = self.disk(self.fixed, meta=meta)
            _result, card = disk.create("VIP1", "F:\\")
            self.assertTrue(card.startswith("F:\\"))
            disk.files[card + "\\SAVEGAME.DAT"] = b"the good one on the memory card"
            before = self.inside(disk, card)
            self.assertEqual(len(before), 2)
            self.assertEqual(disk.create("VIP1"), (0, folder))
            self.assertEqual(disk.delete("VIP1"), 0)
            self.assertEqual(disk.create("VIP1"), (0, folder))
            self.assertEqual(self.inside(disk, card), before)

    def test_the_game_never_deletes_a_cut_off_save(self):
        for label, meta in self.LEFTOVERS.items():
            with self.subTest(label):
                for payload in (self.retail, self.before, self.fixed):
                    disk, folder, _path = self.disk(payload, meta=meta)
                    old = {"\\SaveMeta.xbx": b"", **self.inside(disk, folder)}
                    self.assertNotEqual(disk.delete("VIP1"), 0)
                    self.assertEqual(self.inside(disk, folder), old)

    def test_good_saves_with_something_odd_in_them_stay_where_they_are(self):
        name = "Name=VIP1\r\n"
        metas = {"as written": name, "no copy": name + "NoCopy=1\r\n", "another line first": "NoCopy=1\r\n" + name,
                 "a section": "[default]\r\n" + name, "languages": name + "[JP]\r\nName=VIP1\r\n" * 9}
        for label, text in metas.items():
            for odd in ("nothing", "an unknown file", "no picture", "no type", "no data", "a big file"):
                with self.subTest(label, odd=odd):
                    disk, folder, _path = self.disk(self.fixed, meta=("\ufeff" + text).encode("utf-16-le"))
                    self.assertEqual(disk.listed(folder), "VIP1")              # the game shows it: a good save
                    for file in ("TYPE", "EXTRA", "SaveImage.xbx"):
                        disk.files[f"{folder}\\{file}"] = file.encode()
                    for file in {"no picture": ["SaveImage.xbx"], "no type": ["TYPE", "EXTRA"], "no data": ["SAVEGAME.DAT"]}.get(odd, ()):
                        del disk.files[f"{folder}\\{file}"]
                    if odd == "an unknown file":
                        disk.files[folder + "\\notes.txt"] = b"mine"
                    if odd == "a big file":
                        disk.files[folder + "\\SAVEGAME.DAT"] = bytes(4 << 20)
                    before = dict(disk.files)
                    for state in ("full", "kept", "locked", "", "junk", "another name"):
                        disk.stack = {"junk": b"\xff", "another name": "\r\nName=Other\r\n".encode("utf-16-le")}.get(state, b"\0")
                        disk.full, disk.kept, disk.locked = (state == s for s in ("full", "kept", "locked"))
                        result = disk.create("VIP1")
                        self.assertEqual(result, (0, folder) if state != "locked" else (disk.SHARING, None))
                        self.assertEqual((disk.files, disk.folders), (before, {folder}))

    def test_a_save_that_the_game_lists_is_never_set_aside(self):
        """The list and this check read the name with the same two routines. Random name files: what the list shows stays."""
        import random
        dice = random.Random(812)
        words = ["Name", "Name=", "=", "VIP1", "\r\n", "\n", "\r", "\0", "[default]", "NoCopy=1", " ", "name=", "x" * 130, "\ufeff", "é"]
        words += ["Name=VIP1\r\n", "Name=Other\r\n"] * 4
        disk, folder, path = self.disk(self.fixed)
        seen = {True: 0, False: 0}
        for n in range(1500):
            text = "".join(dice.choice(words) for _ in range(dice.randrange(1, 9)))
            raw = (b"\xff\xfe" if dice.random() < .8 else b"") + text.encode("utf-16-le")
            raw = raw[:dice.choice((len(raw), len(raw), len(raw) - 1, dice.randrange(len(raw) + 1)))]
            disk.files, disk.folders, disk.handles = {path: raw, folder + "\\SAVEGAME.DAT": b"seasons"}, {folder}, {}
            shown = disk.listed(folder)
            result, _ = disk.create("VIP1")
            aside = folder[:-1] + "G" in disk.folders
            self.assertEqual(aside, shown is None, (raw, shown))
            if not aside:
                self.assertEqual(disk.files, {path: raw, folder + "\\SAVEGAME.DAT": b"seasons"})
                self.assertEqual(result == 0, shown == "VIP1", (raw, shown, result))
            seen[aside] += 1
        self.assertGreater(min(seen.values()), 300, seen)

    def test_good_saves_work_as_before(self):
        for payload in (self.retail, self.before, self.fixed):
            disk, folder, path = self.disk(payload)
            self.assertEqual(disk.create("VIP1"), (0, folder))
            self.assertEqual(disk.files[folder + "\\SAVEGAME.DAT"], b"old")
            self.assertEqual(disk.create("Settings1")[0], 0)
            self.assertEqual(len(disk.folders), 2)
            self.assertEqual(disk.delete("VIP1"), 0)
            self.assertEqual(len(disk.folders), 1)
            self.assertNotIn(path, disk.files)

    def test_another_save_is_never_taken_over_or_deleted(self):
        other = "\ufeffName=Somebody\r\n".encode("utf-16-le")
        for payload in (self.retail, self.before, self.fixed):
            for lower in (other, other.replace(b"S", b"Z")):                    # sorts before and after VIP1
                disk, folder, path = self.disk(payload, meta=lower)
                self.assertNotEqual(disk.create("VIP1")[0], 0)
                self.assertNotEqual(disk.delete("VIP1"), 0)
                self.assertEqual(disk.files[path], lower)
                self.assertIn(folder, disk.folders)

    def test_a_name_file_in_use_is_still_an_error(self):
        for payload in (self.retail, self.before, self.fixed):
            disk, folder, path = self.disk(payload)
            disk.locked = True
            self.assertNotEqual(disk.create("VIP1")[0], 0)
            self.assertNotEqual(disk.delete("VIP1"), 0)
            self.assertIn(path, disk.files)

    def test_a_good_save_that_cannot_be_read_for_a_moment_is_left_alone(self):
        for payload in (self.retail, self.before, self.fixed):
            for broken in (1, 2, 99):                  # the first read fails, both fail, every read fails
                for work in ("create", "delete"):
                    with self.subTest(broken=broken, work=work):
                        disk, folder, _path = self.disk(payload)
                        disk.files[folder + "\\SAVEGAME.DAT"] = b"two seasons"
                        before = dict(disk.files)
                        disk.unreadable = broken
                        disk.create("VIP1") if work == "create" else disk.delete("VIP1")
                        if work == "create" or broken > 1:
                            self.assertEqual(disk.files, before)
                        disk.unreadable = 0
                        self.assertEqual(disk.create("VIP1"), (0, folder))

    def test_a_disk_full_of_good_saves_is_the_same_file_by_file(self):
        names = [f"{kind}{n}" for kind in ("VIP", "Settings", "Roster", "League", "Career") for n in range(1, 9)]
        for payload in (self.retail, self.before, self.fixed):
            disk = SaveFolders(payload)
            for name in names:
                result, folder = disk.create(name)
                self.assertEqual(result, 0)
                disk.files[folder + "\\SAVEGAME.DAT"] = name.encode() * 9
                disk.files[folder + "\\EXTRA"] = b"x" + name.encode()
            self.assertEqual(len(disk.folders), len(names))
            good = dict(disk.files)
            for name in names:                         # opening each one again changes nothing
                self.assertEqual(disk.create(name)[0], 0)
                self.assertEqual(disk.files, good)
            for meta in self.LEFTOVERS.values():       # a leftover among them: set aside, deleted, made again
                disk.files, disk.folders = dict(good), {k.rpartition("\\")[0] for k in good}
                _result, folder = disk.create("Broken1")
                del disk.files[folder + "\\SaveMeta.xbx"]
                if meta is not None:
                    disk.files[folder + "\\SaveMeta.xbx"] = meta
                disk.create("Broken1"), disk.delete("Broken1"), disk.create("Broken1")
                self.assertEqual({k: v for k, v in disk.files.items() if not k.startswith(folder[:-1])}, good)


@unittest.skipUnless(HAVE_UC and XBE.is_file(), 'pinned USA XBE, retail ROST and Unicorn required')
class RealFlowTests(unittest.TestCase):
    """b780 mc1: a cut free-agent MyPlayer save (no human-controlled club) that the game itself writes has a matching
    name/folder, so it does NOT trigger the save-list crash; it cold-loads into Career Home. The crash needs a
    name/folder mismatch, which only hand-copied or tool-made saves have; the guard covers those. This test confirms
    the ordinary game-written save still loads with the guard present."""

    def test_cut_free_agent_save_loads_into_career_home(self):
        from mod_editor.core import nfl2k5_my_career_mode as mode, nfl2k5_my_career_home as home
        from mod_editor.core import nfl2k5_injured_reserve as ir
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        from tests.mod_editor.test_nfl2k5_my_career_frontend import retail_roster
        from tests.mod_editor.test_nfl2k5_my_career_mc1 import release
        from tests.nfl2k5_my_career_home_fixture import Machine as Home
        from tests.nfl2k5_my_career_played_fixture import Machine as Played
        payload = guard.apply(ir.apply(home.apply(mode.apply(retail_bytes())[0])[0])[0])[0]
        self.assertEqual((mode.status(payload), home.status(payload), ir.status(payload), guard.status(payload)),
                         ('applied',) * 4)
        roster = retail_roster()
        m = Home(payload)
        p = m.create(roster, club=15, position=0, preseason=False)
        m.child_services()
        release(m, p, 15)
        self.assertEqual(m.get(m.state + 24), 4)
        self.assertEqual([i for i in range(34) if m.get(0xE5775C + 4 * i)], [], 'a free agent has no human club')
        saved = m.native_save(budget=1000000000)
        m.close()
        c = Played(payload)
        c.cold(roster, saved)
        self.assertEqual(c.top(), c.labels['apartment'], 'the cut free-agent save opens Career Home')
        self.assertEqual(c.get(c.state + 24), 4)
        c.close()


if __name__ == '__main__':
    unittest.main()
