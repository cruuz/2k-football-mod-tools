SECTIONS {
 . = start;
 .art (READONLY) : { *(.text*) *(.plan*) . = 11744; split = .; }
 .more . (READONLY) : SUBALIGN(4) { *(.extra*) *(.rodata*) . = 2676; }
 /DISCARD/ : { *(.note*) *(.comment*) *(.eh_frame*) }
}
