"""Games nobody plays use the 2004 television camera (b82: a game between two computer teams has the angle
the original broadcast had). The game's own instructions run here, no picture."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_camera as c, nfl2k5_xbe_space as space  # noqa: E402
from tests.mod_editor import test_nfl2k5_camera_far as far  # noqa: E402

ROW, CHOICE, STATE, PENDING = 0xB665F0, c.OPTION_GLOBAL_VA, 0xB665E4, 0xB665F4


def older_install(payload, revision):
    """The same program as ``revision`` wrote it."""
    va = c.allocation(payload)["va"]
    out, _ = space.install_code(payload, c.OWNER, c.code_for(va, revision), previous=c.code_for(va))
    buf, sections = bytearray(out), c._sections(out)
    for label in c.V9_HOOKS:
        hook, before = c.HOOKS[label]
        off = c._offset(out, hook)
        buf[off:off + len(before)] = before
        section = c._section_for_offset(sections, off)
        buf[section.header_offset + 36:section.header_offset + 56] = c.section_digest(buf, section)
    return bytes(buf)


class Gaps(unittest.TestCase):
    def test_the_new_code_lies_in_gaps_and_the_block_keeps_its_size(self):
        for va in (0x14DBB40, 0x14D0000):
            old, new = c.code_for(va, 8), c.code_for(va)
            self.assertEqual((len(old), len(new)), (c.CODE_SIZE, c.CODE_SIZE))
            changed = [i for i in range(len(old)) if old[i] != new[i]]
            self.assertTrue(all(old[i] == 0xCC for i in changed))
            self.assertLessEqual(len(changed), 81)

    def test_the_list_holds_the_2004_records_of_row_seven(self):
        self.assertEqual(len(c.ORIGINAL_TV_RECORDS), 19)
        self.assertTrue(all((va - c.PRESENTATION_RECORDS_VA) % c.DESCRIPTOR_SIZE == 0 for va in c.ORIGINAL_TV_RECORDS))


class Native(far.SelectionProofTests):
    """The base class gives the pinned 2004 program, the patched one and the processor; its own tests run in its module."""

    def choose(self, h, uc, men, choice, row):
        self.put(uc, CHOICE, choice)
        self.put(uc, ROW, row)
        self.put(uc, PENDING, 0)
        for port in range(8):
            self.put(uc, 0xE5FE88 + 28 * port, 1 + port % 2 if port < men else 0)
        h.execute(uc, 0xA5490)
        return self.get(uc, ROW), self.get(uc, PENDING)

    def test_who_plays_decides_the_row(self):
        h, uc = self.machine()
        old_h, old_uc = self.machine(older_install(self.patched, 8))
        for men in (0, 1, 2, 8):
            for choice in c.MENU_ROWS:
                for row in range(8):
                    got = self.choose(h, uc, men, choice, row)
                    if men or row == 6 or choice != c.STANDARD_ROW:
                        self.assertEqual(got, self.choose(old_h, old_uc, men, choice, row), (men, choice, row))
                        self.assertEqual(got[0], 6 if row == 6 else choice)
                    else:
                        self.assertEqual(got, (c.BROADCAST_ROW, int(row != c.BROADCAST_ROW)))

    def test_the_records_read_for_every_row_state_and_choice(self):
        r = far.r
        h, uc = self.machine()
        own, retail = c.read_preset_table(self.patched), c.read_preset_table(self.retail)
        for choice in range(8):
            for row in range(8):
                for state in range(29):
                    want = (own if row != c.BROADCAST_ROW or choice == c.BROADCAST_ROW else retail)[row][state][1]
                    self.put(uc, CHOICE, choice)
                    self.put(uc, ROW, row)
                    self.put(uc, STATE, state)
                    uc.reg_write(r.UC_X86_REG_EAX, row)
                    uc.reg_write(r.UC_X86_REG_ESI, state)
                    uc.reg_write(r.UC_X86_REG_EBX, 0x3F800000)
                    h.execute(uc, 0xA572D, stop=0xA573C)
                    self.assertEqual((uc.reg_read(r.UC_X86_REG_EDX), uc.reg_read(r.UC_X86_REG_ECX)), (want, 0), (choice, row, state))
                    h.execute(uc, 0xA5A7A, stop=0xA5A97)
                    self.assertEqual((uc.reg_read(r.UC_X86_REG_EDX), uc.reg_read(r.UC_X86_REG_ECX)), (want, 0), (choice, row, state))

    def test_the_mark_mycareer_reads_stays(self):
        self.assertEqual(c._read(self.patched, 0xA54C3, 2), b"\x90\x90")

    def test_beta_79_and_beta_80_installs_are_brought_up_to_date(self):
        for revision in (7, 8):
            old = older_install(self.patched, revision)
            self.assertEqual((c.status(old), c.previous_version(old)), ("previous", revision))
            new, receipt = c.apply(old)
            self.assertEqual((new, receipt["upgraded_from"]), (self.patched, f"v{revision}"))
            mixed = bytearray(old)
            off = c._offset(old, c.HOOKS["row_lookup"][0])
            mixed[off:off + 7] = c._read(self.patched, c.HOOKS["row_lookup"][0], 7)
            self.assertEqual(c.status(bytes(mixed)), "foreign")


for _name in [n for n in dir(far.SelectionProofTests) if n.startswith("test_")]:
    setattr(Native, _name, None)          # they run in their own module


if __name__ == "__main__":
    unittest.main()
