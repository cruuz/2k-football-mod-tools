/* Franchise Super Bowls LXVI to LXX in their own stadiums (USA retail XBE), b81.
 * Site: 0x1332E8 "mov ebp, 0xE79550" (the code "s45" for season index 5 and later) in 0x1332B0, now "jmp sites".
 * The roster has one stadium row for all of those seasons. Before the game looks the row up, this fills it from the
 * table for the season: strings, capacity, roof, surface and climate, and asks for that row's own code. Index 10 and
 * later (and any other index sent here) gets the original row back, so the order of seasons does not matter.
 * Only a row with one of the six codes whose strings lie in one 132-byte block is written; anything else (a roster
 * with another layout) is left alone and plays at "s45" as before.
 * EAX is the season index. EBX, ESI, EDI are set by the game after 0x1332ED; EAX, ECX, EDX are free there.
 * Built by tools/nfl2k5_cpu_ai_assemble.py into mod_editor/core/nfl2k5_super_bowl_sites_code.py */
.intel_syntax noprefix
.text
.global sites, codes, table
.set ROSTER, 0xb72918
.set ENTRY, 256
sites:
    lea ecx, [eax-5]
    cmp ecx, 5
    jbe 1f
    mov ecx, 5
1:  shl ecx, 8
    lea ebp, [ecx+table]
    mov edx, [ROSTER]
    mov ebx, [edx+0x10]
    mov esi, [edx+0x14]
    test ebx, ebx
    jle 9f
2:  mov edi, [esi+0xc]
    test edi, edi
    jz 4f
    xor ecx, ecx
3:  mov eax, [edi]
    cmp eax, [codes+ecx*8]
    jne 5f
    mov eax, [edi+4]
    cmp eax, [codes+ecx*8+4]
    je 6f
5:  inc ecx
    cmp ecx, 6
    jb 3b
4:  add esi, 0x80
    dec ebx
    jnz 2b
    jmp 9f
6:  mov ebx, [esi]                           /* the row's string block */
    mov eax, [esi+8]
    sub eax, ebx
    cmp eax, 130
    ja 9f
    mov eax, [esi+0xc]
    sub eax, ebx
    cmp eax, 130
    ja 9f
    mov eax, [esi+0x10]
    sub eax, ebx
    cmp eax, 130
    ja 9f
    mov eax, [esi+0x14]
    sub eax, ebx
    cmp eax, 130
    ja 9f
    je 7f
    cmp ecx, 5                               /* the original row's empty label is the last two bytes of the block */
    je 9f
7:  mov edx, esi
    lea esi, [ebp+8]
    mov edi, ebx
    mov ecx, 33
    rep movsd
    lodsd
    add eax, ebx
    mov [edx], eax
    lodsd
    add eax, ebx
    mov [edx+8], eax
    lodsd
    add eax, ebx
    mov [edx+0xc], eax
    lodsd
    add eax, ebx
    mov [edx+0x10], eax
    lodsd
    add eax, ebx
    mov [edx+0x14], eax
    lodsd
    mov [edx+4], eax
    lodsd
    mov [edx+0x18], eax
    lodsd
    mov [edx+0x1c], eax
    lea edi, [edx+0x28]
    mov ecx, 21
    rep movsd
    jmp 8f
9:  mov ebp, 0xe79550
8:  mov eax, 0x1332ed
    jmp eax
.balign 8
codes:                                       /* h45 h46 h47 h49 h40 s45 */
    .short 0x68, 0x34, 0x35, 0, 0x68, 0x34, 0x36, 0, 0x68, 0x34, 0x37, 0
    .short 0x68, 0x34, 0x39, 0, 0x68, 0x34, 0x30, 0, 0x73, 0x34, 0x35, 0
.balign 16
table:
