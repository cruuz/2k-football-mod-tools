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
  .site_l 0x0014EF20 : { *(.site_l) }
  .site_m 0x0014EC70 : { *(.site_m) }
  .site_n 0x0014EDC0 : { *(.site_n) }
  .site_o 0x0014EF50 : { *(.site_o) }
  .site_p 0x0014F3B0 : { *(.site_p) }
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
ASSERT(SIZEOF(.site_j) <= 0x30, "site J overflows 0x14EFB0..0x14EFDF")
ASSERT(SIZEOF(.site_k) <= 0xA0, "site K overflows 0x14EBC0..0x14EC5F (retail MAXAGE)")
ASSERT(SIZEOF(.site_l) <= 0x30, "site L overflows 0x14EF20..0x14EF4F (retail HIST_AGO)")
ASSERT(SIZEOF(.site_m) <= 0xF0, "site M overflows 0x14EC70..0x14ED5F (retail delete_first)")
ASSERT(SIZEOF(.site_n) <= 0x10, "site N overflows 0x14EDC0..0x14EDCF (retail get_class)")
ASSERT(SIZEOF(.site_o) <= 0x60, "site O overflows 0x14EF50..0x14EFAF (retail team_stat_now + dead 0x14EF90)")
ASSERT(SIZEOF(.site_p) <= 0x80, "site P overflows 0x14F3B0..0x14F42F (retail set_stat_slot)")
