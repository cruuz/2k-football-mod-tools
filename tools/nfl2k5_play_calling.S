/* Play calling (b81-playbooks): the displaced prologue and the pistol back's wait. */
.intel_syntax noprefix
.text
.global offense_draw, pistol_wait, publish_call, motion_list, brake_on, own_motion, lane_lean, lane_block, block_point
brake_on:
    .byte 1                     /* the build writes 0 for a disc without the repeat brake */
own_motion:
    .byte 0                     /* the build writes 1 once the books have their motion spots */
offense_draw:
    sub esp, 0x8c
    jmp offense_draw_continue

/* A back lined up straight behind a pistol quarterback waits half a second before he goes to the exchange of an inside
 * handoff (inside_handoff in play_calling.c). Without the wait he reaches the exchange before the quarterback has the snap and backs up.
 * At 0x2E44C9, where his task stores the authored delay: eax = the task, edi = the back, [esp+0x30] = the giver,
 * [esp+0x38] = the delay in seconds. Everything but the delay is as the game left it. */
pistol_wait:
    mov edx, [esp+0x38]
    push eax
    mov eax, [esp+0x34]
    mov eax, [eax+0x18]
    mov ecx, ds:[0xe602ec]
    fld dword ptr [eax+0x38]
    fsub dword ptr [ecx+0x18]
    call size
    cmp ecx, 0x43924dd3         /* the giver 292.6 cm (3.2 yards) */
    jb 1f
    cmp ecx, 0x43d6e24e         /* to 429.8 cm (4.7 yards) behind the ball: pistol depth */
    ja 1f
    mov ecx, [edi+0x18]
    fld dword ptr [ecx+0x38]
    fsub dword ptr [eax+0x38]
    push ecx
    call size
    mov eax, ecx
    pop ecx
    cmp eax, 0x4336e148         /* the back 182.9 cm (2 yards) */
    jb 1f
    cmp eax, 0x43bb73b6         /* to 374.9 cm (4.1 yards) behind him */
    ja 1f
    mov eax, [esp+0x34]
    mov eax, [eax+0x18]
    fld dword ptr [ecx+0x30]
    fsub dword ptr [eax+0x30]
    call size
    cmp ecx, 0x42db74bc         /* and within 109.7 cm (1.2 yards) to either side */
    ja 1f
    cmp edx, 0x3f000000
    jae 1f
    push edx
    call inside_handoff
    pop edx
    test eax, eax
    jz 1f
    mov edx, 0x3f000000         /* half a second; a longer authored delay stays */
1:
    pop eax
    mov [eax+0x60], edx
    jmp pistol_continue
size:                           /* the size of st0 as float bits in ecx (positive floats order as integers) */
    fabs
    push ecx
    fstp dword ptr [esp]
    pop ecx
    ret

/* 0x20B7C0: an offense call is chosen: ebx the category, edi the formation, esi the play,
 * [esp+0xc] the team, [esp+0x10] where the call goes (0: to the field). */
publish_call:
    push esi
    push edi
    push ebx
    mov ecx, [esp+0x18]
    mov edx, esp
    call fit_call
    pop ebx
    pop edi
    pop esi
    test eax, eax
    jnz 1f
    mov eax, [esp+0x10]
    test eax, eax
    jmp publish_continue
1:
    mov ecx, [esp+0xc]
    mov edx, [esp+0x10]
    mov eax, ds:[0xe5ff80]
    jmp choose_again

/* 0x2D3CA5, in place of the call that lists the men who may go in motion: esi = the team of the quarterback. */
motion_list:
    call native_motion_list
    mov ecx, esi
    jmp one_in_motion

/* 0x2E309B, in place of a call in the runner's task: edi = the runner, [esp+0x44] = the sideways push. eax and esi are for
 * the displaced call. */
lane_lean:
    lea edx, [esp+0x44]
    push eax
    mov ecx, edi
    call lean
    pop eax
    jmp agility_native

/* 0x23CF16, in place of a call in a drive blocker's task: edi = the blocker, ebx = his man, esi = where the point goes; the
 * task goes on with ebx. */
lane_block:
    push esi
    mov ecx, edi
    mov edx, ebx
    call seal
    mov ebx, eax
    ret 8

block_point:
    push esi
    mov esi, [esp+0x10]
    push [esp+0xc]
    push [esp+0xc]
    call block_point_native
    pop esi
    ret 12
