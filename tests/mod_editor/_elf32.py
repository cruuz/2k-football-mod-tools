"""Prerequisite for tests rebuilding i386 code from C."""
import unittest

from tests.i386_toolchain import gnu_ld_elf_i386

ELF32_REASON = "needs gcc and ld that build 32 bit ELF"
HAVE_ELF32 = gnu_ld_elf_i386() is None
needs_elf32 = unittest.skipUnless(HAVE_ELF32, ELF32_REASON)
