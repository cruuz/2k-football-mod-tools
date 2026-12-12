# rookie faces (b778-rh1, extended by b778-rh2 and b779-rf3): replaces the class generator's skin/face draw and its
# weight/height draw (0xE67EA..0xE6923) and portrait pick (0xE7019..0xE7120, incl. 9 bytes of padding) in FUN_000e6780,
# tables + code in the retail range table at 0x4F4F40.
# b779-rf3: region A also replaces the retail weight/height roll (0xE686E..0xE6923: each uniform and independent between
# the position's two template records) with a per-position table (nflverse combine, see BODY in nfl2k5_rookie_faces.py):
# value = lo + (c * S) >> 10, S = the sum of three random bytes (a bell from -3 to +3 sd); weight and height share one of
# their three bytes (correlation 1/3); weight only: 1 prospect in 64 adds 384 to S (a heavy outlier, centred on +3 sd).
# The generic head-shape draw moved here from region D, which now down-weights each row's last 5/16 (the review's
# plainest/ugliest faces): a first draw that lands there is redrawn once.
# b780 GEN1: a rare surname's first name comes from rarefirst (end of region C, called from region D), which skips a
# full name a player on the roster already carries.
# b81 rookie-faces (the owner, 11/25: "the ugly draft prospect faces are still way too common ... The ugly faces should
# be very rare"): a row's word now counts only its ordinary faces; its homely / ugly / extreme tail (the review's order puts them
# last) lies past them, up to the next row's first id (a sentinel word follows the last row), and only a rare-face
# prospect (RAREK in 256, one byte per prospect) draws there. The last third of a row's hanging-hair faces (where its
# homely and ugly ones sit) is left to the rare-face prospects too, for the first TRIES - LASTTRIES draws. Region C's pick
# does both; NICK0..BUCKETS moved down to make room for the sentinel. The college bands and the draft number flag are retail code
# immediates the Python module writes (COLLEGE_BANDS, NUMBER_VA); they are not assembled here.
# Linked at 0xE67EA: as --32; ld -m elf_i386 -Ttext=0xE67EA; objcopy -O binary.
.intel_syntax noprefix
.set D, 0x4F4F40
.set ROSTER, 0xB72918
.set RNG, 0xE5FCA0
.set RAND, 0x48B50
.set RESUME, 0xE6923       # first retail instruction after the weight/height roll
.set POS, D+0x00
.set FIRSTBAND, D+0x14
.set LASTCODE, D+0x34
.set SIG, D+0x38
.set TCB, D+0x58
.set TCO, D+0x5C
.set RFIRST0, D+0x5D      # u16: pool index of the rare first names (4 per rare surname; = count when none)
.set NICK0, D+0x5F       # b81 rookie-faces: NICK0..BUCKETS moved down (were 0x60, 0x62, 0x63, 0x65, 0x68)
.set NICKMASK, D+0x61
.set RS0, D+0x62          # u16: pool index of the 3 rare surnames (2 East, then 1 South); 0x8000 = off
.set CANARY, D+0x64
.set BUCKETS, D+0x66      # 24 rows: tone 0..5 x build, then East x build, South x build: u16 start, u16 ordinary count |
                          # hanging << 9; then u16 = the id after the last row (each row's rare tail ends at the next start)
.set LASTBITS, D+0xC8
.set TABLE_END, D+0x142
.set TONES, D+0x11        # tone of the East (0x11) / South (0x12) rows
.set LEANMAX, 74          # weight - 150 <= 74: lean (< 225 lb)
.set HEAVYMIN, 125        # weight - 150 >= 125: heavy (>= 275 lb)
.set TRIES, 48            # b81 rookie-faces: 48 (was 24)
.set RAREK, 4             # b81 rookie-faces: rare-face prospects, 4 in 256 (1.6 %)
.set LASTTRIES, 8         # the last 8 tries take any face they draw, an ordinary prospect's from his ordinary faces and
                          # the first half of the rare tail (homely first, so mostly homely; it reaches some faces
                          # labelled ugly in 11 rows): a row whose ordinary faces are all worn (a fully generated league)
                          # gives one of those before a face a player already wears
.set OUTK, 4            # heavy outlier: 4 in 256 prospects (1.6 %)
.set OUTADD, 384
.set BLUEK, 10           # b779-rf3 blue-chip prospects: 10 in 256 (3.9 %); unused since b81 league-aging's grade roll
.set FRAND, 0x48B90       # float rand [0, 1) (ecx = generator)
.set FTOI, 0xE3F10        # float (stack) -> int, ret 4
.set GETTAB, 0x4F4CB4     # rating getter/setter table (stride 0x14, setter at -4)
.set GETEND, 0x4F4EF8
.set GRADEW, 0x4E696C     # .rdata 0.25f (a retail literal read by 186 sites): b81 league-aging's per-rating weight of the roll
.set HALF, 0x4E4184       # .rdata 0.5f         # +3 sd on S (sd of S = 128, the table's c = 8 sd)
.set COLLEGE_TOTAL, 6936   # b780 GEN1 Q84: the sum of the college weights n * n
.set JERSEY_MIN, 0x521B90  # u32 per position: the bottom of his jersey range (FUN_002BD260)
.set JERSEY_WALK, 0x2BD2FD # FUN_002BD260: back to its walk's stop test
.set HAIRPTR, D+0x1F4      # b780 GEN1 Q81: the rookie hair helper (nfl2k5_rookie_faces_hair), 0 when not installed

.text
.globl _start
_start:
regionA:
    jmp body
rndmod:                             # ecx = n -> edx = rand() % n (clobbers eax, ecx)
    push ecx
    call rnd
    pop ecx
    xor edx, edx
    div ecx
    ret
rnd:
    mov ecx, RNG
    jmp RAND
findname:                           # eax = name pointer, ebx = &entries[0].field, ecx = count -> edi = index (count if absent)
    xor edi, edi
1:  cmp edi, ecx
    jae 2f
    cmp [ebx+edi*8], eax
    je 2f
    inc edi
    jmp 1b
2:  ret
inuse:                              # ax = portrait id -> ZF=1 when a roster player already has it; keeps eax
    mov ecx, [ebp]
    mov edx, [ebp+4]
3:  test ecx, ecx
    jz 4f
    cmp [edx+6], ax
    je 5f
    add edx, 0x54
    dec ecx
    jmp 3b
4:  or ecx, 1
5:  ret
nickfix:                            # edi = first-name index, ecx = count. nickname run [NICK0, RFIRST0): keep 1 in NICKMASK+1;
    movzx eax, word ptr [NICK0]     # rare first names [RFIRST0, count): never from an ordinary draw. Redraw from [0, NICK0).
    cmp edi, eax
    jb 7f
    cmp edi, ecx
    jae 7f
    cmp di, [RFIRST0]
    jae 6f
    call rnd
    test al, [NICKMASK]
    jz 7f
6:  movzx ecx, word ptr [NICK0]
    call rndmod
    mov edi, edx
    mov eax, [ebx+edi*8]
    mov [esi+0x10], eax
7:  ret
draw:                               # eax = 4 random bytes x0..x3, cl = lo, ch = c -> eax = lo + (c * S) >> 10,
    push eax                        # S = x0 + x1 + x2, + 384 when x3 < OUTK (the height call forces x3 = 0xFF)
    movzx edx, ah
    movzx eax, al
    add eax, edx
    movzx edx, byte ptr [esp+2]
    add eax, edx
    cmp byte ptr [esp+3], OUTK
    jae 27f
    add eax, OUTADD
27: pop edx
    movzx edx, ch
    imul eax, edx
    shr eax, 10
    movzx ecx, cl
    add eax, ecx
    ret
bodytab:                            # per position 0..16: weight lo (lb - 150), weight c, height lo (in), height c
    .byte  40,  80, 70, 14    #  0 QB
    .byte   0, 122, 66, 18    #  1 K
    .byte  22, 108, 69, 16    #  2 P
    .byte   9, 111, 67, 17    #  3 WR
    .byte  18,  65, 68, 12    #  4 CB
    .byte  29,  68, 68, 13    #  5 FS
    .byte  29,  68, 68, 13    #  6 SS
    .byte  26,  95, 66, 13    #  7 HB
    .byte  64,  81, 69, 11    #  8 FB
    .byte  77,  61, 73, 11    #  9 TE
    .byte  55,  74, 69, 13    # 10 OLB
    .byte  57,  73, 69, 13    # 11 ILB
    .byte 136,  52, 73,  9    # 12 C
    .byte 135,  81, 74,  8    # 13 G
    .byte 130,  93, 75,  9    # 14 T
    .byte 113, 119, 72, 10    # 15 DT
    .byte  75,  78, 72, 11    # 16 DE
body:                               # esi = prospect (his template's position at +0x35), ebx/ebp = templates (kept)
    movzx edi, byte ptr [esi+0x35]
    lea edi, [bodytab+edi*4]
    call rnd
    push eax                        # x0..x2 = weight, x3 = the outlier coin
    mov cx, [edi]
    call draw
    mov [esi+0x2a], al              # weight - 150
    call rnd
    pop edx
    shl eax, 8
    mov al, dl                      # height bytes: the weight's x0 (shared), two new ones
    or eax, 0xFF000000              # no height outlier
    mov cx, [edi+2]
    call draw
    mov [esi+0x2b], al              # height, inches
    push 7                          # generic head shape 0..6 (was at the end of region D)
    pop ecx
    call rndmod
    add edx, edx
    and byte ptr [esi+0x22], 0xF1
    or [esi+0x22], dl
    jmp 28f
regionA_end:
    .fill 0xE6923 - 0xE67EA - (regionA_end - regionA), 1, 0xCC
28:
    .fill 0xE6D51 - 0xE6923, 1, 0
regionC:                            # b779-rf3: the rating loop (29 getter/setter pairs at 0x4F4CB4, retail semantics:
    call gearsetup                  # value = b + r * (a - b) between the two templates) with r from qrand, then the
40: mov ecx, ebx                    # three capped rolls (consistency, aggressiveness, composure) as one small loop
    call [edi]
    mov [esp+0x1c], eax
    fild dword ptr [esp+0x1c]
    fstp dword ptr [esp+0x10]       # a (template A)
    mov ecx, ebp
    call [edi]
    mov [esp+0x1c], eax
    fild dword ptr [esp+0x1c]
    fstp dword ptr [esp+0x1c]       # b (template B)
    mov ecx, RNG
    call qrand
    fld dword ptr [esp+0x10]
    fsub dword ptr [esp+0x1c]
    push ecx
    fmulp st(1), st
    fadd dword ptr [esp+0x20]
    fstp dword ptr [esp]
    call FTOI
    mov dl, al
    mov ecx, esi
    call [edi-4]
    add edi, 0x14
    cmp edi, GETEND
    jl 40b
    push 1                          # aggressiveness +0x51 and (b81 #47) Durability +0x3B at cofs - 1 on their own draw:
    pop edi                         # b + (a - b) * r16 >> 16, a and b capped at 100 (retail: the same in x87). b81 #47g:
41: movzx edx, byte ptr [cofs-1+edi] # composure and consistency follow the grade (the rating loop), as on the real roster
    push edx
    movsx eax, byte ptr [ebx+edx]
    cmp eax, 100
    jl 42f
    push 100
    pop eax
42: movsx ecx, byte ptr [ebp+edx]
    cmp ecx, 100
    jl 43f
    push 100
    pop ecx
43: sub eax, ecx
    push ecx
    push eax
    call rnd
    movzx eax, ax
    pop edx
    imul eax, edx
    sar eax, 16
    pop ecx
    add eax, ecx
    pop edx
    mov [esi+edx], al
    dec edi
    jns 41b
    mov byte ptr [esi+8], 6         # retail (the record's type byte, the college pick's first instruction)
    jmp collegepick                 # b780 GEN1 Q84
qsetup:                             # b81 league-aging: one grade g per prospect, a float in the frame's free slot
    mov ecx, RNG                    # [esp+0x14] (b779-rf3's blue-chip flag slot; a high grade is the blue-chip now)
    call FRAND
    fstp dword ptr [esp+4+0x14]
    mov edi, GETTAB
    ret
qrand:                              # b81 league-aging: st0 = g + GRADEW (u - g), u = FRAND: every rating of a prospect sits
    call FRAND                      # near his one grade, so a class has real stars and busts (b779-rf3 drew each rating on
    fsub dword ptr [esp+4+0x14]     # its own: the overall averaged out, a class's spread was half the real one and its best
    fmul dword ptr [GRADEW]         # rookie 4-8 under the starters' median). A convex mix of g and u stays inside [0, 1):
    fadd dword ptr [esp+4+0x14]     # no clamp. qsetup + qrand keep b779-rf3's 42 bytes (20 + 20, a fill byte and cofs - 1),
                                    # so cofs and every later label keep their addresses.
    ret
    .fill 41 - (. - qsetup), 1, 0xCC
    .byte 0x3B                      # b81 #47: cofs - 1 = Durability (corr(Durability, overall) of generated rookies was
                                    # +0.75..+0.92 under the grade roll, real roster +0.05..+0.20)
cofs:
    .byte 0x51, 0x4E, 0x50          # b81 #47g: aggressiveness first; composure and consistency are no longer drawn here
                                    # (real 2026 roster corr with overall +0.44..+0.71 and +0.62..+0.84; the own draw gave
                                    # generated rookies +0.11..+0.36); aggressiveness (real +0.14..+0.63) keeps its draw
taken:                              # b780 GEN1: eax = a first-name string -> CF = 1 when another player on the roster
    push ecx                        # has it with this prospect's surname string ([esi+0x14]); keeps every register
    push edx
    mov ecx, [ebp]
    mov edx, [ebp+4]
75: cmp [edx+0x10], eax
    jne 76f
    cmp edx, esi
    je 76f
    push eax
    mov eax, [edx+0x14]
    cmp eax, [esi+0x14]
    pop eax
    stc
    je 77f
76: add edx, 0x54
    loop 75b
    clc
77: pop edx
    pop ecx
    ret
rarefirst:                          # b780 GEN1, called from region D: eax = rare surname 0..2 -> [esi+0x10] = one of its
    push edx                        # four first names, (weight ^ height) & 3 first (the body region A rolled), then the
    push ebx                        # next ones while a player on the roster already has that full name ("Raj Patel"
    mov ecx, [esi+0x2a]             # twice in one class); the fourth try is taken as it is. Keeps ebx, edx, esi, ebp.
    xor cl, ch
    and ecx, 3
    lea ebx, [eax*4]
    push 4
    pop edi
50: lea eax, [ebx+ecx]
    add ax, [RFIRST0]
    mov edx, [ebp+0x54]
    mov eax, [edx+eax*8]            # the candidate's pool string
    dec edi
    jz 53f
    call taken
    jnc 53f
    inc ecx
    and ecx, 3
    jmp 50b
53: mov [esi+0x10], eax
    pop ebx
    pop edx
    ret
namefix:                            # b780 GEN1 Q85, called from region B (edi = first-name index, ebx = the pool's first
    call nickfix                    # names): nickfix, then while another player on the roster has this full name, another
    push 4                          # ordinary first name (at most four redraws; then the name stands)
73: mov eax, [esi+0x10]
    call taken
    jnc 74f
    dec dword ptr [esp]
    js 74f
    movzx ecx, word ptr [NICK0]
    call rndmod
    mov edi, edx
    mov eax, [ebx+edi*8]
    mov [esi+0x10], eax
    jmp 73b
74: pop ecx
    ret
dlwrap:                             # b780 GEN1 Q83, from the jersey walk at 0x2BD2F7 when the next number passed his range's
    cmp esi, 100                    # top (eax = position * 4): a DT or DE walking up from his own 90s number keeps going
    jae 71f                         # to 99 before the retail wrap to the bottom of his range
    cmp esi, 91
    jb 71f
    cmp eax, 15 * 4
    jae 72f
71: mov esi, [eax+JERSEY_MIN]
72: jmp JERSEY_WALK
gearsetup:                          # b780 GEN1 Q82: the face mask from any of the position's four templates (the tier's
    call rnd                        # own pair gave his tier away: 16 of 17 positions' tiers wear different masks), the
    shr eax, 30                     # retail helmet bit (+0x0C bit 6: mask 15 and up) after it; then the grade setup
    movzx ecx, byte ptr [esi+0x35]
    lea eax, [eax+ecx*4]            # template row 4 * position + k
    mov ecx, [ROSTER]
    cmp eax, [ecx+8]
    jae 70f
    imul eax, eax, 0x54
    add eax, [ecx+0xC]
    mov eax, [eax+0x20]
    xor eax, [esi+0x20]
    and eax, 0x7C00
    xor [esi+0x20], eax
    mov eax, [esi+0x20]
    and eax, 0x7C00
    cmp eax, 15 << 10
    setae al
    shl al, 6
    and byte ptr [esi+0x0C], 0x3F
    or [esi+0x0C], al
70: jmp qsetup
pick:                               # b81 rookie-faces, region D's draw: ecx = the row's ordinary faces, bh = 0xFF for a
    push ecx                        # rare-face prospect, bl = tries left, edi = the row -> edx = index in the row,
    movzx eax, word ptr [edi+4]     # CF = 1: draw again. Keeps ecx, ebx, esi, edi, ebp.
    sub ax, [edi]                   # the whole row, rare tail included (up to the next row's first id)
    test bh, bh
    js 88f                          # a rare-face prospect draws from the whole row
    cmp bl, LASTTRIES + 1
    jnc 90f                         # an ordinary prospect from his ordinary faces, and in the last tries also from the
    add eax, ecx                    # first half of the rare tail (homely first)
    shr eax, 1
88: xchg eax, ecx
90: call rndmod
    cmp edx, [esp]
    jae 92f                         # in the rare tail: keep (CF = 0)
    mov al, LASTTRIES
    cmp al, bl
    jae 92f                         # the last tries keep any face
    movzx eax, byte ptr [edi+3]
    shr eax, 1                      # hanging-hair faces (first in the row, plainest last)
    imul ecx, eax, 11
    shr ecx, 5                      # their last (11 * hanging) >> 5 hold the homely and ugly ones
    sub eax, edx
    dec eax
    cmp eax, ecx                    # CF = 1: in that last third
    sbb eax, eax
    xor al, bh
    shl al, 1                       # CF = 1: an ordinary prospect in that third, or a rare-face prospect outside it
92: pop ecx
    ret
regionC_end:
    .fill 0xE6F56 - 0xE6D51 - (regionC_end - regionC), 1, 0xCC
29:
collegetab:                         # b780 GEN1 Q84 (replaces the retail college pick 0xE6F56..0xE7019): a 4-bit weight n per
                                    # college row, low nibble first; weight n * n, fitted to the 2026 roster's colleges
    .byte 0x7b, 0x6a, 0x89, 0x57, 0x87, 0xb8, 0x7d, 0x58, 0xcf, 0x87, 0x67, 0x57, 0x97, 0xb8, 0xc7, 0x8a
    .byte 0x98, 0x78, 0x87, 0x56, 0x64, 0x13, 0x43, 0x73, 0x74, 0x77, 0x63, 0x22, 0x53, 0x43, 0x22, 0x42
    .byte 0x33, 0x56, 0x63, 0x25, 0x27, 0x49, 0xab, 0x77, 0x67, 0x9a, 0xa6, 0x9e, 0xc9, 0x8e, 0x0b, 0xa8
    .byte 0x6a, 0x35, 0x44, 0x63, 0x39, 0x34, 0x44, 0x13, 0x5c, 0x24, 0x23, 0x42, 0x24, 0x22, 0x33, 0x13
    .byte 0x32, 0x15, 0x22, 0x11, 0x12, 0x32, 0x22, 0x21, 0x21, 0x22, 0x43, 0x23, 0x12, 0x14, 0x21, 0x21
    .byte 0x22, 0x23, 0x14, 0x12, 0x51, 0x22, 0x12, 0x21, 0x2a, 0x22, 0x14, 0x22, 0x21, 0x01, 0x21, 0x62
    .byte 0x22, 0x32, 0x13, 0x32, 0x22, 0x21, 0x22, 0x23, 0x11, 0x22, 0x54, 0x23, 0x22, 0x32, 0x12, 0x22
    .byte 0x54, 0x11, 0x13, 0x32, 0x12, 0x22, 0x21, 0x63, 0x24, 0x22, 0x22, 0x23, 0x13, 0x31, 0x22, 0x23
    .byte 0x23, 0x21, 0x12, 0x11, 0x11
collegepick:                        # from region C's tail: a college row by weight -> eax = its record (0 past the table)
    call rnd
    mov ecx, COLLEGE_TOTAL
    mul ecx                         # edx = rand * TOTAL >> 32, uniform in [0, TOTAL)
    xor edi, edi
60: mov eax, edi
    shr eax, 1
    movzx eax, byte ptr [collegetab+eax]
    jnc 61f
    shr eax, 4
61: and eax, 15
    imul eax, eax
    sub edx, eax
    jb 62f
    inc edi
    jmp 60b
62: mov ecx, [ROSTER]
    xor eax, eax
    cmp edi, [ecx+0x20]
    jae 63f
    mov eax, [ecx+0x24]
    lea eax, [eax+edi*8]
63:
regionE_end:
    .fill 0xE7019 - 0xE6F56 - (regionE_end - collegetab), 1, 0xCC
regionB:
    mov [esi], eax                  # college (retail store)
    mov ebp, [ROSTER]
    mov ebx, [ebp+0x54]
    mov ecx, [ebp+0x50]
    add ebx, 4                      # surnames first: code term, and the index for the rare check
    mov eax, [esi+0x14]
    call findname
    mov [esp+0x14], edi
    xor edx, edx
    cmp edi, ecx
    jae 12f
    mov eax, edi
    shr eax, 2
    movzx eax, byte ptr [LASTBITS+eax]
    mov ecx, edi
    and ecx, 3
    add ecx, ecx
    shr eax, cl
    and eax, 3
    movsx edx, byte ptr [LASTCODE+eax]
    mov ecx, [ebp+0x50]
12: mov [esp+0x10], edx
    sub ebx, 4
    mov eax, [esi+0x10]
    call findname
    call namefix                    # b780 GEN1 Q85: nickfix + the same-full-name check
    mov eax, [ebx]                  # canary: an older save carries its own pool (no first-name term, no rare groups)
    mov ax, [eax]
    cmp ax, [CANARY]
    jne 9f
    mov eax, edi
    shl eax, 5
    movzx ecx, word ptr [NICK0]
    xor edx, edx
    div ecx
    cmp eax, 31
    ja 13f
    movsx edx, byte ptr [FIRSTBAND+eax]
    add [esp+0x10], edx
    jmp 13f
9:  or dword ptr [esp+0x14], -1
13: movzx eax, byte ptr [esi+0x35]  # position
    cmp eax, 16
    ja 14f
    movsx eax, byte ptr [POS+eax]
    add [esp+0x10], eax
14: mov eax, [esp+0x10]
    add eax, 128
    sar eax, 3
    jns 15f
    xor eax, eax
15: cmp eax, 31
    jbe 16f
    mov al, 31
16: movzx edi, byte ptr [SIG+eax]
    call rnd
    movzx eax, al
    cmp eax, edi
    sbb edi, edi                    # -1 Black, 0 other
    call rnd                        # tone: Black 1..5 by TCB, other 0..1 by TCO
    mov edx, OFFSET TCO
    xor ecx, ecx
    inc ecx
    xor ebx, ebx
    test edi, edi
    jz 17f
    mov edx, OFFSET TCB
    mov cl, 4
    inc ebx
17: cmp al, [edx]
    jb 18f
    inc ebx
    inc edx
    dec ecx
    jnz 17b
18: movzx eax, byte ptr [esi+0x2a]  # build from his weight
    xor edx, edx
    cmp al, LEANMAX
    jbe 19f
    inc edx
    cmp al, HEAVYMIN
    jb 19f
    inc edx
19: jmp regionD
regionB_end:
    .fill 0xE7120 - 0xE7019 - (regionB_end - regionB), 1, 0xCC
    .fill 0x2BD2F7 - 0xE7120, 1, 0
dlhook:                             # b780 GEN1 Q83: FUN_002BD260's wrap (mov esi, [eax+0x521B90]) -> dlwrap
    jmp dlwrap
    nop
    .fill TABLE_END - 0x2BD2FD, 1, 0
regionD:                            # ebx = tone, edx = build
    mov [esp+0x10], ebx             # the tone written to the skin bits
    mov eax, [esp+0x14]             # a rare surname? (-1 on an older pool)
    sub ax, [RS0]
    cmp eax, 3
    jae 20f
    xor ecx, ecx                    # group: East for the first two, South for the third
    cmp al, 2
    setae cl
    mov bl, [TONES+ecx]
    mov [esp+0x10], ebx
    lea ebx, [ecx+6]                # rows 18..23
    call rarefirst                  # first name: pool[RFIRST0 + 4 * rare + ((weight ^ height) & 3)], the next free one
                                    # (b780: was the college's low bits, which barely vary: one surname kept one name)
20: lea edi, [ebx+ebx*2]
    add edi, edx
    lea edi, [BUCKETS+edi*4]
    call rnd                        # b81 rookie-faces: one byte per prospect, RAREK in 256 may get a rare face (bh = 0xFF)
    cmp al, RAREK
    push TRIES
    pop ebx
    sbb bh, bh
22: movzx ecx, word ptr [edi+2]
    and ch, 1                       # the row's ordinary faces (9 bits)
    call pick                       # edx = index, ecx = ordinary faces; CF = 1: draw again
    jc 26f
    cmp bl, TRIES                   # first draw in the last 5/16 of the ordinary faces (the plainest): draw again
    jne 25f
    lea eax, [ecx+ecx*4]
    shr eax, 4
    sub ecx, eax
    cmp edx, ecx
    jae 26f
25: mov [esp+0x14], edx
    movzx eax, word ptr [edi]
    add eax, edx
    call inuse
    jnz 23f
26: dec bl
    jnz 22b
23: mov [esi+6], ax
    mov ecx, [HAIRPTR]              # b780 GEN1 Q81: his hair style from the face (+0x0D) when the rookie hair helper
    jecxz 81f                       # is installed (Hair styles on): ax = the portrait id
    call ecx
81: mov ecx, [esi+0x18]             # skin bits 7-9 = tone, Dreads = hanging face
    and ecx, 0xFFFFFC7E
    mov eax, [esp+0x10]
    shl eax, 7
    or ecx, eax
    movzx eax, byte ptr [edi+3]
    shr eax, 1
    cmp [esp+0x14], eax
    jae 24f
    inc ecx
24: mov [esi+0x18], ecx
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 8
    ret 4
regionD_end:
    .fill D + 0x1F4 - TABLE_END - (regionD_end - regionD), 1, 0xCC
hairptr:
    .long 0                         # b780 GEN1 Q81: written by the build when the rookie hair helper is installed
