# Row 25: the line of player EDX (1, 2) without "Name:  " when that is the name that stands above it, else whole.
# Build: as --32 line.s, .text goes into LINE_CODE of mod_editor/core/nfl2k5_espn_cards.py.  ECX the pop-up, [ESP+4] the buffer, [ESP+8] its size.  For the free end of chart_box (0x113193, 101 bytes).
.intel_syntax noprefix
.code32
.org 0
start:
 push esi
 push edi
 push ecx
 push edx
 mov edi, [esp+0x14]
 or edx, 0x10000                         # column 1: the words of the line
 push 0x40
 push edi
 .byte 0xe8
 .long 0x1C0CD0 - (0x113193 + . - start + 4)
 pop edx
 dec edx
 pop ecx
 lea esi, [edi+0x80]
 push 0x40
 push esi
 .byte 0xe8
 .long 0x1C0A20 - (0x113193 + . - start + 4)
 mov edx, edi
1:
 lodsw
 test ax, ax
 je 2f
 cmp ax, [edx]
 jne 9f
 inc edx
 inc edx
 jmp 1b
2:
 cmp word ptr [edx], 0x3a
 jne 9f
3:
 inc edx
 inc edx
 cmp word ptr [edx], 0x20
 je 3b
4:
 mov ax, [edx]
 inc edx
 inc edx
 stosw
 test ax, ax
 jne 4b
9:
 pop edi
 pop esi
 ret 8
