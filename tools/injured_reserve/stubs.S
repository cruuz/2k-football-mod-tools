/* Modern franchise injured reserve (b780 IR1): the sites that are not plain jumps to a C entry. EXPERIMENTAL.
   ir_config is the Studio-filled table at the end of the blob (nfl2k5_injured_reserve.CONFIG_FIELDS). */
    .intel_syntax noprefix
    .text
    .globl ir_save_stub, ir_load_stub, ir_config, ir_ring_evict

/* 0x2D09FD in the franchise front-office writer, right after its injured reserve loop: "mov esi, 0xE3CC40", 5 bytes,
   replaced by "call ir_save_stub". ebp is the front-office buffer. */
ir_save_stub:
    pushfd
    pushad
    push ebp
    call ir_save_ext
    add esp, 4
    popad
    popfd
    mov esi, 0x00E3CC40
    ret

/* 0x2D0F70 in the front-office loader, right after its injured reserve loop: "mov dword ptr [esp + 0x10], 0", 8 bytes,
   replaced by "call ir_load_stub" and three nops. ebp is the front-office buffer. */
ir_load_stub:
    pushfd
    pushad
    push ebp
    call ir_load_ext
    add esp, 4
    popad
    popfd
    mov DWORD PTR [esp + 0x14], 0
    ret

/* 0x2BFE56, the transaction ring's wrap in 0x2BFDF0. Retail zeroes the cursor, so the next transaction overwrites
   row 0; if row 0 is a trade (kind 7) it is lost. Preserve the trade by copying row 0 to the first non-trade row, then
   clear the cursor so the next write overwrites row 0. The ring stays at 600 rows and the cursor stays in bounds.
   All registers and flags are preserved; the cave's ret 0x10 replaces the fall-through ret at 0x2BFE60. */
ir_ring_evict:
    pushfd
    pushad
    mov edx, [0x00E3F070]              /* row 0's packed word */
    and edx, 0x1f
    cmp edx, 7                         /* TRADE_TXN */
    jne .Lring_zero
    mov ecx, 1
.Lring_scan:
    lea eax, [ecx + ecx*2]
    mov eax, [eax*4 + 0x00E3F070]
    and eax, 0x1f
    cmp eax, 7
    jne .Lring_copy
    inc ecx
    cmp ecx, 600
    jb .Lring_scan
.Lring_zero:
    xor eax, eax
    jmp .Lring_store
.Lring_copy:
    lea eax, [ecx + ecx*2]
    lea edx, [eax*4 + 0x00E3F070]
    mov eax, [0x00E3F070]
    mov [edx], eax
    mov eax, [0x00E3F074]
    mov [edx + 4], eax
    mov eax, [0x00E3F078]
    mov [edx + 8], eax
    xor eax, eax
.Lring_store:
    mov [0x00E3F06C], eax
    popad
    popfd
    ret 0x10

    .balign 16
ir_config:
    .long 0x434D5249                    /* +0  "IRMC" */
    .long 1                             /* +4  version */
    .long 0                             /* +8  the store (owned writable data) */
    .long 0                             /* +12 flags */
    .long 0, 0, 0, 0                    /* +16 reserved */

/* The cap forecast uses EAX=club and ECX=slot. Its native scratch frame includes our return address. */
    .text
    .globl ir_display_count_stub, ir_display_player_stub, ir_unknown_status
ir_display_count_stub:
    push ecx
    push eax
    mov ecx, eax
    call ir_display_count
    mov edx, eax
    pop eax
    pop ecx
    ret
ir_display_player_stub:
    push ecx
    push eax
    mov edx, ecx
    mov ecx, eax
    call ir_display_player
    mov esi, eax
    pop eax
    pop ecx
    cmp esi, [esp+0x40]
    ret

/* Native 0x13E190 has no diagnosis row for unspecified real-world injuries. Keep these players
   Out while their injury clock runs, including after the weekly status recalculation. */
ir_unknown_status:
    xor eax, eax
    test word ptr [edi+0x28], 0x3ff
    jnz 1f
    cmp byte ptr [edi+0x23], 0
    jns 1f
    test dword ptr [edi+0x20], 0x3fc00000
    jz 1f
    mov al, 4
1:
    pop edi
    pop ecx
    ret
