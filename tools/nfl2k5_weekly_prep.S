/* EXPERIMENTAL / UNWITNESSED. Native plans, native temporary bonuses.
 * No new save fields, runtime globals or writable allocation. Options are
 * immutable build immediates. CPU and remembered human prep obey E6011C.
 */
.intel_syntax noprefix
.code32
.text
.global db_group, team_gate, team_seed, before_sim, before_play, remember_clear
.global finalise, game_over, play_begin, play_end, sim_begin, sim_end
.global preview_begin, preview_end, results_begin, results_end, progress_now, progress_prev, progress_add
.extern cpu_option, remember_option
.extern native_human, native_team, native_team_index, native_apply, native_clear
.extern native_sim_value, play_continue, db_continue
.extern native_undo, native_undo_one, native_apply_one, native_managed, native_heal, native_home, native_away
.extern native_sim_next, native_unit_rating, native_progress_value

/* hf812 (revision 3). The plan's points never stay on a roster record. Retail adds them to every man of the club on
 * the desk and, after the next game, recomputes and subtracts them from every man of the club at that time: a man who
 * came back from injured reserve, was signed or traded for in between lost 3 to 6 overall for good, a man who left
 * kept the points, a man hurt or healed in between lost or kept a part, and a rating the add stopped at 100 came
 * back lower. Now they are on the records only inside one call: while the game copies both rosters for a game, or
 * while a preparation screen measures them. The records are put back from a copy, not by subtracting.
 * 0xE51E60[club]: 1 started, 2 final with the points ON the records (made on an older disc; still taken off the old
 * way), 3 final, 4 final and its practice injuries and rehab still to be dealt when the rosters are copied. */
.equ STATE, 0xe51e60
.equ MAN, 64                  /* the record's address and its bytes 0x18..0x53 */
.equ FRAME, 4 + 65 * MAN      /* one club: the number of men, then the men */

db_group:
    xor ecx, ecx
    sub eax, 4
    cmp eax, 2
    setbe cl                  /* CB, FS, SS use the existing DB drill. */
    jmp db_continue

team_gate:
    call native_human
    test eax, eax
    jnz gate_done
    cmp dword ptr [0xe576a0], 2
    jne gate_done
    test ebp, ebp             /* Always allow removal of an applied CPU plan. */
    jz gate_yes
    mov eax, offset cpu_option
    ret
gate_yes:
    mov eax, 1
gate_done:
    ret

team_seed:
    mov ecx, ebp              /* Player routine's actual team, not menu user. */
    jmp native_team_index

before_sim:
    call prepare_current
    jmp native_sim_value
before_play:
    call prepare_current
    mov eax, dword ptr [0xe60184]
    jmp play_continue

/* Preserve all caller state including x87/SSE across native preparation. */
prepare_current:
    pushfd
    pushad
    push ebp
    mov ebp, esp
    sub esp, 528
    and esp, -16
    fxsave [esp]
    cld
    cmp dword ptr [0xe576a0], 2
    jne current_done
    cmp dword ptr [0xe6011c], 1
    jne current_done
    cmp dword ptr [0xe576ac], 32
    jne current_done
    mov eax, dword ptr [0xe576a4]
    sub eax, 7
    cmp eax, 2
    ja current_done
    mov eax, dword ptr [0xe576b4]
    cmp eax, 22
    jae current_done
    mov edx, dword ptr [0xe576bc]
    cmp edx, 17
    jae current_done
    imul eax, eax, 17
    add eax, edx
    lea esi, [eax*8 + 0xe57c40]
    movzx eax, byte ptr [esi]
    and eax, 7
    cmp eax, 3
    jae current_done          /* Complete, unavailable or empty fixture. */
    movzx ecx, byte ptr [esi+1]
    movzx edx, byte ptr [esi+2]
    cmp ecx, 32
    jae current_done
    cmp edx, 32
    jae current_done
    cmp ecx, edx
    je current_done
    call prepare_team
    movzx ecx, byte ptr [esi+2]
    call prepare_team
current_done:
    fxrstor [esp]
    mov esp, ebp
    pop ebp
    popad
    popfd
    ret

prepare_team:
    pushad
    mov ebx, ecx
    cmp dword ptr [ebx*4+0xe51e60], 1
    ja team_done              /* 2, 3, 4: final already; unknown states also refuse. */
    call native_team
    test eax, eax
    jz team_done
    mov ebp, eax
    movzx eax, byte ptr [ebp+0x11c]
    dec eax
    cmp eax, 64
    ja team_done
    xor edi, edi
check_roster:
    mov eax, dword ptr [ebp+edi*4]
    test eax, eax
    jz team_done
    cmp byte ptr [eax+0x35], 16
    ja team_done
    inc edi
    movzx eax, byte ptr [ebp+0x11c]
    cmp edi, eax
    jb check_roster
    imul esi, ebx, 2000
    add esi, 0xe42460
    call human_team           /* b780 modes2: was cmp dword ptr [ebx*4+0xe5775c], 0 (same 8 bytes) */
    test eax, eax
    nop
    je cpu_plan
    mov eax, offset remember_option
    test eax, eax
    jz team_done
    jmp check_plan
cpu_plan:
    mov eax, offset cpu_option
    test eax, eax
    jz team_done
    mov edi, esi
    mov ecx, 500
    mov eax, 0x01000000
    rep stosd
    mov edi, esi
    mov eax, 0x8200005d        /* Low full drill, 1st team, 2 h, Monday. */
    mov ecx, 5
cpu_days:
    stosd
    add eax, 3                /* 2nd and 3rd teams: identical intensity. */
    stosd
    add eax, 3
    stosd
    sub eax, 6
    add eax, 0x10000000
    loop cpu_days
    mov eax, 0xd1000067        /* One hour Day Off, Saturday and Sunday. */
    stosd
    add eax, 0x10000000
    stosd
check_plan:
    xor edi, edi
    xor edx, edx
check_row:
    mov eax, dword ptr [esi+edi*4]
    mov ecx, eax
    and ecx, 511
    jz next_row
    cmp ecx, 173
    jae team_done
    shr eax, 24
    mov ecx, eax
    and ecx, 15
    dec ecx
    cmp ecx, 7
    ja team_done
    and eax, 0x70
    cmp eax, 0x70
    je team_done
    inc edx
next_row:
    inc edi
    cmp edi, 500
    jb check_row
    test edx, edx
    jz team_done              /* Never silently apply an empty human plan. */
    mov dword ptr [ebx*4+STATE], 4
team_done:
    popad
    ret

/* Used only by postgame and season cleanup. Fresh franchise initialization
 * still wipes all plans. The native cleaner removes departed player targets
 * and completed rehab. Its repeat bit is already serialized, not spare data.
 */
remember_clear:
    push ecx
    push edx
    pushad
    cmp ecx, 32
    jae clear_retail
    cmp dword ptr [0xe576a0], 2
    jne clear_retail
    call human_index          /* b780 modes2: was cmp dword ptr [ecx*4+0xe5775c], 0 (same 8 bytes) */
    test eax, eax
    nop
    je clear_cpu
    mov eax, offset remember_option
    jmp clear_enabled
clear_cpu:
    mov eax, offset cpu_option
clear_enabled:
    test eax, eax
    jz clear_retail
    imul edi, ecx, 2000
    add edi, 0xe42460
    mov ecx, 500
mark_repeat:
    test dword ptr [edi], 511
    jz mark_next
    or dword ptr [edi], 0x80000000
mark_next:
    add edi, 4
    loop mark_repeat
    mov dword ptr [esp+32], 0 /* Retain valid repeat rows even across season. */
clear_retail:
    popad
    pop edx
    pop ecx
    jmp native_clear

/* b780 modes2 (revision 2, Q29): who keeps a remembered human plan is asked of the game's own user-club test
 * 13EC30 (C4D50), as team_gate already does, not read from the human-coach array 0xE5775C directly. Retail C4D50
 * reads that same array (C4CA0 gives the team's index), so a Franchise is unchanged. MyCareer marks its club human
 * in the array (it is the player's team) and hooks C4D50 so that weekly management callers see the club as CPU:
 * through the array the club took the remembered human plan path, and no MyCareer plan exists, so it was the only
 * club without weekly prep bonuses. Now it gets the CPU plan like every opponent. Both helpers are new code after
 * the last entry, and the two call sites keep their 8 bytes, so every label (and every hook) stays. */
human_team:                   /* EBP = the team -> EAX nonzero: a human club */
    push ecx
    push edx
    mov ecx, ebp
    call native_human
    pop edx
    pop ecx
    ret
human_index:                  /* ECX = the team index -> EAX nonzero: a human club */
    push ecx
    push edx
    call native_team
    test eax, eax
    jz human_none
    mov ecx, eax
    call native_human
human_none:
    pop edx
    pop ecx
    ret

/* ---- hf812 ---- */
/* EBP = the club, EBX = its index, EDI = a frame: copy every man, and give the plan its base stamina, durability and
 * leadership rows from the same men in the same order (the plan code reads them by roster slot). Keeps all registers. */
keep_club:
    pushad
    movzx ecx, byte ptr [ebp+0x11c]
    cmp ecx, 65
    jbe keep_count
    xor ecx, ecx
keep_count:
    mov eax, ecx
    stosd
    imul edx, ebx, 195
    add edx, 0xe51f60
    xor ebx, ebx
keep_man:
    cmp ebx, ecx
    jae keep_done
    mov esi, dword ptr [ebp+ebx*4]
    mov eax, esi
    stosd
    mov al, byte ptr [esi+0x4c]
    mov byte ptr [edx], al
    mov al, byte ptr [esi+0x39]
    mov byte ptr [edx+1], al
    mov al, byte ptr [esi+0x3b]
    mov byte ptr [edx+2], al
    add edx, 3
    add esi, 0x18
    push ecx
    push 15
    pop ecx
    rep movsd
    pop ecx
    inc ebx
    jmp keep_man
keep_done:
    popad
    ret

/* ESI = a frame, EBX = what to put back: 1 the injury words (0x18..0x29), 2 the weight and the ratings (0x2A, 0x36..0x51).
 * Keeps all registers. */
put_back:
    pushad
    lodsd
    mov edx, eax
put_man:
    dec edx
    js put_done
    lodsd
    lea edi, [eax+0x18]
    push esi
    test bl, 1
    jz put_no_injury
    movsd
    movsd
    movsd
    movsd
    movsw
    jmp put_ratings
put_no_injury:
    add esi, 18
    add edi, 18
put_ratings:
    test bl, 2
    jz put_next
    movsb
    add esi, 11
    add edi, 11
    push 7
    pop ecx
    rep movsd
put_next:
    pop esi
    add esi, MAN - 4
    jmp put_man
put_done:
    popad
    ret

/* Jumped to at the end of the desk's "final" (0x2AC500), whose state is now 3: deal the practice injuries and the rehab
 * to the records as before, and take the points off again at once. */
finalise:
    pushad
    call native_managed
    mov ebx, eax
    mov ecx, eax
    call native_team
    test eax, eax
    jz final_done
    mov ebp, eax
    sub esp, FRAME
    mov edi, esp
    call keep_club
    mov ecx, ebx
    call native_apply
    mov esi, edi
    push 2
    pop ebx
    call put_back
    add esp, FRAME
final_done:
    popad
    ret

/* After a game: ECX = the club, EDX = 1. */
game_over:
    cmp dword ptr [ecx*4+STATE], 2
    je native_undo            /* an older disc put the points on the records */
    pushad
    call native_team
    movzx ecx, byte ptr [eax+0x11c]
over_man:
    dec ecx
    js over_done
    mov edx, dword ptr [eax+ecx*4]
    and byte ptr [edx+0x1b], 0x7f     /* hurt in practice: from now on an ordinary injury, as the native code did */
    jmp over_man
over_done:
    popad
    ret

/* ECX = a club about to be copied for a game (or anything else), EDI = a frame. */
lend:
    pushad
    and dword ptr [edi], 0
    cmp dword ptr [0xe576a0], 2
    jne lend_done
    test ecx, ecx
    jz lend_done
    mov ebp, ecx
    call native_team_index
    cmp eax, 32
    jae lend_done
    mov ebx, eax
    mov eax, dword ptr [ebx*4+STATE]
    sub eax, 3
    cmp eax, 1
    ja lend_done
    push eax
    call keep_club
    mov ecx, ebx
    call native_apply
    pop eax
    mov dword ptr [ebx*4+STATE], 3
    test eax, eax
    jnz lend_done             /* 4: the injuries just dealt stay */
    mov esi, edi              /* 3: they were dealt on the desk, not a second time */
    push 1
    pop ebx
    call put_back
lend_done:
    popad
    ret

/* EDI = two frames, ECX and EDX = the clubs. */
lend_both:
    push edx
    call lend
    pop ecx
    add edi, FRAME
    jmp lend

/* A call to one of the *_begin entries leaves the frames on the caller's stack; the matching *_end takes them away.
 * Between the two the callers use no stack argument or local. */
play_begin:                   /* instead of call 0x77B40 at 0x617E3 */
    pop eax
    sub esp, 2 * FRAME
    push eax
    pushad
    lea edi, [esp+36]
    call native_away
    mov dword ptr [esp+28], eax
    push eax
    call native_home
    mov ecx, eax
    pop edx
    call lend_both
    popad
    ret
sim_begin:                    /* instead of mov edx, [esp+0x14] ; mov ecx, [esp+0x10] at 0x10B460 */
    mov ecx, dword ptr [esp+0x14]
    mov edx, dword ptr [esp+0x18]
    pop eax
    sub esp, 2 * FRAME
    push eax
    pushad
    lea edi, [esp+36]
    call lend_both
    popad
    ret
play_end:                     /* instead of mov eax, [0xE5FFC0] at 0x617F8 */
    mov eax, dword ptr [0xe5ffc0]
    jmp both_back
sim_end:                      /* instead of call 0x1D3060 at 0x10B46D */
    call native_sim_next
both_back:
    pushad
    push 2
    pop ebx
    lea esi, [esp+36+FRAME]   /* the second first, in case both are one club */
    call put_back
    sub esi, FRAME
    call put_back
    popad
    pop ecx
    add esp, 2 * FRAME
    jmp ecx

preview_begin:                /* instead of call apply at 0x2B05F1: ECX = the club */
    pop eax
    sub esp, FRAME
    push eax
    pushad
    lea edi, [esp+36]
    mov ebx, ecx
    call native_team
    mov ebp, eax
    call keep_club
    mov ecx, ebx
    call native_apply
    popad
    ret
preview_end:                  /* instead of call 0x13EC70 at 0x2B0624 */
    call native_managed
    jmp one_back
results_begin:                /* instead of call undo at 0x2B105A: ECX = the club, EDX = 0 */
    pop eax
    sub esp, FRAME
    push eax
    pushad
    lea edi, [esp+36]
    and dword ptr [edi], 0
    cmp dword ptr [ecx*4+STATE], 2
    jne results_new
    call native_undo
    popad
    ret
results_new:
    mov ebx, ecx
    call native_team
    mov ebp, eax
    call keep_club
    movzx esi, byte ptr [ebp+0x11c]
results_man:
    dec esi
    js results_ready
    mov ecx, dword ptr [ebp+esi*4]
    cmp dword ptr [ecx+0x18], 0
    jge results_man
    call native_heal          /* hurt in this week's practice: "before" shows him healthy, as the native undo did */
    jmp results_man
results_ready:
    popad
    ret
results_end:                  /* instead of call 0x2AA450 at 0x2B10F6 */
    call native_unit_rating
one_back:
    pushad
    push 3
    pop ebx
    lea esi, [esp+36]
    call put_back
    popad
    pop ecx
    add esp, FRAME
    jmp ecx

/* Preparation Results, one man and one value: "now" is the record with the points, "previously" the record itself. */
progress_old:                 /* ZF clear: the native way (the season view, or a club whose points are on the records) */
    push eax
    push ecx
    push edx
    call native_managed
    mov eax, dword ptr [eax*4+STATE]
    sub eax, 3
    cmp eax, 1
    ja progress_flag
    cmp dword ptr [0xcc2388], 1
    sbb eax, eax              /* 0 = the preparation view */
    test eax, eax
progress_flag:
    pop edx
    pop ecx
    pop eax
    ret
progress_now:                 /* instead of call 0x365B00 at 0x365B63: ECX = the man, EAX and EDX = the value */
    call progress_old
    jne native_progress_value
    push esi
    push edi
    sub esp, 60
    push eax
    push edx
    push ecx
    lea esi, [ecx+0x18]
    lea edi, [esp+12]
    push 15
    pop ecx
    rep movsd
    push 0
    call native_managed
    mov ecx, eax
    call native_team
    mov edx, eax
    mov ecx, dword ptr [esp+4]
    call native_apply_one
    pop ecx
    pop edx
    pop eax
    push ecx
    call native_progress_value
    pop edx
    mov esi, esp
    lea edi, [edx+0x18]
    push 15
    pop ecx
    rep movsd
    add esp, 60
    pop edi
    pop esi
    ret
progress_prev:                /* instead of call undo-one at 0x365BD9 */
    call progress_old
    jne native_undo_one
    ret 4
progress_add:                 /* instead of call apply-one at 0x365C3C */
    call progress_old
    jne native_apply_one
    ret 4
