/* nfl2k5_show_block_guard (loose_ball): as --32 -o loose_ball.o loose_ball.S && ld -m elf_i386 -Ttext=0x2DFE4B --oformat binary -e _start -o loose_ball.bin loose_ball.o
 * The bytes are padded with 0x90 to the retail extent (mod_editor/core/nfl2k5_show_block_guard.py SITES). */
.intel_syntax noprefix
.text
.globl _start
_start:                                 /* 0x2DFE4B in 0x2DFE10: a man starts for a loose ball he cannot play; EAX = 0, EBX = the man */
    lea edi, [esp+0x50]                 /* the empty request, 0x50 bytes of zeros, as retail */
    push 0x14
    pop ecx
    rep stosd
    mov eax, [ebx+0x10]                 /* his state: retail leaves its +0xD0 as the last state had it, and 0x2DF640 reads through it */
    mov dword ptr [eax+0xd0], 0x2df661  /* +0xC of this address is the 0x7F800000 (never) in 0x2DF640's own code */
    lea eax, [esp+0x50]                 /* the argument, as retail */
