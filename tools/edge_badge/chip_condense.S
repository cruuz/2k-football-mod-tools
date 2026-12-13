# b81 stream-edge-badge (s47edge_chip_condense): the position chip's label, condensed when it has four or more letters.
#
# Replaces VA 0x6C245..0x6C321 of the flip-chip renderer 0x6C0B0 (mode 2, the position badge under the jersey number on
# League Leaders, Rookie Watch, SportsCenter Primetime Players, Season Awards and every other screen that draws the
# chip).  Retail copied the label into a 32-character stack buffer at [esp+0x30] and drew it with the caller's chip
# matrix [ebp+0xC]; a four-letter EDGE was twice the chip's width and spilled over its border.  This block keeps the
# label's pointer at [esp+0x20] (free in mode 2), copies the chip matrix into [esp+0x30] (the old label buffer,
# 64 bytes) and, for a label of four or more characters, scales the matrix's first row (the text's x axis) by
# CONDENSE.  The glyphs keep their height, font, colour and centre; only their width shrinks.  Labels of one to three
# characters draw with an exact copy of the retail matrix.  The rest is the retail sequence, with the colour packing
# (alpha << 24 | rgb) written in 10 bytes instead of 30 and the three one-store setters 0x469F0 (matrix, style +0x60),
# 0x46B50 (colour, +0x20) and 0x46A00 (alignment, +0x64) inlined, which makes room for the copy without a cave.
#
# Build: python3 tools/edge_badge/build.py (writes nothing; --check compares with nfl2k5_edge_badge.CHIP_BLOCK).
        .intel_syntax noprefix
        .code32
        .text
        .globl _start
_start:
        call    0xE5FA0                 # eax = the group-16 abbreviation of the position (ecx = enum)
        mov     [esp + 0x20], eax       # label pointer, read back for the draw
        push    edi                     # edi = the chip's text colour (still needed below)
        mov     esi, [ebp + 0x0C]       # the caller's chip matrix
        lea     edi, [esp + 0x34]       # -> [esp+0x30] after the push
        push    16
        pop     ecx
        rep movsd                       # 4 x 4 floats
        pop     edi
        cmp     word ptr [eax + 2], 0   # label[1] == 0: one letter
        je      1f
        cmp     word ptr [eax + 6], 0   # label[3] == 0: two or three letters (strings are NUL-padded to 4 bytes)
        je      1f
        movss   xmm1, [condense]
        shufps  xmm1, xmm1, 0           # (k, k, k, k): row 0 is (x axis, 0) so its w stays 0
        movups  xmm0, [esp + 0x30]
        mulps   xmm0, xmm1
        movups  [esp + 0x30], xmm0
1:      mov     eax, [ebx + 8]          # --- retail 0x6C26F..0x6C2B1 ---
        mov     ecx, [esp + 0x18]
        or      eax, 1
        mov     [ebx + 8], eax
        mov     [ecx + 0x18], edi
        mov     ecx, [esp + 0x14]
        call    0x21860
        mov     ecx, edi
        call    0x69D10
        fld     dword ptr [ebp + 0x10]
        fmul    dword ptr [0x4E4194]
        mov     esi, eax
        push    ecx                     # (retail also kept esi at [esp+0x10] for its byte-wise colour packing)
        fstp    dword ptr [esp]
        call    0x67FC0
        lea     ecx, [esp + 0x70]
        mov     bl, al
        call    0x46920                 # text style init (style = [esp+0x70])
        lea     edx, [esp + 0x30]       # the (possibly condensed) matrix copy
        mov     [esp + 0xD0], edx       # style +0x60 (retail: mov edx,[ebp+0xC]; call 0x469F0)
        mov     edx, esi                # colour = alpha << 24 | (esi & 0xFFFFFF), as retail 0x6C2BE..0x6C2DA
        shl     edx, 8
        mov     dl, bl
        ror     edx, 8
        mov     [esp + 0x90], edx       # style +0x20 colour (retail: lea ecx,[esp+0x70]; call 0x46B50)
        mov     ecx, [0xA83F10]
        call    0xEF850
        mov     edx, eax
        lea     ecx, [esp + 0x70]
        call    0x469B0
        mov     dword ptr [esp + 0xD4], 3   # style +0x64 centred (retail: mov edx,3; lea ecx,[esp+0x70]; call 0x46A00)
        push    0xC0000000
        push    0xC1600000
        push    0
        lea     ecx, [esp + 0x7C]
        call    0x46A70
        mov     edx, [esp + 0x20]       # the label itself (retail: lea edx,[esp+0x30], the copy)
        jmp     2f
        .fill   0x6C322 - 0x6C245 - 4 - (. - _start), 1, 0xCC
condense:
        .float  0.55                    # CONDENSE: EDGE at 0.55 of its width sits inside the chip like QB or 51
2:                                      # = 0x6C322, retail: lea ecx,[esp+0x70]; call 0xF1C70 (draw)
