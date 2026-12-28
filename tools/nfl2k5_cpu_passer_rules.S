/* CPU quarterbacks 2026: the CPU passer's rules of beta 81. EXPERIMENTAL / UNWITNESSED. GNU as --32.
 * Measured in full CPU against CPU games on the real play code (2026-12-22). State (16 RW bytes): the number of the last
 * pass (PASS). The checkdown factor is the older owner's (nfl2k5_cpu_passer_iq.S).
 *
 * read_hot (0x19BF19) / wait_hot (0x19BB2C, the call to the "is he ready" test 0x19B800 in the throw press): retail
 *         keeps waiting for the receiver he picked while a rusher runs at him, then is hit during the 0.3-0.6 s
 *         throwing motion. When a defender will reach him within k_time and that receiver cannot catch yet (or his
 *         window is still ahead), he takes the best receiver he has already looked at who is ready and whose window
 *         is open now (within k_near seconds, score at least k_good). With no such receiver retail goes on.
 * holds (inside read_hot): on k_share of 256 dropbacks he passes up his windows until k_first + draw x k_step seconds after the
 *         snap, unless a rusher is about to reach him or the throw goes behind the line of scrimmage.
 * lead (0x2DAED8, the end of the lead solver 0x2DA8E0): a CPU throw comes down no farther than the receiver can run by then.
 * miss (0x2D9F75, in the pass accuracy routine 0x2D9700 after the miss is known): draws the number of this pass (PASS).
 *         A retail quarterback who stands still is exact to about 35 yd whatever his Pass Accuracy. A CPU passer's throw
 *         now misses by a random share of distance x k_scale x (k_top - Pass Accuracy), unless it already misses by more
 *         (with nobody about to reach him only the distance past k_free counts, and an open man within k_short of the
 *         line is hit by every quarterback):
 *         half of them long along the native error heading and high (k_high of the miss), half short of or behind the
 *         receiver.
 * hands (0x1C7DB1, the ball contact pass 0x1C78D0): in retail every touch by a defender's hands that is not an
 *         interception knocks the ball away, so CPU defenders broke up a third of all CPU passes. A CPU offense's
 *         forward pass now gets through a CPU defender's arms and off his helmet with chance (HANDS - Coverage) / 256. A
 *         person's pass does so only within 3 yd of the line of scrimmage, with LINE_THROUGH / 256 (batted balls).
 *         Body and leg contact stay retail. A receiver in a catch motion: a ball that touches his arm or body, or
 *         his hands before the catch moment, went dead in retail (catch chance 0 or a veto) although the hands were
 *         about to meet it. Too early, such a contact now lets the ball go on. Inside the catch window a ball on his
 *         arms, chest, neck or helmet counts like one in his catching hands; the catch roll itself stays retail.
 * pick (0x1C831C, after the catch roll of the same pass): one interception decision per defender and pass, chance
 *         P x Interception slider x k_pick (CPU offense) or k_pick_h (a person). Retail rolls again on every tick, so
 *         interceptions depended on the frame rate.
 * hands and pick derive their answers from PASS and the player's number: the same at every frame rate.
 * reach1 (0x1E5CBB) / reach2 (0x1E691C): the catch reach. Retail gives the players of a computer team 15.24 cm (6 in) of
 *         extra reach and a person's team none (the jump over each site is now a NOP). While its forward pass is in
 *         flight the offense now gets k_reach_o, a person's offense k_reach_h; every other player and ball stays retail.
 * "A person's pass" means a controller is on the quarterback who throws (bit 0 of PASS). When the computer throws for a
 * person's club (coach mode, a career receiver), every rule here treats it like any computer pass.
 * A person's aim, a human-controlled defender's hands and loose balls stay retail.
 */
.intel_syntax noprefix
.code32
.text
.global lead, holds, rushed, code_end, read_hot, wait_hot, miss, hands, pick, reach1, reach2
.global k_time, k_good, k_near, k_top, k_scale, k_pick, k_pick_h, k_high, k_reach_o, k_reach_h, k_free
.global k_share, k_first, k_step, k_top_speed, k_acc, k_half_acc
.extern state, ready, flight, rng, rng_word, allowed, window, until

.set PASS, 0x0c          /* u32 drawn once when a pass is thrown (miss) */

.set CLOCK_PTR, 0xe6029c /* [ptr]+0x10 = seconds since the snap */

/* ---- 0x19BF19 "mov esi, [esp+0x18]; test esi, esi" in the QB tick: EDI the QB, [esp+0x18] his target, [esp+0x28] his
 * task state (receiver +0x40, score +0x44, aim point +0x20, time left +0x60) ---- */
read_hot:
    pushad
    mov ebp, [esp+36+0x28]
    call holds
    test eax, eax
    jz 1f
    and dword ptr [esp+36+0x18], 0              /* he passes this window up ... */
    mov dword ptr [ebp+0x60], 0x3f800000        /* ... and stays in the pocket: his time is a second away */
    jmp 2f
1:  call hot
    test eax, eax
    jz 2f
    mov [esp+36+0x18], eax
2:  popad
    mov esi, [esp+4+0x18]
    test esi, esi
    ret

/* ---- EDI the QB, EBP his task state: EAX = 1 while he passes up his windows; clobbers ECX, EDX, ESI ---- */
holds:
    mov eax, [edi+0xc]
    test eax, eax
    jz 1f
    cmp dword ptr [eax], -1
    jne 1f                                      /* a person */
    cmp dword ptr [ebp+0x40], 0
    je 1f                                       /* nobody picked */
    mov ecx, [0xe602ec]
    mov eax, [ecx+0x18]                         /* the line of scrimmage: another number on every play ... */
    add eax, [state+PASS]                       /* ... and after every pass */
    imul eax, eax, 0x9e3779b1
    shr eax, 24
    cmp eax, [k_share]
    jae 1f
    cvtsi2ss xmm0, eax
    mulss xmm0, [k_step]
    addss xmm0, [k_first]                       /* this play's earliest throw */
    mov eax, [CLOCK_PTR]
    ucomiss xmm0, [eax+0x10]
    jbe 1f
    mov eax, [0xe60280]
    mov eax, [eax+8]
    mov eax, [eax+0xc]
    movss xmm0, [ebp+0x28]
    subss xmm0, [ecx+0x18]
    mulss xmm0, [eax+4]                         /* the field direction: the throw goes past the line? */
    xorps xmm1, xmm1
    ucomiss xmm0, xmm1
    jbe 1f                                      /* screens and swings leave on time */
    call rushed
    xor eax, 1
    ret
1:  xor eax, eax
    ret

/* ---- 0x2DAED8 "push 182.88" at the end of the lead solver 0x2DA8E0 (stack below as there): the target [esp+0x50], the
 * seconds until the ball is there [esp+0x28], the receiver [ebp+0x34] (release frame). Retail aims by the route's
 * timetable, also at a spot a receiver who is late cannot reach. A CPU passer's target is pulled back along the line
 * to the receiver until he can: from his speed toward the spot with k_acc up to k_top_speed (or what he runs now).
 * The passer is the ESI the solver saved: a computer passer of a person's club (coach mode, a career receiver) aims so
 * too ---- */
lead:
    mov eax, [esp+4+4]
    mov eax, [eax+0xc]
    test eax, eax
    jz 9f
    cmp dword ptr [eax], -1
    jne 9f                                      /* a person throws */
    mov edx, [ebp+0x34]
    test edx, edx
    jz 9f
    mov edx, [edx+0x18]
    movups xmm0, [esp+4+0x50]
    subps xmm0, [edx+0x30]                      /* the way to run */
    movaps xmm1, xmm0
    mulps xmm1, xmm1
    movhlps xmm2, xmm1
    addss xmm1, xmm2
    sqrtss xmm1, xmm1                           /* its length */
    movaps xmm3, [edx+0x40]
    movaps xmm4, xmm3
    mulps xmm3, xmm0
    movhlps xmm2, xmm3
    addss xmm3, xmm2
    mulps xmm4, xmm4
    movhlps xmm2, xmm4
    addss xmm4, xmm2
    sqrtss xmm4, xmm4
    maxss xmm4, [k_top_speed]                   /* his top speed */
    divss xmm3, xmm1                            /* his speed toward the spot, 0 to top; length 0: NaN, then 0 */
    xorps xmm2, xmm2
    maxss xmm3, xmm2
    minss xmm3, xmm4
    movss xmm5, [esp+4+0x28]                    /* T */
    movaps xmm6, xmm4
    subss xmm6, xmm3                            /* g, the speed still missing */
    mulss xmm4, xmm5                            /* top T */
    movaps xmm7, xmm6
    divss xmm7, [k_acc]
    minss xmm7, xmm5                            /* t1, until top speed or until the ball is there */
    movss xmm2, [k_half_acc]
    mulss xmm2, xmm7
    subss xmm6, xmm2
    mulss xmm6, xmm7
    subss xmm4, xmm6                            /* reach = top T - t1 (g - acc t1 / 2) */
    ucomiss xmm4, xmm1
    jae 9f
    divss xmm4, xmm1
    shufps xmm4, xmm4, 0
    mulps xmm0, xmm4
    addps xmm0, [edx+0x30]
    movups [esp+4+0x50], xmm0
9:  pop eax
    push 0x4336e148                             /* retail: 182.88 */
    jmp eax

/* ---- 0x19BB2C call 0x19B800 in the throw press: ESI his target, EBX the QB; EAX = ready ---- */
wait_hot:
    call ready
    test eax, eax
    jnz 2f
    pushad
    mov edi, ebx
    mov ebp, [ebx+0x20]
    mov ebp, [ebp+0x310]
    call hot
    popad
    xor eax, eax
2:  ret

/* ---- EDI the QB, EBP his task state: EAX = the new target or 0; clobbers the GPRs except EDI/EBP ---- */
/* ---- EDI the QB: EAX = 1 when a defender reaches him within k_time; clobbers ECX, EDX, ESI ---- */
rushed:
    mov edx, [edi+0x18]
    xor esi, esi
1:  call next
    jz 2f
    ucomiss xmm1, [k_far2]
    jae 1b                                      /* farther than 5 yd */
    mulps xmm0, [ecx+0x40]                      /* his way toward the QB x his speed */
    movhlps xmm2, xmm0
    addss xmm0, xmm2
    mulss xmm0, [k_time]
    ucomiss xmm0, xmm1
    jbe 1b                                      /* he does not arrive within that time */
    inc eax
2:  ret

/* ---- ESI a defender (0: start) -> ESI the next one on the field, ZF when there is none; ECX his position, XMM0 the way from
 * him to the position EDX, XMM1 its length squared, EAX 0 ---- */
next:
    xor eax, eax
    test esi, esi
    jnz 1f
    mov esi, [0xe60284]
    mov esi, [esi+4]
    jmp 2f
1:  mov esi, [esi+0x34]
2:  test esi, esi
    jz 3f
    cmp [esi+0x48], eax                         /* 0 = on the field */
    jne 1b
    mov ecx, [esi+0x18]
    movaps xmm0, [edx+0x30]
    subps xmm0, [ecx+0x30]
    movaps xmm1, xmm0
    mulps xmm1, xmm1
    movhlps xmm2, xmm1
    addss xmm1, xmm2
    test esi, esi
3:  ret

hot:
    mov eax, [edi+0xc]
    test eax, eax
    jz none
    cmp dword ptr [eax], -1
    jne none                                    /* a person has the ball: retail */
    mov eax, [ebp+0x40]
    test eax, eax
    jz 3f
    mov ecx, [eax+0x20]
    test dword ptr [ecx+0x420], 0x20000
    jz 3f
    fld dword ptr [ebp+0x60]
    fcomp dword ptr [0x4e4180]
    fnstsw ax
    test ah, 0x41
    jnz none                                    /* ready and his time has come: the native throw */
3:  call rushed
    test eax, eax
    jnz go
none:
    xor eax, eax
    ret
go: sub esp, 16                                 /* [esp] best score, +4 receiver, +8 point, +12 flight */
    mov eax, [k_good]
    mov [esp], eax
    xor eax, eax
    mov [esp+4], eax
    mov ebx, 0xbe4820
7:  mov eax, [ebx]
    test eax, eax
    jz 8f
    cmp dword ptr [ebx+8], 0
    je 8f                                       /* not looked at */
    cmp dword ptr [ebx+0x10], 0
    je 8f                                       /* not eligible */
    mov edx, [eax+0x20]
    test dword ptr [edx+0x420], 0x20000
    jz 8f                                       /* not ready */
    push 0
10: mov eax, [esp]
    shl eax, 5
    lea ecx, [ebx+eax+0x20]                     /* chance k: point, +0x10 time, +0x14 score */
    fld dword ptr [ecx+0x14]
    fcomp dword ptr [esp+4]
    fnstsw ax
    test ah, 0x41
    jnz 11f                                     /* not better */
    push ecx
    push 0x3f400000
    mov esi, edi
    call flight                                 /* ball flight; pops its argument */
    pop ecx
    fsubr dword ptr [ecx+0x10]                  /* time - flight */
    fld st(0)
    fabs
    fcomp dword ptr [k_near]
    fnstsw ax
    fstp st(0)
    test ah, 1
    jz 11f                                      /* his window is not now */
    mov eax, [ecx+0x14]
    mov [esp+4], eax
    mov eax, [ebx]
    mov [esp+8], eax
    mov [esp+12], ecx
11: inc dword ptr [esp]
    cmp dword ptr [esp], 4
    jl 10b
    pop eax
8:  add ebx, 0xa0
    cmp ebx, 0xbe4b40
    jl 7b
    mov eax, [esp+4]
    test eax, eax
    jz 12f
    mov ecx, [esp+8]
    mov [ebp+0x40], eax
    mov edx, [esp]
    mov [ebp+0x44], edx
    movups xmm0, [ecx]
    movups [ebp+0x20], xmm0
    mov dword ptr [ebp+0x60], 0xbc23d70a        /* -0.01: now */
12: add esp, 16
    ret

/* ---- 0x2D9F75 "mov eax, [0xE60280]": EDI the passer, ESI the error heading, [esp+0x14] the miss, [esp+0x30] Pass
 * Accuracy (0..1), [esp+0x54] the heading clamp, [ebp+0xC] the distance ---- */
miss:
    pushad
    mov ecx, 0xe5fca0
    call rng_word
    and eax, -2                                 /* bit 0: a person's pass */
    mov [state+PASS], eax                       /* this pass, for hands and pick */
    mov eax, [edi+0xc]
    test eax, eax
    jz 9f
    cmp dword ptr [eax], -1
    je 7f
    inc dword ptr [state+PASS]                  /* a person throws: untouched */
    jmp 9f
7:
    fld dword ptr [k_top]
    fsub dword ptr [esp+36+0x30]
    fmul dword ptr [k_scale]
    fld dword ptr [k_cap]                       /* at most this share of the distance: on a lapse (Consistency, 0x17AB6F) retail takes 0.5 off his accuracy for the play */
    fcomi st(0), st(1)
    fcmovnb st(0), st(1)
    fstp st(1)
    fld dword ptr [ebp+0xc]
    push esi
    call rushed
    pop esi
    test eax, eax
    jnz 6f
    fsub dword ptr [k_free]                     /* nobody near him: exact up to k_free, then growing with the rest */
    call open_man
    test eax, eax
    jz 5f
    fstp st(0)
    fldz                                        /* and exact to an open man within k_short of the line */
5:
    fcom dword ptr [0x4e4180]
    fnstsw ax
    test ah, 1
    jz 6f
    fstp st(0)
    fldz
6:  fmulp st(1), st(0)
    sub esp, 4
    fstp dword ptr [esp]                        /* the widest miss */
    mov ecx, 0xe5fca0
    call rng
    fmul dword ptr [esp]
    pop eax
    fcom dword ptr [esp+36+0x14]
    fnstsw ax
    test ah, 0x41
    jnz 8f                                      /* not wider than the miss he already has */
    fst dword ptr [esp+36+0x14]
    mov dword ptr [esp+36+0x54], 0              /* no heading clamp */
    test byte ptr [state+PASS+3], 0x40
    jz 7f
    mov edx, [ebp+0x14]                         /* half of them: long and high */
    fmul dword ptr [k_high]
    fadd dword ptr [edx+4]
    fstp dword ptr [edx+4]
    jmp 9f
7:  add dword ptr [esp+4], 0x8000               /* the other half: turned round, short or behind him (ESI of popad) */
8:  fstp st(0)
9:  popad
    mov eax, [0xe60280]
    ret

/* ---- open_man: the receiver [EBP+8] -> EAX 1: aimed within k_short of the line, no defender within k_open; clobbers ECX, EDX ---- */
open_man:
    mov eax, [0xe602ec]
    mov ecx, [ebp+0x14]
    fld dword ptr [ecx+8]
    fsub dword ptr [eax+0x18]
    fabs
    fcomp dword ptr [k_short]
    fnstsw ax
    test ah, 1
    jz 3f
    mov edx, [ebp+8]
    mov edx, [edx+0x18]
    push esi
    xor esi, esi
1:  call next
    jz 2f
    ucomiss xmm1, [k_open2]
    jae 1b
    pop esi
3:  xor eax, eax
    ret
2:  pop esi
    inc eax
    ret

/* ---- decide: EBX the defender, ECX a salt -> EAX 32 bits that stay the same for him and this pass; clobbers ECX, EDX ---- */
decide:
    movsx edx, byte ptr [ebx+0x2e]              /* his player number */
    add edx, ecx
    imul edx, edx, 0x9e3779b1
    xor edx, [state+PASS]
    imul edx, edx, 0x85ebca6b
    mov eax, edx
    shr eax, 15
    xor edx, eax
    imul edx, edx, 0xc2b2ae35
    mov eax, edx
    shr eax, 16
    xor eax, edx
    ret

.set HANDS, 260                              /* never a clean break-up by rating alone: 99 Coverage still misses 63 % */
.set LINE_THROUGH, 160                       /* of 256: a person's pass gets through hands at the line */
.set HAND_PARTS, 0x7bd000                    /* the contact bits of both arms, shoulder to hand (0x7bc000), and the helmet */
.set BODY_PARTS, 0x7ffe00                    /* arms, chest, neck and helmet */
hands:
    test esi, esi                            /* the replaced native instructions */
    mov edi, eax
    je 1f
    and edi, 0xfff7afff
1:  cmp dword ptr [0xe602c0], 4
    jne 3f                                   /* not a forward pass in flight */
    test edi, edi
    jz 3f
    mov eax, [ebx+0x38]
    cmp eax, [0xe60280]
    je receiver
    test edi, HAND_PARTS
    jz 3f
    cmp eax, [0xe60284]
    jne 3f                                   /* not on defense */
    mov eax, [ebx+0xc]
    cmp dword ptr [eax], -1
    jne 3f                                   /* a human-controlled defender */
    push ecx
    push edx
    push LINE_THROUGH
    test byte ptr [state+PASS], 1
    jz 4f
    mov eax, [ebx+0x18]                      /* a person's pass: only within 3 yd of the line of scrimmage */
    fld dword ptr [eax+0x38]
    mov eax, [0xe602ec]
    fsub dword ptr [eax+0x18]
    fabs
    fcomp dword ptr [k_line]
    fnstsw ax
    test ah, 1
    jz 2f
    jmp 5f
4:  mov ecx, [ebx+0x3c]
    movzx ecx, byte ptr [ecx+0x3e]           /* Coverage */
    mov eax, HANDS
    sub eax, ecx
    mov [esp], eax
5:  xor ecx, ecx
    call decide
    shr eax, 24
    cmp eax, [esp]
    jge 2f
    and edi, ~HAND_PARTS
2:  add esp, 4
    pop edx
    pop ecx
3:  ret

receiver:                                    /* a receiver in a catch motion (actions 5 to 7) */
    mov eax, [ebx+0x10]
    mov eax, [eax+4]
    movzx eax, byte ptr [eax+3]
    sub eax, 5
    cmp eax, 2
    ja 3b
    push ecx
    push edx
    mov ecx, ebx
    call until                               /* seconds to the planned catch */
    fcomp dword ptr [k_late]
    fnstsw ax
    test ah, 1
    jnz 2f                                   /* over: retail */
    mov ecx, ebx
    call allowed                             /* the parts this motion catches with */
    test edi, eax
    jnz 1f
    test edi, BODY_PARTS
    jz 4f                                    /* a leg: the ball goes on */
    mov edi, eax                             /* on his arms or chest while he catches: he has it like in his hands */
1:  and edi, eax
    mov ecx, ebx
    mov edx, edi
    call window
    test eax, eax
    jnz 2f
4:  xor edi, edi                             /* too early or the wrong hand: retail knocks the ball away */
2:  pop edx
    pop ecx
    ret

pick:
    cmp dword ptr [0xe602c0], 4
    jne 1f                                   /* not a forward pass in flight */
    mov eax, [ebx+0x38]
    cmp eax, [0xe60284]
    jne 1f                                   /* a receiver */
    fstp st(0)                               /* the roll of this tick; one decision per defender and pass instead */
    push ecx
    push edx
    mov ecx, 0x77
    call decide
    shr eax, 8
    push eax
    fild dword ptr [esp]                     /* 0 .. 2^24 */
    pop eax
    fmul dword ptr [k_u24]
    fdiv dword ptr [0xe6020c]                /* the Interception slider; 0 gives infinity: no picks */
    test byte ptr [state+PASS], 1
    mov eax, offset k_pick
    jz 2f
    mov eax, offset k_pick_h
2:  fdiv dword ptr [eax]
    pop edx
    pop ecx
1:  fcomp dword ptr [esp+4+0x14]             /* the replaced native instructions; EAX is dead until fnstsw */
    fnstsw ax
    ret

/* ---- 0x1E5CBB "mov dword ptr [esp+0x2c], 15.24" (EAX the player's team) and 0x1E691C "mov dword ptr [esp+8], 15.24"
 * (ESI the team); every register is preserved ---- */
reach1:
    push esi
    mov esi, eax
    call extra
    mov [esp+8+0x2c], esi
    pop esi
    ret
reach2:
    push esi
    call extra
    mov [esp+8+8], esi
    pop esi
    ret
extra:                                       /* ESI team -> ESI the extra reach as float bits */
    test esi, esi
    jz 3f
    cmp dword ptr [0xe602c0], 4
    jne 2f
    cmp esi, [0xe60280]
    jne 2f
    test byte ptr [state+PASS], 1
    mov esi, [k_reach_o]
    jz 1f
    mov esi, [k_reach_h]
1:  ret
2:  cmp dword ptr [esi+0x30], 0
    je 3f
    xor esi, esi                             /* a person's team: none, retail */
    ret
3:  mov esi, 0x4173d70a                      /* 15.24 cm, retail */
    ret

.balign 4
k_time:     .float 1.1                       /* seconds until the rusher reaches him */
k_far2:     .float 209032.0                  /* (5 yd = 457.2 cm)^2 */
k_good:     .float 0.75                      /* lowest score he settles for */
k_near:     .float 0.6                       /* seconds between "his window" and "now" */
k_top:      .float 1.1
k_scale:    .float 0.5
k_high:     .float 0.25                      /* how high a long miss flies: share of the miss */
k_u24:      .float 5.9604645e-8              /* 2^-24 */
k_pick:     .float 1.7                       /* interception chance = P x slider x this, CPU passes */
k_pick_h:   .float 1.6                       /* and a person's passes */
k_line:     .float 274.32                    /* 3 yd */
k_free:     .float 1097.28                   /* 12 yd */
k_reach_o:  .float 60.0                      /* cm */
k_reach_h:  .float 60.0                      /* cm */
k_short:    .float 1371.6                    /* 15 yd */
k_open2:    .float 75250.0                   /* (3 yd = 274.32 cm)^2 */
k_late:     .float -0.15                     /* s, retail's own catch window */
k_share:    .long 92                         /* of 256 plays: he passes up his first windows */
k_first:    .float 2.4                       /* s after the snap */
k_step:     .float 0.0173913                 /* s per draw: up to 4.0 s */
k_top_speed: .float 768.1                    /* 8.4 yd/s */
k_acc:      .float 1097.3                    /* 12 yd/s2 */
k_half_acc: .float 548.6
k_cap:      .float 0.3                       /* the widest miss, as a share of the distance */
code_end:
