/* Accelerated clock, revision 2 (hotfix 81.2): a wind-down you can see, asked again every frame, with a switch in the game.
 *
 * The clock has one hook: the game's per-frame clock check (call 0x158F87 -> 0x157D40, after the timers have moved).
 * While every rule below holds, the play clock and the running game clock lose the same small step each frame, under one
 * second a step, so every second is shown. Nothing is stored ahead: the snap, a timeout, a pause, a hurry to the line or an
 * open call screen simply end it where it stands.
 *
 * The switch is the saved settings word 0xE60038. The original game sets it to 1, saves it with the settings and with every
 * franchise, and never reads it. 0 = Off, 10/15/20/25 = that minimum, 1 (every older save) = On with the build's minimum.
 * RX instructions and constants, RO two option words, RW one word (the wind-down's state, see tick).
 */
.intel_syntax noprefix
.code32
.text
.global tick, more_rows, setting, row_high, row_low, row_get, row_next, row_prev, row_text, row_width, row, row_label, names, code_end
.extern options, state, native_check, margin_fn, must_hurry, passer, text_widths, off_text, rows_tail

/* Called in place of 0x157D40, so EAX, ECX, EDX and XMM are free here, as they are for that routine. */
tick:
    push ebx
    push esi
    push edi
    mov ebx, offset state             /* 0 = no wind-down; below 0 = starts in that many seconds (-1024: had for this play); above 0 = seconds a second */
    mov esi, [0xe6028c]
    test esi, esi
    jz idle
    /* Another rule of ours may ask for the rest of the period to run out (a decided game, a knee that settles it): it writes
     * 2.0 into the game clock's own speed (+0x14, always 1.0 in the original). The clock then counts down to 0:00 in plain
     * sight, and the game's own check ends the period there. A timeout, any other stop or a snap puts the normal speed back. */
    cmp dword ptr [esi+20], 0x3f800000
    je rules
    test byte ptr [esi+24], 2
    jnz normal
    cmp dword ptr [0xe602b8], 14
    je normal
    cmp dword ptr [esi+20], 0x40000000
    jne idle
    movss xmm1, [esi+16]              /* 2.5 s for what is left, 10 to 30 seconds a second */
    mulss xmm1, [c0_4]
    maxss xmm1, [c10]
    minss xmm1, [c30]
    movss [esi+20], xmm1
    jmp idle
normal:
    mov dword ptr [esi+20], 0x3f800000
    jmp idle
rules:
    mov eax, [0xe602b8]
    sub eax, 12                       /* 12 = the teams line up, 13 = ready; never the live ball or a dead ball */
    cmp eax, 1
    ja clear
    cmp dword ptr [0xe602b4], 4       /* ordinary downs only */
    jne idle
    mov edi, [0xe602c4]
    dec edi
    cmp edi, 3                        /* never in overtime */
    ja idle
    call setting
    test eax, eax
    jz idle
    cmp dword ptr [options], 1        /* an installation built as disabled */
    jne idle
    cvtsi2ss xmm3, eax                /* the minimum */
    mov ecx, [0xe60294]
    test ecx, ecx
    jz idle
    mov al, [esi+24]
    or al, [ecx+24]
    test al, 14                       /* either clock stopped, paused or counting up */
    jnz idle
    cmp dword ptr [0xb641b4], 0       /* a call screen is open: a person is still choosing */
    jne idle
    mov eax, [0xe60284]
    call called
    jne idle
    mov eax, [0xe60280]
    call called
    jne idle
    test dword ptr [edx+36], 0x40     /* no huddle */
    jnz idle
    mov edx, [edx+12]
    test edx, edx
    jz idle
    test dword ptr [edx+4], 0x4001c0  /* punts, field goals, a knee and a spike keep the normal clock */
    jnz idle
    push eax
    push ecx
    /* Who snaps? The game asks the same man, its passer (0x2D360B): nobody holds him (-1) = the computer snaps, on its own team, for a
     * MyCareer player at another position and in Coach Mode. Then never under 15: from the end of the wind-down its huddle and the walk
     * to the line take five to six seconds and its wait there up to six more; at 10 it always snapped in the last seconds.
     * No passer on the field: the team's controller word decides, 0 = the computer. */
    push 1                            /* only look */
    xor edx, edx                      /* position 0 */
    mov ecx, eax
    call passer                       /* EAX = the man or 0 */
    mov ecx, [esp+4]
    test eax, eax
    jz 1f
    mov eax, [eax+12]
    test eax, eax
    jz 1f
    mov eax, [eax]
    inc eax
    jmp 2f
1:  mov eax, [ecx+48]
2:  test eax, eax
    jnz 3f
    maxss xmm3, [c15]
3:
    call must_hurry                   /* the game's own question for its hurry-up: too little time left for the points needed. */
    test eax, eax                     /* Not the mark team+0x2C: A after the call sets that too, on every down */
    pop ecx
    pop eax
    jnz idle
    movss xmm1, [esi+16]
    cmp edi, 3
    jne floors
    comiss xmm1, [c300]
    ja floors
    push ecx
    mov ecx, eax
    call margin_fn                    /* EAX = points ahead; EDX lost */
    pop ecx
    test eax, eax
    js idle                           /* the team with the ball trails in the last five minutes */
floors:
    test edi, 1
    jz 1f
    subss xmm1, [c120]                /* second and fourth quarter: the last two minutes stay untouched */
1:  subss xmm1, [c15]                 /* and a normal snap always fits before the quarter or the two-minute warning */
    movss xmm0, [ecx+16]
    subss xmm0, xmm3
    minss xmm0, xmm1                  /* seconds still to take */
    xorps xmm2, xmm2
    comiss xmm0, xmm2
    jbe finished
    movss xmm1, [ebx]
    comiss xmm1, xmm2
    ja run
    jb 2f
    movss xmm1, [lead_in]
2:  addss xmm1, [0xb71d0c]            /* this frame's seconds */
    comiss xmm1, xmm2
    jb store
    movaps xmm1, xmm0                 /* begin: the whole amount in 1.25 s, 10 to 24 seconds a second */
    mulss xmm1, [c0_8]
    maxss xmm1, [c10]
    minss xmm1, [c24]
run:
    movss xmm2, [0xb71d0c]
    mulss xmm2, xmm1
    minss xmm2, [c0_95]               /* under one second a frame, so no second is skipped on a slow frame either */
    minss xmm2, xmm0
    movss xmm0, [ecx+16]
    subss xmm0, xmm2
    movss [ecx+16], xmm0
    movss xmm0, [esi+16]
    subss xmm0, xmm2
    movss [esi+16], xmm0
store:
    movss [ebx], xmm1
    jmp done
finished:
    mov dword ptr [ebx], 0xc4800000   /* -1024 = had for this play. MyCareer's Supersim puts the play clock back to 40 when it hands the
                                       * line-up over; without this mark the same play would lose its seconds a second time */
idle:
    cmp byte ptr [ebx+3], 0xc4        /* the mark stays until the snap or a new call */
    je done
clear:
    mov dword ptr [ebx], 0
done:
    pop edi
    pop esi
    pop ebx
    jmp native_check

/* EAX = team. ZF set when its play is chosen (8) and the call is complete (1). EDX = its selection, EAX kept. A zero pointer: no. */
called:
    test eax, eax
    jz 1f
    mov edx, [eax+12]
    test edx, edx
    jz 1f
    push eax
    mov eax, [edx+36]
    not eax
    test al, 9
    pop eax
    ret
1:  or edx, -1                        /* not zero */
    ret

/* EAX = the minimum in seconds, 0 = Off. */
setting:
    mov eax, [0xe60038]
    test eax, eax
    jz 1f
    cmp eax, 25
    ja 2f
    cmp eax, 10
    jae 1f
2:  mov eax, [options+4]
    cmp eax, 10                       /* an old project's 5 seconds left no time for a normal snap */
    jae 1f
    mov eax, 10
1:  ret

/* ---- The row "Accelerated Clock" of the game's own Game Options page, a list row like Quarter Length. */
row_high:
    mov eax, 4
    ret
row_low:
    xor eax, eax
    ret
row_get:                              /* 0 = Off, 1 to 4 = 10, 15, 20, 25 seconds */
    call setting
    test eax, eax
    jz 1f
    push edx
    push ecx
    xor edx, edx
    push 5
    pop ecx
    div ecx
    dec eax
    pop ecx
    pop edx
1:  ret
row_next:
    call row_get
    inc eax
    cmp eax, 4
    jbe row_set
    xor eax, eax
    ret
row_prev:
    call row_get
    dec eax
    jns row_set
    xor eax, eax
    ret
row_set:
    test eax, eax
    jz 1f
    lea eax, [eax+eax*4+5]
1:  mov [0xe60038], eax
    push 1
    pop eax
    ret
row_text:
    call row_get
    mov eax, [names+eax*4]
    ret
row_width:
    push offset names
    push 4
    xor edx, edx
    call text_widths
    ret

/* In the builder of an options page (0x27C536), which walks the rows of 0x34 bytes up to an end mark: where the Game Options
 * list ends (0x501E14), this row follows. Both pages that show the list, main menu and pause menu, are built here. */
more_rows:
    add esi, 0x34
    cmp esi, 0x501e14
    jne 1f
    cmp dword ptr [options], 1
    jne 1f
    mov esi, offset row
1:  inc ecx
    mov eax, ecx
    jmp rows_tail

    .balign 4
lead_in: .float -0.3
c0_4:   .float 0.4
c0_8:   .float 0.8
c0_95:  .float 0.95
c10:    .float 10.0
c15:    .float 15.0
c24:    .float 24.0
c30:    .float 30.0
c120:   .float 120.0
c300:   .float 300.0
names:
    .long off_text, s10, s15, s20, s25
/* A list row (kind 7) of the game's options pages, and the end mark behind it. */
row:
    .long 7, row_label, 0, row_high, row_low, row_get, row_next, row_prev, row_text, row_width, 0, 0, 0
    .long 3
row_label: .string16 "Accelerated Clock"
s10:    .string16 "10 Seconds"
s15:    .string16 "15 Seconds"
s20:    .string16 "20 Seconds"
s25:    .string16 "25 Seconds"
code_end:
