/* Assembly stubs & read-only config for s47comp_picks (WISH W1).
 * Lives strictly on RX code page 0x1546000; zero writes ever target this page. */

.intel_syntax noprefix

.section .text.config, "ax"
.globl comp_config
.align 4
comp_config:
    .long 0x434B5043    /* magic "CPKC" */
    .long 1             /* version */
    .long 0x01547000    /* state pointer (filled by Studio installer) */
    .long 0             /* flags */

.section .text.stubs, "ax"

/* ---- 1. new_franchise @ 0x13EF93 (replaces: mov ecx, 0xe5fca0) ---- */
.globl comp_new_franchise_stub
comp_new_franchise_stub:
    pushad
    pushfd
    call comp_on_new_franchise
    popfd
    popad
    mov ecx, 0x00e5fca0
    ret

/* ---- 2. resign_end @ 0x323720 (6 B jmp; replaces: sub esp,0xc; push esi; xor esi,esi) ---- */
.globl comp_resign_end_stub
comp_resign_end_stub:
    pushad
    pushfd
    call comp_capture_ufas
    popfd
    popad
    sub esp, 0xc
    push esi
    xor esi, esi
    mov eax, 0x00323726
    jmp eax

/* ---- 3. draft_start @ 0x2484E9 (replaces: call 0x325a30) ---- */
.globl comp_draft_start_stub
comp_draft_start_stub:
    pushad
    pushfd
    call comp_on_draft_start
    popfd
    popad
    mov eax, 0x00325a30
    jmp eax

/* ---- 4. draft_rollover @ 0x248538 (replaces: call 0x31e430) ---- */
.globl comp_draft_rollover_stub
comp_draft_rollover_stub:
    mov eax, 0x0031e430
    call eax
    pushad
    pushfd
    call comp_on_draft_rollover
    popfd
    popad
    ret

/* ---- 5. on_clock @ 0x3254D0 (5 B jmp; returns club pointer via 0xc4c50) ---- */
.globl comp_on_clock_stub
comp_on_clock_stub:
    mov eax, dword ptr [0x00e3c0a8]     /* round */
    mov ecx, dword ptr [0x00e3c0a4]     /* pick */
    cmp eax, 2
    jl .Lon_clock_retail
    cmp eax, 7
    jge .Lon_clock_retail
    cmp ecx, 32
    jl .Lon_clock_retail
    push edx
    mov edx, ecx
    mov ecx, eax
    call comp_owner_for                 /* fastcall(round, pick) -> eax = club_idx */
    pop edx
    mov ecx, eax
    mov eax, 0x000c4c50
    jmp eax
.Lon_clock_retail:
    shl eax, 5
    movzx ecx, byte ptr [eax + ecx + 0x00e3c0b4]
    mov eax, 0x000c4c50
    jmp eax

/* ---- 6. next_pick_bound @ 0x325A56 (replaces: call 0xc4be0) ---- */
.globl comp_picks_in_cur_round_stub
comp_picks_in_cur_round_stub:
    push ecx
    push edx
    mov eax, 0x000c4be0
    call eax
    push eax                            /* save base team count (32) */
    mov ecx, dword ptr [0x00e3c0a8]     /* current round */
    call comp_round_count
    pop ecx
    add eax, ecx
    pop edx
    pop ecx
    ret

/* ---- 7. ticker_bound_1/2 @ 0x324CF5, 0x324DB9 (replaces: call 0xc4be0; ebp = ticker round) ---- */
.globl comp_picks_in_ticker_round_stub
comp_picks_in_ticker_round_stub:
    push ecx
    push edx
    mov eax, 0x000c4be0
    call eax
    push eax
    mov ecx, ebp                        /* ticker round 0..6 */
    call comp_round_count
    pop ecx
    add eax, ecx
    pop edx
    pop ecx
    ret

/* ---- 8. ticker_owner @ 0x324D82 (8 B; replaces: movzx ecx, byte [eax+edi+0xe3c0b4]) ---- */
.globl comp_ticker_owner_stub
comp_ticker_owner_stub:
    cmp edi, 32
    jl .Lticker_owner_retail
    cmp ebp, 2
    jl .Lticker_owner_retail
    cmp ebp, 7
    jge .Lticker_owner_retail
    push eax
    push edx
    mov ecx, ebp
    mov edx, edi
    call comp_owner_for
    mov ecx, eax
    pop edx
    pop eax
    ret
.Lticker_owner_retail:
    movzx ecx, byte ptr [eax + edi + 0x00e3c0b4]
    ret

/* ---- 9. ticker_item_fmt @ 0x324D9F (replaces: mov edx, 0xea3bf0; edi = 1-based pick) ---- */
.globl comp_ticker_item_fmt_stub
comp_ticker_item_fmt_stub:
    mov edx, 0x00ea3bf0
    cmp edi, 33
    jl .Lticker_fmt_done
    mov edx, offset comp_str_ticker_item
.Lticker_fmt_done:
    ret

/* ---- 10. ticker_round_fmt @ 0x324E39 (replaces: push 0xea3c1c) ---- */
.globl comp_ticker_round_fmt_stub
comp_ticker_round_fmt_stub:
    push dword ptr [esp]
    cmp dword ptr [0x00e3c0a4], 32
    jl .Lticker_round_reg
    mov dword ptr [esp + 4], offset comp_str_ticker_round
    ret
.Lticker_round_reg:
    mov dword ptr [esp + 4], 0x00ea3c1c
    ret

/* ---- 11. summary_all_rounds @ 0x325558 (5 B jmp; replaces: cmp edi,7; mov ebx,edx) ---- */
.globl comp_summary_all_rounds_stub
comp_summary_all_rounds_stub:
    mov ebx, edx
    cmp edi, 7
    jne .Lsummary_done
    push eax
    push ecx
    push edx
    mov edx, ebx                        /* remaining overall pick index */
    xor eax, eax                        /* round r = 0 */
.Lsummary_loop:
    cmp eax, 7
    jge .Lsummary_out
    push eax
    push edx
    mov ecx, eax
    call comp_round_count               /* eax = comp count in round r */
    add eax, 32                         /* total picks in round r */
    mov ecx, eax                        /* ecx = picks in round r */
    pop edx
    pop eax
    cmp edx, ecx
    jl .Lsummary_found
    sub edx, ecx
    inc eax
    jmp .Lsummary_loop
.Lsummary_found:
    mov edi, eax
    mov ebx, edx
.Lsummary_out:
    pop edx
    pop ecx
    pop eax
.Lsummary_done:
    mov eax, 0x00325579
    jmp eax

/* ---- 12. summary_pick_fmt @ 0x325990 (replaces: push 0xea3a5c; eax = 1-based pick) ---- */
.globl comp_summary_pick_fmt_stub
comp_summary_pick_fmt_stub:
    push dword ptr [esp]
    cmp eax, 33
    jl .Lsummary_pick_reg
    mov dword ptr [esp + 4], offset comp_str_summary_pick
    ret
.Lsummary_pick_reg:
    mov dword ptr [esp + 4], 0x00ea3a5c
    ret

/* ---- 13. announce_pick_fmt @ 0x325CA7 (replaces: push 0xea3b54) ---- */
.globl comp_announce_pick_fmt_stub
comp_announce_pick_fmt_stub:
    push dword ptr [esp]
    cmp dword ptr [0x00e3c0a4], 32
    jl .Lannounce_pick_reg
    mov dword ptr [esp + 4], offset comp_str_announce_pick
    ret
.Lannounce_pick_reg:
    mov dword ptr [esp + 4], 0x00ea3b54
    ret

/* ---- 14. fo_save @ 0x2D08FC (replaces: mov ebx, 0xe3c27c; ebp = front office buf) ---- */
.globl comp_fo_save_stub
comp_fo_save_stub:
    pushad
    pushfd
    mov ecx, ebp
    call comp_save_to_f_orders
    popfd
    popad
    mov ebx, 0x00e3c27c
    ret

/* ---- 15. fo_load @ 0x2D0E9E (replaces: mov esi, 0xe3c27c; ebp = front office buf) ---- */
.globl comp_fo_load_stub
comp_fo_load_stub:
    pushad
    pushfd
    mov ecx, ebp
    call comp_load_from_f_orders
    popfd
    popad
    mov esi, 0x00e3c27c
    ret

.section .note.GNU-stack,"",@progbits
