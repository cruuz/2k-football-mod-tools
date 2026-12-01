SECTIONS {
  .site_a 0x0014E8B0 : { *(.site_a) }
  .site_b 0x0014E930 : { *(.site_b) }
  .site_c 0x0014E9D0 : { *(.site_c) }
  .site_d 0x0014EFE0 : { *(.site_d) }
  .site_e 0x0014F16F : { *(.site_e) }
  .site_f 0x0014F249 : { *(.site_f) }
  .site_g 0x0014F239 : { *(.site_g) }
  .site_h 0x0014EDA8 : { *(.site_h) }
  .site_i 0x0014F170 : { *(.site_i) }
  .site_j 0x0014EFB0 : { *(.site_j) }
  .site_k 0x0014EBC0 : { *(.site_k) }
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.text) *(.data) *(.bss) }
}
ASSERT(SIZEOF(.site_a) <= 0x80, "site A overflows 0x14E8B0..0x14E92F")
ASSERT(SIZEOF(.site_b) <= 0xA0, "site B overflows 0x14E930..0x14E9CF")
ASSERT(SIZEOF(.site_c) <= 0x1F0, "site C overflows 0x14E9D0..0x14EBBF")
ASSERT(SIZEOF(.site_d) <= 0x188, "site D overflows 0x14EFE0..0x14F167")
ASSERT(SIZEOF(.site_e) == 1, "site E is one ret")
ASSERT(SIZEOF(.site_f) <= 0x6E, "site F overflows 0x14F249..0x14F2B6")
ASSERT(SIZEOF(.site_g) == 5, "site G is the writer's 5-byte capacity call at 0x14F239")
ASSERT(SIZEOF(.site_h) == 5, "site H is the 5-byte mov eax, 1 at 0x14EDA8")
ASSERT(SIZEOF(.site_i) <= 0xB0, "site I overflows the fold's dead tail 0x14F170..0x14F21F")
ASSERT(SIZEOF(.site_j) <= 0x30, "site J overflows 0x14EFB0..0x14EFDF (star career pins up to 0x14EFAF)")
ASSERT(SIZEOF(.site_k) <= 0xA0, "site K overflows 0x14EBC0..0x14EC5F (retail MAXAGE)")
